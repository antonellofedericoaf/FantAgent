"""History regression tests: mocked API clients and database sessions only."""
import asyncio
import json
from copy import deepcopy
from types import SimpleNamespace
from urllib.parse import urlsplit
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI, Request

from app.collectors.api_football.client import ApiFootballClient, ApiFootballError
from app.database.connection import engine
from app.services import external_player_history_service as history
from app.web import external_player_history_routes as routes


@pytest.fixture(autouse=True)
def prohibit_live_io(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Live database/network access is prohibited in history tests")
    monkeypatch.setattr(engine, "connect", forbidden)
    monkeypatch.setattr("requests.sessions.Session.request", forbidden)
    monkeypatch.setattr(history, "SessionLocal", forbidden)


def api_client(coverage=True, league_type="League"):
    client = MagicMock(spec=ApiFootballClient)
    profile = {"id": 91, "name": "J. Alvarez", "firstname": "Julian", "lastname": "Alvarez"}
    statistics = {
        "team": {"id": 7, "name": "Previous Club"},
        "league": {"id": 8, "season": 2025},
        "games": {"appearences": 12, "lineups": None, "minutes": 720, "rating": "7.20"},
        "goals": {"total": 0, "assists": None},
    }
    league = {
        "league": {"id": 8, "name": "Domestic League", "type": league_type},
        "country": {"name": "Spain"},
        "seasons": [{"year": 2025, "start": "2025-08-01", "end": "2026-06-01",
                     "coverage": {"players": coverage}}],
    }
    responses = {
        "players/profiles": [{"player": profile}],
        "players": [{"player": {"id": 91}, "statistics": [statistics]}],
        "leagues": [league],
    }
    client.get.side_effect = lambda endpoint, **params: deepcopy(responses[endpoint])
    return client, responses


def test_only_documented_endpoints_and_honest_missing_metrics():
    client, _ = api_client()
    adapter = history.ApiFootballHistoryAdapter(client)
    assert adapter.resolve_identity("Julián Álvarez")["id"] == 91
    rows = adapter.history(91, "2025-2026")
    assert rows[0]["source"] == "api_football"
    assert rows[0]["goals"] == 0
    assert rows[0]["starts"] is None
    assert rows[0]["assists"] is None
    assert rows[0]["average_rating"] == 7.2
    assert rows[0]["missing_metrics"] == ["starts", "assists"]
    assert client.get.call_args_list[0].args == ("players/profiles",)
    assert client.get.call_args_list[0].kwargs == {"search": "alvarez"}
    assert client.get.call_args_list[1].kwargs == {"id": 91, "season": 2025}
    assert client.get.call_args_list[2].kwargs == {"id": 8, "season": 2025}


def test_identity_rejects_ambiguous_surname_and_abbreviated_names():
    client, responses = api_client()
    adapter = history.ApiFootballHistoryAdapter(client)
    assert adapter.resolve_identity("Alvarez") is None
    assert adapter.resolve_identity("Alvarez J.") is None
    client.get.assert_called_once()
    responses["players/profiles"].append({"player": {
        "id": 92, "name": "Julian Alvarez",
    }})
    assert adapter.resolve_identity("Julian Alvarez") is None


def test_transfers_keep_separate_teams_and_reuse_coverage():
    client, responses = api_client()
    stats = deepcopy(responses["players"][0]["statistics"][0])
    stats["team"] = {"id": 9, "name": "Other Club"}
    responses["players"][0]["statistics"].append(stats)
    rows = history.ApiFootballHistoryAdapter(client).history(91, "2025-2026")
    assert [row["team_name"] for row in rows] == ["Previous Club", "Other Club"]
    assert [call.args[0] for call in client.get.call_args_list] == ["players", "leagues"]


@pytest.mark.parametrize("kind", ["uncovered", "missing_league", "cup", "empty", "wrong_player", "calendar_year", "wrong_season"])
def test_unavailable_history_is_explicit(kind):
    client, responses = api_client(coverage=kind != "uncovered", league_type="Cup" if kind == "cup" else "League")
    if kind == "missing_league":
        responses["leagues"] = []
    elif kind == "empty":
        responses["players"] = []
    elif kind == "wrong_player":
        responses["players"][0]["player"]["id"] = 99
    elif kind == "calendar_year":
        responses["leagues"][0]["seasons"][0]["end"] = "2025-12-31"
    elif kind == "wrong_season":
        responses["players"][0]["statistics"][0]["league"]["season"] = 2024
    with pytest.raises(ApiFootballError):
        history.ApiFootballHistoryAdapter(client).history(91, "2025-2026")


def test_provider_errors_propagate_without_fallback():
    client, _ = api_client()
    client.get.side_effect = ApiFootballError("Quota API-Football esaurita.")
    with pytest.raises(ApiFootballError, match="Quota"):
        history.ApiFootballHistoryAdapter(client).resolve_identity("Julian Alvarez")
    client.get.assert_called_once()


@pytest.mark.parametrize("value", [None, "", "NaN", "inf", -1, True, "unknown", 1.5])
def test_missing_or_invalid_counts_stay_null(value):
    assert history.ApiFootballHistoryAdapter._number(value, integer=True) is None


@pytest.mark.parametrize("season", ["2025", "2025-2027", "2025-26", "abcd-efgh"])
def test_invalid_season_fails_before_io(season):
    with pytest.raises(ValueError):
        history.ExternalPlayerHistoryService().list_rows(season)
    with pytest.raises(ValueError):
        history.ExternalPlayerHistoryService().import_missing_previous(season)


def test_missing_key_fails_before_any_database_or_network_access():
    client = ApiFootballClient(api_key="", session=MagicMock())
    with pytest.raises(ApiFootballError, match="API_FOOTBALL_KEY"):
        history.ExternalPlayerHistoryService(client=client).import_missing_previous("2026-2027")
    client.session.get.assert_not_called()


def test_cache_reader_filters_provider_and_verification_without_importing():
    db = MagicMock()
    row = {"source": "api_football", "appearances": 3, "starts": None,
           "minutes": 200, "goals": 0, "assists": None, "average_rating": None}
    db.execute.return_value.mappings.return_value.all.return_value = [row]
    with patch.object(history, "ApiFootballClient", side_effect=AssertionError("GET constructed a client")):
        rows = history.ExternalPlayerHistoryService(session_factory=lambda: db).list_rows("2025-2026", 11)
    sql, params = db.execute.call_args.args
    assert "s.source = :source" in str(sql)
    assert "s.verification_status = 'verified'" in str(sql)
    assert params == {"season": "2025-2026", "player_id": 11, "source": "api_football"}
    assert rows[0]["missing_metrics"] == ["starts", "assists", "average_rating"]
    db.commit.assert_not_called()
    db.close.assert_called_once()


def test_import_prepares_api_rows_then_uses_only_isolated_store():
    client, _ = api_client()
    service = history.ExternalPlayerHistoryService(client=client)
    target = {"player_id": 11, "player_name": "Julian Alvarez", "current_team_code": "ROM"}
    with patch.object(history, "FantacalcioService") as fantasy, \
         patch.object(service, "_missing_targets", return_value=[target]), \
         patch.object(service, "_store", return_value=1) as store:
        fantasy.return_value.latest.return_value = {"rows": []}
        result = service.import_missing_previous("2026-2027", limit=1)
    client.require_configured.assert_called_once()
    assert result["source"] == "api_football"
    assert result["imported_count"] == 1
    assert result["imported"][0]["api_football_player_id"] == 91
    assert store.call_args.args[:3] == (11, {"id": 91, "name": "J. Alvarez", "firstname": "Julian", "lastname": "Alvarez"}, "2025-2026")


def test_coverage_failure_never_reaches_store():
    client, _ = api_client(coverage=False)
    service = history.ExternalPlayerHistoryService(client=client)
    with patch.object(history, "FantacalcioService") as fantasy, \
         patch.object(service, "_missing_targets", return_value=[{"player_id": 11, "player_name": "Julian Alvarez"}]), \
         patch.object(service, "_store") as store:
        fantasy.return_value.latest.return_value = {"rows": []}
        with pytest.raises(ApiFootballError):
            service.import_missing_previous("2026-2027")
    store.assert_not_called()


def test_store_passes_nulls_and_api_source_to_mock_database():
    client, _ = api_client()
    rows = history.ApiFootballHistoryAdapter(client).history(91, "2025-2026")
    db = MagicMock()
    service = history.ExternalPlayerHistoryService(session_factory=lambda: db)
    assert service._store(11, {"id": 91}, "2025-2026", rows) == 1
    sql, params = db.execute.call_args.args
    assert "INSERT INTO player_external_season_stats" in str(sql)
    assert params["source"] == "api_football"
    assert params["starts"] is None and params["assists"] is None
    assert params["goals"] == 0
    db.commit.assert_called_once()
    db.close.assert_called_once()


def route_client(user):
    app = FastAPI()
    @app.middleware("http")
    async def session(request: Request, call_next):
        request.state.user = user
        return await call_next(request)
    app.include_router(routes.router)
    class Client:
        def request(self, method, url, body=None):
            async def run():
                parsed = urlsplit(url)
                content = json.dumps(body).encode() if body is not None else b""
                scope = {
                    "type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"},
                    "http_version": "1.1", "scheme": "http", "method": method,
                    "path": parsed.path, "raw_path": parsed.path.encode(),
                    "query_string": parsed.query.encode(), "root_path": "",
                    "headers": [(b"content-type", b"application/json")],
                    "client": ("test", 1), "server": ("test", 80),
                }
                messages = []
                finished = asyncio.Event()
                sent = False

                async def receive():
                    nonlocal sent
                    if not sent:
                        sent = True
                        return {"type": "http.request", "body": content, "more_body": False}
                    await finished.wait()
                    return {"type": "http.disconnect"}

                async def send(message):
                    messages.append(message)
                    if message["type"] == "http.response.body" and not message.get("more_body"):
                        finished.set()

                await app(scope, receive, send)
                status = next(message["status"] for message in messages if message["type"] == "http.response.start")
                payload = b"".join(message.get("body", b"") for message in messages if message["type"] == "http.response.body")
                return SimpleNamespace(status_code=status, json=lambda: json.loads(payload))
            return asyncio.run(run())

        def get(self, url):
            return self.request("GET", url)

        def post(self, url, json):
            return self.request("POST", url, json)
    return Client()


