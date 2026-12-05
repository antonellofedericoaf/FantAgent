"""Display-only extra metrics: missing data, aggregation, permissions and source reuse."""
from copy import deepcopy
from datetime import date,datetime,timezone
from unittest.mock import patch,Mock
import pytest
from sqlalchemy.exc import SQLAlchemyError
from app.services.sofascore_advanced_service import SofascoreAdvancedService,clean_metrics,extract_players


def record(metrics):return {'metrics':metrics,'source_date':date(2026,11,22),'fetched_at':datetime(2026,11,26,tzinfo=timezone.utc)}


def test_missing_values_signed_goals_prevented_and_role_specific_stats():
    stats={'goalsPrevented':-.4,'touches':0,'expectedGoals':None,'expectedAssists':float('nan'),'ballRecovery':True,'totalCross':-1,'rating':9,'defensiveValueNormalized':.9}
    assert clean_metrics(stats,'G')=={'goalsPrevented':-.4,'touches':0}
    assert clean_metrics(stats,'D')=={'touches':0}


def test_aggregation_uses_known_samples_weighted_ratios_and_maximum_speed():
    rows=[record({'expectedGoals':.5,'topSpeed':33,'totalCross':4,'accurateCross':2}),record({'topSpeed':34,'totalCross':6,'accurateCross':3})]
    data=SofascoreAdvancedService.summarize(rows);items={i['key']:i for g in data['groups'] for i in g['items']}
    assert items['expectedGoals']['value']==.5 and items['expectedGoals']['samples']==1
    assert items['topSpeed']['value']==34 and items['topSpeed']['aggregation']=='max'
    assert items['accurateCross_percentage']['value']==50
    assert SofascoreAdvancedService.summarize([]) is None
    assert SofascoreAdvancedService.summarize([record({})]) is None


def test_zero_denominators_and_different_coverage_never_fabricate_ratios():
    data=SofascoreAdvancedService.summarize([record({'totalCross':0,'accurateCross':0}),record({'totalCross':9})])
    assert not any(i['key'].endswith('_percentage') for g in data['groups'] for i in g['items'])


def test_extraction_uses_only_existing_lineup_and_played_players():
    lineups={'home':{'players':[{'player':{'id':7,'name':'Player','position':'D'},'statistics':{'minutesPlayed':80,'ballRecovery':4}},{'player':{'id':8},'statistics':{'minutesPlayed':0,'ballRecovery':4}}]}}
    assert extract_players(lineups)==[{'source_player_id':7,'player_name':'Player','side':'home','position':'D','minutes':80,'metrics':{'ballRecovery':4}}]


def test_empty_legacy_cache_and_policy_cutoff_cannot_import_history():
    connection=Mock();connection.execute.return_value.scalar.return_value=date(2026,11,21)
    assert SofascoreAdvancedService.persist_fixture(connection,'2026-2027',{'advanced_players':[]},[],{}, {})==0
    connection.execute.assert_not_called()
    assert SofascoreAdvancedService.persist_fixture(connection,'2026-2027',{'date':'2026-11-20','advanced_players':[{'metrics':{'touches':1}}]},[],{}, {})==0
    assert connection.execute.call_count==1


def test_optional_availability_fails_closed_without_breaking_base_statistics():
    service=SofascoreAdvancedService(Mock())
    with patch.object(service,'records',side_effect=SQLAlchemyError('offline')):
        assert service.availability('2026-2027',[7])=={'matches':[],'players':{}}
        matches=[{'match_id':1,'source':'api_football'}];service.enrich_profile('2026-2027',7,matches,[])
        assert 'advanced_statistics' not in matches[0]


@pytest.mark.parametrize('user,status',[(None,401),({'id':82,'role':'user','plan':'basic','status':'active'},200),({'id':83,'role':'user','plan':'premium','status':'active'},200),({'id':84,'role':'admin','plan':'premium','status':'active'},200),({'id':84,'role':'admin','plan':'premium','status':'suspended'},403)])
def test_read_endpoints_follow_authenticated_active_access(user,status):
    from fastapi.testclient import TestClient
    from app.web import main
    client=TestClient(main.app)
    with patch.object(main.AuthService,'user_from_request',return_value=user),patch.object(main.AnalyticsService,'record'),patch.object(SofascoreAdvancedService,'availability',return_value={'matches':[],'players':{}}),patch.object(SofascoreAdvancedService,'detail',return_value={'groups':[]}):
        for path in ['/api/football/advanced/availability?season=2026-2027&player_ids=7','/api/football/advanced/players/7?season=2026-2027']:
            response=client.get(path,headers={'Authorization':'Bearer test-only'});assert response.status_code==status
            if status==200:assert response.headers['cache-control']=='private, no-store'


def test_new_metrics_do_not_enter_the_vt90_input_model():
    from app.analysis.voto_tattica90 import DatiPartita,calcola_vt90
    from dataclasses import fields
    assert not {'expectedGoals','goalsPrevented','expectedAssists'} & {f.name for f in fields(DatiPartita)}
    source={'ruolo':'ATTACCANTE','minuti_giocati':90,'gol_totali':0,'tiri_totali':3,'tiri_in_porta':1}
    assert calcola_vt90({**source,'expectedGoals':3.0,'goalsPrevented':-5}).vt90==calcola_vt90(source).vt90


def test_normal_fixture_import_reuses_two_existing_requests_for_extra_metrics():
    from app.collectors.sofascore_review import SofaReviewClient
    client=SofaReviewClient(session=Mock())
    event={'id':123,'startTimestamp':1795280400,'homeTeam':{'name':'Parma'},'awayTeam':{'name':'Roma'}}
    lineups={'home':{'players':[{'player':{'id':7,'name':'Player','position':'D'},'statistics':{'minutesPlayed':90,'errorLeadToAGoal':0,'expectedAssists':.4}}]},'away':{'players':[]}}
    with patch.object(client,'get',side_effect=[lineups,{'incidents':[]}]) as get:
        result=client.fixture(event)
    assert get.call_count==2
    assert [c.args[0] for c in get.call_args_list]==['/event/123/lineups','/event/123/incidents']
    assert result['advanced_players'][0]['metrics']=={'expectedAssists':.4}
