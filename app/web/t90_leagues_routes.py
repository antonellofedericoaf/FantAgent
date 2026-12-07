"""Separate game frontend and nonpersistent preview tools."""
from pathlib import Path
from fastapi import APIRouter,Depends,Request,Query
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool
from app.web.managed_league_routes import identity
from app.web.league_simulator_routes import body_bytes
from app.services.league_roster_parser import parse_rosters,MAX_ROSTER_UPLOAD
from app.services.t90_leagues_preview_service import PreviewMatch,calculate_preview

PROJECT_DIR=Path(__file__).resolve().parents[2]/"T90Leagues"
router=APIRouter(tags=["T90 Leagues"])

@router.get("/T90Leagues",include_in_schema=False)
@router.get("/T90Leagues/",include_in_schema=False)
def game():
    return FileResponse(PROJECT_DIR/"index.html",headers={"Cache-Control":"private, no-store"})

@router.post("/api/leagues/preview/calculate")
def preview_calculate(payload:PreviewMatch,user=Depends(identity)):
    return calculate_preview(payload)

@router.post("/api/leagues/preview/roster-file")
async def preview_rosters(request:Request,filename:str=Query(max_length=200),user=Depends(identity)):
    data=await body_bytes(request,MAX_ROSTER_UPLOAD)
    from fastapi import HTTPException
    try:
        result=await run_in_threadpool(parse_rosters,data,filename,"classic")
    except ValueError as error:
        raise HTTPException(422,str(error)) from None
    return {"demo":True,"persisted":False,**result}

# Foreign data and experimental prices are scoped to this frontend only.
from fastapi import HTTPException
from pydantic import Field, StrictInt
from app.services.managed_league_models import Contract
from app.web.managed_league_routes import site_admin
from app.services.t90_competition_data_service import T90CompetitionDataService
from app.services.t90_competition_rating_service import T90CompetitionRatingService
from app.services.t90_quotation_service import T90QuotationService


def foreign_service(kind, competition, season):
    try:
        return kind(competition, season)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


def super_user(user=Depends(site_admin)):
    if not user.get("is_superuser"):
        raise HTTPException(403, "Solo il SuperUser del sito può gestire le quotazioni.")
    return user


class QuotationChange(Contract):
    price: StrictInt | None = Field(default=None, ge=1, le=60)
    revision: StrictInt = Field(ge=1)
    reason: str = Field(min_length=5, max_length=500)


@router.get("/api/leagues/competitions/{competition}/summary")
def competition_summary(competition: str, season: str, user=Depends(identity)):
    if competition=="serie-a":
        from app.services.t90_serie_a_quotation_source import T90SerieAQuotationSource
        from app.services import t90_quotation_service
        return foreign_service(lambda comp,year:T90SerieAQuotationSource(year,t90_quotation_service.default_engine),competition,season).summary()
    return foreign_service(T90CompetitionDataService, competition, season).summary()


@router.get("/api/leagues/competitions/{competition}/players")
def competition_players(competition: str, season: str, team: int | None = Query(default=None, gt=0),
                        role: str | None = Query(default=None, pattern="^[PDCA]$"),
                        q: str = Query(default="", max_length=100),
                        offset: int = Query(default=0, ge=0, le=10000),
                        limit: int = Query(default=50, ge=1, le=200), user=Depends(identity)):
    return foreign_service(T90CompetitionDataService, competition, season).players(team, role, q, offset, limit)


@router.get("/api/leagues/competitions/{competition}/fixtures")
def competition_fixtures(competition: str, season: str,
                         round: int | None = Query(default=None, ge=1, le=38),
                         team: int | None = Query(default=None, gt=0), user=Depends(identity)):
    return foreign_service(T90CompetitionDataService, competition, season).fixtures(round, team)


@router.get("/api/leagues/competitions/{competition}/standings")
def competition_standings(competition: str, season: str, user=Depends(identity)):
    return foreign_service(T90CompetitionDataService, competition, season).standings()


@router.get("/api/leagues/competitions/{competition}/fixtures/{fixture_id}")
def competition_fixture(competition: str, season: str, fixture_id: int, user=Depends(identity)):
    return foreign_service(T90CompetitionDataService, competition, season).fixture(fixture_id)


@router.get("/api/leagues/competitions/{competition}/fixtures/{fixture_id}/players/{player_id}/vote")
def competition_vote(competition: str, season: str, fixture_id: int, player_id: int, user=Depends(identity)):
    return foreign_service(T90CompetitionDataService, competition, season).vote(fixture_id, player_id)


@router.get("/api/leagues/competitions/{competition}/quotations")
def competition_quotations(competition: str, season: str,
                           q: str = Query(default="", max_length=100),
                           role: str | None = Query(default=None, pattern="^[PDCA]$"),
                           team: int | None = Query(default=None, gt=0), user=Depends(identity)):
    result = foreign_service(T90QuotationService, competition, season).listing(q, role, team)
    if not user.get("is_superuser"):
        for row in result["items"]:
            row.pop("manual_reason", None)
    return result


@router.post("/api/admin/t90-leagues/{competition}/ratings/recompute")
def competition_recompute(competition: str, season: str, user=Depends(site_admin)):
    try:
        return foreign_service(T90CompetitionRatingService, competition, season).recompute()
    except RuntimeError as error:
        raise HTTPException(409, str(error)) from None


@router.post("/api/admin/t90-leagues/{competition}/quotations/recompute")
def competition_prices_recompute(competition: str, season: str, user=Depends(super_user)):
    return foreign_service(T90QuotationService, competition, season).recompute()


@router.patch("/api/admin/t90-leagues/{competition}/quotations/{player_id}")
def competition_price_change(competition: str, season: str, player_id: int,
                             payload: QuotationChange, user=Depends(super_user)):
    return foreign_service(T90QuotationService, competition, season).change(
        player_id, payload.price, payload.revision, payload.reason, user)


@router.get("/api/admin/t90-leagues/{competition}/quotations/{player_id}/history")
def competition_price_history(competition: str, season: str, player_id: int, user=Depends(super_user)):
    return foreign_service(T90QuotationService, competition, season).history(player_id)

# Initial-price trials are independent of current quotations and game purchase prices.
def initial_service(competition,season):
    from app.services.t90_initial_quotation_service import T90InitialQuotationService
    from app.services import t90_quotation_service
    return foreign_service(lambda comp,year:T90InitialQuotationService(comp,year,t90_quotation_service.default_engine),competition,season)


@router.post("/api/admin/t90-leagues/{competition}/initial-quotations/recompute")
def initial_prices_recompute(competition:str,season:str,user=Depends(super_user)):
    return initial_service(competition,season).recompute()


@router.patch("/api/admin/t90-leagues/{competition}/initial-quotations/{player_id}")
def initial_price_change(competition:str,season:str,player_id:int,payload:QuotationChange,user=Depends(super_user)):
    return initial_service(competition,season).change(player_id,payload.price,payload.revision,payload.reason,user)


@router.get("/api/admin/t90-leagues/{competition}/initial-quotations/{player_id}/history")
def initial_price_history(competition:str,season:str,player_id:int,user=Depends(super_user)):
    return initial_service(competition,season).history(player_id,user)
