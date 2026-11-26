"""Authenticated, read-only football data. Account/security archives are never exposed."""
from fastapi import APIRouter, HTTPException, Query
from app.services.football_data_service import FootballDataService
from app.services.player_profile_service import PlayerProfileService

router = APIRouter()


@router.get('/api/football/catalog')
def catalog(season: str):
    try:
        return FootballDataService().catalog(season)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.get('/api/football/data')
def browse(season: str, kind: str, team_id: int | None = Query(None, gt=0),
           player_id: int | None = Query(None, gt=0), q: str = Query('', max_length=100),
           page: int = Query(1, ge=1), page_size: int = Query(30, ge=30, le=40)):
    try:
        return FootballDataService().browse(season, kind, team_id, player_id, q, page, page_size)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.get('/api/players/{player_id}/profile')
def profile(player_id: int, season: str):
    try:
        return PlayerProfileService().get(season, player_id=player_id)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@router.get('/api/football/players/{external_id}/profile')
def external_profile(external_id: int, season: str):
    try:
        return PlayerProfileService().get(season, external_id=external_id)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@router.get('/api/football/teams')
def team_catalog(season: str):
    from app.services.football_display_service import FootballDisplayService
    try:
        return FootballDisplayService().catalog(season)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.get('/api/football/teams/{team_id}/profile')
def team_profile(team_id: int, season: str):
    from app.services.football_display_service import FootballDisplayService
    try:
        return FootballDisplayService().team(season, team_id)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@router.get('/api/football/season')
def season_overview(season: str):
    from app.services.football_display_service import FootballDisplayService
    try:
        return FootballDisplayService().season(season)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
