"""Read existing identities/catalogues for initial-price experiments; never infer a person by fuzzy name."""
from collections import defaultdict
from datetime import datetime
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.services.t90_quotation_service import T90QuotationService
from app.services.t90_serie_a_quotation_source import canonical_player_id, quotation_identity_links
from app.services.t90_competition_data_service import full_name


def initial_targets(competition,season,engine=None):
    engine=engine or default_engine
    service=T90QuotationService(competition,season,engine)
    data=service.data.data()
    league=service.data.league
    profiles={r["external_player_id"]:r["payload"] for r in data["player_profile"]}
    with engine.connect() as c:
        quotes=[dict(r) for r in c.execute(text("""SELECT player_id,features FROM t90_competition_quotations
            WHERE league_id=:league AND season=:season"""),{"league":league,"season":season}).mappings()]
        identities=[dict(r) for r in c.execute(text("SELECT player_id,source,external_id FROM player_external_identities")).mappings()]
        first_quotes={r["external_player_id"]:dict(r) for r in c.execute(text("""SELECT DISTINCT ON(q.external_player_id)
            q.external_player_id,q.team_slug,q.team_code,q.classic_role,q.player_name,q.captured_at
            FROM fantacalcio_quotation_snapshots q JOIN fantacalcio_import_runs ir ON ir.id=q.run_id
            WHERE ir.season=:season ORDER BY q.external_player_id,q.captured_at,q.id"""),
            {"season":season}).mappings()} if league==135 else {}
        existing_profiles=[dict(r) for r in c.execute(text("""SELECT external_player_id,payload FROM api_football_datasets
            WHERE kind='player_profile' ORDER BY imported_at,id""")).mappings()] if league==135 else []
    links=quotation_identity_links(engine) if league==135 else {}
    ids=defaultdict(set)
    for row in identities:
        if row["source"]=="api_football":
            ids[canonical_player_id(row["player_id"],links)].add(int(row["external_id"]))
    api_profiles={r["external_player_id"]:r["payload"] for r in existing_profiles}
    dates=[r["payload"]["fixture"]["date"][:10] for r in data["fixture"]]
    cutoff=min(dates) if dates else season[:4]+"-08-01"
    from app.normalization.team_names import canonical_team_name
    team_ids={canonical_team_name(r["payload"]["team"]["name"]):r["external_team_id"] for r in data["team"]}
    targets=[]
    for row in quotes:
        pid=row["player_id"];f=row["features"]
        local=service.data.reference.get(pid,{}).get("local_player_id") if league==135 else None
        candidates=ids.get(local,set())
        api_id=next(iter(candidates)) if len(candidates)==1 else None
        if league!=135:
            api_id=pid
        profile=api_profiles.get(api_id,profiles.get(pid,{})) if league==135 else profiles.get(pid,{})
        if api_id is None and profile.get("id"):
            api_id=int(profile["id"])
        first=first_quotes.get(pid,{})
        first_seen=str(first.get("captured_at") or cutoff)[:10]
        initial_team=next((team_ids[key] for value in (first.get("team_slug"),first.get("team_code"))
            if (key:=canonical_team_name(value)) in team_ids),None) if first else f["team_id"]
        initial_role=str(first.get("classic_role") or f["role"]).upper()
        targets.append({"player_id":pid,"api_player_id":api_id,"local_player_id":local,
            "name":f["name"],"role":initial_role,"team_id":initial_team,"profile":profile,
            "aliases":[full_name(profile),first.get("player_name","")],"cutoff":max(cutoff,first_seen),
            "first_seen":first_seen,"preseason":first_seen<=cutoff,"roster_snapshot":"opening_list" if first else "current_roster",
            "league_id":league,"season":season,
            "identity_resolved":f.get("identity_resolved",True)})
    return targets,cutoff


