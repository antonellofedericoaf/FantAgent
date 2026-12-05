
"""Local maintenance for kickoff snapshots and postponed-match office votes."""
import logging
import threading
from fastapi import HTTPException
from app.services.managed_league_common import engine,rows,run
from app.services.managed_league_lineups import freeze_due
from app.services.managed_league_results import calculate

logger=logging.getLogger(__name__)

class ManagedLeagueMaintenance:
    def __init__(self):
        self.stopped=threading.Event()
        self.thread=None

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self.stopped.clear()
        self.thread=threading.Thread(target=self._loop,name="managed-leagues",daemon=True)
        self.thread.start()

    def stop(self):
        self.stopped.set()
        if self.thread:
            self.thread.join(timeout=2)

    @staticmethod
    def tick():
        from app.services.league_listone_windows import market_window
        try:
            with engine.begin() as c:
                seasons=rows(c,"SELECT DISTINCT season FROM league_seasons WHERE status='ACTIVE' AND settings->>'roster_mode'='listone'")
                for item in seasons:
                    market_window(c,item["season"])
        except Exception:
            logger.exception("Listone window observation failed")
        with engine.connect() as c:
            due=rows(c,"""SELECT DISTINCT s.id,s.league_id,l.admin_user_id FROM league_seasons s
                JOIN leagues l ON l.id=s.league_id JOIN league_competitions cp ON cp.season_id=s.id
                JOIN league_rounds r ON r.competition_id=cp.id WHERE s.status='ACTIVE' AND r.deadline<=now()
                AND (r.locked_at IS NULL OR (r.calculated_at IS NULL AND (r.rules->>'auto_calculate')::boolean))
                ORDER BY s.id""")
        for item in due:
            try:
                with engine.begin() as c:
                    # Multiple web workers must not perform the same sweep at once.
                    locked=run(c,"SELECT pg_try_advisory_xact_lock(hashtextextended(:k,0))",k="managed-league:"+item["id"]).scalar()
                    if not locked:
                        continue
                    freeze_due(c,item["id"])
                    pending=rows(c,"""SELECT r.id FROM league_rounds r JOIN league_competitions cp ON cp.id=r.competition_id
                        WHERE cp.season_id=:s AND r.deadline<=now() AND r.calculated_at IS NULL
                        AND (r.rules->>'auto_calculate')::boolean ORDER BY r.deadline""",s=item["id"])
                for r in pending:
                    try:
                        with engine.begin() as c:
                            calculate(c,item["league_id"],item["id"],r["id"],{"id":item["admin_user_id"],"role":"system","status":"active"})
                    except HTTPException as error:
                        if error.status_code!=409:
                            logger.warning("League calculation deferred (%s)",error.status_code)
            except Exception:
                logger.exception("League maintenance failed")

    def _loop(self):
        while not self.stopped.wait(30):
            self.tick()
