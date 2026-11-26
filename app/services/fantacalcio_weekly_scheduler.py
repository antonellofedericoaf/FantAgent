import logging
import os
import threading
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.database.connection import engine
from app.normalization.season import football_season_from_date
from app.services.fantacalcio_service import FantacalcioService
from app.services.response_cache import ResponseCache

logger = logging.getLogger(__name__)


class FantacalcioWeeklyScheduler:
    """Runs the weekly Fantacalcio snapshots once on Tuesday morning."""

    LOCK_KEY = 90417231

    def __init__(self, season=None):
        self.season = season
        self._thread = None
        self._stop = threading.Event()

    def start(self):
        enabled = os.getenv("FANTACALCIO_AUTO_IMPORT", "true").lower() not in {"0", "false", "no"}
        if not enabled or (self._thread and self._thread.is_alive()):
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="fantacalcio-weekly-import", daemon=True)
        self._thread.start()
        logger.info("Fantacalcio weekly scheduler enabled for Tuesday morning")

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _loop(self):
        while not self._stop.is_set():
            try:
                self.run_if_due()
            except Exception:
                logger.exception("Fantacalcio weekly import failed")
            self._stop.wait(300)

    def run_if_due(self, now=None):
        now = now or datetime.now(ZoneInfo("Europe/Rome"))
        now = now.astimezone(ZoneInfo("Europe/Rome"))
        season = self.season or os.getenv("FANTACALCIO_IMPORT_SEASON") or football_season_from_date(now.date())
        if now.weekday() != 1 or not (7 <= now.hour < 11):
            return False
        with engine.connect() as connection:
            locked = connection.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": self.LOCK_KEY}).scalar()
            connection.commit()
            if not locked:
                return False
            try:
                with engine.begin() as check_connection:
                    complete = check_connection.execute(text("""
                        SELECT DISTINCT data_type
                        FROM fantacalcio_import_runs
                        WHERE season = :season AND data_type IN ('quotations', 'statistics')
                          AND captured_at::date = :import_date
                    """), {"season": season, "import_date": now.date()}).scalars().all()
                if {"quotations", "statistics"}.issubset(complete):
                    return False
                service = FantacalcioService()
                errors = []
                for data_type in ("quotations", "statistics"):
                    if data_type in complete:
                        continue
                    try:
                        getattr(service, "import_" + data_type)(season)
                        ResponseCache.clear_prefix("fantacalcio:")
                        ResponseCache.clear_prefix("player-form:")
                        ResponseCache.clear_prefix("serie-a-form:")
                    except Exception as error:
                        errors.append(error)
                        logger.exception("Fantacalcio %s import failed for %s", data_type, season)
                if errors:
                    raise RuntimeError("Weekly imports incomplete; retry in five minutes") from errors[0]
                logger.info("Fantacalcio weekly import completed for %s", season)
                return True
            finally:
                connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": self.LOCK_KEY})
                connection.commit()
