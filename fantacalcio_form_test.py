"""Regole IFF richieste, dati mancanti e tre profili del listone."""
from dataclasses import replace
import pytest
from app.analysis.fantacalcio_form import BonusRules, FantasyMatch as Match, fantasy_vote, calculate_window, calculate_iff, form_state
from iff_demo import demo


def test_three_profiles_reward_both_consistent_bomber_and_exploding_surprise():
    rows=demo();by_name={r['player']:r for r in rows}
    assert [r['player'] for r in rows]==['Sorpresa in esplosione','Bomber continuo','Mediano in leggera ripresa']
    assert by_name['Bomber continuo']['iff']==9.63
    assert by_name['Sorpresa in esplosione']['iff']==9.93
    assert by_name['Mediano in leggera ripresa']['iff']==6.62
    assert by_name['Bomber continuo']['state']=='TOP IN FIRE'


def test_per_match_fantavoto_and_penalty_goals_are_not_double_counted():
    m=Match(1,True,base_rating=6,goals=2,penalty_goals=1,assists=1,
        penalties_saved=1,yellow_cards=1,red_cards=1,penalties_missed=1,own_goals=1,
        goals_conceded=2,is_goalkeeper=True)
    assert fantasy_vote(m)==7
    assert fantasy_vote(replace(m,is_goalkeeper=False))==9
    assert fantasy_vote(replace(m,fantavoto=9.75))==9.75
    assert fantasy_vote(replace(m,fantavoto=0))==0
    assert fantasy_vote(replace(m,played=False)) is None
    assert fantasy_vote(Match(2,True,base_rating=6,goals=1,penalty_goals=1))==8.5
    assert fantasy_vote(Match(2,True,base_rating=6,goals=1,penalty_goals=1),BonusRules(penalty_goal=3))==9


@pytest.mark.parametrize('n,g,factor',[(5,5,1),(5,4,1),(5,3,.75),(5,2,.5),(5,1,.25),(5,0,0),(3,2,1),(3,1,.5),(1,0,1),(1,1,1)])
def test_presence_counts_calendar_games_with_one_absence_tolerance(n,g,factor):
    window=[Match(i,i<g,base_rating=7 if i<g else None) for i in range(n)]
    result=calculate_window(window)
    assert result.played==g and result.calendar_games==n
    assert result.mean==(7 if g else 0) and result.presence_factor==factor
    assert result.score==(7*factor if g else 0)


@pytest.mark.parametrize('n,bonuses,streak',[(3,1,0),(3,2,.35),(5,2,0),(5,3,.35),(8,3,0),(8,4,.35)])
def test_hot_streak_uses_calendar_denominator_and_counts_bonus_games_not_events(n,bonuses,streak):
    recent=[Match(f'r-{i}',True,base_rating=6,goals=3 if i<bonuses else 0,assists=2 if i<bonuses else 0) for i in range(n)]
    previous=[Match(f'p-{i}',True,base_rating=6) for i in range(n)]
    result=calculate_iff(recent,previous)
    assert result.bonus_streak==streak and result.recent.bonus_games==bonuses


def test_assist_counts_as_active_bonus_and_cards_do_not():
    result=calculate_iff([Match('r1',True,base_rating=6,assists=1),Match('r2',True,base_rating=6,assists=1),Match('r3',False)],
                         [Match(f'p{i}',True,base_rating=6) for i in range(3)])
    assert result.bonus_streak==.35 and result.recent.presence_factor==1


def test_no_recent_minutes_force_zero_iff_even_after_high_previous_window():
    result=calculate_iff([Match(f'r{i}',False) for i in range(5)], [Match(f'p{i}',True,fantavoto=10) for i in range(5)])
    assert result.iff==0 and result.p_recent==0 and result.delta==-10


def test_missing_vote_does_not_become_zero_or_reduce_the_played_denominator():
    result=calculate_iff([Match('r1',True,base_rating=7),Match('r2',True)], [Match('p1',True,base_rating=6),Match('p2',True,base_rating=6)])
    assert result.g_recent==2 and result.recent.rated==1
    assert result.recent.mean is None and result.iff is None and result.state=='DA VERIFICARE'


