"""Deterministic warmup lifecycle, revision and cache-key tests; no real DB writes."""
import importlib.util
import sys
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

from app.services.derived_result_warmup_service import DerivedResultWarmupService


CONTROL_CONNECTION = DerivedResultWarmupService._control_connection


class Harness:
    def __init__(self, **options):
        self.revision = "revision-1"
        self.elapsed = 0
        self.now = datetime.fromisoformat("2026-11-16T12:00:00+01:00")
        self.has_data = True
        self.lock_available = True
        self.lock_held = False
        self.calls = []
        self.guard = Mock(side_effect=lambda season: self.has_data)
        self.teams = Mock(return_value=["Milan", "Inter", "Inter"])
        self.service = DerivedResultWarmupService(
            warm=self.warm, version_reader=lambda: self.revision,
            data_guard=self.guard, team_provider=self.teams, lock=self.lock,
            monotonic=lambda: self.elapsed, clock=lambda: self.now, **options,
        )

    @contextmanager
    def lock(self):
        if self.lock_available:
            self.lock_held = True
        try:
            yield self.lock_available
        finally:
            self.lock_held = False

    def warm(self, namespace, parameters):
        assert self.lock_held
        self.calls.append((namespace, parameters))

    def ready(self):
        assert self.service.run_if_due() == 0
        self.elapsed += 60


