from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field
from app.services.plan_settings_service import PlanSettingsService

router=APIRouter()
class PlanSettingsRequest(BaseModel):
    price_cents:int=Field(ge=1,le=100000)
    limits:dict[str,int]
    revision:int
    semiannual_discount_percent:int|None=Field(default=None,ge=0,le=99)
    annual_discount_percent:int|None=Field(default=None,ge=0,le=99)

def admin(request):
    user=getattr(request.state,'user',None)
    if not user or user.get('status','active')!='active' or user.get('role')!='admin':
        raise HTTPException(403,'Funzione riservata all’amministratore.')
    return user

@router.get('/api/plans')
def public_plans():
    return PlanSettingsService.get()

@router.get('/api/admin/plan-settings')
def get_settings(request:Request):
    admin(request)
    return PlanSettingsService.get()

@router.put('/api/admin/plan-settings')
def update_settings(body:PlanSettingsRequest,request:Request):
    user=admin(request)
    try:return PlanSettingsService.update(body.price_cents,body.limits,user['id'],body.revision,semiannual_discount_percent=body.semiannual_discount_percent,annual_discount_percent=body.annual_discount_percent)
    except ValueError as error:raise HTTPException(400,str(error)) from error
