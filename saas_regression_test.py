"""Regression checks without network imports or database mutations."""
import asyncio
from datetime import datetime
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

import pytest
from fastapi import Request
from fastapi.responses import JSONResponse

from app.services.fantacalcio_weekly_scheduler import FantacalcioWeeklyScheduler
from app.services.response_cache import ResponseCache
from app.web import main


@pytest.mark.parametrize("role,plan,path,method,expected", [
    (None, None, "/api/account", "GET", 401),
    ("user", "scout", "/api/overview", "GET", 403),
    ("user", "pro", "/api/overview", "GET", 403),
    ("user", "scout", "/api/tactical-roles", "GET", 403),
    ("user", "pro", "/api/admin/users", "GET", 403),
    ("user", "pro", "/api/fantacalcio/import/statistics", "POST", 403),
    ("user", "scout", "/api/fantacalcio/squad/optimize", "POST", 200),
    ("user", "pro", "/api/fantacalcio/squad/optimize", "POST", 200),
    ("user", "scout", "/api/account/preferences", "PUT", 200),
    ("user", "scout", "/api/analytics/pageview", "POST", 200),
    ("user", "scout", "/api/fantacalcio/quotations", "GET", 200),
    ("admin", "admin", "/api/overview", "GET", 200),
])
def test_access_middleware(role, plan, path, method, expected):
    user = {"id": 123, "role": role, "plan": plan} if role else None
    request = Request({"type": "http", "path": path, "method": method,
                       "headers": [], "query_string": b"", "scheme": "http",
                       "server": ("test", 80)})

    async def endpoint(request):
        return JSONResponse({"ok": True})

    with patch.object(main.AuthService, "user_from_request", return_value=user), \
         patch.object(main.AnalyticsService, "record"):
        response = asyncio.run(main.require_auth_for_private_api(request, endpoint))
    assert response.status_code == expected


@pytest.mark.parametrize("view", ["fantacalcio", "player-form"])
def test_user_pageviews(view):
    request = Request({"type": "http", "headers": []})
    request.state.user = {"id": 123}
    with patch.object(main.AnalyticsService, "record") as record:
        assert main.analytics_pageview(main.PageviewRequest(view=view), request)["ok"]
        assert record.call_args.args[2] == "/view/" + view


def scheduler_dependencies(completed=(), locked=True):
    engine = MagicMock()
    lock = engine.connect.return_value.__enter__.return_value
    lock.execute.return_value.scalar.return_value = locked
    check = engine.begin.return_value.__enter__.return_value
    check.execute.return_value.scalars.return_value.all.return_value = completed
    return engine, lock


def test_scheduler_skips_wrong_day_without_database():
    with patch("app.services.fantacalcio_weekly_scheduler.engine") as engine:
        assert not FantacalcioWeeklyScheduler().run_if_due(datetime(2026, 11, 16, 8, tzinfo=ZoneInfo("Europe/Rome")))
        engine.connect.assert_not_called()


@pytest.mark.parametrize("completed,quotes,stats", [
    ((), 1, 1), (("quotations",), 0, 1), (("statistics",), 1, 0),
    (("quotations", "statistics"), 0, 0),
])
def test_scheduler_imports_only_missing_parts(completed, quotes, stats):
    engine, lock = scheduler_dependencies(completed)
    with patch("app.services.fantacalcio_weekly_scheduler.engine", engine), \
         patch("app.services.fantacalcio_weekly_scheduler.FantacalcioService") as service:
        result = FantacalcioWeeklyScheduler("2026-2027").run_if_due(datetime(2026, 11, 17, 8, tzinfo=ZoneInfo("Europe/Rome")))
    assert service.return_value.import_quotations.call_count == quotes
    assert service.return_value.import_statistics.call_count == stats
    assert result == bool(quotes or stats)
    assert "pg_advisory_unlock" in str(lock.execute.call_args.args[0])


def test_scheduler_unlocks_and_attempts_statistics_after_quotation_failure():
    engine, lock = scheduler_dependencies()
    with patch("app.services.fantacalcio_weekly_scheduler.engine", engine), \
         patch("app.services.fantacalcio_weekly_scheduler.FantacalcioService") as service:
        service.return_value.import_quotations.side_effect = ValueError("unavailable")
        with pytest.raises(RuntimeError):
            FantacalcioWeeklyScheduler().run_if_due(datetime(2026, 11, 17, 8, tzinfo=ZoneInfo("Europe/Rome")))
        service.return_value.import_statistics.assert_called_once()
    assert "pg_advisory_unlock" in str(lock.execute.call_args.args[0])


def test_scheduler_does_not_import_when_another_worker_holds_lock():
    engine, lock = scheduler_dependencies(locked=False)
    with patch("app.services.fantacalcio_weekly_scheduler.engine", engine), \
         patch("app.services.fantacalcio_weekly_scheduler.FantacalcioService") as service:
        assert not FantacalcioWeeklyScheduler().run_if_due(datetime(2026, 11, 17, 8, tzinfo=ZoneInfo("Europe/Rome")))
        service.assert_not_called()


def test_cache_expires_evicts_and_invalidates(monkeypatch):
    monkeypatch.setattr(ResponseCache, "_items", {})
    monkeypatch.setattr(ResponseCache, "MAX_ITEMS", 2)
    clock = MagicMock(return_value=100)
    monkeypatch.setattr("app.services.response_cache.time.monotonic", clock)
    ResponseCache.set("fantacalcio:a", 1, ttl=5)
    ResponseCache.set("other:b", 2, ttl=20)
    clock.return_value = 106
    assert ResponseCache.get("fantacalcio:a") is None
    ResponseCache.set("fantacalcio:c", 3, ttl=30)
    ResponseCache.set("fantacalcio:d", 4, ttl=40)
    assert ResponseCache.get("other:b") is None
    assert len(ResponseCache._items) == 2
    ResponseCache.clear_prefix("fantacalcio:")
    assert not ResponseCache._items


@pytest.fixture(autouse=True)
def default_plan_configuration(monkeypatch):
    from app.services.plan_settings_service import PlanSettingsService
    monkeypatch.setattr(PlanSettingsService,'get',classmethod(lambda cls: {'price_cents':899,'revision':1,'currency':'EUR','interval':'month','limits':dict(cls.DEFAULT_LIMITS)}))
