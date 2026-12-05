"""Calendar presence is not evidence that this team's Diretta votes exist."""
from datetime import date, datetime, timezone
from types import SimpleNamespace
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.database.models import Team, Player, PlayerExternalIdentity, Match, Appearance
from app.database.repositories import PlayerMatchRepository
from app.services.collect_service import CollectService


@pytest.fixture
def db():
    engine=create_engine('sqlite://')
    Team.metadata.create_all(engine,tables=[t.__table__ for t in [Team,Player,PlayerExternalIdentity,Match,Appearance]])
    with Session(engine) as session:
        session.add_all([Team(id=1,name='Atalanta'),Team(id=2,name='Inter')])
        session.add_all([Player(id=1,name='Canonical player',team_id=1,external_source='api_football',external_id='101'),
            Player(id=2,name='Opponent',team_id=2,external_source='diretta',external_id='opponent'),
            Player(id=3,name='Legacy',team_id=1,external_source='diretta',external_id='legacy')])
        session.add(PlayerExternalIdentity(player_id=1,source='diretta',external_id='merged-alias'))
        for mid in range(1,9):
            session.add(Match(id=mid,date='08.11.26' if mid==1 else '22.11.26',football_season='2026-2027',
                status='scheduled' if mid==8 else 'completed',competition_scope='club',home_team='Atalanta',away_team='Inter',
                external_source='api_football' if mid==7 else 'diretta',external_id=str(mid)))
        session.flush()
        session.add_all([
            Appearance(match_id=1,player_id=1,source='diretta',rating=8.4,played=True,minutes=90),
            Appearance(match_id=2,player_id=1,source='api_football',rating=8.5,played=True,minutes=90),
            Appearance(match_id=3,player_id=2,source='diretta',rating=7,played=True,minutes=90),
            Appearance(match_id=4,player_id=1,source='diretta',rating=0,played=False,minutes=0),
            Appearance(match_id=5,player_id=1,source='diretta',rating=None,played=True,minutes=90),
            Appearance(match_id=6,player_id=3,source='diretta',rating=6.5,played=True,minutes=90),
            Appearance(match_id=7,player_id=1,source='api_football',rating=9,played=True,minutes=90),
            Appearance(match_id=8,player_id=1,source='diretta',rating=7,played=True,minutes=90)])
        session.commit();yield session
    engine.dispose()


def roster(*external_ids):
    return [SimpleNamespace(external_source='diretta',external_id=ext) for ext in external_ids]


def test_calendar_api_votes_opponent_bench_and_null_votes_do_not_skip_own_collection(db):
    ids=[str(i) for i in range(1,9)]
    rated=CollectService._rated_result_ids(db,ids,roster('merged-alias','legacy'))
    assert rated=={'1','6'}
    assert {'2','3','4','5'}<=set(ids)-rated


def test_merged_identity_still_counts_the_canonical_players_vote(db):
    assert CollectService._rated_result_ids(db,['1'],roster('merged-alias'))=={'1'}
    assert CollectService._rated_result_ids(db,['1'],roster('opponent'))==set()


def test_source_specific_cursor_does_not_jump_to_api_football_date(db):
    repo=PlayerMatchRepository(db)
    assert repo.latest_date(1,season='2026-2027')==date(2026,11,22)
    # Another unvoted Diretta record may itself have a later date. Removing it
    # demonstrates that API dates cannot move Diretta's per-player cursor.
    db.query(Appearance).filter(Appearance.player_id==1,Appearance.match_id.in_([4,5])).delete()
    assert repo.latest_date(1,season='2026-2027',source='diretta')==date(2026,11,8)
    assert repo.latest_date(1,season='2026-2027',source='api_football')==date(2026,11,22)


def test_recovery_is_skipped_only_after_real_diretta_vote_is_saved(db):
    assert CollectService._rated_result_ids(db,['2'],roster('merged-alias'))==set()
    db.add(Appearance(match_id=2,player_id=1,source='diretta',rating=8,played=True,minutes=90));db.commit()
    assert CollectService._rated_result_ids(db,['2'],roster('merged-alias'))=={'2'}


