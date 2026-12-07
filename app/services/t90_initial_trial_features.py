"""Offline C-trial inputs; the published A/B features and active quotations are untouched."""
from collections import defaultdict
from copy import deepcopy
from datetime import date
import math
from sqlalchemy import text
from app.services.t90_initial_features import build_features, number, FACTORS

TRIAL_FEATURES = ["healthy_usage", "club_strength",
                  "expected_bonus", "expected_key_passes", "expected_shots_on", "quality",
                  "market_log", "saves_90", "conceded_90"]

def senior_spell(st, meta, cutoff):
    league = st.get("league", {})
    info = meta.get(league.get("id"), {})
    name = str(league.get("name") or info.get("league", {}).get("name") or "").lower()
    excluded = ("summer series", "friendly", "friendlies", "youth", "u18", "u19",
                "u20", "u21", "u23", "under 18", "under 19", "primavera", "reserve")
    seasons = [s for s in info.get("seasons", []) if s.get("year") == league.get("season")]
    return (info.get("league", {}).get("type") == "League"
            and (info.get("country") or {}).get("name") != "World"
            and not any(word in name for word in excluded)
            and len(seasons) == 1 and bool(seasons[0].get("end"))
            and seasons[0]["end"][:10] < cutoff)

def observed_metric(spells, group, key):
    """Missing in one spell does not erase another; retain the observed-minute denominator."""
    total = minutes = 0.
    found = False
    for st in spells:
        val = number((st.get(group) or {}).get(key))
        mins = number((st.get("games") or {}).get("minutes"))
        if val is not None and mins is not None and mins > 0:
            total += val * FACTORS.get(st["league"]["id"], .7)
            minutes += mins
            found = True
    return (total, minutes) if found else (None, 0.)

def period_kind(period):
    kind = str(period.get("type") or "").strip().lower()
    if "suspend" in kind or kind in {"red card","yellow card","yellow cards"}:
        return "suspended"
    if kind in {"", "unknown", "personal reasons", "international duty"}:
        return "unknown"
    return "medical"


def classify_availability(starting, bench, minutes, medical=False, suspended=False):
    # Actual participation/selection wins over a stale medical period.
    if starting:
        return "starter"
    if bench:
        return "substitute" if (minutes or 0) > 0 else "bench_unused" if minutes == 0 else "bench_unknown_minutes"
    if medical:
        return "medical"
    if suspended:
        return "suspended"
    return "unknown"  # Not selected / missing is not proof of a technical exclusion.

def healthy_usage(summary, fallback):
    known = sum(summary.get(k, 0) for k in ("starter", "substitute", "bench_unused", "bench_unknown_minutes"))
    if known < 8:
        return fallback, "aggregate_fallback"
    start_minutes = summary.get("starter_minutes", [])
    sub_minutes = summary.get("substitute_minutes", [])
    avg_start = sum(start_minutes)/len(start_minutes) if start_minutes else 75.
    avg_sub = sum(sub_minutes)/len(sub_minutes) if sub_minutes else 20.
    # Known unused benches count as available but without minutes. Unknown absences do not.
    estimate = (summary.get("starter", 0)*avg_start + summary.get("substitute", 0)*avg_sub
                + summary.get("bench_unknown_minutes", 0)*10.)/(90*known)
    return min(1., estimate), "observed_when_available"

