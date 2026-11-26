"""Private administration of post-match manual observations."""
from uuid import UUID
from fastapi import APIRouter,Request,Query,HTTPException,Depends,Response
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel,Field,ConfigDict
from typing import Literal
from app.services.vt90_manual_event_service import Vt90ManualEventService,ManualEventConflict
from app.web.plan_settings_routes import admin
from app.normalization.season import football_season_date_range

def private_response(request:Request,response:Response):
    admin(request)
    response.headers['Cache-Control']='private, no-store'


router=APIRouter(prefix='/api/admin/vt90',tags=['VT90 admin'],dependencies=[Depends(private_response)])


class ManualFields(BaseModel):
    model_config=ConfigDict(extra='forbid')
    id_partita:int=Field(strict=True,gt=0)
    id_giocatore:int=Field(strict=True,gt=0)
    codice_evento:str=Field(min_length=1,max_length=60)
    gravita:Literal['GRAVE','GRAVISSIMO']='GRAVE'
    note_opzionali:str|None=Field(default=None,max_length=2000)


class ManualCreate(ManualFields):request_id:UUID
class ManualUpdate(ManualFields):revision:int=Field(strict=True,gt=0)
class ManualPreview(ManualFields):event_id:int|None=Field(default=None,strict=True,gt=0)


def invoke(function,*args,**kwargs):
    try:return jsonable_encoder(function(*args,**kwargs))
    except ManualEventConflict as error:raise HTTPException(409,str(error)) from error
    except ValueError as error:raise HTTPException(400,str(error)) from error


@router.get('/manual-events/catalogue')
def catalogue(request:Request):
    admin(request);return Vt90ManualEventService.catalogue()


@router.get('/matches')
def matches(request:Request,season:str=Query('2026-2027',pattern=r'^\d{4}-\d{4}$'),round:int|None=Query(None,ge=1,le=38)):
    admin(request);invoke(football_season_date_range,season)
    return invoke(Vt90ManualEventService().matches,season,round)


@router.get('/matches/{match_id}')
def match(request:Request,match_id:int):
    admin(request);return invoke(Vt90ManualEventService().dossier,match_id)


@router.post('/manual-events/preview')
def preview(body:ManualPreview,request:Request):
    admin(request);values=body.model_dump(exclude={'event_id'})
    return invoke(Vt90ManualEventService().preview,values,event_id=body.event_id)


@router.post('/manual-events',status_code=201)
def create(body:ManualCreate,request:Request):
    user=admin(request)
    return invoke(Vt90ManualEventService().save,body.model_dump(exclude={'request_id'}),user['id'],request_id=str(body.request_id))


@router.patch('/manual-events/{event_id}')
def update(event_id:int,body:ManualUpdate,request:Request):
    user=admin(request)
    return invoke(Vt90ManualEventService().save,body.model_dump(exclude={'revision'}),user['id'],event_id=event_id,expected_revision=body.revision)


@router.delete('/manual-events/{event_id}')
def remove(event_id:int,request:Request,revision:int=Query(ge=1)):
    user=admin(request)
    return invoke(Vt90ManualEventService().remove,event_id,user['id'],revision)


class DraftImport(BaseModel):
    model_config=ConfigDict(extra='forbid')
    season:str=Field(pattern=r'^\d{4}-\d{4}$')
    round:int|None=Field(default=None,ge=1,le=38)
    force:bool=False


class DraftDecision(BaseModel):
    model_config=ConfigDict(extra='forbid')
    revision:int=Field(strict=True,gt=0)


@router.get('/drafts')
def drafts(request:Request,season:str=Query('2026-2027',pattern=r'^\d{4}-\d{4}$'),round:int|None=Query(None,ge=1,le=38),status:str='all'):
    admin(request);invoke(football_season_date_range,season)
    from app.services.vt90_draft_review_service import Vt90DraftReviewService
    return invoke(Vt90DraftReviewService().list,season,round,status)


@router.post('/drafts/import',status_code=202)
def import_drafts(body:DraftImport,request:Request):
    admin(request)
    from app.services.web_job_service import WebJobService
    return invoke(WebJobService().start_vt90_drafts,body.season,None,body.force)


@router.post('/drafts/{draft_id}/approve')
def approve_draft(draft_id:int,body:ManualUpdate,request:Request):
    user=admin(request)
    from app.services.vt90_draft_review_service import Vt90DraftReviewService
    return invoke(Vt90DraftReviewService().approve,draft_id,body.model_dump(exclude={'revision'}),user['id'],body.revision)


@router.post('/drafts/{draft_id}/dismiss')
def dismiss_draft(draft_id:int,body:DraftDecision,request:Request):
    user=admin(request)
    from app.services.vt90_draft_review_service import Vt90DraftReviewService
    return invoke(Vt90DraftReviewService().dismiss,draft_id,user['id'],body.revision)


@router.post('/drafts/{draft_id}/reopen')
def reopen_draft(draft_id:int,body:DraftDecision,request:Request):
    user=admin(request)
    from app.services.vt90_draft_review_service import Vt90DraftReviewService
    return invoke(Vt90DraftReviewService().dismiss,draft_id,user['id'],body.revision,reopen=True)


class DraftSelection(DraftDecision):
    id:int=Field(strict=True,gt=0)


class DraftBatch(BaseModel):
    model_config=ConfigDict(extra='forbid')
    items:list[DraftSelection]=Field(min_length=1,max_length=500)


@router.post('/drafts/approve-selected')
def approve_selected(body:DraftBatch,request:Request):
    user=admin(request)
    from app.services.vt90_draft_review_service import Vt90DraftReviewService
    return invoke(Vt90DraftReviewService().approve_many,[item.model_dump() for item in body.items],user['id'])


class DraftSeverity(DraftDecision):
    gravita:Literal['GRAVE','GRAVISSIMO']


@router.post('/drafts/{draft_id}/severity')
def severity_draft(draft_id:int,body:DraftSeverity,request:Request):
    user=admin(request)
    from app.services.vt90_draft_review_service import Vt90DraftReviewService
    return invoke(Vt90DraftReviewService().revise_applied,draft_id,user['id'],body.revision,severity=body.gravita)


@router.post('/drafts/{draft_id}/remove')
def remove_draft(draft_id:int,body:DraftDecision,request:Request):
    user=admin(request)
    from app.services.vt90_draft_review_service import Vt90DraftReviewService
    return invoke(Vt90DraftReviewService().revise_applied,draft_id,user['id'],body.revision,remove=True)