def test_empty_roster_and_source_votes_cannot_cross_match_ids(db):
    assert CollectService._rated_result_ids(db,['1'],[])==set()
    assert CollectService._rated_result_ids(db,['absent'],roster('merged-alias'))==set()


@pytest.mark.parametrize('fixture_id,from_date,expected_calls',[('1',None,0),('2',None,1),('2','2026-11-20',1)])
def test_incremental_orchestration_reopens_missing_votes_and_respects_explicit_dates(db,fixture_id,from_date,expected_calls):
    from unittest.mock import MagicMock, patch
    from app.models.player_data import PlayerData
    db.query(Appearance).filter(Appearance.player_id==1,Appearance.match_id.in_([4,5])).delete()
    player=PlayerData(name='Canonical player',external_source='diretta',external_id='merged-alias',profile_url='/player/alias/')
    existing=db.get(Player,1)
    repos=MagicMock();repos.get_by_external_id.return_value=existing;repos.save.return_value=False;repos.sync_roster.return_value=(0,0)
    manager=MagicMock();manager.collect_team.return_value=[{'result':{'players':[player],'recent_result_ids':[fixture_id],'fixtures':[]}}]
    match_repo=PlayerMatchRepository(db)
    with patch('app.services.collect_service.SessionLocal',return_value=db),patch('app.services.collect_service.CollectorManager',return_value=manager),patch('app.services.collect_service.PlayerRepository',return_value=repos),patch('app.services.collect_service.PlayerCollector'),patch('app.services.diretta_repair_service.datetime') as clock,patch.object(CollectService,'_collect_player_with_retry',return_value=1) as collect:
        clock.now.return_value=datetime(2026,11,23,tzinfo=timezone.utc)
        result=CollectService().collect_team('Atalanta',season='2026-2027',incremental=True,collect_player_matches=True,from_date=from_date,delay=0,repair_days=30)
    assert collect.call_count==expected_calls
    assert result['players_succeeded']==expected_calls
    assert result['matches_missing_ratings']==expected_calls
    if expected_calls:
        assert collect.call_args.kwargs['from_date']==(from_date or '2026-11-19')


def test_league_report_preserves_repair_and_saved_row_counts():
    from unittest.mock import patch, MagicMock
    from app.services.league_collect_service import LeagueCollectService
    current={'player_errors':[],'inserted':0,'roster_activated':0,'new_completed_matches':0,
        'matches_missing_ratings':1,'match_rows_inserted':12,'match_rows_updated':4,'fixture_rows_updated':5}
    with patch('app.services.league_collect_service.CollectService') as collect,patch('app.services.league_collect_service.TacticalRoleService') as tactical,patch('app.services.league_collect_service.PlayerReconciliationService') as reconcile,patch('app.services.league_collect_service.DataQualityService') as quality,patch.object(LeagueCollectService,'_coverage',return_value=100):
        collect.return_value.collect_team.return_value=current
        tactical.return_value.find.return_value=[]
        reconcile.return_value.preview.return_value=[]
        quality.return_value.audit.return_value={'active_records':30}
        result=LeagueCollectService()._collect_team('Atalanta','2026-2027',True,False,True,None,0,0)
    assert result['matches_missing_ratings']==1
    assert result['match_rows_inserted']==12 and result['match_rows_updated']==4
    assert result['fixture_rows_updated']==5


def test_cli_reports_vote_recovery_instead_of_no_news():
    from io import StringIO
    from unittest.mock import patch
    from rich.console import Console
    from app.cli.collect_league import _progress
    buffer=StringIO()
    with patch('app.cli.collect_league.console',Console(file=buffer,width=200,color_system=None)):
        _progress(1,20,{'team':'Atalanta','status':'completed','matches_missing_ratings':1,'match_rows_inserted':12})
    text=buffer.getvalue()
    assert 'Recupero voti Diretta: 1' in text and '12' in text
    assert 'nessuna novita trovata' not in text