@pytest.mark.parametrize('p,delta,label',[(8,-.2,'TOP IN FIRE'),(8,-.21,'STABILE'),(7.5,.8,'IN ASCESA'),(7,-.8,'IN CALO'),(7,.79,'STABILE')])
def test_state_boundaries(p,delta,label):
    assert form_state(p,delta)==label


def test_no_previous_calendar_does_not_invent_momentum():
    result=calculate_iff([Match('r',True,base_rating=7)],[])
    assert result.delta is None and result.iff==7 and result.provisional


def test_duplicate_and_overlapping_fixtures_are_rejected():
    m=Match(1,True,base_rating=7)
    with pytest.raises(ValueError):calculate_window([m,m])
    with pytest.raises(ValueError):calculate_iff([m],[m])
    with pytest.raises(ValueError):Match(1,True,goals=0,penalty_goals=1)
    with pytest.raises(ValueError):Match(1,True,fantavoto=float('nan'))


def test_snapshot_orders_by_iff_instead_of_delta_or_role_percentile():
    from form_snapshot_v3_test import model
    from form_algorithm_corrections_test import fixture, appearance, SEASON
    games=[fixture(i,i) for i in range(1,7)]
    rows=[]
    for g in games:
        recent=g['match_id']>=4
        rows.extend([appearance(g,1,rating=6.2 if recent else 6,goals=1),
                     appearance(g,2,rating=6.3 if recent else 5.5)])
    results=model(games,rows).build(SEASON,window=3)
    assert [r['player_id'] for r in results]==[1,2]
    assert results[0]['iff']==9.63 and results[1]['iff']==6.62
    assert results[0]['delta']<results[1]['delta']
    assert results[0]['form_state']=='TOP IN FIRE'
    assert results[0]['form_score']==results[0]['iff']


def test_state_filters_do_not_change_scores_and_keep_basic_restrictions():
    from main_plan_integration_test import request, BASIC, PREMIUM, main
    from unittest.mock import patch
    rows=[{'player_id':i,'player':f'P{i}','role':'forward','iff':10-i/10,'form_score':10-i/10,
           'form_state':'TOP IN FIRE' if i<10 else 'STABILE','trend':'stable'} for i in range(1,21)]
    with patch.object(main.DerivedResultService,'get_or_compute',return_value=rows),patch.object(main,'_canonical_form_rows',return_value=rows):
        status,data=request('/api/player-form?page=1&form_state=TOP%20IN%20FIRE',PREMIUM)
        assert status==200 and data['total']==9
        assert all(r['form_state']=='TOP IN FIRE' for r in data['rows'])
        assert request('/api/player-form?page=1&form_state=unknown',PREMIUM)[0]==400
        status,basic=request('/api/player-form?page=1&form_state=TOP%20IN%20FIRE',BASIC)
        assert status==200 and basic['total']<=7
        assert len(rows)==20


def test_budget_optimizer_keeps_its_original_score_scale():
    from app.services.fantacalcio_squad_service_v13 import FantacalcioStrategicSquadService
    from app.services.derived_result_service import DerivedResultService
    from unittest.mock import patch
    rows=[{'player_id':1,'form_score':9.63,'iff':9.63,'legacy_performance_score':75.0}]
    with patch.object(DerivedResultService,'get_or_compute',return_value=rows):
        scores=FantacalcioStrategicSquadService()._form_scores('2026-2027')
    assert scores=={1:75.0}


