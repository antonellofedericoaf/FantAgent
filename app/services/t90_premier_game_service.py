"""Premier catalogue and provisional insights for the existing isolated league engine."""
from datetime import datetime
import re
from sqlalchemy import text
from app.services.t90_league_scope import current_scope
from app.services.t90_competition_data_service import T90CompetitionDataService, ROLES, full_name
from app.services.managed_league_common import engine


def sync_premier_storage(season):
    if not current_scope.get():
        raise RuntimeError("Sincronizzazione consentita solo nell'archivio Premier.")
    service=T90CompetitionDataService("premier-league",season,engine)
    data=service.data()
    profiles={r["external_player_id"]:r["payload"] for r in data["player_profile"]}
    with engine.begin() as c:
        for row in data["team"]:
            team=row["payload"]["team"]
            c.execute(text("""INSERT INTO teams(id,name,country,league) VALUES(:i,:n,'England','Premier League')
                ON CONFLICT(id) DO UPDATE SET name=EXCLUDED.name"""),{"i":team["id"],"n":team["name"]})
        for row in data["squad_player"]:
            pid=row["external_player_id"];p=row["payload"];role=ROLES.get(p.get("position"))
            c.execute(text("""INSERT INTO players(id,name,team_id,position,external_source,external_id,status)
                VALUES(:i,:n,:t,:r,'api_football',:x,'ACTIVE')
                ON CONFLICT(id) DO UPDATE SET name=EXCLUDED.name,team_id=EXCLUDED.team_id,position=EXCLUDED.position"""),
                {"i":pid,"n":full_name(profiles.get(pid,p)),"t":row["external_team_id"],"r":role,"x":str(pid)})
        for row in data["fixture"]:
            p=row["payload"];fid=p["fixture"]["id"];date=p["fixture"]["date"]
            c.execute(text("""INSERT INTO matches(id,date,competition,home_team,away_team,home_score,away_score,
                football_season,source_season,kickoff_at,status,external_source,external_id,competition_scope)
                VALUES(:i,:d,'Premier League',:h,:a,:hs,:as,:s,:s,:kick,:status,'api_football',:x,'club')
                ON CONFLICT(id) DO UPDATE SET home_score=EXCLUDED.home_score,away_score=EXCLUDED.away_score,
                 kickoff_at=EXCLUDED.kickoff_at,status=EXCLUDED.status"""),
                {"i":fid,"d":datetime.fromisoformat(date.replace("Z","+00:00")).strftime("%d.%m.%y"),
                 "h":p["teams"]["home"]["name"],"a":p["teams"]["away"]["name"],
                 "hs":(p.get("goals") or {}).get("home"),"as":(p.get("goals") or {}).get("away"),
                 "s":season,"kick":date,"status":p["fixture"]["status"]["short"],"x":str(fid)})
    return {"teams":len(data["team"]),"players":len(data["squad_player"]),"fixtures":len(data["fixture"])}


def premier_catalogue(season):
    service=T90CompetitionDataService("premier-league",season,engine)
    data=service.data();profiles={r["external_player_id"]:r["payload"] for r in data["player_profile"]}
    names={r["external_team_id"]:r["payload"]["team"]["name"] for r in data["team"]}
    return [{"player_id":r["external_player_id"],"player":full_name(profiles.get(r["external_player_id"],r["payload"])),
             "classic_role":ROLES.get(r["payload"].get("position")),"mantra_roles":[],
             "team_code":names.get(r["external_team_id"]),"aliases":[r["payload"].get("name","")],"source_ids":[]}
            for r in data["squad_player"] if ROLES.get(r["payload"].get("position"))]


def enrich_premier_roster(players,season,number,rules):
    from app.services.managed_league_provisional import enrich
    service=T90CompetitionDataService("premier-league",season,engine)
    data=service.data()
    fixtures={}
    for row in data["fixture"]:
        p=row["payload"]
        match=re.search(r"(\d+)$",str(p["league"].get("round") or ""))
        if match and int(match[1])==number:
            fixtures[p["fixture"]["id"]]=p
    team_fixture={p["teams"][side]["id"]:p for p in fixtures.values() for side in ("home","away")}
    memberships={r["external_player_id"]:r["external_team_id"] for r in data["squad_player"]}
    teams={r["external_team_id"]:r["payload"]["team"]["name"] for r in data["team"]}
    all_votes=service.ratings(data,inputs=True)
    by_player={v["player_id"]:v for v in all_votes if v["fixture_id"] in fixtures}
    means={}
    for v in all_votes:
        if v["vt90"] is not None:means.setdefault(v["player_id"],[]).append(float(v["vt90"]))
    result=[];votes={}
    keys=("gol_totali","assist_totali","ammonizioni","espulsioni_totali","autogol","rigori_sbagliati","rigori_parati","gol_subiti")
    for raw in players:
        p=dict(raw);pid=p["player_id"];tid=memberships.get(pid);f=team_fixture.get(tid)
        values=means.get(pid,[])
        p.update(player_team=teams.get(tid),photo=None,probability=None,prediction_at=None,prediction_confidence=None,
            availability=None,iff=None,iff_at=None,mean_vt90=round(sum(values)/len(values),2) if values else None,
            vt90_samples=len(values),vote_status="PENDING_VALIDATION",official=None,
            recommendation_score=(sum(values)/len(values)*2 if values else 0))
        if f:
            side="away" if f["teams"]["home"]["id"]==tid else "home"
            p.update(opponent=f["teams"][side]["name"],fixture_status=f["fixture"]["status"]["short"],
                     fixture_kickoff=f["fixture"]["date"])
        v=by_player.get(pid)
        if v:
            votes[pid]={"player_id":pid,"match_id":v["fixture_id"],"minutes":v["minutes"],"vt90":float(v["vt90"]) if v["vt90"] is not None else None,
                "calculated_at":v["calculated_at"],"sv_reason":v["sv_reason"],
                "inputs":{key:v["input_data"].get(key) for key in keys}}
        result.append(p)
    return enrich(result,votes,rules) if rules else result
