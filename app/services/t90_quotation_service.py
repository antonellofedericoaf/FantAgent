"""Experimental T90 Leagues prices; legacy quotations and prediction engines are untouched."""
from collections import defaultdict
import hashlib
import json
import math
from fastapi import HTTPException
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.services.t90_competition_data_service import T90CompetitionDataService, ROLES, full_name

MODEL = "t90-price-preview-0.2"
CAPS = {"P": 25, "D": 30, "C": 40, "A": 60}
HARD_CAP = 60
REFERENCE_PEAK = 42
FIELD_SCALE = (REFERENCE_PEAK-1)/(60-1)
PRIOR_MINUTES = 270


def draft_price(role, season_fv, recent_fv, season_share, recent_share, clean_sheet_rate=None):
    """Fixed initial scale; a structural ceiling does not continually renormalize the market."""
    if role not in CAPS:
        return None
    involvement = max(0., min(1., .6*season_share+.4*recent_share))
    if role == "P":
        # Inputs are pure VT90, not fantasy ratings carrying a second conceded-goal deduction.
        quality = lambda vote: max(0., min(1., (vote-5.)/2.))
        strength = .35+.5*(.7*quality(season_fv)+.3*quality(recent_fv))
        if clean_sheet_rate is not None:
            strength += .15*max(0., min(1., clean_sheet_rate))
        value = 1+24*(strength*math.sqrt(involvement))**1.5
    else:
        quality = lambda fv: max(0., min(1., (fv-5.)/3.))
        strength = .7*quality(season_fv)+.3*quality(recent_fv)
        value = 1+(CAPS[role]-1)*FIELD_SCALE*(strength*math.sqrt(involvement))**1.5
        # Exceptional sustained output can grow above the normal 40–44 band.
        value += 8*max(0., season_fv-9.)*math.sqrt(involvement)
    return max(1, min(HARD_CAP, round(value)))


