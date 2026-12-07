"""Read-only, offline study of opening prices. Never changes game prices or calls a provider."""
import csv
import hashlib
import json
import math
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.database.connection import engine
from app.services.t90_serie_a_quotation_source import quotation_identity_links, canonical_player_id
from app.services.vt90_service import Vt90Service

SEASON = "2026-2027"
PRIOR = "2025-2026"
ROLES = ("P", "D", "C", "A")


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (ValueError, TypeError):
        return None


def timestamp(value):
    return datetime.fromisoformat(str(value).replace("Z", "+00:00")).replace(tzinfo=timezone.utc)


def load_rows():
    links = quotation_identity_links(engine)
    canonical = lambda pid: canonical_player_id(pid, links)
    with engine.connect() as c:
        c.exec_driver_sql("SET TRANSACTION READ ONLY")
        quotes = [dict(r) for r in c.execute(text("""SELECT q.* FROM fantacalcio_quotation_snapshots q
            JOIN fantacalcio_import_runs ir ON ir.id=q.run_id WHERE ir.season=:season
            ORDER BY q.captured_at,q.id"""), {"season": SEASON}).mappings()]
        datasets = [dict(r) for r in c.execute(text("""SELECT kind,season,payload,local_player_id,
            external_player_id,external_team_id,local_match_id,external_fixture_id
            FROM api_football_datasets WHERE league_id=135
            AND ((season=:prior AND kind IN ('player_season','standing','fixture'))
                OR (season=:season AND kind IN ('player_profile','fixture')))
            ORDER BY imported_at,id"""), {"prior": PRIOR, "season": SEASON}).mappings()]
        identities = [dict(r) for r in c.execute(text(
            "SELECT player_id,source,external_id FROM player_external_identities")).mappings()]
        fixture_links = [dict(r) for r in c.execute(text("""SELECT mi.match_id,mi.external_id
            FROM match_external_identities mi JOIN matches m ON m.id=mi.match_id
            WHERE mi.source='api_football' AND m.football_season=:prior"""),
            {"prior": PRIOR}).mappings()]
    providers = defaultdict(set)
    for r in identities:
        providers[(r["source"], str(r["external_id"]))].add(canonical(r["player_id"]))
    first, latest, initial_versions = {}, {}, defaultdict(set)
    for q in quotes:
        pid = q["external_player_id"]
        first.setdefault(pid, q)
        latest[pid] = q
        initial_versions[pid].add(q["classic_initial"])
    assert all(len(v) == 1 for v in initial_versions.values()), "Opening values changed; inspect vintages first"
    cutoff = min(timestamp(r["payload"]["fixture"]["date"]) for r in datasets
                 if r["season"] == SEASON and r["kind"] == "fixture")
    ranks, clubs, stats, births, finished_ids = {}, {}, {}, {}, set()
    for r in datasets:
        p = r["payload"]
        if r["kind"] == "fixture" and r["season"] == PRIOR:
            if p["fixture"]["status"]["short"] in {"FT", "AET", "PEN"} and timestamp(p["fixture"]["date"]) < cutoff:
                finished_ids.add(r["external_fixture_id"])
        elif r["kind"] == "standing":
            tid = p["team"]["id"]
            ranks[tid] = (21-p["rank"])/20
            clubs[tid] = p["team"]["name"]
        elif r["kind"] == "player_profile":
            candidates = providers.get(("api_football", str(r["external_player_id"])), set())
            local = canonical(r["local_player_id"])
            if local is None and len(candidates) == 1:
                local = next(iter(candidates))
            if local is not None and (p.get("birth") or {}).get("date"):
                births[local] = p["birth"]["date"]
        elif r["kind"] == "player_season":
            st = p.get("statistics") or {}
            if st.get("league", {}).get("id") != 135 or st.get("league", {}).get("season") != 2025:
                continue
            candidates = providers.get(("api_football", str(r["external_player_id"])), set())
            local = canonical(r["local_player_id"])
            if local is None and len(candidates) == 1:
                local = next(iter(candidates))
            if local is None or candidates and candidates != {local}:
                continue
            stats[(local, r["external_team_id"])] = st
            if (p.get("player", {}).get("birth") or {}).get("date"):
                births[local] = p["player"]["birth"]["date"]
    from app.normalization.team_names import canonical_team_name
    club_ids = {canonical_team_name(name): tid for tid, name in clubs.items()}
    local_to_fixture = {}
    for link in fixture_links:
        fid = int(link["external_id"])
        if fid in finished_ids:
            local_to_fixture[link["match_id"]] = fid
    prior_votes = defaultdict(dict)
    for vote in Vt90Service(engine).records(PRIOR, 135, allow_stale=True):
        fid = local_to_fixture.get(vote["match_id"])
        if fid is None:
            continue
        pid = canonical(vote["player_id"])
        previous = prior_votes[pid].get(fid)
        if previous is None or vote["coverage"] > previous["coverage"]:
            prior_votes[pid][fid] = vote
    stats_by_player = defaultdict(list)
    for (pid, tid), st in stats.items():
        stats_by_player[pid].append((tid, st))
    rows = []
    for external, q in first.items():
        if timestamp(q["captured_at"]) >= cutoff:
            continue
        role = str(q["classic_role"]).upper()
        if role not in ROLES or q["classic_initial"] is None:
            continue
        provider_ids = providers.get(("fantacalcio", str(external)), set())
        local = canonical(latest[external]["player_id"])
        if local is None and len(provider_ids) == 1:
            local = next(iter(provider_ids))
        if provider_ids and local is not None and provider_ids != {local}:
            local = None  # Conflicting identities are excluded, never guessed.
        history = stats_by_player.get(local, [])
        team_id = next((club_ids[key] for value in (q["team_slug"], q["team_code"])
                        if (key := canonical_team_name(value)) in club_ids), None)
        f = {"club_strength": ranks.get(team_id), "club_unknown": float(team_id not in ranks),
             "history_missing": float(not history)}
        try:
            f["age"] = (cutoff.date()-datetime.fromisoformat(births[local]).date()).days/365.25
        except (KeyError, ValueError):
            f["age"] = None
        def total(group, field):
            values = [number(st.get(group, {}).get(field)) for _, st in history]
            return sum(values) if values and all(v is not None for v in values) else None
        mins, starts, apps = total("games", "minutes"), total("games", "lineups"), total("games", "appearences")
        f.update(minutes_share=min(mins/3420, 1) if mins is not None else None,
                 starts_share=min(starts/38, 1) if starts is not None else None,
                 appearances_share=min(apps/38, 1) if apps is not None else None)
        for group, field, key in [("goals","total","goals"),("goals","assists","assists"),
                                 ("penalty","scored","penalties"),("passes","key","key_passes"),
                                 ("cards","yellow","yellow"),("cards","red","red")]:
            value = total(group, field)
            f[key] = value
        if role == "P":
            for field in ("saves", "conceded"):
                value = total("goals", field)
                f[field+"_90"] = 90*value/(mins+450) if value is not None and mins is not None else None
        else:
            f.update(saves_90=None, conceded_90=None)
        votes = list(prior_votes.get(local, {}).values())
        usable = [v for v in votes if v["vt90"] is not None and (v["minutes"] or 0) > 0]
        vm = sum(v["minutes"] for v in usable)
        f["vt90"] = (6*900+sum(float(v["vt90"])*v["minutes"] for v in usable))/(900+vm) if usable else None
        f["vt90_missing"] = float(not usable)
        previous_team = max(history, key=lambda x: number(x[1].get("games", {}).get("minutes")) or 0)[0] if history else None
        f["changed_club"] = float(previous_team != team_id) if previous_team is not None and team_id is not None else None
        rows.append({"id": external, "local_id": local, "group": str(local) if local is not None else "list:"+str(external),
                     "name": q["player_name"], "role": role, "team": q["team_code"],
                     "initial": q["classic_initial"], "current": latest[external]["classic_current"],
                     "first_seen": str(q["captured_at"]), "features": f})
    # Competition proxy is observable from the opening roster; no price labels are used.
    totals = defaultdict(float)
    for r in rows:
        totals[(r["team"], r["role"])] += r["features"]["minutes_share"] or 0
    for r in rows:
        mins = r["features"]["minutes_share"]
        denom = totals[(r["team"], r["role"])]
        r["features"]["roster_minutes_share"] = mins/denom if mins is not None and denom else None
    audit = {"opening_players_all": len(first), "initial_values_stable": True, "preseason_players": len(rows),
             "later_entries_excluded": len(first)-len(rows), "cutoff": cutoff.isoformat(),
             "prior_season": PRIOR, "historical_matches": len(finished_ids),
             "with_prior_serie_a_stats": sum(r["features"]["history_missing"] == 0 for r in rows),
             "with_prior_vt90": sum(r["features"]["vt90_missing"] == 0 for r in rows),
             "known_prior_club": sum(r["features"]["club_unknown"] == 0 for r in rows),
             "starting_probability_archived": False,
             "scope": "retrospective opening-price reconstruction; all sporting outcomes precede cutoff; source data imported later",
             "unavailable_inputs": ["preseason starting probabilities", "historic depth charts", "verified prior seasons outside Serie A"]}
    return rows, audit


