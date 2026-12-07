"""Foreign import isolation, replay and interruption checks; no live provider calls."""
from pathlib import Path
from uuid import uuid4
import pytest
from sqlalchemy import create_engine, text
from app.database.connection import engine as real_engine
from app.collectors.api_football.client import ApiFootballQuotaError
from app.services.t90_competition_store import T90CompetitionStore
from app.services.t90_competition_import_service import T90CompetitionImportService, LOCK_KEY


@pytest.fixture
def store():
    schema = "test_foreign_" + uuid4().hex
    with real_engine.begin() as c:
        c.exec_driver_sql("CREATE SCHEMA " + schema)
    db = create_engine(real_engine.url, connect_args={"options": "-csearch_path="+schema+",public"})
    try:
        with db.begin() as c:
            c.exec_driver_sql(Path("app/database/migrations/069_t90_competition_imports.sql").read_text())
        yield T90CompetitionStore(39, "2026-2027", db)
    finally:
        db.dispose()
        with real_engine.begin() as c:
            c.exec_driver_sql("DROP SCHEMA " + schema + " CASCADE")


def fixture(fid=100, status="FT", league=39):
    return {"fixture": {"id": fid, "date": "2026-08-25T18:00:00+00:00", "status": {"short": status}},
            "league": {"id": league, "season": 2026},
            "teams": {"home": {"id": 1, "name": "Alpha"}, "away": {"id": 2, "name": "Beta"}}}


class FakeClient:
    def __init__(self, limit=1000):
        self.requests_made, self.remaining, self.limit = 0, 7500, limit
        self.calls = []
        self.incomplete = False
        self.foreign_fixture = False
        self.injured = True

    def require_configured(self):
        pass

    def get_object(self, endpoint, **params):
        return self.get(endpoint, **params)

    def get(self, endpoint, **params):
        if self.requests_made >= self.limit:
            raise ApiFootballQuotaError("Limite avvio raggiunto.", "run_limit")
        self.requests_made += 1
        self.remaining -= 1
        self.calls.append((endpoint, params))
        if endpoint == "leagues":
            return [{"league": {"id": 39, "name": "Premier League"}, "country": {"name": "England"},
                     "seasons": [{"year": 2026, "coverage": {"fixtures": {
                         "lineups": True, "statistics_players": True, "statistics_fixtures": True},
                         "players": True, "standings": True, "injuries": True, "top_scorers": True,
                         "top_assists": True, "top_cards": True}}]}]
        if endpoint == "teams":
            return [{"team": {"id": i, "name": name}} for i, name in [(1, "Alpha"), (2, "Beta")]]
        if endpoint == "fixtures" and "league" in params:
            return [fixture(league=135 if self.foreign_fixture else 39), fixture(101, "NS")]
        if endpoint == "fixtures":
            row = fixture()
            row.update(
                events=[{"team": {"id": 1}, "player": {"id": 10}, "type": "Goal"}],
                lineups=[] if self.incomplete else [{"team": {"id": i}, "formation": "4-3-3", "startXI": [{"player": {"id": i*100+j}} for j in range(11)]} for i in [1, 2]],
                statistics=[{"team": {"id": i}, "statistics": [{"type": "Total Shots", "value": 4}]} for i in [1, 2]],
                players=[{"team": {"id": i}, "players": [{"player": {"id": i*100+j, "name": "Player "+str(i)},
                           "statistics": [{"games": {"minutes": 90, "position": "Midfielder"}}]} for j in range(11)]} for i in [1, 2]])
            return [row]
        if endpoint == "players":
            return [{"player": {"id": 10, "name": "Player 1"},
                     "statistics": [
                         {"league": {"id": league, "season": year}, "team": {"id": 1},
                          "games": {"minutes": 90, "rating": "7.0"}} for league, year in [(39, 2026), (135, 2026), (39, 2025)]]
                     }]
        if endpoint == "players/profiles":
            return [{"player": {"id": params["player"], "name": "Full player profile"}}]
        if endpoint == "standings":
            return [{"league": {"id": 39, "standings": [[{"rank": 1, "team": {"id": 1}, "points": 3}]]}}]
        if endpoint == "players/squads":
            return [{"team": {"id": params["team"]}, "players": [{"id": params["team"]*10, "name": "Player"}]}]
        if endpoint == "teams/statistics":
            return {"team": {"id": params["team"]}, "league": {"id": 39, "season": 2026}, "form": "W"}
        if endpoint == "injuries":
            return [{"league": {"id": 39, "season": 2026}, "fixture": {"id": 100},
                     "player": {"id": 10, "type": "Missing Fixture", "reason": "Injury"},
                     "team": {"id": 1}}] if self.injured else []
        if endpoint.startswith("players/top"):
            return []
        raise AssertionError((endpoint, params))


def service(store, client=None, **options):
    return T90CompetitionImportService("premier-league", "2026-2027", store=store,
                                       client=client or FakeClient(), **options)