def archived_fixture_rows(stats, datasets=(), responses=()):
    """Read-only fake archive; the enrichment never calls a remote provider."""
    from unittest.mock import MagicMock
    from app.services.fantasy_fixture_service import FantasyFixtureService
    engine=MagicMock()
    connection=engine.connect.return_value.__enter__.return_value
    def execute(sql, params=None):
        query=str(sql);result=MagicMock()
        if 'FROM player_merges' in query:result.all.return_value=[(11,1)]
        elif 'FROM player_external_identities' in query:result.__iter__.return_value=iter([('101',11),('102',2)])
        elif 'FROM match_external_identities' in query:result.__iter__.return_value=iter([(100,'10')])
        elif 'FROM appearances' in query:result.mappings.return_value=iter(stats)
        elif 'FROM api_football_datasets' in query:result.mappings.return_value=iter(datasets)
        elif 'FROM api_football_responses' in query:result.scalars.return_value.all.return_value=list(responses)
        else:raise AssertionError(query)
        return result
    connection.execute.side_effect=execute
    return FantasyFixtureService(engine).load('2026-2027')


def test_archived_events_deduplicate_penalty_own_goals_and_cards():
    def event(kind,detail,minute,assist=None):
        return {'type':kind,'detail':detail,'player':{'id':101},'assist':{'id':assist},
            'team':{'id':10},'time':{'elapsed':minute,'extra':None}}
    events=[event('Goal','Normal Goal',1,102),event('Goal','Penalty',2),
        event('Goal','Own Goal',3),event('Goal','Missed Penalty',4),
        event('Card','Yellow Card',5),event('Card','Red Card',6)]
    datasets=[{'kind':'fixture_detail','external_fixture_id':'10','payload':{'events':events}}]
    datasets += [{'kind':'fixture_event','external_fixture_id':'10','payload':e} for e in events]
    datasets.append({'kind':'fixture_event','external_fixture_id':'10','payload':{**events[1],'comments':'same goal'}})
    stats=[{'player_id':11,'match_id':100,'raw_stats':{'api_football':{'goals':{'total':2}}},'extra':{}},
        {'player_id':2,'match_id':100,'raw_stats':{},'extra':{}}]
    data=archived_fixture_rows(stats,datasets,['10'])
    scorer=data[(1,100)]
    assert {k:scorer[k] for k in ['goals','penalty_goals','own_goals','penalties_missed','yellow_cards','red_cards']}==dict(goals=2,penalty_goals=1,own_goals=1,penalties_missed=1,yellow_cards=1,red_cards=1)
    assert data[(2,100)]['assists']==1
    assert scorer['events_complete']


def test_empty_complete_event_response_is_zero_but_unknown_is_missing():
    stats=[{'player_id':11,'match_id':100,'raw_stats':{},'extra':{}}]
    covered=archived_fixture_rows(stats,responses=['10'])[(1,100)]
    unknown=archived_fixture_rows(stats)[(1,100)]
    assert covered['own_goals']==0 and 'own_goals' not in covered['missing']
    assert 'own_goals' not in unknown and 'own_goals' in unknown['missing']


def test_inconsistent_archive_does_not_invent_goals_or_fantasy_vote():
    from app.services.fantacalcio_form_adapter import fantasy_match
    match,gaps,_=fantasy_match({'match_id':1,'minutes':90,'rating':6,'goals':0,'penalty_goals':1})
    assert match.goals==0 and 'goals_inconsistent' in gaps
    assert fantasy_vote(match) is None
    supplied,gaps,_=fantasy_match({'match_id':1,'minutes':90,'rating':6,'goals':0,'penalty_goals':1,'fantavoto':8.5})
    assert fantasy_vote(supplied)==8.5 and not gaps


def test_form_version_invalidates_only_form_snapshots(monkeypatch):
    from app.services.derived_result_service import DerivedResultService as D
    namespaces=['player-form-v2-sources','serie-a-form','analysis','squad-pool']
    before={ns:D.key(ns,{'season':'2026-2027'}) for ns in namespaces}
    monkeypatch.setattr(D,'FORM_MODEL_VERSION','new_iff_version')
    after={ns:D.key(ns,{'season':'2026-2027'}) for ns in namespaces}
    assert all(before[ns]!=after[ns] for ns in namespaces[:2])
    assert all(before[ns]==after[ns] for ns in namespaces[2:])