@pytest.fixture(autouse=True)
def no_external_io(monkeypatch):
    for key in ("DERIVED_WARMUP_ENABLED", "DERIVED_WARMUP_SEASON", "DERIVED_WARMUP_ANALYSIS"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr("requests.get", Mock(side_effect=AssertionError("Network forbidden")))
    # Every test must explicitly substitute DB control connections and cache computation.
    monkeypatch.setattr(DerivedResultWarmupService, "_control_connection",
                        Mock(side_effect=AssertionError("Real DB connection forbidden")))


def test_debounce_warms_exact_canonical_keys_once():
    h = Harness()
    h.ready()
    h.elapsed = 59
    assert h.service.run_if_due() == 0
    h.elapsed = 60
    assert h.service.run_if_due() == 15
    assert h.calls == [
        ("vt90-ratings", {"season": "2026-2027"}),
        ("statistics-defaults", {"season": "2026-2027"}),
        ("player-form-v2-sources", {"season": "2026-2027", "role": None, "window": 3, "trend": None, "competitions": "all"}),
        ("serie-a-form", {"season": "2026-2027", "role": None, "direction": None}),
        ("deals-v2", {"season": "2026-2027"}),
        *[("player-form-v2-sources", {"season": "2026-2027", "role": None, "window": n, "trend": None, "competitions": "all"}) for n in (5, 8, 10, 15, 30)],
        *[("player-form-v2-sources", {"season": "2026-2027", "role": None, "window": 3, "trend": None, "competitions": scope}) for scope in ("official","serie-a")],
        ("analysis", {"team": "Inter", "season": "2026-2027", "competition": None}),
        ("analysis", {"team": "Milan", "season": "2026-2027", "competition": None}),
        ("squad-pool", {"season": "2026-2027", "model": "fantacalcio_squad_v4.4"}),
    ]
    h.elapsed = 3600
    assert h.service.run_if_due() == 0
    assert len(h.calls) == 15


def test_import_churn_resets_the_entire_quiet_period():
    h = Harness(include_analysis=False)
    h.ready()
    h.elapsed = 60
    h.revision = "revision-2"
    assert h.service.run_if_due() == 0
    h.elapsed = 119
    assert h.service.run_if_due() == 0
    h.elapsed = 120
    assert h.service.run_if_due() == 13


def test_no_api_data_does_not_enumerate_teams_lock_or_compute():
    h = Harness()
    h.has_data = False
    h.service._lock = Mock(side_effect=AssertionError("No lock without API data"))
    h.ready()
    assert h.service.run_if_due() == 0
    h.teams.assert_not_called()
    assert not h.calls
    assert not h.service._pending


def test_api_data_appearing_after_import_is_debounced():
    h = Harness(include_analysis=False)
    h.has_data = False
    h.ready()
    assert h.service.run_if_due() == 0
    h.has_data = True
    h.revision = "revision-2"
    assert h.service.run_if_due() == 0
    h.elapsed += 60
    assert h.service.run_if_due() == 13


def test_revision_during_job_discards_pending_and_restarts_after_quiet():
    h = Harness()
    h.ready()

    def import_during_first_job(namespace, parameters):
        h.warm(namespace, parameters)
        h.revision = "revision-2"

    h.service._warm = import_during_first_job
    assert h.service.run_if_due() == 1
    assert len(h.calls) == 1
    assert not h.service._pending
    assert h.service.run_if_due() == 0
    h.elapsed += 60
    h.service._warm = h.warm
    assert h.service.run_if_due() == 15


def test_revision_after_lock_acquisition_prevents_any_old_job():
    h = Harness()
    h.ready()

    @contextmanager
    def lock_after_another_import():
        h.revision = "revision-2"
        yield True

    h.service._lock = lock_after_another_import
    assert h.service.run_if_due() == 0
    assert not h.calls and not h.service._pending


def test_revision_between_jobs_is_checked_before_next_compute():
    h = Harness(include_analysis=False)
    h.ready()
    reads = iter(["revision-1"] * 4 + ["revision-2"])
    # Poll, lock check, before first, after first, before second.
    h.service._version_reader = lambda: next(reads)
    assert h.service.run_if_due() == 1
    assert len(h.calls) == 1


def test_guard_is_rechecked_before_each_job():
    h = Harness()
    h.ready()

    def remove_data(namespace, parameters):
        h.warm(namespace, parameters)
        h.has_data = False

    h.service._warm = remove_data
    assert h.service.run_if_due() == 1
    assert not h.service._pending


def test_busy_cross_worker_lock_returns_without_computing():
    h = Harness()
    h.ready()
    h.lock_available = False
    assert h.service.run_if_due() == 0
    assert not h.calls
    h.lock_available = True
    assert h.service.run_if_due() == 15


def test_failed_job_does_not_block_others_and_only_failure_retries():
    h = Harness(include_analysis=False)
    h.ready()

    def fail_one(namespace, parameters):
        if namespace == "serie-a-form":
            raise ImportError("Optional dependency unavailable")
        h.warm(namespace, parameters)

    h.service._warm = fail_one
    assert h.service.run_if_due() == 12
    assert len(h.service._pending) == 1
    h.service._warm = h.warm
    assert h.service.run_if_due() == 1
    assert h.calls[-1][0] == "serie-a-form"
    assert h.service.run_if_due() == 0


def test_stopping_between_jobs_prevents_more_work():
    h = Harness()
    h.ready()

    def stop_during_job(namespace, parameters):
        h.warm(namespace, parameters)
        h.service.stop()

    h.service._warm = stop_during_job
    assert h.service.run_if_due() == 1
    assert h.service.run_if_due() == 0
    assert len(h.calls) == 1
    assert not h.lock_held


def test_overlapping_poll_does_not_wait_or_compute():
    h = Harness()
    h.ready()
    h.service._run_lock.acquire()
    try:
        assert h.service.run_if_due() == 0
    finally:
        h.service._run_lock.release()
    assert not h.calls


def test_daily_validity_rewarms_after_quiet_even_without_new_import():
    h = Harness(include_analysis=False)
    h.ready()
    assert h.service.run_if_due() == 13
    h.now += timedelta(days=1)
    assert h.service.run_if_due() == 0
    h.elapsed += 60
    assert h.service.run_if_due() == 13


def test_default_current_season_rolls_in_july_and_env_overrides(monkeypatch):
    h = Harness(include_analysis=False)
    h.now = datetime.fromisoformat("2027-06-30T12:00:00+02:00")
    assert h.service._season() == "2026-2027"
    h.now += timedelta(days=1)
    assert h.service._season() == "2027-2028"
    monkeypatch.setenv("DERIVED_WARMUP_SEASON", "2025/2026")
    assert h.service._season() == "2025-2026"
    h.service.season = "2024-2025"
    assert h.service._season() == "2024-2025"
    h.service.season = "2024-2026"
    with pytest.raises(ValueError):
        h.service._season()


def test_analysis_is_optional_and_bounded(monkeypatch):
    h = Harness()
    monkeypatch.setenv("DERIVED_WARMUP_ANALYSIS", "false")
    assert len(h.service._jobs("2026-2027")) == 13
    h.teams.assert_not_called()
    monkeypatch.setenv("DERIVED_WARMUP_ANALYSIS", "true")
    h.teams.return_value = [f"Team {i:02}" for i in range(100)]
    assert len(h.service._jobs("2026-2027")) == 13 + h.service.MAX_TEAMS


def test_start_is_idempotent_and_stop_interrupts_event_wait():
    h = Harness()
    polled = threading.Event()
    h.service.run_if_due = lambda: polled.set()
    assert h.service.start()
    assert polled.wait(1)
    thread = h.service._thread
    assert thread.daemon and thread.name == "derived-result-warmup"
    assert not h.service.start()
    assert h.service._thread is thread
    assert h.service.stop(timeout=1)
    assert not thread.is_alive()


def test_disabled_service_never_starts(monkeypatch):
    h = Harness()
    monkeypatch.setenv("DERIVED_WARMUP_ENABLED", "false")
    assert not h.service.start()
    assert h.service._thread is None


def test_poll_error_does_not_kill_daemon():
    h = Harness()
    recovered = threading.Event()
    calls = []

    def poll():
        calls.append(True)
        if len(calls) == 1:
            raise RuntimeError("Temporary revision-read failure")
        recovered.set()
        h.service._stop.set()

    h.service.poll_interval = 0.001
    h.service.run_if_due = poll
    assert h.service.start()
    assert recovered.wait(1)
    assert h.service.stop(timeout=1)
    assert len(calls) == 2


def test_version_reads_use_existing_derived_revision_function(monkeypatch):
    from app.services.derived_result_service import DerivedResultService

    service = DerivedResultWarmupService()
    connection = MagicMock()
    service._control_connection = MagicMock()
    service._control_connection.return_value.__enter__.return_value = connection
    reader = Mock(return_value="revision")
    monkeypatch.setattr(DerivedResultService, "_version", reader)
    assert service._read_version() == "revision"
    reader.assert_called_once_with(connection)


def test_data_guard_requires_linked_api_appearance_and_advanced_row_same_season():
    service = DerivedResultWarmupService()
    connection = MagicMock()
    service._control_connection = MagicMock()
    service._control_connection.return_value.__enter__.return_value = connection
    connection.execute.return_value.scalar.return_value = False
    assert not service._has_api_data("2026-2027")
    statement, params = connection.execute.call_args.args
    sql = str(statement)
    assert "s.appearance_id = a.id" in sql
    assert "a.source = :source AND s.source = :source" in sql
    assert "m.football_season = :season" in sql
    assert "b.status = 'running'" in sql
    assert "b.requested_seasons @> CAST(:requested_seasons AS JSONB)" in sql
    assert params == {"source": "api_football", "season": "2026-2027",
                      "requested_seasons": '["2026-2027"]'}
    connection.commit.assert_not_called()


@pytest.mark.parametrize("acquired", [False, True])
def test_pg_try_lock_is_nonblocking_and_transaction_ends_before_compute(acquired):
    service = DerivedResultWarmupService()
    connection = MagicMock()
    connection.execute.return_value.scalar.return_value = acquired
    service._control_connection = MagicMock()
    service._control_connection.return_value.__enter__.return_value = connection
    with service._advisory_lock() as result:
        assert result is acquired
        assert connection.commit.call_count == 1
        assert str(connection.execute.call_args.args[0]) == "SELECT pg_try_advisory_lock(:key)"
    sql = [str(call.args[0]) for call in connection.execute.call_args_list]
    assert len(sql) == (2 if acquired else 1)
    if acquired:
        assert sql[-1] == "SELECT pg_advisory_unlock(:key)"


def test_advisory_lock_is_released_even_when_compute_raises():
    service = DerivedResultWarmupService()
    connection = MagicMock()
    connection.execute.return_value.scalar.return_value = True
    service._control_connection = MagicMock()
    service._control_connection.return_value.__enter__.return_value = connection
    with pytest.raises(RuntimeError):
        with service._advisory_lock():
            raise RuntimeError("Compute failed")
    assert "pg_advisory_unlock" in str(connection.execute.call_args.args[0])


def test_control_engine_avoids_app_pool_and_holds_no_database_transaction(monkeypatch):
    import sqlalchemy
    from sqlalchemy.pool import NullPool

    service = DerivedResultWarmupService()
    fake_engine = MagicMock()
    create = Mock(return_value=fake_engine)
    monkeypatch.setattr(sqlalchemy, "create_engine", create)
    # Call the saved implementation against a mocked engine; no connection is opened.
    CONTROL_CONNECTION(service)
    assert create.call_args.kwargs["poolclass"] is NullPool
    assert create.call_args.kwargs["isolation_level"] == "AUTOCOMMIT"
    assert create.call_args.kwargs["connect_args"]["connect_timeout"] == 2
    assert "lock_timeout=100" in create.call_args.kwargs["connect_args"]["options"]
    fake_engine.connect.assert_called_once()


@pytest.mark.parametrize("namespace, module_name, class_name, method, parameters, expected", [
    ("player-form-v2-sources", "form_snapshot_service", "FormSnapshotService", "build",
     {"season": "2026-2027", "role": None, "window": 3, "trend": None, "competitions": "all"},
     {"season": "2026-2027", "window": 3, "competitions": "all"}),
    ("serie-a-form", "form_snapshot_service", "FormSnapshotService", "build",
     {"season": "2026-2027", "role": None, "direction": None},
     {"season": "2026-2027", "mode": "season"}),
    ("deals-v2", "fantacalcio_service", "FantacalcioService", "deals",
     {"season": "2026-2027"}, None),
    ("analysis", "team_analysis_service", "TeamAnalysisService", "analyze",
     {"team": "Inter", "season": "2026-2027", "competition": None},
     {"team_name": "Inter", "season": "2026-2027", "formation": "auto", "competition": None}),
])
def test_default_warm_uses_exact_persistent_namespace_without_user_context(
        monkeypatch, namespace, module_name, class_name, method, parameters, expected):
    from app.services.derived_result_service import DerivedResultService

    constructor = Mock()
    getattr(constructor.return_value, method).return_value = {"football": "only"}
    monkeypatch.setitem(sys.modules, "app.services." + module_name,
                        SimpleNamespace(**{class_name: constructor}))
    cache = Mock(side_effect=lambda ns, params, compute: compute())
    monkeypatch.setattr(DerivedResultService, "get_or_compute", cache)
    assert DerivedResultWarmupService._warm_job(namespace, parameters) == {"football": "only"}
    assert cache.call_args.args[:2] == (namespace, parameters)
    operation = getattr(constructor.return_value, method)
    if expected is None:
        operation.assert_called_once_with("2026-2027", limit=1000000)
    else:
        operation.assert_called_once_with(**expected)



def test_module_and_constructor_do_not_import_main_database_or_optional_models(monkeypatch):
    import builtins
    from pathlib import Path

    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        forbidden = ("app.web.main", "app.database", "app.services.player_form_service",
                     "app.services.team_analysis_service", "sklearn", "xgboost")
        if any(name == prefix or name.startswith(prefix + ".") for prefix in forbidden):
            raise AssertionError("Unexpected eager dependency: " + name)
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    path = Path(__file__).parent / "app/services/derived_result_warmup_service.py"
    spec = importlib.util.spec_from_file_location("isolated_warmup_import_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    service = module.DerivedResultWarmupService()
    assert service._thread is None and service._control_engine is None


def test_failed_unlock_invalidates_physical_connection():
    service = DerivedResultWarmupService()
    connection = MagicMock()
    locked = MagicMock()
    locked.scalar.return_value = True
    connection.execute.side_effect = [locked, RuntimeError("Session lost on unlock")]
    service._control_connection = MagicMock()
    service._control_connection.return_value.__enter__.return_value = connection
    with pytest.raises(RuntimeError):
        with service._advisory_lock():
            pass
    connection.invalidate.assert_called_once()


def test_start_does_not_clear_stop_event_for_an_alive_stopping_worker():
    h = Harness()
    h.service._stop.set()
    h.service._thread = Mock()
    h.service._thread.is_alive.return_value = True
    assert not h.service.start()
    assert h.service._stop.is_set()


def test_missing_revision_never_warms_or_reads_teams():
    h = Harness()
    h.revision = None
    h.ready()
    assert h.service.run_if_due() == 0
    h.guard.assert_not_called()
    h.teams.assert_not_called()
    assert not h.calls


def test_requested_historical_season_waits_for_its_own_import():
    h=Harness(include_analysis=False)
    h.ready()
    h.service._completed=h.service._observed
    h.service._read_requests=lambda:[('serie-a-form',{'season':'2025-2026','role':None,'direction':None})]
    h.service._data_guard=lambda season:season!='2025-2026'
    assert h.service.run_if_due()==0
    assert not h.calls
    assert len(h.service._pending)==1
    h.service._data_guard=lambda season:True
    assert h.service.run_if_due()==1
    assert h.calls[0][1]['season']=='2025-2026'