USERS = [
    {"id": 1, "role": "user", "plan": "scout", "status": "active"},
    {"id": 2, "role": "user", "plan": "pro", "status": "active"},
    {"id": 3, "role": "admin", "plan": "admin", "status": "active"},
]


@pytest.mark.parametrize("user", USERS)
def test_get_is_cache_only_for_basic_premium_and_admin(user):
    db = MagicMock()
    db.execute.return_value.mappings.return_value.all.return_value = []
    with patch.object(history, "SessionLocal", return_value=db), \
         patch.object(history, "ApiFootballClient", side_effect=AssertionError("GET network")), \
         patch.object(history.ExternalPlayerHistoryService, "import_missing_previous") as importer:
        response = route_client(user).get("/api/players/11/external-history?season=2025-2026&refresh=true")
    assert response.status_code == 200
    assert response.json()["rows"] == []
    assert response.json()["source"] == "api_football"
    assert response.json()["cache_only"] is True
    assert response.json()["status"] == "not_cached"
    assert response.json()["isolated"] is True
    assert response.json()["usage"] == "fallback_model_only"
    importer.assert_not_called()
    db.commit.assert_not_called()


@pytest.mark.parametrize("user,expected", [(None, 401), ({**USERS[0], "status": "suspended"}, 401), ({**USERS[2], "status": "suspended"}, 401), (USERS[0], 403), (USERS[1], 403), ({"id": 4, "role": "admin"}, 401)])
def test_import_permissions_fail_closed(user, expected):
    with patch.object(routes, "ExternalPlayerHistoryService") as service:
        response = route_client(user).post("/api/players/external-history/import", json={"current_season": "2026-2027"})
    assert response.status_code == expected
    service.assert_not_called()


