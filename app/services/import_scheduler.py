"""Local scheduler. Runs while FantAgent is up; never replays a backlog."""
import json
import logging
import os
import threading
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from sqlalchemy import text
from app.database.connection import engine
from app.services.import_automation_service import ImportAutomationService, ROME, validate_config

logger = logging.getLogger(__name__)


class ImportScheduler:
    def __init__(self):
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="import-scheduler", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)

    def seed_legacy(self):
        enabled = os.getenv("FANTACALCIO_AUTO_IMPORT", "true").lower() not in {"0", "false", "no"}
        season = os.getenv("FANTACALCIO_IMPORT_SEASON") or None
        with engine.begin() as c:
            c.execute(text("""INSERT INTO import_schedules(id,name,enabled,season,weekdays,times,config,system_key)
                VALUES(:id,'Fantacalcio.it settimanale',:enabled,:season,'[1]'::jsonb,'["07:00"]'::jsonb,
                CAST(:config AS JSONB),'fantacalcio_weekly') ON CONFLICT(system_key) DO NOTHING"""),
                {"id": uuid4().hex, "enabled": enabled, "season": season,
                 "config": json.dumps(validate_config({"sources": ["fantacalcio"]}))})

    def _loop(self):
        seeded = False
        while not self._stop.is_set():
            try:
                if not seeded:
                    self.seed_legacy()
                    seeded = True
                self.run_if_due()
            except Exception:
                logger.exception("Import scheduler tick failed")
            self._stop.wait(30)

    def run_if_due(self, now=None):
        now = now or datetime.now(timezone.utc)
        service = ImportAutomationService()
        # Same lock across web workers; the unique slot is a second durable guard.
        with engine.connect() as lock:
            acquired = lock.execute(text("SELECT pg_try_advisory_lock(90417243)")).scalar()
            lock.commit()
            if not acquired:
                return []
            launched = []
            try:
                for schedule in service.schedules():
                    if not schedule["enabled"]:
                        continue
                    # Five-minute grace, at most one execution per tick/program.
                    # A repeated DST wall-clock time has the same unique slot key.
                    for minutes in range(5):
                        due = (now - timedelta(minutes=minutes)).astimezone(ROME)
                        if due.weekday() in schedule["weekdays"] and due.strftime("%H:%M") in schedule["times"]:
                            result = service.launch(schedule["config"], schedule["season"],
                                                    schedule["id"], due.strftime("%Y-%m-%d %H:%M"))
                            if result:
                                launched.append(result)
                            break
                return launched
            finally:
                lock.rollback()
                lock.execute(text("SELECT pg_advisory_unlock(90417243)"))
                lock.commit()
