"""Warm canonical football snapshots after committed imports become quiet.

Lifecycle wiring belongs to the application: instantiate, start(), then stop().
No route, user entitlement, remote collector, or ML model is imported at startup.

Environment:
    DERIVED_WARMUP_ENABLED: true by default.
    DERIVED_WARMUP_SEASON: optional YYYY-YYYY override of the current season.
    DERIVED_WARMUP_ANALYSIS: true by default; false skips per-team analysis.
"""
import json
import logging
import os
import threading
import time
from collections import deque
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

from app.core.data_sources import API_FOOTBALL_SOURCE
from app.normalization.season import football_season_date_range, football_season_from_date


logger = logging.getLogger(__name__)


class DerivedResultWarmupService:
    POLL_INTERVAL_SECONDS = 10
    QUIET_SECONDS = 60
    MAX_TEAMS = 20
    LOCK_KEY = 90417232

    def __init__(
        self, season=None, *, warm=None, version_reader=None, data_guard=None,
        team_provider=None, lock=None, monotonic=None, clock=None,
        include_analysis=None, poll_interval=10, quiet_seconds=60,
    ):
        if poll_interval <= 0 or quiet_seconds < 0:
            raise ValueError("Warmup intervals must be positive (quiet time may be zero).")
        self.season = season
        self._read_requests = self._requested_jobs if warm is None else (lambda: [])
        self._warm = warm or self._warm_job
        self._version_reader = version_reader or self._read_version
        self._data_guard = data_guard or self._has_api_data
        self._team_provider = team_provider or self._local_teams
        self._lock = lock or self._advisory_lock
        self._monotonic = monotonic or time.monotonic
        self._clock = clock or (lambda: datetime.now(ZoneInfo("Europe/Rome")))
        self._include_analysis = include_analysis
        self.poll_interval = poll_interval
        self.quiet_seconds = quiet_seconds
        self._stop = threading.Event()
        self._thread = None
        self._lifecycle_lock = threading.Lock()
        self._run_lock = threading.Lock()
        self._control_engine = None
        self._observed = None
        self._completed = None
        self._quiet_until = 0
        self._pending = deque()

    @staticmethod
    def _enabled(name):
        return os.getenv(name, "true").strip().lower() not in {"0", "false", "no", "off"}

    def start(self):
        """Start at most one daemon; an already stopping thread cannot be restarted."""
        with self._lifecycle_lock:
            if not self._enabled("DERIVED_WARMUP_ENABLED"):
                return False
            if self._thread and self._thread.is_alive():
                return False
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._loop, name="derived-result-warmup", daemon=True,
            )
            self._thread.start()
            return True

    def stop(self, timeout=2):
        """Wake promptly; an in-progress calculation finishes at its next job boundary."""
        with self._lifecycle_lock:
            self._stop.set()
            thread = self._thread
        if thread and thread is not threading.current_thread():
            thread.join(timeout=max(0, timeout))
        return thread is None or not thread.is_alive()

    def _loop(self):
        try:
            while not self._stop.is_set():
                try:
                    self.run_if_due()
                except Exception:
                    # A temporary DB failure must not kill the daemon or bypass the guard.
                    logger.exception("Derived result warmup poll failed")
                self._stop.wait(self.poll_interval)
        finally:
            if self._control_engine is not None:
                self._control_engine.dispose()

    def _season(self):
        season = self.season or os.getenv("DERIVED_WARMUP_SEASON")
        if season:
            football_season_date_range(season)
            return season.replace("/", "-")
        return football_season_from_date(self._clock().date())

    def _token(self):
        # Cache validity is daily in Rome, so a quiet new day also needs a warmup.
        return (self._version_reader(), self._season(), self._clock().date())

    def _observe(self, token):
        if token != self._observed:
            self._observed = token
            self._completed = None
            self._pending.clear()
            self._quiet_until = self._monotonic() + self.quiet_seconds
            return True
        return False

    def _jobs(self, season):
        jobs = [
            ("vt90-ratings", {"season": season}),
            ("statistics-defaults", {"season": season}),
            ("player-form-v2-sources", {"season": season, "role": None, "window": 3, "trend": None, "competitions": "all"}),
            ("serie-a-form", {"season": season, "role": None, "direction": None}),
            ("deals-v2", {"season": season}),
        ]
        jobs.extend(("player-form-v2-sources", {"season": season, "role": None, "window": n, "trend": None, "competitions": "all"})
                    for n in (5, 8, 10, 15, 30))
        jobs.extend(("player-form-v2-sources", {"season": season, "role": None, "window": 3, "trend": None, "competitions": scope})
                    for scope in ("official", "serie-a"))
        analysis = (self._enabled("DERIVED_WARMUP_ANALYSIS")
                    if self._include_analysis is None else self._include_analysis)
        if analysis:
            names = sorted({name for name in self._team_provider(season) if isinstance(name, str) and name})
            jobs.extend(("analysis", {"team": name, "season": season, "competition": None})
                        for name in names[:self.MAX_TEAMS])
        from app.services.fantacalcio_squad_service_v13 import FantacalcioStrategicSquadService
        jobs.append(("squad-pool", {"season": season, "model": FantacalcioStrategicSquadService.MODEL_VERSION}))
        return jobs

    def run_if_due(self):
        """Perform one bounded pass; injectable dependencies permit wholly offline tests."""
        if self._stop.is_set() or not self._run_lock.acquire(blocking=False):
            return 0
        try:
            token = self._token()
            self._observe(token)
            requested = self._read_requests()
            if requested and self._completed == token:
                self._completed = None
                self._pending.extend(requested)
            if token[0] is None or self._completed == token or self._monotonic() < self._quiet_until:
                return 0
            if not self._data_guard(token[1]):
                self._pending.clear()
                return 0
            # Never wait for another worker or occupy an application SQL pool slot for this lock.
            with self._lock() as acquired:
                if not acquired or self._stop.is_set():
                    return 0
                latest = self._token()
                if self._observe(latest) or latest != token:
                    return 0
                if not self._pending:
                    seen = set()
                    for job in requested + self._jobs(token[1]):
                        key = (job[0], json.dumps(job[1], sort_keys=True))
                        if key not in seen:
                            self._pending.append(job)
                            seen.add(key)
                completed = 0
                failures = []
                for _ in range(len(self._pending)):
                    if self._stop.is_set():
                        break
                    if self._observe(self._token()):
                        return completed
                    if not self._data_guard(token[1]):
                        self._pending.clear()
                        return completed
                    namespace, parameters = self._pending.popleft()
                    if parameters.get("season", token[1]) != token[1] and not self._data_guard(parameters["season"]):
                        failures.append((namespace, parameters))
                        continue
                    try:
                        self._warm(namespace, dict(parameters))
                        completed += 1
                    except Exception:
                        logger.exception("Derived warmup failed for %s", namespace)
                        failures.append((namespace, parameters))
                    # Includes the final job: imports during computation must restart the quiet period.
                    if self._observe(self._token()):
                        return completed
                self._pending.extend(failures)
                if not self._pending and not self._stop.is_set():
                    self._completed = token
                return completed
        finally:
            self._run_lock.release()

    def _control_connection(self):
        """Short, independent PostgreSQL connections; no application-pool checkout waits.

        Session-level advisory locks require a live session, but never a live
        transaction. NullPool also closes the physical session on unlock errors.
        """
        if self._control_engine is None:
            from sqlalchemy import create_engine
            from sqlalchemy.pool import NullPool
            from app.database.connection import engine

            self._control_engine = create_engine(
                engine.url, poolclass=NullPool, isolation_level="AUTOCOMMIT",
                connect_args={
                    "connect_timeout": 2,
                    "options": "-c statement_timeout=2000 -c lock_timeout=100",
                },
            )
        return self._control_engine.connect()

    def _read_version(self):
        from app.services.derived_result_service import DerivedResultService

        with self._control_connection() as connection:
            return DerivedResultService._version(connection)

    def _has_api_data(self, season):
        from sqlalchemy import text

        with self._control_connection() as connection:
            return bool(connection.execute(text("""
                SELECT EXISTS (
                    SELECT 1
                    FROM appearances a
                    JOIN matches m ON m.id = a.match_id
                    JOIN appearance_advanced_stats s ON s.appearance_id = a.id
                    WHERE a.source = :source AND s.source = :source
                      AND m.football_season = :season
                      AND m.competition_scope = 'club'
                ) AND NOT EXISTS (
                    SELECT 1 FROM api_football_bulk_runs b
                    WHERE b.status = 'running'
                      AND b.requested_seasons @> CAST(:requested_seasons AS JSONB)
                )
            """), {"source": API_FOOTBALL_SOURCE, "season": season,
                     "requested_seasons": json.dumps([season])}).scalar())

    def _local_teams(self, season):
        from app.collectors.api_football.team_resolver import ApiFootballTeamResolver
        return [team.name for team in ApiFootballTeamResolver().league("Serie A", season=season)]

    def _requested_jobs(self):
        from sqlalchemy import text
        from app.database.connection import engine
        from app.services.derived_result_service import DerivedResultService
        with engine.connect() as c:
            rows = c.execute(text("""SELECT cache_key,namespace,parameters FROM derived_snapshot_requests
                WHERE attempts<3 AND (last_attempt_at IS NULL OR last_attempt_at<NOW()-INTERVAL '1 minute')
                ORDER BY requested_at LIMIT 100""")).all()
        obsolete=[key for key,namespace,params in rows if key!=DerivedResultService.key(namespace,params)]
        if obsolete:
            with engine.begin() as c:
                c.execute(text("DELETE FROM derived_snapshot_requests WHERE cache_key=ANY(:keys)"),{"keys":obsolete})
        return [(namespace,params) for key,namespace,params in rows
                if namespace in DerivedResultService.CORE_NAMESPACES and key not in obsolete]

    @contextmanager
    def _advisory_lock(self):
        from sqlalchemy import text

        with self._control_connection() as connection:
            acquired = bool(connection.execute(
                text("SELECT pg_try_advisory_lock(:key)"), {"key": self.LOCK_KEY},
            ).scalar())
            connection.commit()
            try:
                yield acquired
            finally:
                if acquired:
                    try:
                        connection.execute(
                            text("SELECT pg_advisory_unlock(:key)"), {"key": self.LOCK_KEY},
                        )
                        connection.commit()
                    except Exception:
                        connection.invalidate()
                        raise

    @staticmethod
    def _warm_job(namespace, parameters):
        # These are exactly the canonical pre-entitlement computations in main.
        # Imports stay lazy: optional analysis/model dependencies cannot break startup.
        from app.services.derived_result_service import DerivedResultService

        if namespace == "statistics-defaults":
            from app.services.statistics_view_service import StatisticsViewService
            return StatisticsViewService.warm(parameters["season"])

        if namespace == "squad-pool":
            from app.services.fantacalcio_squad_service_v13 import FantacalcioStrategicSquadService
            return FantacalcioStrategicSquadService().pool(parameters["season"])

        def compute():
            if namespace == "vt90-ratings":
                from app.services.vt90_service import Vt90Service
                return Vt90Service().recompute(parameters["season"])
            if namespace == "player-form-v2-sources":
                from app.services.player_form_service import PlayerFormService
                from app.services.form_snapshot_service import FormSnapshotService
                return FormSnapshotService().build(season=parameters["season"], window=parameters["window"], competitions=parameters.get("competitions", "all"))
            if namespace == "serie-a-form":
                from app.services.serie_a_incremental_form_service import SerieAIncrementalFormService
                from app.services.form_snapshot_service import FormSnapshotService
                return FormSnapshotService().build(season=parameters["season"], mode="season")
            if namespace == "deals-v2":
                from app.services.fantacalcio_service import FantacalcioService
                return FantacalcioService().deals(parameters["season"], limit=1000000)
            if namespace == "analysis":
                from app.services.team_analysis_service import TeamAnalysisService
                return TeamAnalysisService().analyze(
                    team_name=parameters["team"], season=parameters["season"],
                    formation="auto", competition=parameters["competition"],
                )
            raise ValueError(f"Unsupported canonical warmup namespace: {namespace}")

        return DerivedResultService.get_or_compute(namespace, parameters, compute)
