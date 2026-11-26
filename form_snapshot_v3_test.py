"""Adaptive seasons, comparable windows and safe snapshot reads (no provider calls)."""
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
import pytest
from form_algorithm_corrections_test import fixture, appearance, Stats, Resolver, SEASON
from app.services.form_snapshot_service import FormSnapshotService
from app.services.form_availability_service import FormAvailabilityService
from app.services.derived_result_service import DerivedResultService, SnapshotPending


def model(games, rows, availability=None):
    complete=[{**{k:0 for k in ['penalties_saved','penalties_missed','own_goals','yellow_cards','red_cards','goals_conceded']},**r} for r in rows]
    return FormSnapshotService(Stats(complete), Resolver(), fixture_loader=lambda season:games,
        availability_loader=lambda ids, as_of:availability or {})


@pytest.mark.parametrize('count,recent,previous',[(1,1,0),(2,2,0),(3,3,0),(4,4,0),(5,5,0),(6,5,1),(7,5,2),(8,5,3),(9,5,4),(10,5,5),(11,5,5)])
def test_adaptive_windows_disjoint_and_no_future_data(count,recent,previous):
    games=[fixture(i,i) for i in range(1,count+1)]
    rows=[appearance(g,position='M',passes_completed=None) for g in games]
    row=model(games,rows).build(SEASON, window=5)[0]
    assert (row['comparison_recent_games'],row['comparison_previous_games'])==(recent,previous)
    assert row['team_matches']==recent and row['minutes']==90*recent
    if previous:
        assert row['comparison_previous_period']['to']<row['comparison_recent_period']['from']
        assert row['trend_delta']==0 and row['trend']=='stable'
        assert row['form_score']==row['trend_current_score']
    else:
        assert row['trend_delta'] is None and row['trend_status']=='not_enough_games'
    assert row['sample_provisional']==(count<10)


def test_short_calendar_does_not_invent_a_previous_window():
    games=[fixture(i,i) for i in range(1,4)]
    rows=[appearance(g,p,goals=goals) for g in games for p,goals in [(1,1),(2,0)]]
    ranked=model(games,rows).build(SEASON, window=5)
    assert all(r['trend_delta'] is None and r['comparison_previous_games']==0 for r in ranked)


def test_mixed_competition_labels_keep_all_team_games():
    games=[fixture(i,i,competition='Serie A (Italia)' if i%2 else 'Serie A') for i in range(1,12)]
    ranked=model(games,[appearance(g) for g in games]).build(SEASON, window=5)
    assert ranked[0]['season_fixture_count']==11 and ranked[0]['comparison_recent_games']==5


def test_injured_player_keeps_historical_form_and_zero_for_unplayed_recent_window():
    games=[fixture(i,i) for i in range(1,12)]
    rows=[appearance(g) for g in games[:4]]
    result=model(games,rows,{1:{'availability_status':'unavailable','availability_reason':'Infortunio segnalato'}}).build(SEASON, window=5)[0]
    assert result['minutes']==0 and result['form_score']==0
    assert result['sample_status']=='no_recent_minutes' and result['trend_delta']<0
    assert result['last_observed_at'] is not None


def test_little_minutes_remain_observed_not_an_excellent_form_index():
    games=[fixture(i,i) for i in range(1,12)]
    row=model(games,[appearance(g,minutes=20,rating=9) for g in games]).build(SEASON, window=5)[0]
    assert row['minutes']==100 and row['average_rating']==9
    assert row['form_score'] is not None and row['sample_status']=='qualified'
    assert row['presence_factor']==1


def test_goalkeeper_is_not_rewarded_only_for_volume_of_saves():
    games=[fixture(i,i) for i in range(1,11)]
    rows=[appearance(g,p,position='G',saves=saves,goals_conceded=conceded) for g in games
          for p,saves,conceded in [(1,3,1),(2,12,4)]]
    ranked=model(games,rows).build(SEASON, window=5)
    assert ranked[0]['player_id']==1 and ranked[0]['save_percentage']==75
    assert ranked[1]['saves_per90']>ranked[0]['saves_per90']
    assert ranked[0]['form_score']>ranked[1]['form_score']


def test_false_profile_flag_does_not_clear_supported_open_injury():
    now=datetime(2026,11,17,tzinfo=timezone.utc)
    episodes=[{'player_id':1,'source':'diretta','start_date':'2026-09-21','reason':'Caviglia','collected_at':'2026-10-13'}]
    reports=[{'player_id':1,'kind':'player_profile','payload':{'injured':False},'checked_at':now},
             {'player_id':1,'kind':'injury','payload':{'fixture':{'date':'2026-10-31T18:00:00Z'},'player':{'type':'Missing Fixture','reason':'Ankle Injury'}},'checked_at':now}]
    result=FormAvailabilityService.resolve([1],episodes,[],reports,{1:'2026-09-20'},now)[1]
    assert result['availability_status']=='unavailable' and result['availability_conflict']
    assert result['availability_valid_until']>'2026-11-17'
    reports[1]['payload']['player']['type']='Questionable'
    # A doubt alone does not certify a future absence.
    result=FormAvailabilityService.resolve([2],[],[],[dict(reports[1],player_id=2)],{},now)[2]
    assert result['availability_status']=='review'