def count(store, table="t90_competition_datasets"):
    with store.engine.connect() as c:
        return c.execute(text("SELECT count(*) FROM "+table)).scalar()


def test_import_contains_season_stats_and_match_players_without_core_identity_writes(store):
    result = service(store).run()
    assert result["status"] == "completed" and result["official_votes"] is False
    inventory = {r["kind"]: r["records"] for r in result["inventory"]}
    assert inventory["team"] == 2 and inventory["fixture"] == 2
    assert inventory["fixture_detail"] == 1 and inventory["fixture_player"] == 22
    assert inventory["lineup"] == 2 and inventory["squad_player"] == 2
    assert inventory["player_season"] == 1 and inventory["player_profile"] == 2
    with store.engine.connect() as c:
        rows = c.execute(text("SELECT league_id,season,payload FROM t90_competition_datasets WHERE kind='player_season'")).all()
        assert rows[0][0:2] == (39, "2026-2027")
        assert rows[0].payload["statistics"]["league"] == {"id": 39, "season": 2026}
        # Only the migration's three isolated tables exist in this test schema.
        tables = c.execute(text("SELECT tablename FROM pg_tables WHERE schemaname=current_schema()")).scalars().all()
        assert set(tables) == {"t90_competition_datasets", "t90_competition_responses", "t90_competition_import_runs"}


def test_replay_uses_cache_and_does_not_duplicate_rows(store):
    first = service(store).run()
    old_count = count(store)
    client = FakeClient()
    second = service(store, client).run()
    assert second["status"] == "completed" and second["requests_made"] == 0
    assert second["cache_hits"] > 0
    assert count(store) == old_count


def test_quota_pause_keeps_results_and_next_run_resumes(store):
    result = service(store, FakeClient(limit=4)).run()
    assert result["status"] == "quota_paused" and result["stop_reason"] == "run_limit"
    assert count(store) > 0
    resumed = service(store).run()
    assert resumed["status"] == "completed" and resumed["cache_hits"] == 4


def test_partial_fixture_is_not_frozen_in_cache(store):
    client = FakeClient()
    client.incomplete = True
    result = service(store, client).run()
    assert result["status"] == "partial"
    assert any(e["section"].startswith("fixture_details") for e in result["errors"])
    assert "fixture_player" in {r["kind"] for r in result["inventory"]}
    retry = FakeClient()
    result = service(store, retry).run()
    assert result["status"] == "completed"
    assert result["requests_made"] == 1
    assert retry.calls[0][0] == "fixtures"


def test_rejects_wrong_league_before_storing_calendar(store):
    client = FakeClient()
    client.foreign_fixture = True
    with pytest.raises(ValueError, match="campionato o stagione"):
        service(store, client).run()
    assert "fixture" not in {r["kind"] for r in store.inventory()}
    with store.engine.connect() as c:
        assert c.execute(text("SELECT status FROM t90_competition_import_runs")).scalar() == "failed"


def test_refresh_removes_disappeared_injuries(store):
    service(store).run()
    client = FakeClient()
    client.injured = False
    assert service(store, client, refresh=True).run()["status"] == "completed"
    assert "injury" not in {r["kind"] for r in store.inventory()}


def test_separate_competition_storage_and_empty_snapshot_are_scoped(store):
    key = store.request_key("teams", {"league": 39, "season": 2026})
    store.save_response(key, "teams", {}, [{"id": 1}])
    store.replace(key, [store.record("team", 1, {"name": "English"})])
    spanish = T90CompetitionStore(140, "2026-2027", store.engine)
    spanish.save_response(key, "teams", {}, [{"id": 1}])
    spanish.replace(key, [spanish.record("team", 1, {"name": "Spanish"})])
    store.replace(key, [])
    assert store.inventory() == []
    assert spanish.inventory()[0]["records"] == 1


def test_import_lock_prevents_concurrent_bulk_downloads(store):
    with store.engine.connect() as lock:
        lock.execute(text("SELECT pg_advisory_lock(:key)"), {"key": LOCK_KEY})
        lock.commit()
        try:
            client = FakeClient()
            with pytest.raises(RuntimeError, match="già in corso"):
                service(store, client).run()
            assert client.requests_made == 0
        finally:
            lock.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK_KEY})
            lock.commit()


def test_no_credentials_or_account_data_in_archive(store):
    for endpoint, params in [("status", {}), ("teams", {"api_key": "test-key"})]:
        with pytest.raises(ValueError):
            store.save_response("secret", endpoint, params, [])
    with pytest.raises(ValueError):
        T90CompetitionStore(135, "2026-2027", store.engine)
    with pytest.raises(ValueError):
        T90CompetitionImportService("premier-league", "2026-2028", client=FakeClient(), store=store)
    assert count(store, "t90_competition_responses") == 0
