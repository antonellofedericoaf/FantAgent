from pathlib import Path
import requests

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.services.dashboard_service import DashboardService
from app.services.sofascore_match_catalog_service import (
    SofascoreMatchCatalogService,
)
from app.services.sofascore_stats_service import (
    SofascoreStatsService,
)
from app.services.serie_a_incremental_form_service import SerieAIncrementalFormService
from app.services.player_form_service import PlayerFormService
from app.services.season_catalog_service import SeasonCatalogService
from app.services.web_job_service import WebJobService
from app.services.transfer_service import TransferService
from app.services.tactical_role_service import TacticalRoleService
from app.services.other_match_source_service import OtherMatchSourceService
from app.services.fantacalcio_service import FantacalcioService
from app.services.fantacalcio_squad_service import FantacalcioSquadService
from app.services.probable_lineup_consensus_service import (
    ProbableLineupConsensusService,
)
from app.web.fantacalcio_squad_routes import router as fantacalcio_squad_router
from app.web.external_player_history_routes import router as external_player_history_router


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(
    title="FantAgent API",
    version="0.3.0",
    description="Dashboard e API locale FantAgent.",
)
app.mount(
    "/static",
    StaticFiles(directory=STATIC_DIR),
    name="static",
)

dashboard = DashboardService()
jobs = WebJobService()
app.include_router(fantacalcio_squad_router)
app.include_router(external_player_history_router)


class JobRequest(BaseModel):
    kind: str
    season: str = "2026-2027"
    team: str | None = None
    since: str | None = None
    team_limit: int | None = None
    event_limit: int | None = None
    player_limit: int | None = None
    retries: int | None = None
    delay: float | None = None
    team_delay: float | None = None


class ManualTacticalRoleRequest(BaseModel):
    player_id: int
    positions: list[str]


@app.get("/api/tactical-roles/options")
def tactical_role_options():
    return TacticalRoleService.ROLES


@app.get("/api/tactical-roles")
def tactical_roles():
    return TacticalRoleService().catalog()


