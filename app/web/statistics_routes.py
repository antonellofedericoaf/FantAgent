"""Paginated, local-only statistics fixtures and lineup previews."""
from fastapi import APIRouter,Query,Request,HTTPException
from app.services.statistics_cache_service import StatisticsCacheService
from app.services.statistics_match_service import StatisticsMatchService
from app.services.result_page_service import role_group
from app.services.entitlement_service import EntitlementService
from app.normalization.player_names import name_tokens

router=APIRouter(prefix='/api/statistics',tags=['Statistics'])


def match_page(rows,page,page_size):
    start=(page-1)*page_size
    return {'rows':rows[start:start+page_size],'total':len(rows),'page':page,'page_size':page_size,
        'has_more':start+page_size<len(rows)}


@router.get('/fixtures')
def fixtures(season:str=Query(pattern=r'^\d{4}-\d{4}$'),team:str|None=Query(None,max_length=100),
    upcoming:bool=False,scope:str='club',competition:str|None=Query(None,max_length=100),
    friendlies_only:bool=False,official_only:bool=False,from_date:str|None=None,to_date:str|None=None,
    page:int=Query(1,ge=1),page_size:int=Query(15,ge=1,le=15)):
    try:
        params=dict(season=season,team=team,scope=scope,competition=competition,friendlies_only=friendlies_only,
            official_only=official_only,from_date=from_date,to_date=to_date,upcoming=upcoming)
        rows=StatisticsCacheService.get('fixtures-v3-competition-aliases',params,lambda:StatisticsMatchService().rows(**params))
        return match_page(rows,page,page_size)
    except ValueError as error:raise HTTPException(400,str(error)) from error


@router.get('/advanced-matches')
def advanced_matches(season:str=Query(pattern=r'^\d{4}-\d{4}$'),team:str|None=Query(None,max_length=100),
    player_name:str|None=Query(None,max_length=100),position:str|None=None,
    competition:str|None=Query(None,max_length=100),friendlies_only:bool=False,official_only:bool=False,
    from_date:str|None=None,to_date:str|None=None,
    page:int=Query(1,ge=1),page_size:int=Query(15,ge=1,le=15)):
    from app.services.statistics_view_service import StatisticsViewService
    from app.normalization.season import parse_diretta_date
    from datetime import date
    try:
        rows=StatisticsViewService.advanced(season,team,False,competition,friendlies_only,official_only)
        start=date.fromisoformat(from_date) if from_date else None;end=date.fromisoformat(to_date) if to_date else None
        grouped={}
        for row in rows:
            day=parse_diretta_date(row.get('date'))
            if (row.get('minutes') or 0)<=0:continue
            if start and (not day or day<start):continue
            if end and (not day or day>end):continue
            if player_name and ' '.join(name_tokens(player_name)) not in ' '.join(name_tokens(row.get('player',''))):continue
            if position and role_group(row.get('position'))!=position:continue
            key=row.get('match_id')
            if key is None:continue
            grouped.setdefault(key,[]).append(row)
        matches=sorted(grouped.values(),key=lambda group:(parse_diretta_date(group[0].get('date')) or date.min,
            group[0].get('kickoff_at') or '',group[0].get('match_id')),reverse=True)
        result=match_page(matches,page,page_size)
        result['matches']=[{'match_id':group[0]['match_id'],'rows':group} for group in result.pop('rows')]
        return result
    except ValueError as error:raise HTTPException(400,str(error)) from error


@router.get('/fixtures/{match_id}/preview')
def fixture_preview(match_id:int,request:Request,season:str=Query(pattern=r'^\d{4}-\d{4}$')):
    from app.services.fixture_preview_service import FixturePreviewService
    from app.services.probable_lineup_consensus_service import ProbableLineupConsensusService
    if not getattr(request.state,'guest_authorized',False):
        EntitlementService.require_user(getattr(request.state,'user',None))
    params=dict(season=season,upcoming=True)
    rows=StatisticsCacheService.get('fixtures-v3-competition-aliases',params,lambda:StatisticsMatchService().rows(**params))
    fixture=next((row for row in rows if row['match_id']==match_id),None)
    if fixture is None:raise HTTPException(404,'Partita non presente nel calendario della stagione selezionata.')
    from app.services.site_access_service import SiteAccessService
    allowed=EntitlementService.preview(SiteAccessService.reader(request.state.user),
        ProbableLineupConsensusService().get_cached(),'probable_lineups','fixtures')
    return FixturePreviewService.build({**fixture,'season':season},allowed)
