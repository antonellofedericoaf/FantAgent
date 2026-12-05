
"""Explicit administrative trial actions and their minimal audit history."""
from typing import Literal
from fastapi import APIRouter,Request,Depends,HTTPException
from pydantic import BaseModel,Field,ConfigDict
from app.web.access_routes import administrator
from app.services.admin_user_service import AdminUserService
from app.services.site_access_service import SiteAccessService

def admin_identity(request:Request):
    return administrator(request)

router=APIRouter(prefix="/api/admin/users",tags=["Utenti"],dependencies=[Depends(admin_identity)])

class TrialAction(BaseModel):
    model_config=ConfigDict(extra="forbid")
    action:Literal["grant","revoke","reset"]
    days:int|None=Field(default=None,ge=1,le=90)
    revision:int=Field(ge=0)

@router.post("/{user_id}/trial")
def trial(user_id:int,payload:TrialAction,request:Request):
    origin=request.headers.get("origin")
    if origin and origin.rstrip("/")!=str(request.base_url).rstrip("/"):
        raise HTTPException(403,"Origine non autorizzata.")
    return AdminUserService.trial(user_id,administrator(request),payload.action,
        payload.days or SiteAccessService.get()["trial_days"],payload.revision)

@router.get("/{user_id}/history")
def history(user_id:int):
    return {"events":AdminUserService.history(user_id)}