def load_availability(targets, inputs, engine, year=2025):
    """Only exact identities and prior-season senior fixtures, no provider calls."""
    from app.services.t90_serie_a_quotation_source import quotation_identity_links, canonical_player_id
    links = quotation_identity_links(engine)
    canon = lambda pid: canonical_player_id(pid, links)
    with engine.connect() as c:
        c.exec_driver_sql("SET TRANSACTION READ ONLY")
        fixtures = [dict(r) for r in c.execute(text("""SELECT external_fixture_id,payload->'fixture' fixture,
            payload->'league' league,payload->'teams' teams,payload->'lineups' lineups
            FROM api_football_datasets WHERE kind='fixture_detail' AND season=:season"""),
            {"season":f"{year}-{year+1}"}).mappings()]
        identities = c.execute(text("SELECT player_id,external_id FROM player_external_identities WHERE source='api_football'")).all()
        apps = [dict(r) for r in c.execute(text("""SELECT a.player_id,a.minutes,a.source,a.absence_status,
            a.played,mi.external_id fid FROM appearances a JOIN matches m ON m.id=a.match_id
            JOIN match_external_identities mi ON mi.match_id=m.id AND mi.source='api_football'
            WHERE m.football_season=:season AND m.is_friendly IS NOT TRUE"""),
            {"season":f"{year}-{year+1}"}).mappings()]
    api_by_local = defaultdict(set)
    for local, ext in identities:
        api_by_local[canon(local)].add(int(ext))
    observations = {}
    for a in apps:
        candidates = api_by_local.get(canon(a["player_id"]), set())
        if len(candidates) != 1:
            continue
        key = (next(iter(candidates)), int(a["fid"]))
        old = observations.get(key)
        if old is None or a["source"] == "api_football":
            observations[key] = {**a, **({"explicit_absence":old["explicit_absence"]} if old and old.get("explicit_absence") else {})}
        # Keep explicit medical evidence from Diretta even when API minutes are preferred.
        if a["absence_status"] in ("infortunato", "squalificato"):
            observations[key] = {**observations[key], "explicit_absence":a["absence_status"]}
    by_team = defaultdict(list)
    for f in fixtures:
        if (f["fixture"].get("status") or {}).get("short") not in {"FT","AET","PEN"}:
            continue
        for side in ("home", "away"):
            by_team[(f["league"]["id"], f["teams"][side]["id"])].append(f)
    result = {}
    for t in targets:
        pid = t["api_player_id"]
        spells = [s for s in inputs["histories"].get(pid, []) if senior_spell(s, inputs["league_meta"], t["cutoff"])]
        fixtures_seen = {}
        for s in spells:
            for fixture in by_team.get((s["league"]["id"], s["team"]["id"]), []):
                if fixture["fixture"]["date"][:10] < t["cutoff"]:
                    fixtures_seen[fixture["external_fixture_id"]] = (fixture, s["team"]["id"])
        summary = defaultdict(int)
        summary["starter_minutes"] = []
        summary["substitute_minutes"] = []
        for fid, (f, tid) in fixtures_seen.items():
            selected = next((line for line in (f["lineups"] or []) if line["team"]["id"] == tid), {})
            if not selected.get("startXI"):
                summary["unknown"] += 1
                continue
            starts = {p["player"]["id"] for p in selected.get("startXI", [])}
            bench = {p["player"]["id"] for p in selected.get("substitutes", [])}
            obs = observations.get((pid, fid), {})
            mins = number(obs.get("minutes"))
            if mins is None and obs.get("played") is False:
                mins = 0.
            status = obs.get("explicit_absence") or obs.get("absence_status")
            medical = status == "infortunato"
            suspended = status == "squalificato"
            for period in inputs["injuries"].get(pid, []):
                begin, end = period.get("start"), period.get("end")
                if begin and end and begin[:10] <= f["fixture"]["date"][:10] <= end[:10]:
                    kind = period_kind(period)
                    if kind == "suspended":
                        suspended = True
                    elif kind == "medical":
                        medical = True
            kind = classify_availability(pid in starts, pid in bench, mins, medical, suspended)
            summary[kind] += 1
            if medical and kind in ("starter","substitute"):
                summary["conflicting_medical_period"] += 1
            if kind in ("starter","substitute") and mins is not None and mins > 0:
                summary[kind+"_minutes"].append(mins)
        summary["fixtures_seen"] = len(fixtures_seen)
        summary["known_available"] = sum(summary[k] for k in ("starter","substitute","bench_unused","bench_unknown_minutes"))
        summary["unknown_note"] = "Includes unregistered periods and unobserved absences; never interpreted as technical choice."
        result[pid] = dict(summary)
    return result

def build_trial_features(targets, inputs, market, availability):
    # Never mutate frozen B's input dictionaries or annual valuation snapshot.
    filtered = deepcopy(inputs)
    by_api = {t["api_player_id"]:t for t in targets}
    filtered["histories"] = {pid:[s for s in spells if senior_spell(s, inputs["league_meta"], by_api[pid]["cutoff"])]
                              for pid, spells in inputs["histories"].items() if pid in by_api}
    filtered["injuries"] = {pid:[p for p in periods if period_kind(p) == "medical"]
                            for pid,periods in inputs["injuries"].items()}
    rows = build_features(targets, filtered, deepcopy(market))
    for row in rows:
        pid = row["api_player_id"]
        spells = filtered["histories"].get(pid, [])
        base = row["features"]
        context = availability.get(pid, {})
        usage, source = healthy_usage(context, base["expected_usage"])
        features = {"healthy_usage":usage, "club_strength":base["club_strength"],
                    "quality":base["prior_vt90"] if base["prior_vt90"] is not None else base["prior_rating"],
                    "market_log":math.log1p(row["market"]["value_eur"]/1e6)
                                 if row["market"] and row["market"]["eligible"] else None,
                    "saves_90":base["saves_90"] if row["role"]=="P" else 0.,
                    "conceded_90":base["conceded_90"] if row["role"]=="P" else 0.}
        # Shrink per-90 rates on observed minutes, then project a common 38-game opportunity.
        # More G/A cannot reduce the corresponding feature or dilute the other's denominator.
        priors = {"P":(.0,.0,.0,.0),"D":(.025,.025,.5,.1),
                  "C":(.08,.08,1.,.3),"A":(.2,.07,.8,.8)}[row["role"]]
        for (group, key, name), prior in zip(
                [("goals","total","expected_goals"),("goals","assists","expected_assists"),
                 ("passes","key","expected_key_passes"),("shots","on","expected_shots_on")], priors):
            val, mins = observed_metric(spells, group, key)
            relative_target = FACTORS.get(row["league_id"],1.)
            features[name] = ((90*val/relative_target+450*prior)/(mins+450)*38*usage
                              if val is not None and usage is not None else None)
        features["expected_bonus"] = (3*features["expected_goals"]+features["expected_assists"]
                                      if features["expected_goals"] is not None and features["expected_assists"] is not None else None)
        row["trial_features"] = features
        row["availability_evidence"] = context
        row["usage_source"] = source
        row["quality_source"] = ("prior_pure_vt90" if base["prior_vt90"] is not None
                                 else "prior_provider_rating" if base["prior_rating"] is not None else "unknown")
        row["trial_expected_usage"] = usage
    return rows