class T90QuotationService:
    def __init__(self, competition, season, engine=None):
        self.engine = engine or default_engine
        self.competition = competition
        if competition == "serie-a":
            from app.services.t90_serie_a_quotation_source import T90SerieAQuotationSource
            self.data = T90SerieAQuotationSource(season, self.engine)
        else:
            self.data = T90CompetitionDataService(competition, season, self.engine)
        self.scope = self.data.scope

    def recompute(self):
        from app.services.t90_competition_import_service import LOCK_KEY
        with self.engine.connect() as lock:
            acquired=lock.execute(text("SELECT pg_try_advisory_lock(:key)"),{"key":LOCK_KEY}).scalar()
            lock.commit()
            if not acquired:
                raise HTTPException(409,"Import o calcolo già in corso; riprova al termine.")
            try:
                return self._recompute()
            finally:
                lock.execute(text("SELECT pg_advisory_unlock(:key)"),{"key":LOCK_KEY})
                lock.commit()

    def _recompute(self):
        data = self.data.data()
        votes = self.data.ratings(data, inputs=True)
        profiles = {r["external_player_id"]: r["payload"] for r in data["player_profile"]}
        by_player = defaultdict(list)
        fixtures = {r["external_fixture_id"]: r["payload"] for r in data["fixture"]
                    if (r["payload"].get("fixture", {}).get("status") or {}).get("short") in {"FT","AET","PEN"}}
        team_games = defaultdict(list)
        for fid, fixture in fixtures.items():
            for side in ("home", "away"):
                team_games[fixture["teams"][side]["id"]].append((fixture["fixture"]["date"], fid))
        for row in votes:
            by_player[row["player_id"]].append(row)
        output = []
        for row in data["squad_player"]:
            pid, tid = row["external_player_id"], row["external_team_id"]
            role = ROLES.get(row["payload"].get("position"))
            if role not in CAPS:
                continue
            games = sorted(team_games[tid])
            recent_ids = {fid for _, fid in games[-3:]}
            player_votes = by_player[pid]
            metric = "vt90" if role == "P" else "fantasy_vote"
            usable = [v for v in player_votes if v[metric] is not None and (v["minutes"] or 0)>0]
            current_team_votes = [v for v in player_votes if v["team_id"] == tid]
            minutes = sum(v["minutes"] or 0 for v in current_team_votes)
            recent_minutes = sum(v["minutes"] or 0 for v in current_team_votes if v["fixture_id"] in recent_ids)
            def shrunk(items):
                mins = sum(v["minutes"] or 0 for v in items)
                return (6.*PRIOR_MINUTES+sum(float(v[metric])*(v["minutes"] or 0) for v in items))/(PRIOR_MINUTES+mins)
            season_fv, recent_fv = shrunk(usable), shrunk([v for v in usable if v["fixture_id"] in recent_ids])
            share = minutes/(90*len(games)) if games else 0
            recent_share = recent_minutes/(90*len(recent_ids)) if recent_ids else 0
            clean_values = [(v.get("input_data") or {}).get("gol_subiti") for v in usable if (v["minutes"] or 0)>=60]
            known_clean = [v for v in clean_values if v is not None]
            clean_rate = sum(v==0 for v in known_clean)/len(known_clean) if known_clean else None
            resolved = row["payload"].get("identity_resolved", True)
            quote = draft_price(role, season_fv, recent_fv, share, recent_share, clean_rate) if resolved and tid is not None else None
            features = {"name": full_name(profiles.get(pid, row["payload"])), "role": role, "team_id": tid,
                        "season_fv": season_fv, "recent_fv": recent_fv, "season_share": share,
                        "recent_share": recent_share, "minutes": minutes, "samples": len(usable),
                        "unusable_samples": sum(v["vt90"] is not None and v["fantasy_vote"] is None for v in player_votes),
                        "role_cap": CAPS[role], "prior_minutes": PRIOR_MINUTES,
                        "season_weight": .7, "recent_weight": .3, "official": False,
                        "performance_basis": "VT90" if role=="P" else "FVT90",
                        "clean_sheet_rate": clean_rate if role=="P" else None,
                        "hard_cap": HARD_CAP, "field_scale": FIELD_SCALE,
                        "identity_resolved": resolved, "ratings_stale": any(v.get("is_stale",False) for v in player_votes),
                        "fixture_inputs": sorted((v["fixture_id"], v["source_hash"]) for v in player_votes)}
            digest = hashlib.sha256(json.dumps([MODEL, features], sort_keys=True).encode()).hexdigest()
            output.append({**self.scope, "player": pid, "model": MODEL, "hash": digest,
                           "price": quote, "features": json.dumps(features, allow_nan=False)})
        with self.engine.begin() as c:
            c.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
                      {"key": "t90-quotes:"+str(self.data.league)+":"+self.data.season})
            if output:
                c.execute(text("""INSERT INTO t90_competition_quotations
                    (league_id,season,player_id,model_version,source_hash,generated_price,features)
                    VALUES(:league,:season,:player,:model,:hash,:price,CAST(:features AS jsonb))
                    ON CONFLICT(league_id,season,player_id) DO UPDATE SET
                     model_version=EXCLUDED.model_version,source_hash=EXCLUDED.source_hash,
                     generated_price=EXCLUDED.generated_price,features=EXCLUDED.features,
                     revision=t90_competition_quotations.revision+1,calculated_at=now(),updated_at=now()
                    WHERE t90_competition_quotations.source_hash<>EXCLUDED.source_hash"""), output)
        return {"draft": True, "model": MODEL, "players": len(output), "active_in_game": False, "usable_in_test_leagues": True}

    def listing(self, query="", role=None, team=None):
        self.data.data()  # Ensure season exists and scope is supported.
        with self.engine.connect() as c:
            rows = [dict(r) for r in c.execute(text("""SELECT player_id,generated_price,manual_price,
                COALESCE(manual_price,generated_price) AS price,manual_reason,features,revision,
                calculated_at,updated_at,model_version FROM t90_competition_quotations
                WHERE league_id=:league AND season=:season ORDER BY COALESCE(manual_price,generated_price) DESC NULLS LAST,player_id"""),
                self.scope).mappings()]
        from app.services.t90_competition_data_service import search_key
        from app.services.t90_initial_quotation_service import T90InitialQuotationService
        initial = T90InitialQuotationService(self.competition,self.data.season,self.engine).rows()
        from pathlib import Path
        study_path=Path(__file__).resolve().parents[1]/"config/t90_initial_experiments.json"
        studies=json.loads(study_path.read_text()) if self.competition=="serie-a" and study_path.exists() else None
        if studies and studies["season"]!=self.data.season:studies=None
        items = []
        for row in rows:
            features = row.pop("features")
            row.update(name=features["name"], role=features["role"], team_id=features["team_id"],
                       minutes=features["minutes"], samples=features["samples"],
                       season_fv=round(features["season_fv"], 2), recent_fv=round(features["recent_fv"], 2),
                       season_share=round(features["season_share"], 3), recent_share=round(features["recent_share"], 3),
                       performance_basis=features.get("performance_basis","FVT90"),
                       data_status="unresolved" if not features.get("identity_resolved",True) else "stale" if features.get("ratings_stale") else "available",
                       manual=row["manual_price"] is not None)
            reference = getattr(self.data,"reference",{}).get(row["player_id"],{})
            row.update(reference_price=reference.get("reference_price"), reference_at=reference.get("reference_at"),
                       difference=row["price"]-reference["reference_price"] if row["price"] is not None and reference.get("reference_price") is not None else None,
                       team_name=reference.get("team_name"))
            draft = initial.get(row["player_id"],{})
            row.update(initial_price=draft.get("price"), initial_generated_price=draft.get("generated_price"),
                       initial_locked=draft.get("is_locked",False), initial_revision=draft.get("revision"),
                       initial_features=draft.get("features"), reference_initial_price=reference.get("reference_initial"),
                       initial_difference=draft["price"]-reference["reference_initial"] if draft.get("price") is not None and reference.get("reference_initial") is not None else None)
            benchmark=(studies or {}).get("rows",{}).get(str(row["player_id"]),{})
            row.update(initial_study_a=benchmark.get("a"),initial_study_b=benchmark.get("b"),
                       initial_study_a_difference=benchmark["a"]-benchmark["reference_initial"] if benchmark else None,
                       initial_study_b_difference=benchmark["b"]-benchmark["reference_initial"] if benchmark else None)
            if role and row["role"] != role or team and row["team_id"] != team or query and search_key(query) not in search_key(row["name"]):
                continue
            items.append(row)
        return {"items": items, "draft": True, "model": MODEL, "active_in_game": False, "usable_in_test_leagues": True,
                "parameters": {"role_caps": CAPS, "hard_cap": HARD_CAP, "reference_peak": REFERENCE_PEAK,
                               "field_scale": FIELD_SCALE, "prior_minutes": PRIOR_MINUTES, "season_weight": .7, "recent_weight": .3},
                "initial_experiments":{k:v for k,v in studies.items() if k!="rows"} if studies else None,
                "reference_available": self.competition=="serie-a",
                "comparison": self.comparison(items),
                "calibrated": False}

    @staticmethod
    def comparison(items):
        pairs = [r for r in items if r["generated_price"] is not None and r.get("reference_price") is not None]
        return {"players":len(pairs),
                "mae":round(sum(abs(r["generated_price"]-r["reference_price"]) for r in pairs)/len(pairs),2) if pairs else None,
                "within_2":sum(abs(r["generated_price"]-r["reference_price"])<=2 for r in pairs),
                "unresolved":sum(r.get("data_status")=="unresolved" for r in items)}

    def change(self, player_id, price, revision, reason, user):
        if not user or user.get("role") != "admin" or not user.get("is_superuser") or user.get("status", "active") != "active":
            raise HTTPException(403, "Solo l’amministratore del sito può modificare le quotazioni.")
        with self.engine.begin() as c:
            row = c.execute(text("""SELECT * FROM t90_competition_quotations
                WHERE league_id=:league AND season=:season AND player_id=:player FOR UPDATE"""),
                {**self.scope, "player": player_id}).mappings().first()
            if row is None:
                raise HTTPException(404, "Quotazione non trovata.")
            if row["revision"] != revision:
                raise HTTPException(409, "La quotazione è cambiata. Aggiorna i dati prima di salvarla.")
            if price is not None and (type(price) is not int or not 1 <= price <= HARD_CAP):
                raise HTTPException(422, "Prezzo non valido.")
            if not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 500:
                raise HTTPException(422, "Inserisci una motivazione da 5 a 500 caratteri.")
            before = row["manual_price"] if row["manual_price"] is not None else row["generated_price"]
            after = price if price is not None else row["generated_price"]
            c.execute(text("""UPDATE t90_competition_quotations SET manual_price=:price,manual_reason=:reason,
                manual_actor_id=:actor,revision=revision+1,updated_at=now()
                WHERE league_id=:league AND season=:season AND player_id=:player"""),
                {**self.scope, "player": player_id, "price": price, "reason": reason.strip(), "actor": user["id"]})
            c.execute(text("""INSERT INTO t90_competition_quotation_changes
                (league_id,season,player_id,actor_id,previous_price,new_price,previous_manual_price,
                 new_manual_price,reason,revision)
                VALUES(:league,:season,:player,:actor,:before,:after,:previous,:price,:reason,:revision)"""),
                {**self.scope, "player": player_id, "actor": user["id"], "before": before, "after": after,
                 "previous": row["manual_price"], "price": price, "reason": reason.strip(), "revision": revision+1})
        return {"saved": True, "price": after, "revision": revision+1, "draft": True}

    def history(self, player_id):
        with self.engine.connect() as c:
            return {"items": [dict(r) for r in c.execute(text("""SELECT previous_price,new_price,
                previous_manual_price,new_manual_price,reason,revision,actor_id,created_at
                FROM t90_competition_quotation_changes WHERE league_id=:league AND season=:season
                AND player_id=:player ORDER BY id DESC LIMIT 100"""),
                {**self.scope, "player": player_id}).mappings()]}