def local_prior_inputs(targets,year,engine=None):
    engine=engine or default_engine
    api_ids=[t["api_player_id"] for t in targets if t["api_player_id"]]
    histories=defaultdict(dict);injuries=defaultdict(list);team_games={};teams={};meta={};team_goals={}
    with engine.connect() as c:
        rows=[dict(r) for r in c.execute(text("""SELECT kind,external_player_id,external_team_id,payload
            FROM api_football_datasets WHERE season=:season AND
            ((kind='player_season' AND external_player_id=ANY(:ids)) OR kind IN('standing','fixture','league'))
            ORDER BY imported_at,id"""),{"season":f"{year}-{year+1}","ids":api_ids}).mappings()]
        cached=[dict(r) for r in c.execute(text("""SELECT api_player_id,payload FROM t90_historical_responses
            WHERE season_year=:year AND api_player_id=ANY(:ids)"""),{"year":year,"ids":api_ids}).mappings()]
        cached_meta=c.execute(text("SELECT league_id,payload FROM t90_historical_leagues WHERE season_year=:year"),{"year":year}).all()
        injury_rows=c.execute(text("""SELECT external_player_id,payload FROM api_football_datasets
            WHERE kind='sidelined' AND external_player_id=ANY(:ids)"""),{"ids":api_ids}).all()
    for pid,payload in injury_rows:injuries[pid].append(payload)
    games=defaultdict(set)
    for row in rows:
        kind,p=row["kind"],row["payload"]
        if kind=="league":
            meta[p["league"]["id"]]=p
        elif kind=="fixture" and (p["fixture"].get("status") or {}).get("short") in {"FT","AET","PEN"}:
            lid=p["league"]["id"]
            for side in ("home","away"):games[(lid,p["teams"][side]["id"])].add(p["fixture"]["id"])
        elif kind=="standing":
            lid=135  # Local prior archive contains the Serie A standings.
            rank=p.get("rank");played=(p.get("all") or {}).get("played")
            if rank:teams[(lid,p["team"]["id"])]=(21-rank)/20
            if played:team_games[(lid,p["team"]["id"])]=played
            goals=(p.get("all") or {}).get("goals",{}).get("for")
            if goals is not None:team_goals[(lid,p["team"]["id"])]=goals
        elif kind=="player_season":
            st=p.get("statistics") or {}
            if st.get("league",{}).get("season")==year:
                histories[row["external_player_id"]][(st["league"]["id"],st["team"]["id"])]=st
    for key,fids in games.items():team_games[key]=max(team_games.get(key,0),len(fids))
    meta.update(dict(cached_meta))
    for lid,metadata in meta.items():
        for group in metadata.get("standings_snapshot",[]):
            for standings in group.get("league",{}).get("standings",[]):
                size=max((r.get("rank",0) for r in standings),default=0)
                for standing in standings:
                    rank=standing.get("rank")
                    if rank and size:
                        teams[(lid,standing["team"]["id"])]=(size+1-rank)/size
                    played=(standing.get("all") or {}).get("played")
                    if played:team_games[(lid,standing["team"]["id"])]=played
                    goals=(standing.get("all") or {}).get("goals",{}).get("for")
                    if goals is not None:team_goals[(lid,standing["team"]["id"])]=goals
    public_stats_ids=set(histories)
    history_scope={}
    for row in cached:
        payload=row["payload"]
        history_scope[row["api_player_id"]]=payload.get("scope") or ("full_player_year" if row["api_player_id"] not in public_stats_ids else "available_local_spells")
        if "sidelined" in payload:injuries[row["api_player_id"]]=payload["sidelined"]
        for item in payload.get("statistics",[]):
            st=item.get("statistics") or {}
            if st.get("league",{}).get("season")==year:
                histories[row["api_player_id"]][(st["league"]["id"],st["team"]["id"])]=st
        team_games.update({tuple(map(int,k.split(":"))):v for k,v in payload.get("team_games",{}).items()})
    # Pure VT90 from the prior season, when already available; never recompute the legacy archive.
    from app.services.vt90_service import Vt90Service
    prior_quality=defaultdict(dict)
    for vote in Vt90Service(engine).records(f"{year}-{year+1}",135,allow_stale=True):
        api=vote.get("api_player_id")
        if api is None or vote.get("vt90") is None or not (vote.get("minutes") or 0)>0:continue
        api=int(api)
        if api not in api_ids:continue
        old=prior_quality[api].get(vote["match_id"])
        if old is None or vote["coverage"]>old["coverage"]:prior_quality[api][vote["match_id"]]=vote
    quality={}
    for api,games in prior_quality.items():
        mins=sum(v["minutes"] for v in games.values())
        quality[api]=(6*900+sum(float(v["vt90"])*v["minutes"] for v in games.values()))/(900+mins)
    return {"prior_vt90":quality,"histories":{pid:list(spells.values()) for pid,spells in histories.items()},
            "injuries":dict(injuries),"team_games":team_games,"team_goals":team_goals,"team_strength":teams,"league_meta":meta,
            "cached_ids":{r["api_player_id"] for r in cached},
            "cached_complete_ids":{pid for pid,scope in history_scope.items() if scope=="full_player_year"},
            "history_scope":history_scope}


def injury_context(periods,cutoff):
    from datetime import date
    day=date.fromisoformat(cutoff)
    active=False;recent=False;unknown=False;seen=set()
    for row in periods:
        start=row.get("start");end=row.get("end")
        if not start or (start,end,row.get("type")) in seen:continue
        seen.add((start,end,row.get("type")))
        try:begin=date.fromisoformat(start[:10])
        except (ValueError,TypeError):continue
        if begin>day:continue
        try:finish=date.fromisoformat(end[:10]) if end else None
        except (ValueError,TypeError):finish=None
        if finish is None:
            if (day-begin).days<=90:unknown=True
            continue
        if finish>=day:
            active=True  # Later actual recovery date is NOT used as a preseason prognosis.
        elif (finish-begin).days>=60 and (day-finish).days<=90:
            recent=True
    return {"injured_at_cutoff":active,"recent_long_return":recent,"uncertain":unknown,
            "coverage":"historical_periods" if periods else "unknown",
            "future_recovery_days":None}
