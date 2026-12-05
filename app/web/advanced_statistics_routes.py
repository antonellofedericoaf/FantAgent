"""Authenticated reads from local advanced statistics; no provider requests."""
from fastapi import APIRouter,HTTPException,Query,Response,Path,Request,Depends
from sqlalchemy.exc import SQLAlchemyError
from app.services.sofascore_advanced_service import SofascoreAdvancedService

from app.services.entitlement_service import EntitlementService

def active_reader(request:Request):
    if not getattr(request.state,'guest_authorized',False):
        EntitlementService.require_user(getattr(request.state,'user',None))

router=APIRouter(prefix='/api/football/advanced',tags=['Advanced statistics'],dependencies=[Depends(active_reader)])


@router.get('/availability')
def availability(response:Response,season:str,player_ids:str=Query('',max_length=2000),team:str|None=Query(None,max_length=100),competition:str|None=Query(None,max_length=100),friendlies_only:bool=False):
    response.headers['Cache-Control']='private, no-store'
    try:
        raw=[part for part in player_ids.split(',') if part]
        if len(raw)>300 or any(not part.isdigit() or not 0<int(part)<=2147483647 for part in raw):raise ValueError('Elenco giocatori non valido.')
        return SofascoreAdvancedService().availability(season,list(dict.fromkeys(map(int,raw))),team,competition,friendlies_only)
    except ValueError as error:raise HTTPException(422,str(error)) from error


@router.get('/players/{player_id}')
def detail(response:Response,player_id:int=Path(gt=0),season:str=Query(...),match_id:int|None=Query(None,gt=0),team:str|None=Query(None,max_length=100),competition:str|None=Query(None,max_length=100),friendlies_only:bool=False):
    response.headers['Cache-Control']='private, no-store'
    try:return SofascoreAdvancedService().detail(season,player_id,match_id,team,competition,friendlies_only)
    except ValueError as error:raise HTTPException(404,str(error)) from error
    except SQLAlchemyError as error:raise HTTPException(503,'Statistiche avanzate temporaneamente non disponibili.') from error