@app.post("/api/tactical-roles/manual")
def save_manual_tactical_roles(body: ManualTacticalRoleRequest):
    try:
        return TacticalRoleService().save_manual(
            body.player_id, body.positions
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error



@app.post("/api/fantacalcio/import/quotations")
def import_fantacalcio_quotations(
    season: str = Query("2026-2027"),
):
    try:
        return FantacalcioService().import_quotations(season)
    except (ValueError, requests.RequestException) as error:
        raise HTTPException(400, str(error)) from error


@app.post("/api/fantacalcio/import/statistics")
def import_fantacalcio_statistics(
    season: str = Query("2026-2027"),
):
    try:
        return FantacalcioService().import_statistics(season)
    except (ValueError, requests.RequestException) as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/fantacalcio/quotations")
def fantacalcio_quotations(
    season: str | None = Query(None),
):
    return FantacalcioService().latest("quotations", season)


@app.get("/api/fantacalcio/statistics")
def fantacalcio_statistics(
    season: str | None = Query(None),
):
    return FantacalcioService().latest("statistics", season)


@app.get("/api/fantacalcio/imports")
def fantacalcio_imports(
    season: str | None = Query(None),
):
    return FantacalcioService().runs(season)


@app.get("/api/fantacalcio/deals")
def fantacalcio_deals(
    season: str = Query("2026-2027"),
    limit: int = Query(100, ge=1, le=1000),
):
    return FantacalcioService().deals(season, limit)


@app.get("/api/fantacalcio/forecast/{external_player_id}")
def fantacalcio_forecast(
    external_player_id: int,
    season: str = Query("2026-2027"),
):
    try:
        return FantacalcioService().forecast(
            season, external_player_id
        )
    except ValueError as error:
        raise HTTPException(404, str(error)) from error



@app.get("/api/probable-lineups")
def probable_lineups(refresh: bool = Query(False)):
    try:
        return ProbableLineupConsensusService().get(refresh=refresh)
    except (ValueError, requests.RequestException) as error:
        raise HTTPException(502, str(error)) from error


@app.post("/api/probable-lineups/refresh")
def refresh_probable_lineups():
    try:
        return ProbableLineupConsensusService().refresh()
    except (ValueError, requests.RequestException) as error:
        raise HTTPException(502, str(error)) from error


class CommandRequest(BaseModel):
    command: str
    arguments: str = ""


@app.get("/", include_in_schema=False)


def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")


def health():
    return {"status": "ok", "service": "fantagent"}


@app.get("/api/seasons")
def season_catalog():
    return SeasonCatalogService().list()

@app.get("/api/overview")


def overview(season: str = "2026-2027"):
    return dashboard.overview(season=season)


@app.get("/api/teams")


def teams(season: str = "2026-2027"):
    return dashboard.teams(season=season)


@app.get("/api/teams/{team_name}")


def team(team_name: str, season: str = "2026-2027"):
    try:
        return dashboard.team(team_name, season=season)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@app.get("/api/teams/{team_name}/analysis")


def analysis(
    team_name: str,
    season: str = "2026-2027",
    competition: str | None = None,
):
    try:
        return dashboard.analysis(
            team_name, season=season, competition=competition
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/teams/{team_name}/summary")


def team_summary(
    team_name: str,
    season: str | None = None,
    player: str | None = None,
    friendlies_only: bool = False,
    official_only: bool = False,
    scope: str = "club",
    from_date: str | None = None,
    to_date: str | None = None,
    sort_by: str = "minutes",
    position: str | None = None,
    competition: str | None = None,
):
    try:
        return dashboard.summary(
            team_name=team_name,
            season=season,
            player_name=player,
            friendlies_only=friendlies_only,
            official_only=official_only,
            scope=scope,
            from_date=from_date,
            to_date=to_date,
            competition=competition,
            sort_by=sort_by,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/teams/{team_name}/matches")


def team_matches(
    team_name: str,
    season: str | None = None,
    player: str | None = None,
    friendlies_only: bool = False,
    official_only: bool = False,
    scope: str = "club",
    from_date: str | None = None,
    to_date: str | None = None,
    sort_by: str = "date",
    order: str = "desc",
):
    try:
        return dashboard.matches(
            team_name=team_name,
            season=season,
            player_name=player,
            friendlies_only=friendlies_only,
            official_only=official_only,
            scope=scope,
            from_date=from_date,
            to_date=to_date,
            sort_by=sort_by,
            order=order,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/leagues/{league_name}/summary")


def league_summary(
    league_name: str,
    season: str | None = None,
    player: str | None = None,
    friendlies_only: bool = False,
    official_only: bool = False,
    competition: str | None = None,
    scope: str = "club",
    from_date: str | None = None,
    to_date: str | None = None,
    sort_by: str = "minutes",
    position: str | None = None,
):
    try:
        return dashboard.league_summary(
            league=league_name,
            season=season,
            player_name=player,
            friendlies_only=friendlies_only,
            official_only=official_only,
            competition=competition,
            scope=scope,
            from_date=from_date,
            to_date=to_date,
            sort_by=sort_by,
            position=position,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/teams/{team_name}/season-matches")


def team_season_matches(
    team_name: str,
    season: str | None = None,
    scope: str = "club",
    competition: str | None = None,
    friendlies_only: bool = False,
    official_only: bool = False,
):
    return dashboard.season_matches(
        team_name,
        season=season,
        scope=scope,
        competition=competition,
        friendlies_only=friendlies_only,
        official_only=official_only,
    )


@app.get("/api/teams/{team_name}/fixtures")


def team_fixtures(
    team_name: str,
    season: str | None = None,
    scope: str = "club",
    competition: str | None = None,
    friendlies_only: bool = False,
    official_only: bool = False,
):
    return dashboard.fixtures(
        team_name,
        season=season,
        scope=scope,
        competition=competition,
        friendlies_only=friendlies_only,
        official_only=official_only,
    )

@app.get("/api/matches/{match_id}")


def match_detail(match_id: int):
    try:
        return dashboard.match_detail(match_id)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@app.get("/api/players/{player_id}")


def player(
    player_id: int,
    season: str | None = None,
    team: str | None = None,
    competition: str | None = None,
):
    try:
        return dashboard.player(
            player_id,
            season=season,
            team_name=team,
            competition=competition,
        )
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@app.get("/api/sofascore/matches")


def sofascore_matches(
    team: str | None = None,
    season: str = "2026-2027",
    with_stats_only: bool = False,
    limit: int = Query(100, ge=1, le=500),
):
    return SofascoreMatchCatalogService().list(
        team_name=team,
        season=season,
        with_stats_only=with_stats_only,
        limit=limit,
    )


@app.get("/api/sofascore/stats")


def sofascore_stats(
    team: str,
    season: str = "2026-2027",
    match_id: int | None = None,
    player_name: str | None = None,
    competition: str | None = None,
    friendlies_only: bool = False,
    official_only: bool = False,
    player_id: int | None = None,
    sort_by: str = "rating",
    order: str = "desc",
    limit: int = Query(100, ge=1, le=5000),
):
    try:
        return SofascoreStatsService().list(
            team_name=team,
            season=season,
            match_id=match_id,
            player_name=player_name,
            player_id=player_id,
            competition=competition,
            friendlies_only=friendlies_only,
            official_only=official_only,
            sort_by=sort_by,
            order=order,
            limit=limit,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/sofascore/stats/aggregate")


def sofascore_stats_aggregate(
    team: str,
    season: str = "2026-2027",
    player_name: str | None = None,
    competition: str | None = None,
    friendlies_only: bool = False,
    official_only: bool = False,
    player_id: int | None = None,
    sort_by: str = "rating",
    order: str = "desc",
):
    try:
        return SofascoreStatsService().aggregate(
            team_name=team,
            season=season,
            player_name=player_name,
            player_id=player_id,
            competition=competition,
            friendlies_only=friendlies_only,
            official_only=official_only,
            sort_by=sort_by,
            order=order,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/jobs")


def job_list():
    return jobs.list()


@app.post("/api/jobs", status_code=202)
def job_start(request: JobRequest):
    try:
        return jobs.start(
            request.kind,
            request.season,
            team=request.team,
            since=request.since,
            team_limit=request.team_limit,
            event_limit=request.event_limit,
            player_limit=request.player_limit,
            retries=request.retries,
            delay=request.delay,
            team_delay=request.team_delay,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/jobs/{job_id}")


def job_detail(job_id: str):
    try:
        return jobs.get(job_id)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@app.post("/api/jobs/{job_id}/cancel")
def job_cancel(job_id: str):
    try:
        return jobs.cancel(job_id)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


@app.post("/api/jobs/cancel-all")
def job_cancel_all():
    return jobs.cancel_all_imports()


@app.get("/api/commands")


def command_catalog():
    return jobs.catalog()


@app.post("/api/commands", status_code=202)
def command_start(request: CommandRequest):
    try:
        return jobs.start_command(
            request.command,
            request.arguments,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error



@app.get("/api/leagues/serie-a/sofascore/aggregate")
def league_sofascore_aggregate(
    season: str = "2026-2027",
    player_name: str | None = None,
    competition: str | None = None,
    friendlies_only: bool = False,
    official_only: bool = False,
    sort_by: str = "rating",
    order: str = "desc",
):
    return PlayerFormService().league_aggregate(
        season=season,
        player_name=player_name,
        competition=competition,
        friendlies_only=friendlies_only,
        official_only=official_only,
        sort_by=sort_by,
        order=order,
    )


@app.get("/api/leagues/serie-a/sofascore/stats")
def league_sofascore_stats(
    season: str = "2026-2027", player_name: str | None = None,
    competition: str | None = None,
    friendlies_only: bool = False, official_only: bool = False,
    sort_by: str = "date", order: str = "desc",
    limit: int = Query(5000, ge=1, le=5000),
):
    try:
        return PlayerFormService().league_stats(
            season=season, player_name=player_name,
            competition=competition,
            friendlies_only=friendlies_only,
            official_only=official_only,
            sort_by=sort_by, order=order, limit=limit,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/player-form")
def player_form(
    season: str = "2026-2027",
    role: str | None = None,
    window: int = Query(5, ge=1, le=30),
    trend: str | None = None,
):
    try:
        return PlayerFormService().rank(
            season=season,
            role=role,
            window=window,
            trend=trend,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error

@app.get("/api/player-form/serie-a")
def serie_a_incremental_form(
    season: str = "2026-2027",
    role: str | None = None,
    direction: str | None = None,
):
    try:
        return SerieAIncrementalFormService().rank(
            season=season,
            role=role,
            direction=direction,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


class OtherMatchSourceRequest(BaseModel):
    match_id: int
    source_name: str
    source_url: str
    source_title: str | None = None
    evidence_text: str | None = None
    extracted_data: dict = {}
    confidence: float | None = None
    verification_status: str = "draft"
    notes: str | None = None


@app.get("/api/transfers")
def transfers(limit: int = Query(500, ge=1, le=2000)):
    return TransferService().list(limit=limit)

@app.get("/api/other-sources")
def other_sources(team: str, season: str):
    return OtherMatchSourceService().list(team, season)


@app.post("/api/other-sources")
def save_other_source(request: OtherMatchSourceRequest):
    try:
        return OtherMatchSourceService().save(
            request.model_dump()
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.post("/api/other-sources/{source_id}/promote")
def promote_other_source(source_id: int):
    try:
        return OtherMatchSourceService().promote(source_id)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.get("/api/other-sources/aggregate")
def other_sources_aggregate(team: str, season: str):
    return OtherMatchSourceService().aggregate(team, season)
