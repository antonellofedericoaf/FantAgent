"""Admin-only workflow and scheduling endpoints (protected by app middleware)."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.services.import_automation_service import ImportAutomationService, SOURCES

router = APIRouter(prefix="/api/admin/imports", tags=["Importazioni"])
service = ImportAutomationService()


class WorkflowRequest(BaseModel):
    season: str | None = None
    config: dict = Field(default_factory=dict)


class ScheduleRequest(WorkflowRequest):
    name: str
    enabled: bool = False
    weekdays: list[int]
    times: list[str]


@router.get("")
def status():
    from app.services.api_football_quota_service import ApiFootballQuotaService
    return {"api_quota":ApiFootballQuotaService().status(),"sources": SOURCES, "timezone": "Europe/Rome", "schedules": service.schedules(),
            "runs": service.history(), "source_activity":service.source_activity(), "requires_running_service": True}


@router.post("/runs", status_code=202)
def start(body: WorkflowRequest):
    try:
        return service.launch(body.config, body.season)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


@router.get("/runs/{run_id}")
def detail(run_id: str):
    try:
        return service.detail(run_id)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/runs/{run_id}/cancel")
def cancel(run_id: str):
    try:
        return service.cancel(run_id)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/schedules")
def create_schedule(body: ScheduleRequest):
    try:
        return service.save_schedule(body.model_dump())
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.put("/schedules/{schedule_id}")
def edit_schedule(schedule_id: str, body: ScheduleRequest):
    try:
        return service.save_schedule(body.model_dump(), schedule_id)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@router.delete("/schedules/{schedule_id}")
def delete_schedule(schedule_id: str):
    service.delete_schedule(schedule_id)
    return {"deleted": True}
