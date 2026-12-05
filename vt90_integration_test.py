"""Event context, fantasy rules and spreadsheet interoperability contracts."""
from dataclasses import replace
from io import BytesIO
from openpyxl import load_workbook
import pytest
from app.analysis.voto_tattica90 import DatiPartita, calcola_vt90
from app.services.vt90_context_service import fixture_context
from app.services.vt90_service import fantasy_adjustment, match_input, Vt90Service
from app.services.vt90_export_service import Vt90ExportService, STANDARD_HEADERS
from app.services.vt90_view_service import Vt90ViewService


def fixture(events,goals):
    return {'teams':{'home':{'id':1},'away':{'id':2}},'goals':goals,'events':events,
        'league':{'id':135,'round':'Regular Season - 12'},'fixture':{'status':{'elapsed':90}},
        'players':[{'team':{'id':1,'name':'A'},'players':[{'player':{'id':11}},{'player':{'id':12}}]},
                   {'team':{'id':2,'name':'B'},'players':[{'player':{'id':21}}]}]}


def goal(pid,side,minute,detail='Normal Goal',assist=None):
    return {'type':'Goal','detail':detail,'time':{'elapsed':minute},'team':{'id':side},'player':{'id':pid},'assist':{'id':assist}}


def test_real_event_order_score_before_goal_assist_and_duplicates():
    events=[goal(11,1,50,assist=12),goal(21,2,20),goal(11,1,60,'Penalty')]
    result=fixture_context(fixture(events+[dict(events[0],comments='same event')],{'home':2,'away':1}))
    assert result['clutch_complete']
    assert result['players'][11]['goals']==[
        {'gol_fatti_prima':0,'gol_subiti_prima':1,'su_rigore':False},
        {'gol_fatti_prima':1,'gol_subiti_prima':1,'su_rigore':True}]
    assert result['players'][12]['assists'][0]['gol_subiti_prima']==1
    assert result['penalties_against']=={2:1}


def test_own_goal_changes_opponents_score_but_not_scorers_goal_count():
    result=fixture_context(fixture([goal(11,1,10,'Own Goal'),goal(11,1,20)],{'home':1,'away':1}))
    assert result['clutch_complete']
    assert len(result['players'][11]['goals'])==1
    assert result['players'][11]['goals'][0]['gol_subiti_prima']==1
    incomplete=fixture_context(fixture([goal(11,1,10)],{'home':2,'away':0}))
    assert not incomplete['clutch_complete']


def fantasy_data():
    return DatiPartita('ATTACCANTE',90,gol_totali=2,gol_su_rigore=1,assist_totali=1,
        rigori_sbagliati=0,autogol=0,ammonizioni=1,espulsioni_totali=0)


def test_fantasy_goals_and_penalties_are_disjoint_and_missing_is_not_zero():
    result=fantasy_adjustment(fantasy_data())
    assert result['delta']==6 and not result['mancanti']
    assert result['voci']['gol_azione']==3 and result['voci']['gol_rigore']==2.5
    missing=fantasy_adjustment(replace(fantasy_data(),autogol=None))
    assert missing['delta'] is None and 'autogol' in missing['mancanti']
    keeper=fantasy_adjustment(replace(fantasy_data(),ruolo='PORTIERE',rigori_parati=1,gol_subiti=2))
    assert keeper['delta']==7


def export_row(**changes):
    data=fantasy_data()
    row={'player_id':99,'match_id':100,'player':'PLAYER','team':'A','role':data.ruolo,'position':'forward',
        'classic_role':'A','listone_id':1234,'listone_name':'PLAYER','vt90':7.2,'vt90_calibrated':7.4,
        'fvt90':13.2,'fvt90_calibrated':13.4,'coverage':.8,'round':12,'minutes':90,'played':True,
        'inputs':data.__dict__,'fantasy_missing':[]}
    row.update(changes);return row


def test_xlsx_has_team_blocks_typed_ids_exact_header_and_single_vote():
    rows=[export_row(),export_row(player_id=100,player='NO CODE',listone_id=None)]
    data=Vt90ExportService.excel(rows,'2026-2027',12,'calibrated')
    wb=load_workbook(BytesIO(data),data_only=False)
    assert wb.sheetnames==['Fantacalcio','Tattica90','Non associati','Regolamento']
    ws=wb['Fantacalcio']
    assert ws['A5'].value=='A' and [c.value for c in ws[6]]==STANDARD_HEADERS
    assert ws['A7'].value==1234 and ws['A7'].data_type=='n'
    assert ws['D7'].value==7.2 and ws['E7'].value==1 and ws['I7'].value==1
    assert ws.max_column==13 and ws.max_row==7
    assert dict(wb['Regolamento'].values)['Base voto']==6.0
    assert wb['Tattica90']['E2'].value==7.2 and wb['Tattica90']['F2'].value==13.2
    assert wb['Non associati']['A2'].value==100


def test_export_preserves_unknown_cells_sv_and_never_emits_formulas():
    row=export_row(player='=1+1',listone_name='=1+1',vt90=None,
        inputs={**fantasy_data().__dict__,'autogol':None})
    wb=load_workbook(BytesIO(Vt90ExportService.excel([row],'2026-2027',12)))
    assert wb.active['C7'].data_type=='s' and wb.active['C7'].value=='=1+1'
    assert wb.active['D7'].value=='S.V.' and wb.active['J7'].value is None
    csv=Vt90ExportService.csv([row]).decode('utf-8-sig')
    assert "'=1+1" in csv


