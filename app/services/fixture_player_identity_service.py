"""Read-time cross-provider identities supported by repeated fixture evidence."""
from collections import defaultdict
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.normalization.team_names import canonical_team_name
from app.normalization.season import parse_diretta_date
from app.normalization.player_names import is_abbreviated
from app.services.rating_comparison_service import compatible_names
from app.services.player_name_service import PlayerNameService
from app.services.response_cache import ResponseCache


def infer_links(rows, merges=None):
    merges = merges or {}
    def canonical(pid):
        seen = set()
        while pid in merges and pid not in seen:
            seen.add(pid)
            pid = merges[pid]
        return pid
    fixtures = defaultdict(list)
    for raw in rows:
        day = parse_diretta_date(str(raw.get("date") or ""))
        side = canonical_team_name(raw.get("team") or "")
        home, away = (canonical_team_name(raw.get(k) or "") for k in ("home_team","away_team"))
        if not day or side not in {home,away} or raw.get("source") not in {"diretta","api_football"}:
            continue
        fixtures[(str(day),*sorted((home,away)),side)].append({**raw,"pid":canonical(raw["player_id"])})
    options, reverse, evidence, conflicts = defaultdict(set), defaultdict(set), defaultdict(dict), defaultdict(dict)
    for fixture, players in fixtures.items():
        direct = [r for r in players if r["source"]=="diretta"]
        api = [r for r in players if r["source"]=="api_football"]
        reserved = {r["pid"] for r in direct} & {r["pid"] for r in api}
        for source in direct:
            for target in api:
                a,b = source["pid"],target["pid"]
                if a==b or a in reserved or b in reserved:
                    continue
                names_a = [source.get("name"),source.get("display_name")]
                names_b = [target.get("name"),target.get("display_name")]
                if not any(compatible_names(x,y) for x in names_a for y in names_b if x and y):
                    continue
                options[a].add(b);reverse[b].add(a)
                pair = a,b
                if source.get("minutes") is None or target.get("minutes") is None or source.get("starter") is None or target.get("starter") is None:
                    continue
                if abs(source["minutes"]-target["minutes"])>1 or bool(source["starter"])!=bool(target["starter"]):
                    conflicts[pair][fixture] = {"date":fixture[0],"source_minutes":source["minutes"],"target_minutes":target["minutes"],"source_starter":bool(source["starter"]),"target_starter":bool(target["starter"])}
                    continue
                evidence[pair][fixture] = {"date":fixture[0],"team":source.get("team"),
                    "minutes":target["minutes"],"starter":bool(target["starter"]),
                    "source_name":source.get("display_name") or source["name"],
                    "target_name":target.get("display_name") or target["name"]}
    links, reviewed, rejected = {}, [], []
    for (a,b), matches in sorted(evidence.items()):
        games = list(matches.values())
        informative = {r["minutes"] for r in games if 0<r["minutes"]<85}
        reason = ("ambiguous_identity" if len(options[a])!=1 or len(reverse[b])!=1 else
                  "conflicting_participation" if conflicts[(a,b)] and (len(games)<6 or len(games)/(len(games)+len(conflicts[(a,b)]))<.9) else
                  "insufficient_repeated_evidence" if len(games)<3 or len(informative)<2 and len(games)<6 else None)
        item = {"source_id":a,"target_id":b,"source_name":games[0]["source_name"],
                "target_name":games[0]["target_name"],"matching_fixtures":len(games),
                "informative_minutes":sorted(informative),"fixtures":games,"participation_disagreements":list(conflicts[(a,b)].values())}
        if reason:
            rejected.append({**item,"reason":reason})
        else:
            links[a] = b
            reviewed.append(item)
    return {"links":links,"reviewed":reviewed,"rejected":rejected}


def fixture_identities(engine=None):
    engine = engine or default_engine
    key = "fixture-identities:v2:"+str(id(engine))
    cached = ResponseCache.get(key)
    if cached is not None:
        return cached
    if getattr(getattr(engine,"dialect",None),"name","postgresql")!="postgresql":
        return {"links":{},"reviewed":[],"rejected":[],"names":{}}
    with engine.connect() as c:
        merges = dict(c.execute(text("SELECT source_player_id,target_player_id FROM player_merges")).all())
        rows = [dict(r) for r in c.execute(text("""SELECT a.player_id,a.source,a.minutes,a.starter,p.name,
            COALESCE(v.context->>'team',t.name) AS team,m.date,m.home_team,m.away_team
            FROM appearances a JOIN players p ON p.id=a.player_id JOIN matches m ON m.id=a.match_id
            LEFT JOIN teams t ON t.id=p.team_id LEFT JOIN vt90_ratings v ON v.appearance_id=a.id
            WHERE a.source IN ('diretta','api_football') AND a.played IS TRUE AND a.minutes>0""")).mappings()]
        names = PlayerNameService.load(c,{r["player_id"]:r["name"] for r in rows})
    for row in rows:
        row["display_name"] = names.get(row["player_id"],row["name"])
    result = infer_links(rows,merges)
    # A verified complete name is preferable to an abbreviated provider label.
    for item in result["reviewed"]:
        a,b = item["source_id"],item["target_id"]
        if is_abbreviated(names.get(b)) and not is_abbreviated(names.get(a)):
            names[b] = names[a]
    result["names"] = names
    return ResponseCache.set(key,result,ttl=45)