@pytest.mark.parametrize("user", [None, {**USERS[0], "status": "suspended"}])
def test_unauthenticated_and_suspended_get_cannot_read(user):
    with patch.object(routes, "ExternalPlayerHistoryService") as service:
        response = route_client(user).get("/api/players/11/external-history")
    assert response.status_code == 401
    service.assert_not_called()


def test_admin_post_calls_import_explicitly_and_get_cannot_import():
    with patch.object(routes, "ExternalPlayerHistoryService") as service:
        service.return_value.import_missing_previous.return_value = {"source": "api_football", "imported_count": 1}
        client = route_client(USERS[2])
        response = client.post("/api/players/external-history/import", json={"current_season": "2026-2027", "limit": 2})
        assert response.status_code == 200
        service.return_value.import_missing_previous.assert_called_once_with("2026-2027", limit=2)
        assert client.get("/api/players/external-history/import").status_code == 405


def test_admin_post_reports_missing_key_without_io():
    with patch.object(history, "ApiFootballClient", return_value=ApiFootballClient(api_key="", session=MagicMock())):
        response = route_client(USERS[2]).post("/api/players/external-history/import", json={"current_season": "2026-2027"})
    assert response.status_code == 503
    assert "API_FOOTBALL_KEY" in response.json()["detail"]


