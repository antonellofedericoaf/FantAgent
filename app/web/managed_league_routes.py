
"""Thin HTTP contracts for private leagues and site-wide post-match publication."""
from fastapi import APIRouter,Depends,HTTPException,Request,Query
from pydantic import Field,StrictInt
from app.services.managed_league_models import Contract,CreateLeague,LeagueSettings,Lineup,Trade
from app.services.managed_league_service import ManagedLeagueService as Leagues
from app.services.league_team_assignment_service import LeagueTeamAssignmentService as Assignments
from app.services.managed_league_lineups import ManagedLeagueLineups as Lineups
from app.services.managed_league_market import ManagedLeagueMarket as Market
from app.services.managed_league_common import engine,season,rows,fixtures
from app.services.vt90_publication_service import Vt90PublicationService as Publications
from app.web.league_simulator_routes import body_bytes
from starlette.concurrency import run_in_threadpool

def identity(request:Request):
    user=getattr(request.state,"user",None)
    if not user or not user.get("id") or user.get("status","active")!="active":
        raise HTTPException(401,"Accedi con un account attivo.")
    origin=request.headers.get("origin")
    if request.method not in {"GET","HEAD"} and origin and origin.rstrip("/")!=str(request.base_url).rstrip("/"):
        raise HTTPException(403,"Origine non autorizzata.")
    return user

def site_admin(user=Depends(identity)):
    if user.get("role")!="admin":
        raise HTTPException(403,"Solo l'amministratore del sito può pubblicare i voti VT90.")
    return user

router=APIRouter(tags=["Leghe"],dependencies=[Depends(identity)])

class ListoneTeam(Contract):
    name:str=Field(min_length=1,max_length=100)
class ListoneRoster(Contract):
    player_ids:list[StrictInt]=Field(min_length=25,max_length=25)
    quotes:dict[str,StrictInt|None]=Field(max_length=50)
    revision:int=Field(ge=0)
    request_key:str=Field(min_length=16,max_length=80,pattern=r"^[a-zA-Z0-9_-]+$")
class Join(Contract):
    invite_code:str=Field(min_length=12,max_length=100)
class TeamInvitation(Contract):
    email:str=Field(min_length=3,max_length=320)
    revision:int=Field(ge=0)
class UnassignTeam(Contract):
    revision:int=Field(ge=0)
    expected_user_id:StrictInt=Field(gt=0)
    reason:str=Field(default="Rimozione richiesta dall'amministratore",min_length=5,max_length=300)
class InvitationToken(Contract):
    token:str=Field(pattern=r"^[a-zA-Z0-9_-]{24}\.[a-f0-9]{64}$")
class SettingsChange(Contract):
    settings:LeagueSettings
    revision:int=Field(ge=1)
class ImportConfirmation(Contract):
    assignments:dict[str,StrictInt]=Field(default_factory=dict,max_length=1600)
    balances:dict[str,StrictInt]=Field(max_length=64)
class Schedule(Contract):
    name:str=Field(min_length=1,max_length=100)
    type:str=Field(pattern="^(SCONTRI_DIRETTI|PUNTI_TOTALI)$")
    rounds:list[int]=Field(min_length=1,max_length=38)
class Accept(Contract):
    accept:bool
class Replace(Contract):
    outgoing_id:int=Field(gt=0)
    incoming_id:int=Field(gt=0)
    quote_id:int=Field(gt=0)
    request_key:str=Field(min_length=16,max_length=80,pattern=r"^[a-zA-Z0-9_-]+$")
class Action(Contract):
    action:str=Field(pattern="^(accept|approve|reject|cancel)$")
class Adjustment(Contract):
    amount:int=Field(ge=-1000000000,le=1000000000)
    reason:str=Field(min_length=5,max_length=300)
class Publish(Contract):
    fingerprint:str=Field(pattern=r"^[a-f0-9]{64}$")
    automatic_ack:list[str]=Field(default_factory=list,max_length=500)
class Recalculate(Contract):
    recalculate:bool=False

@router.get("/api/leagues")
def list_leagues(user=Depends(identity)):
    return {"leagues":Leagues.list(user),"invitations":Assignments.inbox(user),"settings_schema":LeagueSettings.model_json_schema(),"defaults":LeagueSettings().model_dump()}

@router.post("/api/leagues")
def create(payload:CreateLeague,user=Depends(identity)):
    return Leagues.create(user,payload)

@router.post("/api/leagues/join")
def join(payload:Join,user=Depends(identity)):
    return Leagues.join(user,payload.invite_code)

@router.post("/api/leagues/team-invitations/preview")
def preview_invitation(payload:InvitationToken,user=Depends(identity)):
    return Assignments.preview(user,payload.token)

