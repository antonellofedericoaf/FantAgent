"""Cache reads and explicit admin imports for isolated external-player history."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.collectors.api_football.client import ApiFootballError
from app.services.external_player_history_service import ExternalPlayerHistoryService


router = APIRouter(prefix="/api/players")


def _active_user(request: Request):
    # The application middleware resolves sessions and rejects suspended users.
    # Keep the router fail-closed when mounted or called without that middleware.
    user = getattr(request.state, "user", None)
    if not user or user.get("status") != "active":
        raise HTTPException(401, "Autenticazione richiesta.")
    return user


def _profile_reader(request: Request):
    if getattr(request.state,"guest_authorized",False):
        return {"role":"guest"}
    return _active_user(request)


def _admin(user=Depends(_active_user)):
    if user.get("role") != "admin":
        raise HTTPException(403, "Importazione riservata agli amministratori.")
    return user


class HistoryImportRequest(BaseModel):
    current_season: str = Field(pattern=r"^[0-9]{4}-[0-9]{4}$")
    limit: int = Field(default=10, ge=1, le=100)


@router.get("/{player_id}/external-history")
def external_history(
    player_id: int, season: str | None = None, user=Depends(_profile_reader),
):
    try:
        cached = ExternalPlayerHistoryService().list_rows(season=season, player_id=player_id)
        fields = (
            "season", "team_name", "team_country", "competition_name",
            "appearances", "starts", "minutes", "goals", "assists",
            "average_rating", "source", "verification_status", "missing_metrics",
        )
        rows = [{key: row.get(key) for key in fields} for row in cached]
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    return {
        "player_id": player_id,
        "season": season,
        "isolated": True,
        "usage": "fallback_model_only",
        "source": ExternalPlayerHistoryService.SOURCE,
        "cache_only": True,
        "status": "cached" if rows else "not_cached",
        "message": None if rows else (
            "Storico API-Football non presente in cache. Occorre un'importazione "
            "amministratore con API_FOOTBALL_KEY configurata e copertura della stagione."
        ),
        "rows": rows,
    }


@router.post("/external-history/import")
def import_external_history(body: HistoryImportRequest, user=Depends(_admin)):
    try:
        return ExternalPlayerHistoryService().import_missing_previous(
            body.current_season, limit=body.limit,
        )
    except ApiFootballError as error:
        raise HTTPException(503, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