def fold(row, count, salt):
    return int(hashlib.sha256((salt+row["group"]).encode()).hexdigest()[:12], 16) % count


class Ridge:
    def __init__(self, features, alpha=10):
        self.features, self.alpha = features, alpha

    def vector(self, row):
        role, f = row["role"], row["features"]
        values = [1., *[float(role == r) for r in ROLES[:-1]]]
        for r in ROLES:
            for name in self.features:
                value = f[name]
                values.append(0. if role != r else value if value is not None else self.impute[(r,name)])
        return values

    def fit(self, rows):
        self.impute = {}
        for role in ROLES:
            for name in self.features:
                values = [r["features"][name] for r in rows if r["role"] == role and r["features"][name] is not None]
                self.impute[(role,name)] = float(np.median(values)) if values else 0.
        x = np.asarray([self.vector(r) for r in rows], dtype=float)
        self.mean, self.scale = x.mean(axis=0), x.std(axis=0)
        self.mean[0], self.scale[0] = 0., 1.
        self.scale[self.scale < 1e-8] = 1.
        x = (x-self.mean)/self.scale
        y = np.asarray([r["initial"] for r in rows], dtype=float)
        penalty = np.eye(x.shape[1])*self.alpha
        penalty[0,0] = 0
        self.beta = np.linalg.solve(x.T@x+penalty, x.T@y)
        return self

    def predict(self, rows):
        x = np.asarray([self.vector(r) for r in rows], dtype=float)
        return np.clip(((x-self.mean)/self.scale)@self.beta, 1, 60)

    def coefficients(self):
        names = ["intercept", *["role:"+r for r in ROLES[:-1]],
                 *[r+":"+name for r in ROLES for name in self.features]]
        coefficients = self.beta/self.scale
        coefficients[0] -= float(np.sum(self.mean[1:]*coefficients[1:]))
        return dict(zip(names, map(float, coefficients)))


