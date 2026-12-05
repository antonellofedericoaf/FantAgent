"""Bounded simulator uploads, private calculations and explicitly published snapshots."""
import html
import re
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field, StrictInt, ValidationError, model_validator, field_validator
from starlette.concurrency import run_in_threadpool

from app.services.league_file_parser import MAX_UPLOAD
from app.services.league_card_service import LeagueCardService
from app.services.league_simulation_service import LeagueSimulationService
from app.services.league_simulation_store import LeagueSimulationStore
from app.services.vt90_view_service import Vt90ViewService
from app.services.league_screenshot_review import ImageReview, ScreenshotReviewService
from app.services.league_rule_models import ModifierRules
from app.services.league_mantra_service import parse_roles

router = APIRouter()
STATIC = Path(__file__).parent/"static"


class Rules(BaseModel):
    model_config = ConfigDict(extra="forbid")
    vote_type: Literal["calibrated","pure"] = "pure"
    modifiers: ModifierRules = Field(default_factory=ModifierRules)
    mantra_substitution_mode: Literal["basic","easy","master"] = "basic"
    mantra_penalty_in_fantasy: bool | None = None
    first_goal: Literal[66,68,70] = 66
    goal_interval: Literal[3,4,5,6] = 4
    max_substitutions: int = Field(default=3,ge=1,le=11)
    substitution_mode: Literal["traditional","hybrid","dynamic"] = "traditional"
    allowed_formations: list[Literal["3-4-3","3-5-2","4-3-3","4-4-2","4-5-1","5-3-2","5-4-1"]] = Field(
        default_factory=lambda:["3-4-3","3-5-2","4-3-3","4-4-2","4-5-1","5-3-2","5-4-1"],min_length=1,max_length=7)
    office_reserve_mode: Literal["off","standard","unlimited","unique","unique_extra"] = "off"
    office_goalkeeper_vote: float = Field(default=3,ge=0,le=10,allow_inf_nan=False)
    office_outfield_vote: float = Field(default=4,ge=0,le=10,allow_inf_nan=False)
    home_advantage: Literal[0,1,2] = 0
    allow_short_teams: bool = True  # Legacy input; short teams are always calculated.


    @field_validator("vote_type")
    @classmethod
    def single_vote(cls,value):
        return "pure"


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    game_mode: Literal["classic","mantra"] = "classic"
    season: str = Field(pattern=r"^20\d{2}-20\d{2}$")
    round: int = Field(ge=1,le=38)
    match_index: int = Field(default=0,ge=0,le=19)


class PlayerCorrection(BaseModel):
    model_config = ConfigDict(extra="forbid",allow_inf_nan=False)
    name: str | None = Field(default=None,min_length=1,max_length=120)
    role: Literal["P","D","C","A"] | None = None
    bench: bool | None = None
    appearance: Literal["played","sv","unknown"] | None = None
    vote: float | None = Field(default=None,ge=0,le=10)
    fantasy_vote: float | None = Field(default=None,ge=-20,le=40)
    confirmed_bonus: float | None = Field(default=None,ge=-20,le=20)
    source_confirmed: bool = False
    mantra_roles: str | None = Field(default=None,max_length=60)
    mantra_slot: int | None = Field(default=None,ge=0,le=10)
    mantra_source_penalty: int | None = Field(default=None,ge=0,le=1)
    attack_event: bool | None = None
    has_cards: bool | None = None

    @model_validator(mode="after")
    def valid_mantra_roles(self):
        if self.mantra_roles is not None and not parse_roles(self.mantra_roles):
            raise ValueError("Ruoli Mantra non validi.")
        return self


class TeamCorrection(BaseModel):
    model_config = ConfigDict(extra="forbid",allow_inf_nan=False)
    name: str | None = Field(default=None,min_length=1,max_length=120)
    total: float | None = Field(default=None,ge=-100,le=500)
    formation: str | None = Field(default=None,pattern=r"^(?:[1-5]-){2,3}[1-5]$")


    original_adjustment: float = Field(default=0,ge=-100,le=100,allow_inf_nan=False)
    simulated_adjustment: float = Field(default=0,ge=-100,le=100,allow_inf_nan=False)
    captain_key: str | None = Field(default=None,max_length=40)
    vice_captain_key: str | None = Field(default=None,max_length=40)
    mantra_lineup_confirmed: bool = False


class Calculation(Selection):
    assignments: dict[str, StrictInt | None] = Field(default_factory=dict,max_length=1600)
    rules: Rules = Field(default_factory=Rules)
    all_matches: bool = False
    automatic: bool = False
    corrections: dict[str, PlayerCorrection] = Field(default_factory=dict,max_length=1600)
    team_corrections: dict[str, TeamCorrection] = Field(default_factory=dict,max_length=40)
    snapshot_token: str | None = Field(default=None,pattern=r"^[a-zA-Z0-9_-]{32}$")


    @model_validator(mode="after")
    def compatible_modifiers(self):
        mods = self.rules.modifiers
        if self.game_mode == "mantra":
            if any(getattr(mods,key).enabled for key in ("defense","goalkeeper","midfield","attack","formation")):
                raise ValueError("In Mantra usa D-Factor, Rendimento, Fair Play e Capitano.")
            if mods.d_factor.enabled and mods.performance.enabled:
                raise ValueError("D-Factor e Rendimento sono alternativi in Mantra.")
        elif mods.d_factor.enabled:
            raise ValueError("Il D-Factor richiede la modalita Mantra.")
        return self


async def body_bytes(request, limit):
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") != str(request.base_url).rstrip("/"):
        raise HTTPException(403,"Origine della richiesta non autorizzata.")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > limit:
            raise HTTPException(413,"File o richiesta troppo grande.")
    return bytes(data)


