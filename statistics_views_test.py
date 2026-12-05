"""Calendar pagination, duplicate identities, optional lineups and cache invalidation."""
from unittest.mock import Mock,MagicMock
from datetime import datetime,timezone
import pytest
from app.services.statistics_match_service import deduplicate_fixtures
from app.services.fixture_preview_service import FixturePreviewService
from app.services.statistics_cache_service import StatisticsCacheService
from app.services.derived_result_service import DerivedResultService
from app.services.response_cache import ResponseCache
from app.services.statistics_view_service import StatisticsViewService
from app.web import statistics_routes


def fixture(identifier=1,**extra):
    return dict(match_id=identifier,home_team='Inter',away_team='Milan',date='28.11.26',
        competition='Serie A',status='scheduled',source='diretta',kickoff_at='2026-11-28T19:45:00+00:00',
        **extra)


def test_duplicate_sources_and_rescheduling_are_grouped_transitively():
    rows=[fixture(1),fixture(2,api_fixture_id='99'),
        {**fixture(3,api_fixture_id='99'),'date':'29.11.26','source':'api_football'},
        {**fixture(4),'date':'29.11.26'}]
    result=deduplicate_fixtures(rows)
    assert len(result)==1 and result[0]['match_id']==3


def test_cup_and_reverse_fixture_are_not_duplicates():
    rows=[fixture(),{**fixture(2),'competition':'Coppa Italia'},
        {**fixture(3),'home_team':'Milan','away_team':'Inter'}]
    assert len(deduplicate_fixtures(rows))==3


def test_completed_duplicate_suppresses_scheduled_copy():
    result=deduplicate_fixtures([fixture(),{**fixture(2),'status':'completed'}])
    assert len(result)==1 and result[0]['status']=='completed'


def test_match_pagination_keeps_all_players_and_orders_by_time(monkeypatch):
    rows=[dict(match_id=i,date=f'{i:02}.11.26',minutes=90,position='Forward',player=f'P{i}',rating=None)
        for i in range(1,21)]
    rows +=[{**r,'player':'Sub','minutes':5} for r in rows]+[{**rows[-1],'player':'Bench','minutes':0}]
    monkeypatch.setattr(StatisticsViewService,'advanced',Mock(return_value=rows))
    kwargs=dict(season='2026-2027',team=None,player_name=None,position=None,competition=None,
        friendlies_only=False,official_only=False,from_date=None,to_date=None,page=1,page_size=15)
    result=statistics_routes.advanced_matches(**kwargs)
    assert result['total']==20 and len(result['matches'])==15 and result['has_more']
    assert result['matches'][0]['match_id']==20
    assert all(len(m['rows'])==2 for m in result['matches'])
    second=statistics_routes.advanced_matches(**{**kwargs,'page':2})
    assert len(second['matches'])==5 and not second['has_more']
    assert {m['match_id'] for m in result['matches']}.isdisjoint(m['match_id'] for m in second['matches'])


def test_cached_preview_never_borrows_a_different_round_or_opponent(monkeypatch):
    monkeypatch.setattr(FixturePreviewService,'seasons',Mock(return_value={}))
    selected={**fixture(),'season':'2026-2027'}
    cached={**selected,'teams':[{'team':'Inter','starters':[{'player':'Player'}]}]}
    assert FixturePreviewService.build(selected,{'fixtures':[cached]})['probable'] is not None
    assert FixturePreviewService.build(selected,{'fixtures':[{**cached,'kickoff_at':'2026-12-05T19:45:00+00:00'}]})['probable'] is None
    assert FixturePreviewService.build(selected,{'fixtures':[{**cached,'away_team':'Roma'}]})['probable'] is None
    assert FixturePreviewService.build(selected,{'fixtures':[],'entitlement':{'locked':True}})['probable'] is None


def test_optional_cup_opponent_keeps_one_team_statistics(monkeypatch):
    monkeypatch.setattr(FixturePreviewService,'seasons',Mock(return_value={'inter':{'team':'Inter','statistics':{'form':'WWL'}}}))
    result=FixturePreviewService.build({**fixture(),'season':'2026-2027','away_team':'Arsenal'},{'fixtures':[]})
    assert result['teams'][0]['statistics']['form']=='WWL'
    assert result['teams'][1]=={'team':'Arsenal'}


def test_statistics_cache_reuses_payload_and_invalidates_on_revision(monkeypatch):
    ResponseCache.clear_prefix('stats-view:')
    version=['first'];monkeypatch.setattr('app.services.statistics_cache_service.engine',MagicMock())
    monkeypatch.setattr(DerivedResultService,'_version',lambda *_:version[0])
    shared=Mock(side_effect=lambda namespace,params,compute:compute())
    monkeypatch.setattr(DerivedResultService,'get_or_compute',shared)
    compute=Mock(return_value=[{'player':'Same'}])
    first=StatisticsCacheService.get('test',{'season':'2026-2027'},compute)
    assert StatisticsCacheService.get('test',{'season':'2026-2027'},compute)==first
    assert compute.call_count==1
    version[0]='after-import'
    StatisticsCacheService.get('test',{'season':'2026-2027'},compute)
    assert compute.call_count==2 and shared.call_count==2
    ResponseCache.clear_prefix('stats-view:')


@pytest.mark.parametrize("upcoming", [False, True])
def test_calendar_ignores_retired_unlinked_fixtures_but_keeps_api_identities(monkeypatch, upcoming):
    from datetime import timedelta
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.database.connection import Base
    from app.database.models import Match, MatchExternalIdentity
    from app.services import statistics_match_service as service

    local_engine = create_engine("sqlite://")
    Base.metadata.create_all(local_engine)
    sessions = sessionmaker(bind=local_engine)
    day = datetime.now(timezone.utc).date() + timedelta(days=2 if upcoming else -2)
    status = "scheduled" if upcoming else "completed"
    with sessions.begin() as db:
        for identifier, source, opponent in ((1,"sofascore","Milan"),
                                             (2,"diretta","Milan"),
                                             (3,"sofascore","Roma")):
            db.add(Match(id=identifier, date=(day+timedelta(days=identifier)).strftime("%d.%m.%y"),
                status=status, home_team="Inter", away_team=opponent, competition="Serie A",
                football_season="2026-2027", competition_scope="club",
                external_source=source, external_id=str(identifier)))
        db.flush()
        db.add(MatchExternalIdentity(match_id=3, source="api_football",
                                    external_id="99", matched_by="verified"))
    monkeypatch.setattr(service, "SessionLocal", sessions)
    try:
        rows = service.StatisticsMatchService().rows("2026-2027", team="Inter", upcoming=upcoming)
        assert {row["match_id"] for row in rows} == {2, 3}
        assert next(row for row in rows if row["match_id"] == 3)["api_fixture_id"] == "99"
    finally:
        local_engine.dispose()


def test_italian_competition_suffix_does_not_duplicate_calendar():
    from app.services.statistics_match_service import fixture_key
    base={**fixture(),"status":"completed"}
    decorated={**fixture(2),"competition":"Serie A (Italia)","status":"completed"}
    assert len(deduplicate_fixtures([base,decorated]))==1
    assert fixture_key(base)==fixture_key(decorated)


def test_same_api_identifier_does_not_merge_other_countries_or_opponents():
    rows=[fixture(api_fixture_id="same"),
          {**fixture(2,api_fixture_id="same"),"competition":"Serie A (Brasile)"},
          {**fixture(3,api_fixture_id="same"),"away_team":"Genoa"}]
    assert len(deduplicate_fixtures(rows))==3
