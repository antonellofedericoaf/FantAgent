"""Whole-statistics importer checks; provider calls mocked, DB schema rolled back."""
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, MagicMock
from uuid import uuid4
import pytest
from sqlalchemy import text
from app.collectors.api_football.client import ApiFootballClient, ApiFootballError
from app.services.api_football_bulk_service import ApiFootballBulkService, BulkQuotaStop, BulkSectionError
from app.services.api_football_dataset_store import ApiFootballDatasetStore


def client_response(response):
    session=Mock();session.get.return_value.status_code=200
    session.get.return_value.headers={}
    session.get.return_value.json.return_value={"response":response,"paging":{"current":1,"total":1},"errors":[]}
    return ApiFootballClient(api_key="test-only",session=session,quota=Mock())


def test_single_object_statistics_are_not_discarded():
    payload={"team":{"id":1},"fixtures":{"played":{"total":11}}}
    assert client_response(payload).get_object("teams/statistics",team=1,league=135,season=2026)==payload
    with pytest.raises(ApiFootballError):
        client_response(payload).get("teams/statistics",team=1)


def test_request_cache_keys_are_order_independent_and_season_specific():
    key=ApiFootballDatasetStore.request_key
    assert key("players",{"season":2026,"league":135})==key("players",{"league":135,"season":2026})
    assert key("players",{"season":2026})!=key("players",{"season":2025})


def test_season_player_statistics_do_not_mix_leagues_or_years():
    def stats(year,league=135):
        return {"league":{"id":league,"season":year},"team":{"id":3},"games":{"minutes":90}}
    rows=[{"player":{"id":9},"statistics":[stats(2026),stats(2025),stats(2026,2)]}]
    result=list(ApiFootballBulkService.player_rows("2026-2027",rows))
    assert len(result)==1
    assert result[0][1]["league"]=={"id":135,"season":2026}


def test_current_profile_temporal_scope_remains_explicit():
    store=object.__new__(ApiFootballDatasetStore);store.teams={};store.players={};store.matches={}
    record=store.record("2025-2026","player_profile",9,{"age":25},"key",player=9,temporal="current_snapshot")
    assert record["temporal"]=="current_snapshot"
    assert record["season"]=="2025-2026"


def test_quota_exhaustion_stops_without_marking_section_complete():
    client=Mock();client.requests_made=10;client.max_requests=10;client.remaining=0;client.rate_remaining=10
    client.get.side_effect=ApiFootballError("Budget esaurito")
    store=Mock();store.cached.return_value=None
    service=ApiFootballBulkService(client,store,progress=lambda _:None)
    with pytest.raises(BulkQuotaStop):service.fetch("players",{"season":2026})
    store.save_response.assert_not_called()


def test_completed_cached_request_spends_no_quota():
    client=Mock();store=Mock();store.cached.return_value={"status":"complete","response":[{"id":1}]}
    service=ApiFootballBulkService(client,store,progress=lambda _:None)
    assert service.fetch("teams",{"season":2026})[0]==[{"id":1}]
    client.get.assert_not_called()


@pytest.mark.parametrize("endpoint,params",[("status",{}),("teams",{"api_key":"hidden"})])
def test_credentials_and_account_responses_cannot_be_archived(endpoint,params):
    store=object.__new__(ApiFootballDatasetStore);store.engine=Mock()
    with pytest.raises(ValueError):store.save_response("key",endpoint,params,{})
    store.engine.begin.assert_not_called()