def test_bad_season_and_limit_http_errors():
    client = route_client(USERS[2])
    assert client.get("/api/players/11/external-history?season=2025-2027").status_code == 400
    assert client.post("/api/players/external-history/import", json={"current_season": "2026-2027", "limit": 0}).status_code == 422


def test_get_preserves_public_fields_and_omits_internal_raw_stats():
    db = MagicMock()
    db.execute.return_value.mappings.return_value.all.return_value = [{
        "season": "2025-2026", "source": "api_football", "team_name": "Previous Club",
        "verification_status": "verified", "appearances": 12, "starts": None,
        "minutes": 720, "goals": 0, "assists": None, "average_rating": 7.2,
        "raw_stats": {"provider_internal": "not part of the public contract"},
        "external_player_id": "91", "identity_confidence": 1,
    }]
    with patch.object(history, "SessionLocal", return_value=db):
        response = route_client(USERS[0]).get("/api/players/11/external-history")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "cached"
    assert payload["rows"][0]["starts"] is None
    assert payload["rows"][0]["goals"] == 0
    assert "raw_stats" not in payload["rows"][0]
    assert "external_player_id" not in payload["rows"][0]
    assert "starts" in payload["rows"][0]["missing_metrics"]


@pytest.mark.parametrize("module_name,method_name", [
    ("fantacalcio_squad_service_v3", "_external_metrics"),
    ("fantacalcio_squad_service_v9", "_external_league_factors"),
])
def test_active_squad_history_reads_only_api_football(module_name, method_name):
    from importlib import import_module
    module = import_module("app.services." + module_name)
    db = MagicMock()
    data = {
        "player_id": 11, "season": "2025-2026", "appearances": 12,
        "starts": 8, "minutes": 720, "goals": 2, "assists": 1,
        "average_rating": 7.2, "teams": ["Previous Club"],
        "team_name": "Previous Club", "competition_name": "La Liga",
    }
    def execute(statement, params):
        sql = " ".join(str(statement).split())
        assert "FROM player_external_season_stats" in sql
        assert "AND source = 'api_football'" in sql
        assert "verification_status = 'verified'" in sql
        assert params["player_ids"] == [11]
        response = MagicMock()
        response.mappings.return_value.all.return_value = [data]
        return response
    db.execute.side_effect = execute
    with patch.object(module, "SessionLocal", return_value=db):
        result = getattr(module.FantacalcioStrategicSquadService, method_name)(
            [11], "2025-2026"
        ) if method_name == "_external_metrics" else getattr(
            module.FantacalcioStrategicSquadService, method_name
        )([11])
    if method_name == "_external_metrics":
        assert result[11]["appearances"] == 12
        assert result[11]["recent_starter_rate"] == pytest.approx(8 / 12)
    else:
        factor = module.FantacalcioStrategicSquadService._league_factor("La Liga", "Previous Club")
        assert result[(11, "2025-2026")]["factor"] == factor
        assert result[(11, "2025-2026")]["competitions"][0]["appearances"] == 12
    db.commit.assert_not_called()
    db.close.assert_called_once()


@pytest.mark.parametrize("module_name,method_name", [
    ("fantacalcio_squad_service_v3", "_external_metrics"),
    ("fantacalcio_squad_service_v9", "_external_league_factors"),
])
def test_empty_squad_history_does_not_open_a_database(module_name, method_name):
    from importlib import import_module
    module = import_module("app.services." + module_name)
    with patch.object(module, "SessionLocal", side_effect=AssertionError("No players")):
        method = getattr(module.FantacalcioStrategicSquadService, method_name)
        assert (method([], "2025-2026") if method_name == "_external_metrics" else method([])) == {}


