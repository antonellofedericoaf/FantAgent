"""Conservative name suggestions; ambiguous names always require confirmation."""
import re
from rapidfuzz import fuzz
from sqlalchemy import text
from app.database.connection import engine
from app.services.league_file_parser import normalize
from app.services.vt90_view_service import Vt90ViewService
from app.services.league_player_identities import (
    VERIFIED_IDENTITIES, VERIFIED_PROVIDER_ALIASES, VERIFIED_DISPLAY_NAMES, verified_links,
)


def candidate_score(player, candidate):
    if not (player.get("mantra_mode") or player.get("mantra_roles")) and player["role"] != str(candidate["classic_role"]).upper():
        return 0
    needle = normalize(player["name"])
    aliases = {normalize(candidate.get("player")),normalize(candidate.get("listone_name")), *[normalize(name) for name in candidate.get("aliases",[])]}
    aliases.discard("")
    score = max((fuzz.ratio(needle,alias) for alias in aliases),default=0)
    if needle in aliases:
        score = 100
    # An explicit screen ellipsis may truncate the first name after a full compound surname.
    # Require a substantial multiword prefix; the normal uniqueness margin still applies.
    if re.search(r"(?:\.\.\.|…)\s*$",player["name"]) and len(needle)>=8 and len(needle.split())>=2:
        if any(alias.startswith(needle) for alias in aliases):
            score = max(score,97)
    # Full surname plus explicit first-name abbreviations (J. / Jo.), in either order.
    prefixes = {normalize(value) for value in re.findall(r"(?<!\w)([^\W\d_]{1,3})\.",player["name"],re.UNICODE)}
    tokens = needle.split()
    for alias in aliases:
        other = alias.split()
        long = [t for t in tokens if len(t)>1 and t not in prefixes]
        initials = [t for t in tokens if len(t)==1 or t in prefixes]
        if long and all(t in other for t in long) and initials and len(tokens)==len(other):
            remaining = list(other)
            for t in long:
                remaining.remove(t)
            for prefix in sorted(initials,key=len,reverse=True):
                match = next((i for i,word in enumerate(remaining) if word.startswith(prefix)),None)
                if match is None:
                    break
                remaining.pop(match)
            else:
                if not remaining:
                    score = max(score,97)
    club = str(player.get("club_code") or "").upper()
    if club and candidate.get("team_code") and club != candidate["team_code"].upper():
        score -= 8
    return max(0,score)


def suggest(player, candidates):
    ranked = sorted(((candidate_score(player,c),c) for c in candidates),
                    key=lambda item:(-item[0],item[1]["player_id"]))
    ranked = [(score,c) for score,c in ranked[:5] if score >= 55]
    selected = None
    if ranked and ranked[0][0] >= 95 and (len(ranked)==1 or ranked[0][0]-ranked[1][0] >= 8):
        selected = ranked[0][1]["player_id"]
    return selected, [{"id":c["player_id"],"name":c["player"],"club":c.get("team_code"),
                       "role":c["classic_role"].upper(),"score":round(score,1)} for score,c in ranked]


