"""Authenticated Tattica90 views, provenance and downloadable football votes."""
from typing import Literal
from fastapi import APIRouter,HTTPException,Query,Response,Request
from fastapi.encoders import jsonable_encoder
from app.services.vt90_service import Vt90Service
from app.services.vt90_view_service import Vt90ViewService
from app.services.vt90_export_service import Vt90ExportService

router=APIRouter(prefix='/api/vt90',tags=['Tattica90'])


@router.get('/catalogue')
def catalogue(request:Request,season:str=Query('2026-2027',pattern=r'^\d{4}-\d{4}$')):
    try:
        admin=(getattr(request.state,'user',None) or {}).get('role')=='admin'
        data=Vt90ViewService(allow_stale=True,official_only=not admin).catalogue(season)
        data["publication_mode"]="admin_preview" if admin else "official"
        return data
    except ValueError as error:raise HTTPException(400,str(error)) from error


@router.get('/ratings')
def ratings(request:Request,season:str=Query('2026-2027',pattern=r'^\d{4}-\d{4}$'),mode:Literal['season','matches']='season',
    round:int|None=Query(None,ge=1,le=38),team:str|None=Query(None,max_length=100),player:str|None=Query(None,max_length=100),
    role:Literal['goalkeeper','defender','midfielder','forward']|None=None,
    page:int=Query(1,ge=1),page_size:int=Query(40,ge=30,le=40),sort_by:str='vt90',order:Literal['asc','desc']='desc'):
    try:
        if page_size not in {30,40}:raise ValueError('Risultati per pagina: seleziona 30 o 40.')
        admin=(getattr(request.state,'user',None) or {}).get('role')=='admin'
        data=Vt90ViewService(allow_stale=True,official_only=not admin).page(season,mode,round,team,player,role,page,page_size,sort_by,order)
        data["publication_mode"]="admin_preview" if admin else "official"
        return data
    except ValueError as error:raise HTTPException(400,str(error)) from error


@router.get('/players/{player_id}/matches/{match_id}')
def rating_detail(player_id:int,match_id:int,request:Request,season:str=Query('2026-2027',pattern=r'^\d{4}-\d{4}$')):
    try:
        from app.services.vt90_manual_event_service import public_rating
        user=getattr(request.state,'user',None) or {}
        if user.get('role')=='admin':
            return jsonable_encoder(Vt90Service().detail(season,player_id,match_id,allow_stale=True))
        from app.services.vt90_publication_service import Vt90PublicationService
        return jsonable_encoder(Vt90PublicationService.official(season,match_id,player_id))
    except ValueError as error:raise HTTPException(404,str(error)) from error


@router.get('/export')
def export(request:Request,season:str=Query('2026-2027',pattern=r'^\d{4}-\d{4}$'),format:Literal['xlsx','csv']='xlsx',
    round:int|None=Query(None,ge=1,le=38),version:Literal['pure','calibrated']='pure',
    mode:Literal['season','matches']='matches',team:str|None=Query(None,max_length=100),
    player:str|None=Query(None,max_length=100),role:Literal['goalkeeper','defender','midfielder','forward']|None=None):
    try:
        if format=='xlsx' and round is None:raise ValueError('Per il file voti Excel seleziona una giornata.')
        admin=(getattr(request.state,'user',None) or {}).get('role')=='admin'
        service=Vt90ViewService(allow_stale=True,official_only=not admin)
        rows=service.select(season,'matches' if format=='xlsx' else mode,round,team,player,role)
        if not rows:raise ValueError('Nessun dato disponibile per questi filtri.')
        if format=='xlsx' and not any(r.get('listone_id') for r in rows):
            raise ValueError('Nessun codice listone associato. Usa il CSV completo per questi giocatori.')
        if format=='xlsx':
            body=Vt90ExportService.excel(rows,season,round,version)
            media='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        else:body=Vt90ExportService.csv(rows);media='text/csv; charset=utf-8'
        period=f'Giornata_{round}' if round is not None and (format=='xlsx' or mode=='matches') else 'Stagione'
        short_season=season[:4]+'-'+season[-2:]
        source='Tattica90_AnteprimaAdmin' if admin else 'Tattica90'
        filename=f'Voti_{source}_Stagione_{short_season}_{period}.{format}'
        return Response(body,media_type=media,headers={'Content-Disposition':f'attachment; filename="{filename}"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
    except ValueError as error:raise HTTPException(400,str(error)) from error
