from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.services.external_player_history_service import ExternalPlayerHistoryService
from app.services.saved_fantasy_squad_service import SavedFantasySquadService
from app.services.fantacalcio_squad_service_v13 import FantacalcioStrategicSquadService as FantacalcioSquadService


router = APIRouter(prefix="/api/fantacalcio/squad")


class SquadRequest(BaseModel):
    season: str = "2026-2027"
    budget: int
    budget_shares: dict[str, float] | None = None


class SquadEvaluationRequest(BaseModel):
    season: str = "2026-2027"
    external_player_ids: list[int]
    budget: int | None = None


class SavedSquadCreateRequest(BaseModel):
    league_name: str
    team_name: str
    season: str = "2026-2027"
    initial_budget: int
    external_player_ids: list[int]


class SavedSquadUpdateRequest(BaseModel):
    external_player_ids: list[int]
    league_name: str | None = None
    team_name: str | None = None


class TargetPlayersRequest(BaseModel):
    external_player_ids: list[int]


@router.get("/players")
def players(season: str = Query("2026-2027")):
    return {
        "season": season,
        "role_limits": FantacalcioSquadService.ROLE_LIMITS,
        "rows": FantacalcioSquadService().pool(season),
    }


@router.post("/optimize")
def optimize(body: SquadRequest):
    try:
        return FantacalcioSquadService().optimize(
            body.season, body.budget, body.budget_shares
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.post("/evaluate")
def evaluate(body: SquadEvaluationRequest):
    try:
        return FantacalcioSquadService().evaluate(
            body.season,
            body.external_player_ids,
            body.budget,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.get("/saved")
def saved_squads(season: str | None = Query(None)):
    return {"rows": SavedFantasySquadService().list(season)}


@router.post("/saved")
def create_saved_squad(body: SavedSquadCreateRequest):
    try:
        return SavedFantasySquadService().create(
            body.league_name, body.team_name, body.season,
            body.initial_budget, body.external_player_ids,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.get("/saved/{squad_id}")
def saved_squad(squad_id: int):
    try:
        return SavedFantasySquadService().get(squad_id)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@router.put("/saved/{squad_id}")
def update_saved_squad(squad_id: int, body: SavedSquadUpdateRequest):
    try:
        return SavedFantasySquadService().update(
            squad_id, body.external_player_ids, body.league_name, body.team_name
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.delete("/saved/{squad_id}")
def delete_saved_squad(squad_id: int):
    try:
        return SavedFantasySquadService().delete(squad_id)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/saved/{squad_id}/evaluate")
def evaluate_saved_squad(squad_id: int):
    try:
        return SavedFantasySquadService().evaluate(squad_id)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.post("/saved/{squad_id}/target-suggestions")
def target_suggestions(squad_id: int, body: TargetPlayersRequest):
    try:
        return SavedFantasySquadService().target_suggestions(
            squad_id, body.external_player_ids
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
