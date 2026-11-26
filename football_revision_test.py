"""Requested attendance mathematics, exact starting-score weights, and roster consistency."""
import math
from dataclasses import replace
from unittest.mock import patch
import pytest
from app.analysis.api_lineup_optimizer import MatchHistory as H, SquadPlayer as P, score_player, compute_scores, optimize_lineup
from app.services.form_snapshot_service import FormSnapshotService as F
from app.services.player_performance_metrics import pass_counts
from app.services.transfer_service import TransferService
from app.services.api_team_analysis_service import slots_for


@pytest.mark.parametrize('n,g,factor',[(5,5,1),(5,4,1),(5,3,.75),(5,2,.5),(5,1,.25),(5,0,0),(1,0,1),(1,1,1),(0,0,0)])
def test_attendance_tolerance_and_linear_decay(n,g,factor):
    r=F.window_score([80.]*g,n)
    assert r['presence_factor']==factor
    assert r['mean_performance']==(80 if g else 0)
    assert r['score']==(80*factor if g else 0) and math.isfinite(r['score'])


def test_two_independent_windows_allow_one_absence_each():
    recent=F.window_score([80.]*4,5);previous=F.window_score([60.]*4,5)
    assert recent['score']-previous['score']==20
    assert F.window_score([],5)['score']-F.window_score([60.]*4,5)['score']==-60


@pytest.mark.parametrize('g,expected',[(0,50),(1,59.75),(2,69.5),(3,79.25),(4,89),(20,89)])
def test_exact_incremental_prior_warmup_and_elastic_windows(g,expected):
    player=P(1,'A','CB',storico_partite=[H(i,'TITOLARE',90) for i in range(g)])
    score=score_player(player)
    assert score['score_base']==pytest.approx(expected)
    assert score['long_window']==min(10,g) and score['short_window']==min(4,g)


def test_forced_absences_are_removed_and_only_long_medical_stop_penalizes_return():
    starts=[H(i,'TITOLARE',90) for i in range(10)]
    short=P(1,'A','CB',storico_partite=[H(12,'INFORTUNATO'),H(11,'SQUALIFICATO')]+starts)
    assert score_player(short)['eligible_games']==10
    assert score_player(short)['score_base']==89
    long=replace(short,storico_partite=[H(14,'SQUALIFICATO'),H(13,'INFORTUNATO'),H(12,'SQUALIFICATO'),H(11,'INFORTUNATO'),H(10,'INFORTUNATO')]+starts)
    assert score_player(long)['medical_stop']==3
    assert score_player(long)['score_base']==pytest.approx(89*.85)
    returned=replace(long,storico_partite=[H(15,'TITOLARE',90)]+long.storico_partite)
    assert score_player(returned)['medical_stop']==0


def test_emergency_substitute_is_penalized_only_with_matching_fixture_proof():
    regular=P(1,'Starter','CB',storico_partite=[H(i,'INFORTUNATO' if i>=8 else 'TITOLARE',0 if i>=8 else 90) for i in range(10,0,-1)])
    reserve=P(2,'Reserve','CB',storico_partite=[H(i,'TITOLARE' if i>=8 else 'PANCHINA',90 if i>=8 else 0) for i in range(10,0,-1)])
    scores=compute_scores([regular,reserve])
    assert scores[2]['emergency_multiplier']==.75
    assert scores[2]['score_base']==pytest.approx(score_player(reserve)['score_base']*.75)
    regular.disponibile_prossima=False
    assert compute_scores([regular,reserve])[2]['emergency_multiplier']==1