def test_view_filters_before_pagination_and_averages_only_real_votes():
    class Store:
        def records(self,season):return [export_row(player_id=i,player=f'P{i}',vt90=None if i==2 else 7.2) for i in range(1,46)]
        aggregate=staticmethod(Vt90Service.aggregate)
        metadata=staticmethod(Vt90Service.metadata)
    view=Vt90ViewService(Store())
    page=view.page('2026-2027',mode='matches',round_number=12,page=2,page_size=40)
    assert page['total']==45 and len(page['rows'])==5
    assert view.page('2026-2027',mode='matches',round_number=11)['total']==0
    assert len(view.select('2026-2027',player='P12',mode='matches'))==1
    agg=Vt90Service.aggregate([export_row(),export_row(vt90=None,fvt90=None)])
    assert agg[0]['matches']==2 and agg[0]['vt90_sample_size']==1 and agg[0]['vt90']==7.2


@pytest.fixture(autouse=True)
def stable_private_vote_permissions(monkeypatch):
    from app.services.site_access_service import SiteAccessService
    from app.services.auth_service import AuthService
    config={"revision":1,"pages":SiteAccessService.defaults(),"guest_profile_limit":3,
            "trial_enabled":True,"trial_days":7,"catalogue":[]}
    monkeypatch.setattr(SiteAccessService,"get",classmethod(lambda cls:config))
    monkeypatch.setattr(AuthService,"provider",staticmethod(lambda:"local"))


@pytest.mark.parametrize('plan,role',[('basic','user'),('premium','user'),('premium','admin')])
def test_private_vote_views_and_csv_are_available_to_authenticated_plans(plan,role):
    from unittest.mock import patch
    from main_plan_integration_test import request,main,BASIC
    user={**BASIC,'plan':plan,'role':role}
    with patch('app.web.vt90_routes.Vt90ViewService.page',return_value={'rows':[export_row()],'total':1}),patch('app.web.vt90_routes.Vt90ViewService.select',return_value=[export_row()]):
        assert request('/api/vt90/ratings',None)[0]==401
        assert request('/api/vt90/ratings',user)[0]==200
        assert request('/api/vt90/ratings?page=2&page_size=40',user)[0]==200
        assert request('/api/vt90/ratings?page_size=30',user)[0]==200
        assert request('/api/vt90/ratings?page_size=35',user)[0]==400
        status,body=request('/api/vt90/export?format=csv&round=12',user)
        assert status==200 and ';VT90;' in body and 'VT90 calibrato' not in body and 'FVT90' in body
        assert request('/api/vt90/export?format=xlsx',user)[0]==400
        assert request('/api/vt90/ratings?round=0',user)[0]==422


def test_suspended_session_cannot_download_votes():
    from fastapi import HTTPException
    from unittest.mock import patch
    from main_plan_integration_test import request,main
    with patch.object(main.AuthService,'provider',return_value='clerk'):
        # Exercise the actual middleware with a rejected identity check.
        import asyncio
        async def exchange():
            messages=[]
            async def receive():return {'type':'http.request','body':b'','more_body':False}
            async def send(message):messages.append(message)
            scope={'type':'http','asgi':{'version':'3.0','spec_version':'2.4'},'http_version':'1.1','scheme':'http','method':'GET','path':'/api/vt90/export','raw_path':b'/api/vt90/export','query_string':b'format=csv','headers':[(b'authorization',b'Bearer suspended-test-session')],'server':('test',80),'client':('127.0.0.1',1234)}
            with patch.object(main.AuthService,'user_from_request',side_effect=HTTPException(403,'Account sospeso')):
                await main.app(scope,receive,send)
            return next(m['status'] for m in messages if m['type']=='http.response.start')
        assert asyncio.run(exchange())==403


def test_benchmarks_are_never_used_as_a_fabricated_zero_and_fvt90_is_not_clamped_to_ten():
    result=calcola_vt90(DatiPartita('ATTACCANTE',90,gol_totali=2,gol_su_rigore=0,assist_totali=0,
        rigori_sbagliati=0,autogol=0,ammonizioni=0,espulsioni_totali=0,voto_api_football=None))
    adjustment=fantasy_adjustment(fantasy_data())
    assert result.voto_finale==result.vt90
    assert result.vt90+adjustment['delta']>10


def test_missing_goal_time_disables_clutch_and_lineup_supplies_actual_team():
    payload=fixture([goal(11,1,None)],{'home':1,'away':0})
    payload['players']=[]
    payload['lineups']=[{'team':{'id':1,'name':'A'},'startXI':[{'player':{'id':11}}],'substitutes':[]}]
    result=fixture_context(payload)
    assert not result['clutch_complete']
    assert result['player_teams'][11]==1 and result['team_names'][11]=='A'


def test_empty_source_season_returns_empty_view_instead_of_pending():
    class Store:
        def records(self,season):return []
        def has_source_data(self,season):return False
    assert Vt90ViewService(Store()).available('2020-2021')==[]


def test_penalty_conceded_discount_requires_complete_full_match_goalkeeper():
    row={'position':'goalkeeper','minutes':90,'starter':True,'raw_stats':{'api_football':{'games':{'position':'Goalkeeper'},'goals':{'conceded':2}}}}
    context={'duration':90,'clutch_complete':True,'players':{},'player_teams':{11:1},'penalties_against':{1:1}}
    bonus={'red_cards':0}
    full=match_input(row,bonus,context,1,11,None)
    assert full.gol_subiti_ravvicinati_o_rigore==1
    partial=match_input({**row,'minutes':45,'starter':False},bonus,context,1,11,None)
    assert partial.gol_subiti_ravvicinati_o_rigore is None
    unknown=match_input(row,bonus,{**context,'clutch_complete':False},1,11,None)
    assert unknown.gol_subiti_ravvicinati_o_rigore is None
