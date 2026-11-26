from fastapi import APIRouter, HTTPException, Query, Request, Depends
from pydantic import BaseModel, Field

from app.services.external_player_history_service import ExternalPlayerHistoryService
from app.services.entitlement_service import EntitlementService
from app.services import squad_access_service as access
from app.services.saved_fantasy_squad_service import SavedFantasySquadService, SquadConflictError
from app.services.fantacalcio_squad_service_v13 import FantacalcioStrategicSquadService as FantacalcioSquadService


def require_squad_premium(request: Request):
    EntitlementService.require_user(getattr(request.state, "user", None))


router = APIRouter(prefix="/api/fantacalcio/squad", dependencies=[Depends(require_squad_premium)])


def _owner_id(request: Request):
    user = getattr(request.state, "user", None)
    return None if user and user["role"] == "admin" else user["id"]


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
    expected_updated_at: str | None = None
    league_name: str | None = None
    team_name: str | None = None


class ApplySquadChangesRequest(BaseModel):
    outgoing_player_ids: list[int] = Field(min_length=1, max_length=4)
    incoming_player_ids: list[int] = Field(min_length=1, max_length=4)
    expected_updated_at: str


class TargetPlayersRequest(BaseModel):
    external_player_ids: list[int]


@router.get("/players")
def players(request: Request, season: str = Query("2026-2027")):
    return {
        "season": season,
        "role_limits": FantacalcioSquadService.ROLE_LIMITS,
        "rows": [access.player_view(request.state.user,row) for row in FantacalcioSquadService().pool(season) if row.get("serie_a_eligible", True)],
    }


@router.post("/optimize")
def optimize(body: SquadRequest, request: Request):
    try:
        with EntitlementService.operation(request.state.user, "squad_create"):
            result = FantacalcioSquadService().optimize(
                body.season, body.budget, body.budget_shares, diversify=True
            )
        return access.response(request.state.user, result)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.post("/evaluate")
def evaluate(body: SquadEvaluationRequest, request: Request):
    try:
        return access.evaluate(request.state.user, lambda: FantacalcioSquadService().evaluate(
            body.season,
            body.external_player_ids,
            body.budget,
        ))
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.get("/saved")
def saved_squads(request: Request, season: str | None = Query(None)):
    return {"rows": SavedFantasySquadService().list(season, _owner_id(request))}


@router.post("/saved")
def create_saved_squad(body: SavedSquadCreateRequest, request: Request):
    try:
        with EntitlementService.operation(request.state.user, "squad_save"):
            result = SavedFantasySquadService().create(
                body.league_name, body.team_name, body.season,
                body.initial_budget, body.external_player_ids,
                request.state.user["id"],
            )
        return access.response(request.state.user, access.saved_view(request.state.user,result))
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.get("/saved/{squad_id}")
def saved_squad(squad_id: int, request: Request):
    try:
        return access.saved_view(request.state.user, SavedFantasySquadService().get(squad_id, _owner_id(request)))
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@router.put("/saved/{squad_id}")
def update_saved_squad(squad_id: int, body: SavedSquadUpdateRequest, request: Request):
    try:
        return access.saved_view(request.state.user, SavedFantasySquadService().update(
            squad_id, body.external_player_ids, body.league_name, body.team_name,
            _owner_id(request), expected_updated_at=body.expected_updated_at,
        ))
    except SquadConflictError as error:
        raise HTTPException(409, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.delete("/saved/{squad_id}")
def delete_saved_squad(squad_id: int, request: Request):
    try:
        return SavedFantasySquadService().delete(squad_id, _owner_id(request))
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/saved/{squad_id}/evaluate")
def evaluate_saved_squad(squad_id: int, request: Request):
    try:
        return access.evaluate(request.state.user, lambda: SavedFantasySquadService().evaluate(squad_id, _owner_id(request)))
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.post("/saved/{squad_id}/target-suggestions")
def target_suggestions(squad_id: int, body: TargetPlayersRequest, request: Request):
    try:
        with EntitlementService.operation(request.state.user, "squad_advice"):
            result = SavedFantasySquadService().target_suggestions(squad_id, body.external_player_ids, _owner_id(request))
            if not EntitlementService.is_premium(request.state.user):
                result["proposals"] = result["proposals"][:1]
                if not result["proposals"]:
                    raise ValueError("Nessuna combinazione sostenibile per gli obiettivi scelti. La prova non è stata consumata.")
        return access.response(request.state.user, result)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.post("/saved/{squad_id}/apply-changes")
def apply_saved_squad_changes(squad_id: int, body: ApplySquadChangesRequest, request: Request):
    try:
        return access.saved_view(request.state.user, SavedFantasySquadService().apply_changes(
            squad_id, body.outgoing_player_ids, body.incoming_player_ids,
            body.expected_updated_at, _owner_id(request),
        ))
    except SquadConflictError as error:
        raise HTTPException(409, str(error)) from error
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