@router.post("/api/leagues/team-invitations/{key}/respond")
def respond_invitation(key:str,payload:Accept,user=Depends(identity)):
    return Assignments.respond(user,key,payload.accept)

@router.post("/api/leagues/{lid}/seasons/{sid}/teams/{tid}/invitations")
def invite_team(lid:str,sid:str,tid:str,payload:TeamInvitation,request:Request,user=Depends(identity)):
    return Assignments.invite(lid,sid,tid,user,payload.email,payload.revision,str(request.base_url))

@router.post("/api/leagues/{lid}/seasons/{sid}/teams/{tid}/unassign")
def unassign_team(lid:str,sid:str,tid:str,payload:UnassignTeam,user=Depends(identity)):
    return Assignments.remove(lid,sid,tid,user,payload.revision,payload.expected_user_id,payload.reason)

@router.post("/api/leagues/{lid}/seasons/{sid}/team-invitations/{key}/revoke")
def revoke_team_invitation(lid:str,sid:str,key:str,user=Depends(identity)):
    return Assignments.revoke(lid,sid,key,user)

@router.post("/api/leagues/{lid}/seasons")
def new_season(lid:str,payload:CreateLeague,user=Depends(identity)):
    return Leagues.create_season(lid,user,payload)

@router.get("/api/leagues/{lid}/seasons/{sid}")
def view(lid:str,sid:str,user=Depends(identity)):
    return Leagues.view(lid,sid,user)

@router.get("/api/leagues/{lid}/seasons/{sid}/calendar")
def calendar_options(lid:str,sid:str,user=Depends(identity)):
    return Lineups.calendar_options(lid,sid,user)

@router.put("/api/leagues/{lid}/seasons/{sid}/settings")
def settings(lid:str,sid:str,payload:SettingsChange,user=Depends(identity)):
    Leagues.settings(lid,sid,user,payload.settings,payload.revision)
    return {"saved":True}

@router.post("/api/leagues/{lid}/seasons/{sid}/import-rosters")
async def upload(lid:str,sid:str,request:Request,filename:str=Query(max_length=200),user=Depends(identity)):
    from app.services.league_roster_parser import MAX_ROSTER_UPLOAD
    data=await body_bytes(request,MAX_ROSTER_UPLOAD)
    try:
        return await run_in_threadpool(Leagues.preview,lid,sid,user,data,filename)
    except ValueError as e:
        raise HTTPException(422,str(e)) from None

@router.post("/api/leagues/{lid}/import-rosters")
async def upload_alias(lid:str,request:Request,season_id:str,filename:str=Query(max_length=200),user=Depends(identity)):
    return await upload(lid,season_id,request,filename,user)

@router.post("/api/leagues/{lid}/seasons/{sid}/imports/{key}/confirm")
def confirm_import(lid:str,sid:str,key:str,payload:ImportConfirmation,user=Depends(identity)):
    return Leagues.commit_import(lid,sid,user,key,payload.assignments,payload.balances)

@router.post("/api/leagues/{lid}/seasons/{sid}/teams/{tid}/claim")
def claim(lid:str,sid:str,tid:str,user=Depends(identity)):
    return Leagues.claim(lid,sid,user,tid)

@router.post("/api/leagues/{lid}/seasons/{sid}/claims/{key}")
def resolve_claim(lid:str,sid:str,key:str,payload:Accept,user=Depends(identity)):
    Leagues.resolve_claim(lid,sid,user,key,payload.accept)
    return {"resolved":True}

@router.post("/api/leagues/{lid}/seasons/{sid}/competitions")
def schedule(lid:str,sid:str,payload:Schedule,user=Depends(identity)):
    if any(n<1 or n>38 for n in payload.rounds):
        raise HTTPException(422,"Giornate Serie A da 1 a 38.")
    return Lineups.calendar(lid,sid,user,payload.name,payload.type,payload.rounds)

@router.get("/api/leagues/{lid}/seasons/{sid}/rounds/{rid}/teams/{tid}")
def lineup_view(lid:str,sid:str,rid:str,tid:str,user=Depends(identity)):
    return Lineups.view(lid,sid,rid,tid,user)

@router.put("/api/leagues/{lid}/seasons/{sid}/rounds/{rid}/teams/{tid}/lineup")
def lineup_save(lid:str,sid:str,rid:str,tid:str,payload:Lineup,user=Depends(identity)):
    return Lineups.save(lid,sid,rid,tid,user,payload)

@router.get("/api/leagues/{lid}/seasons/{sid}/rounds/{rid}/teams/{tid}/recommend")
def recommend(lid:str,sid:str,rid:str,tid:str,formation:str,user=Depends(identity)):
    from app.services.managed_league_insights import recommend as advise
    data=Lineups.view(lid,sid,rid,tid,user)
    if formation not in data["round"]["rules"]["allowed_formations"]:
        raise HTTPException(422,"Modulo non consentito.")
    return advise(data["players"],formation,data["round"]["rules"])