def metrics(rows, predictions):
    target = np.asarray([r["initial"] for r in rows])
    errors = abs(np.rint(predictions)-target)
    high = target >= 15
    return {"players": len(rows), "mae": round(float(errors.mean()),3),
            "mae_initial_at_least_15": round(float(errors[high].mean()),3) if high.any() else None,
            "expensive_players": int(high.sum()), "within_2": int((errors <= 2).sum()),
            "bias": round(float((np.rint(predictions)-target).mean()),3)}


def selection_loss(rows, predictions):
    target = np.asarray([r["initial"] for r in rows])
    err = abs(predictions-target)
    high = target >= 15
    return .5*float(err.mean())+.5*float(err[high].mean()) if high.any() else float(err.mean())


def tune(rows, features):
    scores = []
    for alpha in (1.,10.,100.):
        pred = np.zeros(len(rows))
        for inner in range(3):
            train = [r for r in rows if fold(r,3,"inner") != inner]
            ids = [i for i,r in enumerate(rows) if fold(r,3,"inner") == inner]
            fitted = Ridge(features,alpha).fit(train)
            pred[ids] = fitted.predict([rows[i] for i in ids])
        scores.append((selection_loss(rows,pred),alpha))
    return min(scores)[1]


def price_fingerprints():
    with engine.connect() as c:
        c.exec_driver_sql("SET TRANSACTION READ ONLY")
        queries = {
            "imported_prices": "SELECT id,external_player_id,classic_initial,classic_current FROM fantacalcio_quotation_snapshots ORDER BY id",
            "t90_prices": "SELECT league_id,season,player_id,generated_price,manual_price,revision FROM t90_competition_quotations ORDER BY league_id,season,player_id",
        }
        return {key:hashlib.sha256(json.dumps([list(r) for r in c.execute(text(sql))],default=str).encode()).hexdigest()
                for key,sql in queries.items()}


