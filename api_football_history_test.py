"""Offline whole-season backfill: no provider calls or application DB writes."""
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from app.collectors.api_football.client import ApiFootballClient, ApiFootballError
from app.collectors.api_football.collector import ApiFootballCollector
from app.collectors.api_football.team_resolver import ApiFootballTeamResolver
from app.services.api_football_league_import_service import ApiFootballLeagueImportService


def fixture(identifier, month, status="FT"):
    return {
        "fixture": {"id": identifier, "timestamp": int(datetime(2026, month, 20, tzinfo=timezone.utc).timestamp()), "status": {"short": status}},
        "teams": {"home": {"id": 1, "name": "Inter"}, "away": {"id": 2, "name": "Milan"}},
        "league": {"name": "Serie A", "type": "League"}, "goals": {"home": 1, "away": 0},
    }


class Client:
    def __init__(self, limit=90):
        self.requests_made = 0
        self.max_requests = limit
        self.remaining = 100
        self.rate_remaining = 100

    def require_configured(self):
        pass

    def get(self, endpoint, **params):
        self.requests_made += 1
        if endpoint == "leagues":
            return [{"seasons": [{"year": 2026, "coverage": {"fixtures": {"lineups": True, "statistics_players": True}}}]}]
        if endpoint == "teams":
            return [{"team": {"id": 1, "name": "Inter"}}, {"team": {"id": 2, "name": "Milan"}}]
        assert endpoint == "fixtures"
        return [fixture(11, 8), fixture(12, 10), fixture(13, 12, "NS")]


def service(tmp_path, known, limit=90, complete=True):
    client = Client(limit)
    imported, calendar = [], []

    def collect_event(identifier):
        client.requests_made += 1
        imported.append(identifier)
        if complete:
            known.add(str(identifier))
        return {"event_id": str(identifier), "details_complete": complete}

    importer = SimpleNamespace(collector=SimpleNamespace(client=client, event=ApiFootballCollector.event),
        session_factory=Mock(), store_fixture=calendar.append, collect_event=collect_event)
    instance = ApiFootballLeagueImportService(importer=importer, resolver=ApiFootballTeamResolver(client))
    instance.CHECKPOINT_DIR = tmp_path
    instance._complete_event_ids = lambda: set(known)
    return instance, imported, calendar


def test_backfill_includes_old_and_recent_finished_matches_once(tmp_path):
    instance, imported, calendar = service(tmp_path, set())
    result = instance.collect("Serie A", "2026-2027")
    assert result["status"] == "completed"
    assert set(imported) == {11, 12}
    assert len(imported) == 2
    assert len(calendar) == 3
    assert result["since"] is None


def test_resume_after_budget_imports_only_remaining_history(tmp_path):
    known = set()
    first, imported, _ = service(tmp_path, known, limit=4)
    assert first.collect("Serie A", "2026-2027")["status"] == "partial"
    assert imported == [12]
    second, imported, _ = service(tmp_path, known, limit=4)
    assert second.collect("Serie A", "2026-2027", resume=True)["status"] == "completed"
    assert imported == [11]
    third, imported, _ = service(tmp_path, known)
    assert third.collect("Serie A", "2026-2027", resume=True)["imported"] == 0
    assert imported == []


def test_partial_details_are_reported_and_retried(tmp_path):
    known = set()
    instance, _, _ = service(tmp_path, known, complete=False)
    assert instance.collect("Serie A", "2026-2027")["status"] == "partial"
    assert known == set()
    retry, imported, _ = service(tmp_path, known)
    assert retry.collect("Serie A", "2026-2027", resume=True)["status"] == "completed"
    assert set(imported) == {11, 12}


def test_missing_key_cannot_call_provider_or_write_checkpoint(tmp_path):
    instance, _, calendar = service(tmp_path, set())
    session = Mock()
    instance.importer.collector.client = ApiFootballClient(api_key="", session=session)
    with pytest.raises(ApiFootballError, match="API_FOOTBALL_KEY"):
        instance.collect("Serie A", "2026-2027")
    session.get.assert_not_called()
    assert calendar == []
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("errors,expected", [
    ({"plan": "Free plans do not have access to this season: private-test-key"}, "stagione richiesta"),
    ({"token": "Invalid credential private-test-key"}, "ha rifiutato"),
])
def test_provider_rejection_is_actionable_without_echoing_credentials(errors, expected):
    session = Mock()
    response = session.get.return_value
    response.status_code = 200
    response.headers = {}
    response.json.return_value = {"errors": errors, "response": []}
    client = ApiFootballClient(api_key="private-test-key", session=session,quota=Mock())
    with pytest.raises(ApiFootballError) as raised:
        client.get("leagues", id=135, season=2026)
    assert expected in str(raised.value)
    assert "private-test-key" not in str(raised.value)
    assert client.requests_made == 1