def test_ready_only_request_enqueues_without_calculating():
    fake=MagicMock();c=fake.connect.return_value.__enter__.return_value
    c.execute.return_value.first.return_value=None
    compute=MagicMock()
    with patch('app.services.derived_result_service.engine',fake),patch.object(DerivedResultService,'_version',return_value='v'),patch.object(DerivedResultService,'enqueue') as enqueue:
        with pytest.raises(SnapshotPending):DerivedResultService.get_or_compute('serie-a-form',{},compute,read_only=True)
    compute.assert_not_called();enqueue.assert_called_once()


def test_previous_complete_snapshot_is_served_while_update_is_queued():
    fake=MagicMock();c=fake.connect.return_value.__enter__.return_value
    c.execute.return_value.first.side_effect=[None,([{'form_score':60}],'2026-11-16')]
    compute=MagicMock()
    with patch('app.services.derived_result_service.engine',fake),patch.object(DerivedResultService,'_version',return_value='v'),patch.object(DerivedResultService,'enqueue'):
        assert DerivedResultService.get_or_compute('serie-a-form',{},compute,read_only=True)==[{'form_score':60}]
        assert DerivedResultService.metadata()['status']=='updating'
    compute.assert_not_called()


def test_static_snapshot_has_no_daily_expiry_but_analysis_does():
    for namespace,daily in [('serie-a-form',False),('deals-v2',False),('player-form-v2-sources',False),('analysis',True)]:
        fake=MagicMock();c=fake.connect.return_value.__enter__.return_value
        c.execute.return_value.first.return_value=([{'ok':True}],'2026-01-01')
        with patch('app.services.derived_result_service.engine',fake),patch.object(DerivedResultService,'_version',return_value='v'):
            DerivedResultService.get_or_compute(namespace,{},lambda:None,read_only=True)
        assert c.execute.call_args.args[1]['daily']==daily


def test_prepared_read_does_not_wait_for_background_calculation_lock():
    from concurrent.futures import ThreadPoolExecutor
    params={'season':SEASON};key=DerivedResultService.key('serie-a-form',params)
    lock=DerivedResultService._locks[int(key[:8],16)%len(DerivedResultService._locks)]
    fake=MagicMock();c=fake.connect.return_value.__enter__.return_value
    c.execute.return_value.first.return_value=([{'form_score':61}],'2026-11-17')
    compute=MagicMock()
    with patch('app.services.derived_result_service.engine',fake),patch.object(DerivedResultService,'_version',return_value='v'),ThreadPoolExecutor(max_workers=1) as pool:
        lock.acquire()
        try:
            future=pool.submit(DerivedResultService.get_or_compute,'serie-a-form',params,compute,read_only=True)
            assert future.result(timeout=1)==[{'form_score':61}]
        finally:
            lock.release()
    compute.assert_not_called()


@pytest.mark.parametrize('count,recent,previous',[(1,1,0),(2,2,0),(3,3,0),(4,3,1),(5,3,2),(6,3,3),(7,3,3),(11,3,3)])
def test_default_recent_window_is_three_with_adaptive_early_season(count,recent,previous):
    games=[fixture(i,i) for i in range(1,count+1)]
    row=model(games,[appearance(g) for g in games]).build(SEASON)[0]
    assert row['window']==3
    assert (row['comparison_recent_games'],row['comparison_previous_games'])==(recent,previous)
    assert row['required_minutes']==0
    assert row['minutes']==90*recent
    if previous:
        assert row['trend_delta']==0


def test_seasonal_default_keeps_full_season_and_five_game_comparison():
    games=[fixture(i,i) for i in range(1,12)]
    row=model(games,[appearance(g) for g in games]).build(SEASON,mode='season')[0]
    assert row['team_matches']==11 and row['minutes']==990
    assert row['window']==5
    assert (row['comparison_recent_games'],row['comparison_previous_games'])==(5,5)


@pytest.mark.parametrize('scope,count',[('all',6),('official',4),('serie-a',2)])
def test_all_competition_modes_use_their_own_team_calendar(scope,count):
    games=[fixture(i,i,competition='Serie A' if i<=2 else 'Coppa Italia' if i<=4 else 'Friendlies Clubs',is_friendly=i>4) for i in range(1,7)]
    row=model(games,[appearance(g) for g in games]).build(SEASON,competitions=scope)[0]
    assert row['season_fixture_count']==count and row['competitions']==scope
    assert row['comparison_recent_games']==min(3,count)


def test_preseason_form_can_use_friendlies_before_first_league_game():
    games=[fixture(i,i,competition='Friendlies Clubs',is_friendly=True) for i in range(1,7)]
    rows=[appearance(g) for g in games]
    row=model(games,rows).build(SEASON)[0]
    assert row['form_score'] is not None and row['comparison_previous_games']==3
    assert model(games,rows).build(SEASON,competitions='serie-a')==[]
    assert model(games,rows).build(SEASON,mode='season')==[]


def test_matches_without_any_player_statistics_do_not_count_as_zero_performances():
    games=[fixture(i,i,competition='Serie A' if i<=2 else 'Friendlies Clubs',statistics_available=i<=2) for i in range(1,7)]
    rows=[appearance(g) for g in games[:2]]
    row=model(games,rows).build(SEASON)[0]
    assert row['season_fixture_count']==6 and row['minutes']==0
    assert row['comparison_recent_games']==row['comparison_previous_games']==3
    assert row['iff'] is None and row['trend_delta'] is None
    assert row['calendar_coverage_complete'] is False