def test_scipy_assignment_is_global_not_greedy_and_uses_exact_role_coefficients():
    slots=['CB','RB']+[f'other{i}' for i in range(9)]
    players=[P(1,'A','CB',['RB'],prior_score=89),P(2,'B','CB',prior_score=80)]+[P(i+3,str(i),role,prior_score=90) for i,role in enumerate(slots[2:])]
    result=optimize_lineup(players,['shape'],{'shape':slots})
    assignments={r['player_id']:r for r in result['assignments']}
    assert assignments[1]['slot']=='RB' and assignments[1]['fit']==.85
    assert assignments[2]['slot']=='CB' and assignments[2]['fit']==1
    assert result['total_score']==pytest.approx(89*.85+80+9*90)
    players[1].disponibile_prossima=False
    other=optimize_lineup(players,['shape'],{'shape':slots})
    assert all(r['player_id']!=2 for r in other['assignments']) and len(other['assignments'])==10


def test_incompatible_slot_coefficient_continuity_and_zero_score_ties():
    slots=['GK']+[f'r{i}' for i in range(10)]
    players=[P(1,'GK','GK',prior_score=0)]+[P(i+2,str(i),r,prior_score=0) for i,r in enumerate(slots[1:])]
    result=optimize_lineup(players,['latest','old'],{'latest':slots,'old':list(reversed(slots))})
    assert result['formation']=='latest' and result['continuity_multiplier']==1.02
    assert all(a['fit']==1 for a in result['assignments'])
    outsider=P(30,'Unknown','X',prior_score=50)
    one=optimize_lineup([outsider],['latest'],{'latest':slots})
    assert one['assignments'][0]['fit']==.1 and one['total_score']==5


def test_completed_pass_convention_with_invalid_data_protection():
    assert pass_counts({'passes':{'total':50,'accuracy':'43'}})=={'passes_attempted':50,'passes_completed':43,'passes_failed':7,'pass_accuracy_percentage':86}
    assert pass_counts({'passes':{'total':0,'accuracy':'0'}})['pass_accuracy_percentage'] is None
    assert pass_counts({'passes':{'total':5,'accuracy':8}})['passes_completed'] is None
    assert pass_counts({'passes':{'total':20,'accuracy':None}})['passes_failed'] is None


def test_free_agent_is_not_a_club_named_after_the_player():
    assert TransferService._clean_side({'id':None,'name':'Doppio Andrea'},['A. Doppio'],'Free agent',True)['name']=='Svincolato'
    assert TransferService._clean_side({'id':1,'name':'Real Club'},['Player'],'Free',True)['name']=='Real Club'


def test_grid_roles_preserve_left_right_and_holding_versus_attacking_positions():
    assert slots_for('4-3-3')[1]=='left_back' and slots_for('4-3-3')[4]=='right_back'
    assert slots_for('4-4-1-1')[-2]=='attacking_midfield'
    assert slots_for('4-1-4-1')[5]=='defensive_midfield'
    assert len(slots_for('3-4-2-1'))==11


def test_injury_return_date_requires_same_player_and_containing_episode():
    from app.services.injury_return_service import report_returns
    class Rows:
        def mappings(self):return [{'pid':1,'start':'2026-08-01','finish':'2026-08-20','source':'API-Football'}]
    class Connection:
        def execute(self,*args,**kwargs):return Rows()
    reports=[{'api_player_id':1,'fixture':{'date':'2026-08-10T18:00:00Z'}},
             {'api_player_id':1,'fixture':{'date':'2026-09-01'}},
             {'api_player_id':2,'fixture':{'date':'2026-08-10'}}]
    result=report_returns(Connection(),reports)
    assert result[0]['return_date']=='2026-08-20'
    assert result[1]['return_date'] is None and result[2]['return_date'] is None


def test_current_team_endpoint_matches_api_roster_and_does_not_resurrect_aliases():
    from app.services.dashboard_service import DashboardService
    from app.services.roster_identity_service import RosterIdentityService
    from app.services.player_summary_service import PlayerSummaryService
    rosters=RosterIdentityService().load('2026-2027')
    for name in ['Atalanta','Parma']:
        reference=RosterIdentityService.team(rosters,name)
        team=DashboardService().team(name,'2026-2027')
        ids=[p['id'] for p in team['roster']]
        assert len(ids)==len(set(ids)) and set(ids)==set(reference['members'])
        summary=PlayerSummaryService().summarize(name,season='2026-2027')
        assert len({p['player_id'] for p in summary})==len(summary)
        assert {p['player_id'] for p in summary}<=set(ids)