def test_transfer_external_history_filter_preserves_other_read_sources():
    from datetime import date
    from app.services import transfer_service
    db = MagicMock()
    previous = {"name": "Test Player", "team": "Previous Club", "source": "api_football",
                "first_seen_on": date(2025, 7, 1), "last_seen_on": date(2026, 6, 30),
                "appearances": 12, "confidence": "1"}
    current = {**previous, "team": "Current Club", "source": "diretta",
               "first_seen_on": date(2026, 8, 1)}
    responses = []
    for rows in ([previous], [], [current]):
        response = MagicMock()
        response.mappings.return_value.all.return_value = rows
        responses.append(response)
    db.execute.side_effect = responses
    with patch.object(transfer_service, "SessionLocal", return_value=db), \
         patch.object(transfer_service.TransferService, "_api_transfers", return_value=None):
        result = transfer_service.TransferService().list()
    query = " ".join(str(db.execute.call_args_list[0].args[0]).split())
    membership, external = query.split("UNION ALL")
    assert "pts.appearances >= 2" in membership
    assert "api_football" not in membership
    assert "AND es.source = 'api_football'" in external
    assert "es.verification_status = 'verified'" in external
    player = next(row for row in result if row["player"] == "Test Player")
    assert player["source"] == "api_football"
    assert (player["from_team"], player["to_team"]) == ("Previous Club", "Current Club")
    assert db.execute.call_count == 3
    db.commit.assert_not_called()
    db.close.assert_called_once()


@pytest.mark.parametrize("module_name,class_name", [
    ("external_player_history_service_v2", "SafeExternalPlayerHistoryService"),
    ("external_player_history_service_v4", "TeamAwareExternalPlayerHistoryService"),
])
def test_retired_history_names_reexport_active_service_and_require_key(module_name, class_name):
    from importlib import import_module
    module = import_module("app.services." + module_name)
    service_class = getattr(module, class_name)
    assert service_class is history.ExternalPlayerHistoryService
    client = ApiFootballClient(api_key="", session=MagicMock())
    with pytest.raises(ApiFootballError, match="API_FOOTBALL_KEY"):
        service_class(client=client).import_missing_previous("2026-2027")
    client.session.get.assert_not_called()


class HistoryReadQuery:
    """Record ORM predicates without executing SQL or opening a connection."""
    def __init__(self, rows=(), first=None):
        self.rows = rows
        self.first_row = first
        self.filters = []
        self.outerjoins = []
        self.joins = []

    def join(self, *args):
        self.joins.append(args)
        return self

    def group_by(self, *args):
        return self

    def outerjoin(self, *args):
        self.outerjoins.append(args)
        return self

    def filter(self, *conditions):
        self.filters.extend(conditions)
        return self

    def order_by(self, *args):
        return self

    def all(self):
        return list(self.rows)

    def first(self):
        return self.first_row

    def count(self):
        return len(self.rows)


def assert_excludes_retired_source(predicates, model):
    from sqlalchemy.dialects import postgresql
    sql = " AND ".join(str(item.compile(
        dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True},
    )) for item in predicates)
    assert f"{model.__tablename__}.source != 'sofascore'" in sql


@pytest.mark.parametrize("source", ["api_football", "manual"])
def test_summary_lineup_only_query_excludes_retired_source(source):
    from app.database.models import Match, MatchTeamLineup
    from app.services import player_summary_service as summary
    match = Match(id=1, date="01.11.26", home_team="Inter", away_team="Milan",
                  home_score=1, away_score=0, football_season="2026-2027",
                  competition="Serie A", competition_scope="club")
    lineup = MatchTeamLineup(source=source, team_name="Inter", raw_data={
        "players": [{"player": {"name": "Test Player"}, "substitute": False}],
    })
    query = HistoryReadQuery([(match, lineup)])
    db = MagicMock()
    db.query.return_value = query
    with patch.object(summary, "SessionLocal", return_value=db):
        rows = summary.PlayerSummaryService._include_lineup_only_starters([], "Inter")
    assert_excludes_retired_source(query.filters, MatchTeamLineup)
    assert rows[0]["source"] == source + "_lineup"
    assert rows[0]["minutes"] is None and rows[0]["goals"] is None
    db.commit.assert_not_called()
    db.close.assert_called_once()