@router.post("/api/leagues/{lid}/seasons/{sid}/rounds/{rid}/calculate")
def calculate(lid:str,sid:str,rid:str,payload:Recalculate,user=Depends(identity)):
    from app.services.managed_league_results import calculate
    with engine.begin() as c:
        return calculate(c,lid,sid,rid,user,payload.recalculate)

@router.get("/api/leagues/{lid}/seasons/{sid}/rounds/{rid}/results")
def results(lid:str,sid:str,rid:str,user=Depends(identity)):
    from app.services.managed_league_lineups import scoped_round,freeze_due
    with engine.begin() as c:
        season(c,lid,sid,user,lock=True)
        freeze_due(c,sid)
        r=scoped_round(c,sid,rid)
        r.pop("roster_snapshot",None)
        return {"round":r,"results":rows(c,"SELECT * FROM league_results WHERE round_id=:r",r=rid),
            "matches":rows(c,"SELECT * FROM league_matches WHERE round_id=:r ORDER BY id",r=rid),
            "history":rows(c,"SELECT revision,fingerprint,created_at,actor_id FROM league_result_history WHERE round_id=:r ORDER BY revision DESC",r=rid)}

@router.get("/api/leagues/{lid}/seasons/{sid}/free-agents")
def free_agents(lid:str,sid:str,user=Depends(identity)):
    return Market.free_agents(lid,sid,user)

@router.post("/api/leagues/{lid}/seasons/{sid}/teams/{tid}/replace")
def replace(lid:str,sid:str,tid:str,payload:Replace,user=Depends(identity)):
    return Market.replace(lid,sid,user,tid,payload.outgoing_id,payload.incoming_id,payload.quote_id,payload.request_key)

@router.post("/api/leagues/{lid}/seasons/{sid}/teams/{tid}/trades")
def trade(lid:str,sid:str,tid:str,payload:Trade,user=Depends(identity)):
    return Market.propose(lid,sid,tid,user,payload)

@router.post("/api/leagues/{lid}/seasons/{sid}/trades/{key}")
def resolve_trade(lid:str,sid:str,key:str,payload:Action,user=Depends(identity)):
    return Market.resolve(lid,sid,key,user,payload.action)

@router.post("/api/leagues/{lid}/seasons/{sid}/teams/{tid}/credits")
def adjust(lid:str,sid:str,tid:str,payload:Adjustment,user=Depends(identity)):
    return Market.adjust_credits(lid,sid,tid,user,payload.amount,payload.reason)

@router.get("/api/admin/vt90-publication/matches")
def publication_matches(season:str=Query(pattern=r"^20\d{2}-20\d{2}$"),round:int=Query(ge=1,le=38),user=Depends(site_admin)):
    return {"matches":Publications.list(season,round)}

@router.get("/api/admin/vt90-publication/matches/{mid}")
def publication_preview(mid:int,season:str=Query(pattern=r"^20\d{2}-20\d{2}$"),user=Depends(site_admin)):
    return Publications.preview(season,mid)

@router.post("/api/admin/vt90-publication/matches/{mid}")
def publish(mid:int,payload:Publish,season:str=Query(pattern=r"^20\d{2}-20\d{2}$"),user=Depends(site_admin)):
    return Publications.publish(season,mid,user,payload.fingerprint,payload.automatic_ack)

@router.get("/api/official-vt90/players/{pid}/matches/{mid}")
def official_vote(pid:int,mid:int,season:str=Query(pattern=r"^20\d{2}-20\d{2}$")):
    return Publications.official(season,mid,pid)

@router.post("/api/leagues/{lid}/seasons/{sid}/listone/teams")
def create_listone_team(lid:str,sid:str,payload:ListoneTeam,user=Depends(identity)):
    from app.services.league_listone_service import LeagueListoneService
    return LeagueListoneService.create_team(lid,sid,user,payload.name)

@router.get("/api/leagues/{lid}/seasons/{sid}/teams/{tid}/listone")
def listone_roster(lid:str,sid:str,tid:str,user=Depends(identity)):
    from app.services.league_listone_service import LeagueListoneService
    return LeagueListoneService.view(lid,sid,tid,user)

@router.put("/api/leagues/{lid}/seasons/{sid}/teams/{tid}/listone")
def save_listone_roster(lid:str,sid:str,tid:str,payload:ListoneRoster,user=Depends(identity)):
    from app.services.league_listone_service import LeagueListoneService
    return LeagueListoneService.save(lid,sid,tid,user,payload)