def test_statistics_aggregate_counts_played_matches_and_excludes_bench_votes():
    from app.services.api_football_stats_service import ApiFootballStatsService
    service=ApiFootballStatsService()
    service.list=lambda **kwargs:[{'player_id':1,'player':'A','position':'M','minutes':90,'played':True,'rating':7.5,'goals':1},
                                  {'player_id':1,'player':'A','position':'M','minutes':0,'played':False,'rating':0,'goals':0}]
    row=service.aggregate('Club','2026-2027')[0]
    assert row['appearances']==1 and row['rating']==7.5 and row['minutes']==90 and row['goals']==1


@pytest.mark.parametrize('reason,expected',[("Coach's decision",None),('Rest',None),('Transfer negotiations',None),('Inactive',None),('Knee Injury','INFORTUNATO'),('Jumpers Knee','INFORTUNATO'),('Yellow Cards','SQUALIFICATO'),('Red Card','SQUALIFICATO')])
def test_only_verified_medical_or_suspension_reasons_are_forced_absences(reason,expected):
    from app.services.api_team_analysis_service import forced_absence
    assert forced_absence(reason)==expected


def test_recent_view_scores_latest_four_without_altering_combined_formula():
    recent_starter=P(1,'Recent starter','CB',storico_partite=[H(i,'TITOLARE' if i<4 else 'PANCHINA',90 if i<4 else 0) for i in range(10)])
    combined=compute_scores([recent_starter])[1]
    recent=compute_scores([recent_starter],score_mode='recent')[1]
    assert combined['score_base']==pytest.approx(62.6)
    assert recent['score_base']==100
    assert recent['score_mode']=='recent' and combined['score_mode']=='combined'


def test_recent_model_can_select_another_starter_with_same_slots_and_eligibility():
    new=P(1,'New starter','CB',storico_partite=[H(i,'TITOLARE' if i<4 else 'PANCHINA',90 if i<4 else 0) for i in range(10)])
    established=P(2,'Established','CB',storico_partite=[H(i,'TITOLARE' if i>=1 else 'PANCHINA',90 if i>=1 else 0) for i in range(10)])
    slots=['CB']+[f'other{i}' for i in range(10)]
    others=[P(i+3,str(i),slot,prior_score=90) for i,slot in enumerate(slots[1:])]
    first=optimize_lineup([new,established,*others],['shape'],{'shape':slots})
    second=optimize_lineup([new,established,*others],['shape'],{'shape':slots},score_mode='recent')
    assert next(r for r in first['assignments'] if r['slot']=='CB')['player_id']==2
    assert next(r for r in second['assignments'] if r['slot']=='CB')['player_id']==1


def test_recent_warmup_and_medical_return_keep_shared_safeguards():
    p=P(1,'New','CB',storico_partite=[H(1,'TITOLARE',90)])
    assert compute_scores([p],score_mode='recent')[1]['score_base']==62.5
    p.storico_partite=[H(i,'INFORTUNATO') for i in range(3)]+[H(i+3,'TITOLARE',90) for i in range(10)]
    score=compute_scores([p],score_mode='recent')[1]
    assert score['medical_stop']==3 and score['score_base']==85


def test_two_pitches_invalidate_only_analysis_cache_keys():
    from app.services.derived_result_service import DerivedResultService as D
    before={namespace:D.key(namespace,{'season':'2026-2027'}) for namespace in ['analysis','serie-a-form']}
    with patch.object(D,'ANALYSIS_MODEL_VERSION','next-test-model'):
        assert D.key('analysis',{'season':'2026-2027'})!=before['analysis']
        assert D.key('serie-a-form',{'season':'2026-2027'})==before['serie-a-form']