def round_catalogue(season, round_number, *, season_records=None):
    if season_records is None:
        season_records = Vt90ViewService().select(season,"matches")
    records = [r for r in season_records if r.get("round") == round_number]
    candidates, ratings, duplicate = {}, {}, set()
    def canonical(pid):
        seen = set()
        for _ in range(32):
            if pid in seen:
                raise ValueError("Identità calciatore non valida.")
            seen.add(pid)
            target = merges.get(pid)
            if target is None:
                return pid
            pid = target
        raise ValueError("Identità calciatore non valida.")
    with engine.connect() as c:
        quotes = c.execute(text("""SELECT DISTINCT ON(q.player_id) q.player_id,p.name AS player,
            q.player_name AS listone_name,q.classic_role,q.team_code,q.mantra_roles
            FROM fantacalcio_quotation_snapshots q JOIN fantacalcio_import_runs r ON r.id=q.run_id
            JOIN players p ON p.id=q.player_id WHERE r.season=:season
            AND q.player_id IS NOT NULL ORDER BY q.player_id,q.captured_at DESC,q.id DESC"""),
            {"season":season}).mappings().all()
        merges = dict(c.execute(text("SELECT source_player_id,target_player_id FROM player_merges")).all())
        from app.services.fixture_player_identity_service import fixture_identities
        identity_report = fixture_identities(engine)
        for source,target in identity_report["links"].items():
            source,target = canonical(source),canonical(target)
            if source != target:
                merges[source] = target
        external_ids = list({value for pair in VERIFIED_IDENTITIES for value in pair}
                            | {value for _,external,api in VERIFIED_PROVIDER_ALIASES for value in (external,api)})
        providers = ["fantacalcio","api_football",*[source for source,_,_ in VERIFIED_PROVIDER_ALIASES]]
        provider_rows = c.execute(text("""SELECT player_id,source,external_id
            FROM player_external_identities WHERE source=ANY(:providers) AND external_id=ANY(:ids)
            UNION SELECT id AS player_id,external_source AS source,external_id
            FROM players WHERE external_source=ANY(:providers) AND external_id=ANY(:ids)"""),
            {"ids":external_ids,"providers":providers}).mappings().all()
        for source,target in verified_links(provider_rows,canonical).items():
            source,target = canonical(source),canonical(target)
            if source != target:
                merges[source] = target
        identities = {canonical(r["player_id"]) for r in quotes}
        identities.update(canonical(r["player_id"]) for r in season_records)
        name_ids = identities | {source for source in merges if canonical(source) in identities}
        names = dict(c.execute(text("SELECT id,name FROM players WHERE id=ANY(:ids)"), {"ids":list(name_ids)}).all()) if name_ids else {}
        from app.services.player_name_service import PlayerNameService
        names = PlayerNameService.load(c,names)
        for pid in list(names):
            if canonical(pid)==pid and pid in identity_report["names"]:
                names[pid] = identity_report["names"][pid]
        for external_id,display_name in VERIFIED_DISPLAY_NAMES.items():
            targets = {canonical(r["player_id"]) for r in provider_rows
                       if r["source"]=="api_football" and str(r["external_id"])==external_id}
            if len(targets)==1:
                names[next(iter(targets))] = display_name
        for raw in quotes:
            if str(raw["classic_role"]).upper() in {"P","D","C","A"}:
                pid = canonical(raw["player_id"])
                if pid not in candidates:
                    candidates[pid] = {**dict(raw),"player_id":pid,"player":names.get(pid,raw["player"]),"aliases":[]}
                candidates[pid]["aliases"].extend([raw["player"],raw["listone_name"]])
        # Keep the season roster searchable even when a selected round has no ratings.
        for raw in season_records:
            pid = canonical(raw["player_id"])
            if pid not in candidates:
                candidates[pid] = {k:raw.get(k) for k in ["player_id","player","listone_name","classic_role","team_code"]}
                candidates[pid].update(player_id=pid,player=names.get(pid,raw["player"]),aliases=[])
        profiles = c.execute(text("""SELECT DISTINCT ON(local_player_id) local_player_id,payload
            FROM api_football_datasets WHERE kind='player_profile' AND season=:season
            AND local_player_id=ANY(:ids) ORDER BY local_player_id,imported_at DESC,id DESC"""),
            {"season":season,"ids":list(identities)}).mappings().all() if identities else []
        for profile in profiles:
            pid = canonical(profile["local_player_id"])
            candidate = candidates.get(pid)
            if not candidate:
                continue
            data = profile["payload"]
            first, last = data.get("firstname") or "", data.get("lastname") or ""
            aliases = candidate.setdefault("aliases",[])
            aliases.extend([data.get("name") or "", (first+" "+last).strip()])
            # Leghe uses surname + first initial (Goncalves P. / Pote).
            for index in range(len(last.split())):
                surname = " ".join(last.split()[index:])
                if first:
                    aliases.extend([surname+" "+first[0],first[0]+" "+surname])
        for source in merges:
            candidate = candidates.get(canonical(source))
            if candidate and names.get(source):
                candidate.setdefault("aliases",[]).append(names[source])
        statuses = dict(c.execute(text("SELECT id,status FROM matches WHERE id=ANY(:ids)"),
                                 {"ids":list({r["match_id"] for r in records})}).all()) if records else {}
    for raw in records:
        row = dict(raw)
        pid = canonical(row["player_id"])
        row["player_id"] = pid
        row["player"] = names.get(pid,row["player"])
        # The season listone defines the fantasy role; the statistical VT90 role stays in inputs.
        row["classic_role"] = str(candidates.get(pid,{}).get("classic_role") or row.get("classic_role") or "").upper()
        row["provisional"] = str(statuses.get(row["match_id"]) or "").casefold() not in {
            "finished","ft","aet","pen","completed","after_extra_time","after_penalties"}
        if pid in ratings:
            if ratings[pid]["match_id"] != row["match_id"]:
                duplicate.add(pid)
            elif row.get("coverage",0) > ratings[pid].get("coverage",0):
                ratings[pid] = row
        else:
            ratings[pid] = row
        if pid not in candidates:
            candidates[pid] = {k:row.get(k) for k in ["player_id","player","listone_name","classic_role","team_code"]}
    for pid in duplicate:
        # A double appearance in the same round requires upstream identity repair.
        ratings[pid] = {**ratings[pid],"vt90":None,"vt90_calibrated":None}
    for candidate in candidates.values():
        candidate["source_ids"] = [source for source in merges if canonical(source)==candidate["player_id"]]
    return [c for c in candidates.values() if str(c.get("classic_role") or "").upper() in {"P","D","C","A"}], ratings