def test_team_detail_filters_retired_appearances_lineups_and_advanced_stats():
    from app.database.models import Appearance, AppearanceAdvancedStat, Match, MatchTeamLineup
    from app.services import team_match_service as matches
    match = SimpleNamespace(id=1, date="", home_team="Inter", away_team="Milan",
                            external_source="diretta", football_season="2026-2027")
    db = MagicMock()
    service = matches.TeamMatchService()
    recorded = []
    def capture(*entities):
        recorder = HistoryReadQuery(first=match if entities[0] is Match else None)
        recorded.append((entities, recorder))
        return recorder
    db.query.side_effect = capture
    with patch.object(matches, "SessionLocal", return_value=db), \
         patch.object(service, "_equivalent_matches", return_value=[match]), \
         patch.object(service, "_latest_formation", return_value=None), \
         patch.object(service, "_match", return_value={"match_id": 1}), \
         patch("app.services.vt90_service.Vt90Service") as vt90:
        assert service.detail(1)["players"] == []
        vt90.return_value.load.assert_called_once_with("2026-2027")
    lineup_query = next(q for entities, q in recorded if entities[0] is MatchTeamLineup)
    assert_excludes_retired_source(lineup_query.filters, MatchTeamLineup)
    query = next(q for entities, q in recorded if Appearance in entities)
    assert_excludes_retired_source(query.filters, Appearance)
    advanced_join = next(args[1] for args in query.outerjoins if args[0] is AppearanceAdvancedStat)
    assert_excludes_retired_source([advanced_join], AppearanceAdvancedStat)
    db.commit.assert_not_called()


def test_team_match_counts_exclude_retired_statistics():
    from app.database.models import Appearance, AppearanceAdvancedStat, Match
    from app.services import team_match_service as matches
    match = SimpleNamespace(id=1, home_team="Inter", away_team="Milan")
    queries = []
    def query(*entities):
        recorder = HistoryReadQuery([match] if entities[0] is Match else [])
        queries.append((entities, recorder))
        return recorder
    db = MagicMock()
    db.query.side_effect = query
    service = matches.TeamMatchService()
    with patch.object(matches, "SessionLocal", return_value=db), \
         patch.object(service, "_match", return_value={"match_id": 1}), \
         patch.object(service, "_deduplicate", side_effect=lambda rows: rows):
        result = service.list("Inter")
    assert result[0]["players"] == result[0]["players_with_advanced_stats"] == 0
    counts = [q for entities, q in queries if entities[0] is Appearance.match_id]
    assert len(counts) == 2
    for query in counts:
        assert_excludes_retired_source(query.filters, Appearance)
    advanced = next(query for query in counts if query.joins)
    assert_excludes_retired_source(advanced.filters, AppearanceAdvancedStat)


def test_formation_fallback_excludes_retired_lineups():
    from app.database.models import MatchTeamLineup
    from app.services.team_match_service import TeamMatchService
    lineup = SimpleNamespace(team_name="Inter", formation="3-5-2", source="api_football")
    query = HistoryReadQuery([(lineup, SimpleNamespace(id=1, date="01.11.26"))])
    db = MagicMock()
    db.query.return_value = query
    assert TeamMatchService._latest_formation(
        db, "Inter", SimpleNamespace(id=2, date="02.11.26"),
    ) is lineup
    assert_excludes_retired_source(query.filters, MatchTeamLineup)


def test_retired_provider_has_no_preferential_merge_branch():
    from app.services.team_match_service import TeamMatchService
    target = {"source": "other_verified", "starter": True, "played": True, "minutes": 90}
    TeamMatchService._merge_player(target, {
        "source": "sofascore", "starter": False, "played": True, "minutes": 44,
    })
    assert target["starter"] is True
    assert target["minutes"] == 90
    # Authorized API statistics retain the established precedence.
    TeamMatchService._merge_player(target, {
        "source": "api_football", "starter": False, "played": True, "minutes": 30,
    })
    assert target["starter"] is False
    assert target["minutes"] == 30