async def options(request, model):
    data = await body_bytes(request,128*1024)
    try:
        return model.model_validate_json(data)
    except ValidationError:
        raise HTTPException(422,"Controlla stagione, giornata, parametri e abbinamenti.") from None


def validate_key(key):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{32}",key):
        raise HTTPException(404,"Simulazione non trovata.")


@router.get("/api/league-simulator/catalogue")
def catalogue(request: Request, season: str):
    LeagueSimulationService.season(request,season)
    try:
        data = Vt90ViewService().catalogue(season)
        from app.services.league_round_service import round_defaults
        return {"rounds":data["rounds"],"rated":data["rated"],
                "model_version":data["model"]["version"],**round_defaults(season,data["rounds"])}
    except ValueError as error:
        raise HTTPException(422,str(error)) from error


@router.post("/api/league-simulator/upload",status_code=201)
async def upload(request: Request, filename: str):
    if len(filename)>180:
        raise HTTPException(422,"Nome file troppo lungo.")
    content = await body_bytes(request,MAX_UPLOAD)
    try:
        return await run_in_threadpool(LeagueSimulationService.upload,request,content,filename)
    except (ValueError, UnicodeError) as error:
        raise HTTPException(422,str(error)) from error


@router.post("/api/league-simulator/{key}/prepare")
async def prepare(key: str, request: Request):
    validate_key(key)
    selection = await options(request,Selection)
    try:
        return await run_in_threadpool(LeagueSimulationService.prepare,request,key,selection)
    except ValueError as error:
        raise HTTPException(422,str(error)) from error


@router.post("/api/league-simulator/{key}/detect-round")
async def detect_import_round(key: str, request: Request):
    validate_key(key)
    selection = await options(request,Selection)
    try:
        LeagueSimulationService.season(request,selection.season)
        document = await run_in_threadpool(
            LeagueSimulationStore.load,request,key,selection.match_index)
        from app.services.league_round_detection import LeagueRoundDetectionService
        learned = await run_in_threadpool(LeagueSimulationStore.associations,request)
        return await run_in_threadpool(
            LeagueRoundDetectionService.detect,document["fixtures"][selection.match_index],
            selection.season,selection.round,learned)
    except ValueError as error:
        raise HTTPException(422,str(error)) from error


@router.get("/api/league-simulator/{key}/image-review")
def image_review(key: str, request: Request):
    validate_key(key)
    return ScreenshotReviewService.load(request,key)


@router.post("/api/league-simulator/{key}/image-review")
async def save_image_review(key: str, request: Request):
    validate_key(key)
    review = await options(request,ImageReview)
    return await run_in_threadpool(ScreenshotReviewService.save,request,key,review)


@router.post("/api/league-simulator/{key}/bonus-hints")
async def bonus_hints(key: str, request: Request):
    validate_key(key)
    selection = await options(request,Calculation)
    return await run_in_threadpool(ScreenshotReviewService.hints,request,key,selection)


@router.post("/api/league-simulator/{key}/calculate")
async def calculate(key: str, request: Request):
    validate_key(key)
    calculation = await options(request,Calculation)
    try:
        return await run_in_threadpool(LeagueSimulationService.calculate,request,key,calculation)
    except ValueError as error:
        raise HTTPException(422,str(error)) from error


@router.post("/api/league-simulator/{key}/card")
async def card(key: str, request: Request, layout: Literal["post","story"]="post"):
    validate_key(key)
    calculation = await options(request,Calculation)
    if calculation.all_matches:
        raise HTTPException(422,"Scarica la card di una partita alla volta.")
    report = await run_in_threadpool(LeagueSimulationService.reviewed,request,key,calculation)
    if not report["complete"]:
        raise HTTPException(409,"Completa il risultato prima di scaricare la card.")
    data = await run_in_threadpool(LeagueCardService.png,report,str(request.base_url).rstrip("/"),layout=="story")
    return Response(data,media_type="image/png",headers={"Content-Disposition":"attachment; filename=tattica90-simulazione.png"})


@router.post("/api/league-simulator/{key}/share",status_code=201)
async def share(key: str, request: Request):
    validate_key(key)
    calculation = await options(request,Calculation)
    token = await run_in_threadpool(LeagueSimulationService.share,request,key,calculation)
    return {"url":"/s/"+token,"card_url":"/api/public/simulations/"+token+"/card.png","expires_in_days":30}


@router.get("/api/public/simulations/{token}")
def public_result(token: str):
    validate_key(token)
    return LeagueSimulationStore.public(token)


@router.get("/api/public/simulations/{token}/card.png")
def public_card(token: str, request: Request, layout: Literal["post","story"]="post"):
    validate_key(token)
    report = LeagueSimulationStore.public(token)
    return Response(LeagueCardService.png(report,str(request.base_url).rstrip("/")+"/s/"+token,layout=="story"),
                    media_type="image/png",headers={"X-Content-Type-Options":"nosniff"})


@router.get("/s/{token}",response_class=HTMLResponse,include_in_schema=False)
def shared_page(token: str, request: Request):
    validate_key(token)
    report = LeagueSimulationStore.public(token)
    title = report["home"]["name"]+" – "+report["away"]["name"]+" · Simulazione VT90"
    origin = str(request.base_url).rstrip("/")
    template = (STATIC/"league_share.html").read_text()
    for key,value in {"__TITLE__":title,"__CARD__":origin+"/api/public/simulations/"+token+"/card.png",
                      "__URL__":origin+"/s/"+token}.items():
        template = template.replace(key,html.escape(value,quote=True))
    return HTMLResponse(template,headers={"Cache-Control":"private, no-store","Referrer-Policy":"same-origin"})