def test_schema_upsert_views_and_cache_roundtrip_are_transactional():
    from app.database.connection import engine
    with engine.connect() as connection:
        transaction=connection.begin()
        try:
            schema="bulk_test_"+uuid4().hex
            connection.exec_driver_sql("CREATE SCHEMA "+schema)
            connection.exec_driver_sql("SET LOCAL search_path TO "+schema+",public")
            for table in ("teams","players","matches"):
                connection.exec_driver_sql("CREATE TABLE "+table+" (id INTEGER PRIMARY KEY)")
            connection.exec_driver_sql(Path("app/database/migrations/037_api_football_datasets.sql").read_text())
            connection.exec_driver_sql("CREATE TABLE player_external_season_stats(appearances INTEGER NOT NULL,starts INTEGER NOT NULL,minutes INTEGER NOT NULL,goals INTEGER NOT NULL,assists INTEGER NOT NULL,average_rating FLOAT NOT NULL)")
            connection.exec_driver_sql(Path("app/database/migrations/038_external_stats_missing_values.sql").read_text())
            connection.exec_driver_sql(Path("app/database/migrations/039_api_football_match_metrics_views.sql").read_text())
            connection.exec_driver_sql("INSERT INTO player_external_season_stats VALUES(0,0,NULL,0,0,NULL)")
            @contextmanager
            def borrowed():yield connection
            store=object.__new__(ApiFootballDatasetStore)
            store.engine=SimpleNamespace(connect=borrowed,begin=borrowed)
            store.teams={};store.players={};store.matches={}
            key=store.request_key("players",{"season":2026})
            store.save_response(key,"players",{"season":2026},[{"player":{"id":9}}])
            assert store.cached(key,datetime.now(timezone.utc).date())["status"]=="complete"
            connection.exec_driver_sql("UPDATE api_football_responses SET fetched_at=NOW()-INTERVAL '2 days'")
            assert store.cached(key,datetime.now(timezone.utc).date()) is None
            assert store.cached(key,None)["status"]=="complete"
            record=store.record("2026-2027","player_season","9:3",{"statistics":{"games":{"minutes":90,"rating":"7.50"}}},key,player=9,team=3)
            store.put([record]);store.put([record])
            assert connection.execute(text("SELECT COUNT(*) FROM api_football_datasets")).scalar()==1
            row=connection.execute(text("SELECT minutes,rating FROM api_football_player_season_statistics")).one()
            assert row.minutes==90 and row.rating==Decimal("7.50")
            store.put([],request_scope=("2026-2027",key))
            assert connection.execute(text("SELECT COUNT(*) FROM api_football_datasets")).scalar()==0
            metrics=[{"type":"expected_goals","value":"1.25"},{"type":"Ball Possession","value":"52%"},{"type":"goals_prevented","value":None}]
            raw={"statistics":metrics,"statistics_1h":[{"type":"expected_goals","value":"0.75"}],"statistics_2h":None}
            store.put([store.record("2026-2027","fixture_team_statistics","7:3",raw,key,team=3,fixture=7),store.record("2026-2027","fixture_period_statistics","7:3",raw,key,team=3,fixture=7)])
            metrics=connection.execute(text("SELECT period,metric_name,numeric_value FROM api_football_match_team_metrics")).all()
            assert len(metrics)==4
            values={(r.period,r.metric_name):r.numeric_value for r in metrics}
            assert values[("full_time","expected_goals")]==Decimal("1.25")
            assert values[("first_half","expected_goals")]==Decimal("0.75")
            assert values[("full_time","Ball Possession")]==52
            assert values[("full_time","goals_prevented")] is None
        finally:
            transaction.rollback()


def test_dribbled_past_is_not_dispossessed():
    from app.collectors.api_football.collector import ApiFootballCollector
    stats=ApiFootballCollector.player_stats({"dribbles":{"past":2}})
    assert stats["dribbledPast"]==2
    assert "dispossessed" not in stats


def test_career_targets_do_not_expand_to_every_historical_transfer_player():
    store=Mock();store.put.return_value=1
    service=ApiFootballBulkService(client=Mock(),store=store,progress=lambda _:None)
    service.player_ids={1}
    service.fetch=lambda *args,**kwargs:([{"player":{"id":999},"transfers":[]}],"key")
    service.simple("2026-2027","transfers","transfers",{"team":1},1,team=1,temporal="career")
    assert service.player_ids=={1}
    service.fetch=lambda *args,**kwargs:([{"player":{"id":2},"fixture":{"id":12}}],"key")
    service.simple("2026-2027","injury","injuries",{"league":135,"season":2026},"league")
    assert service.player_ids=={1,2}


@pytest.mark.parametrize("returned_id,accepted",[(9,True),(10,False)])
def test_missing_profile_import_requires_exact_identity(returned_id,accepted):
    store=MagicMock();connection=store.engine.connect.return_value.__enter__.return_value
    connection.execute.side_effect=[[("9",)],[],[]]
    service=ApiFootballBulkService(client=Mock(),store=store,progress=lambda _:None)
    service.fetch=lambda *args,**kwargs:([{"player":{"id":returned_id,"name":"Player"}}],"key")
    service.enrich_profiles("2025-2026")
    if accepted:
        assert store.record.call_args.kwargs["temporal"]=="current_snapshot"
        store.put.assert_called_once()
        assert service.errors==[]
    else:
        store.put.assert_not_called()
        assert len(service.errors)==1


def test_offline_league_uses_season_calendar_not_sparse_team_metadata():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from unittest.mock import patch
    from app.database.models import Team,Match,MatchExternalIdentity
    from app.collectors.api_football.team_resolver import ApiFootballTeamResolver
    db_engine=create_engine("sqlite://")
    Team.metadata.create_all(db_engine,tables=[Team.__table__,Match.__table__,MatchExternalIdentity.__table__])
    sessions=sessionmaker(bind=db_engine)
    with sessions() as db:
        db.add_all([Team(name="Inter"),Team(name="Milan"),Team(name="Napoli",league="Serie A")])
        for identifier,season,home,away,source in [(1,"2026-2027","Inter","AC Milan","api_football"),(2,"2025-2026","Cremonese","Pisa","api_football"),(3,"2026-2027","Napoli","Foreign Club","sofascore")]:
            db.add(Match(id=identifier,football_season=season,competition="Serie A",competition_scope="club",home_team=home,away_team=away))
            db.add(MatchExternalIdentity(match_id=identifier,source=source,external_id=str(identifier),matched_by="fixture_test"))
        db.commit()
    with patch("app.database.connection.SessionLocal",sessions):
        resolver=ApiFootballTeamResolver(client=Mock())
        assert {t.name for t in resolver.league("Serie A",season="2026-2027")}=={"Inter","Milan"}
        assert {t.name for t in resolver.league("Serie A",season="2025-2026")}=={"Cremonese","Pisa"}
    db_engine.dispose()