@pytest.mark.parametrize("existing_source,allowed", [
    ("sofascore", True), ("diretta", False), ("api_football", False),
])
def test_retired_statistics_do_not_block_verified_source_promotion(existing_source, allowed):
    from app.database.models import Appearance, Match, OtherMatchSource, Player, Team
    from app.services import other_match_source_service as other
    team = SimpleNamespace(id=1, name="Inter")
    player = SimpleNamespace(id=11, name="Test Player")
    source = SimpleNamespace(match_id=1, verification_status="verified", extracted_data={
        "match_validation": {"score_match": True, "date_match": True},
        "teams": {"Inter": {"players": [{"name": "Test Player", "starter": True, "minutes": 90}]}},
    })
    existing = SimpleNamespace(source=existing_source, played=True, minutes=90)
    db = MagicMock()
    db.get.side_effect = lambda model, identifier: source if model is OtherMatchSource else SimpleNamespace(id=1)
    db.query.side_effect = lambda model: HistoryReadQuery(
        [team] if model is Team else [player] if model is Player else [existing]
    )
    with patch.object(other, "SessionLocal", return_value=db), \
         patch("app.services.other_source_discovery_service.OtherSourceDiscoveryService.reextract") as reextract:
        if allowed:
            result = other.OtherMatchSourceService().promote(1)
            assert result["appearances_saved"] == 1
            promoted = db.add.call_args.args[0]
            assert isinstance(promoted, Appearance) and promoted.source == "other_verified"
            db.commit.assert_called_once()
        else:
            with pytest.raises(ValueError, match="Nessuna presenza promossa"):
                other.OtherMatchSourceService().promote(1)
            db.add.assert_not_called()
            db.commit.assert_not_called()
        reextract.assert_called_once_with(1)
    db.close.assert_called_once()


@pytest.mark.parametrize("source", ["api_football", "manual"])
@pytest.mark.parametrize("substitute", [False, True])
def test_match_query_lineup_enrichment_excludes_retired_source(source, substitute):
    from app.database.models import Match, MatchTeamLineup
    from app.services.match_query_service import MatchQueryService
    match = Match(date="01.11.26", home_team="Inter", away_team="Milan",
                  home_score=1, away_score=0)
    lineup = MatchTeamLineup(source=source, team_name="Inter", raw_data={
        "players": [{"player": {"name": "Test Player"}, "substitute": substitute}],
    })
    query = HistoryReadQuery([(match, lineup)])
    db = MagicMock()
    db.query.return_value = query
    rows = [{
        "player": "Test Player", "date": "01.11.26",
        "home_team": "Inter", "away_team": "Milan", "score": "1-0",
        "starter": False, "played": False, "on_bench": False,
        "minutes": None,
    }]
    MatchQueryService._enrich_from_lineups(
        db, rows, season="2026-2027", competition_scope="club",
    )
    assert_excludes_retired_source(query.filters, MatchTeamLineup)
    assert rows[0]["lineup_source"] == source
    assert rows[0]["starter"] is not substitute
    assert rows[0]["played"] is not substitute
    assert rows[0]["on_bench"] is substitute
    assert rows[0]["minutes"] is None
    assert rows[0]["lineup_order"] == 0
    db.commit.assert_not_called()


def test_match_query_no_allowed_lineup_preserves_appearance():
    from app.database.models import MatchTeamLineup
    from app.services.match_query_service import MatchQueryService
    # A database with only retired lineups returns no rows after the source filter.
    query = HistoryReadQuery()
    db = MagicMock()
    db.query.return_value = query
    rows = [{
        "player": "Test Player", "date": "01.11.26",
        "home_team": "Inter", "away_team": "Milan", "score": "1-0",
        "starter": False, "played": True, "on_bench": False, "minutes": 30,
    }]
    original = deepcopy(rows)
    MatchQueryService._enrich_from_lineups(db, rows)
    assert_excludes_retired_source(query.filters, MatchTeamLineup)
    assert rows == original
    db.commit.assert_not_called()


def test_match_query_empty_enrichment_does_not_read_lineups():
    from app.services.match_query_service import MatchQueryService
    db = MagicMock()
    MatchQueryService._enrich_from_lineups(db, [])
    db.query.assert_not_called()