def main():
    before = price_fingerprints()
    rows, audit = load_rows()
    context = ["club_strength","club_unknown","age"]
    history = ["history_missing","minutes_share","starts_share","appearances_share","goals","assists",
               "penalties","key_passes","yellow","red","saves_90","conceded_90","vt90","vt90_missing"]
    candidates = {"role_median": None, "role_club_age": context,
                  "role_prior_performance": history,
                  "role_prior_performance_club": context+history+["changed_club","roster_minutes_share"]}
    predictions, results = {}, {}
    for name, features in candidates.items():
        pred = np.zeros(len(rows));alphas=[]
        for outer in range(5):
            train = [r for r in rows if fold(r,5,"outer") != outer]
            ids = [i for i,r in enumerate(rows) if fold(r,5,"outer") == outer]
            test = [rows[i] for i in ids]
            if features is None:
                medians = {role:float(np.median([r["initial"] for r in train if r["role"] == role])) for role in ROLES}
                pred[ids] = [medians[r["role"]] for r in test]
            else:
                alpha = tune(train, features);alphas.append(alpha)
                pred[ids] = Ridge(features,alpha).fit(train).predict(test)
        predictions[name] = pred
        results[name] = {**metrics(rows,pred), "selection_loss": round(selection_loss(rows,pred),3),
                         "outer_selected_alphas": alphas,
                         "by_role": {role: metrics([r for r in rows if r["role"] == role],
                             pred[[i for i,r in enumerate(rows) if r["role"] == role]]) for role in ROLES}}
        print(name, json.dumps(results[name]), flush=True)
    winner = min(results,key=lambda key:results[key]["selection_loss"])
    features = candidates[winner]
    model = Ridge(features,tune(rows,features)).fit(rows) if features else None
    examples = []
    for i,r in enumerate(rows):
        if r["id"] in {133,2788,5589,6052,7523,5995,5585,2764,6875}:
            examples.append({k:r[k] for k in ("id","name","role","team","initial","current")} |
                            {"historical":r["features"],"out_of_fold_initial_estimate":int(np.rint(predictions[winner][i]))})
    from app.services.fantacalcio_squad_service_v13 import FantacalcioStrategicSquadService
    league_factors = {name:FantacalcioStrategicSquadService._league_factor(name, "")
        for name in ("Premier League (Inghilterra)", "LaLiga (Spagna)", "Bundesliga (Germania)",
                     "Ligue 1 (Francia)", "Serie A (Italia)", "Eredivisie", "Liga Portugal",
                     "Serie B (Italia)", "Primavera 1 (Italia)", "Other")}
    after = price_fingerprints()
    assert before == after, "Price data changed during analysis; rerun without concurrent price updates"
    report = {"audit":audit, "prices_unchanged":True,
              "existing_analysis_league_factors":{"implementation":"fantacalcio_squad_service_v10.py",
                  "active_model":FantacalcioStrategicSquadService.MODEL_VERSION,
                  "values":league_factors,"learned_from_initial_prices":False}, "validation":"Nested 5 outer / 3 inner player-group folds; no same player in train/test; imputation/scaling fit only on training.",
              "selection":"50% overall absolute error + 50% absolute error on initial prices >=15; expensive tail is not hidden by many cheap players.",
              "models":results,"exploratory_winner":winner,"model_features":features,
              "final_alpha":model.alpha if model else None,"coefficients":model.coefficients() if model else {},
              "examples":examples,"applied":False,
              "limitations":["One season of opening labels; no independent league/year validation.",
                             "No archived preseason starting probabilities; previous starts and roster competition are proxies.",
                             "No verified foreign prior league history; newcomers are incomplete, not presumed weak.",
                             "Feature-family winner selected exploratorily on these folds; a final independent holdout remains required.",
                             "Club differences are associations, not causal estimates.",
                             "This reconstructs opening prices only; weekly changes need a separately validated model."]}
    dest=ROOT/"reports/t90-initial-price-study-2026-12-07"
    dest.with_suffix(".json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    with dest.with_suffix(".csv").open("w",newline="") as out:
        writer=csv.writer(out)
        writer.writerow(["id","name","role","team","initial","latest","history_missing",*candidates])
        for i,r in enumerate(rows):
            writer.writerow([r["id"],r["name"],r["role"],r["team"],r["initial"],r["current"],r["features"]["history_missing"],
                             *[int(np.rint(predictions[name][i])) for name in candidates]])
    print(json.dumps({"audit":audit,"winner":winner,"examples":examples},ensure_ascii=False),flush=True)


if __name__ == "__main__":
    main()
