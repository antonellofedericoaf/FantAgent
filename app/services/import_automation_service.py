"""Persistent import programs, bounded configuration and process history."""
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import text
from app.database.connection import engine
from app.normalization.season import football_season_from_date, football_season_date_range

ROME = ZoneInfo("Europe/Rome")
SOURCES = {"api_football": "API-Football", "sofascore": "SofaScore", "diretta": "Diretta",
           "fantacalcio": "Fantacalcio.it", "probable_lineups": "Probabili formazioni"}
START_LOCK = 90417242
RUN_LOCK = 90417241


def validate_config(value):
    sources = value.get("sources", ["api_football", "sofascore", "diretta", "fantacalcio", "probable_lineups"])
    if not isinstance(sources, list) or not sources or any(s not in SOURCES for s in sources):
        raise ValueError("Seleziona almeno una fonte valida.")
    result = {"sources": list(dict.fromkeys(sources))}
    for name, default, lower, upper in (("days", 7, 1, 30), ("event_limit", 3, 1, 10),
                                       ("max_requests", 7500, 10, 7500), ("delay", 2, 1, 30),
                                       ("team_delay", 3, 1, 60), ("team_limit", None, 1, 20),
                                       ("player_limit", None, 1, 100)):
        item = value.get(name, default)
        if item is None and default is None:
            result[name] = None
        elif isinstance(item, bool) or not isinstance(item, int) or not lower <= item <= upper:
            raise ValueError(f"{name}: scegli un intero tra {lower} e {upper}.")
        else:
            result[name] = item
    # Legacy schedules may contain 120/300: the shared daily guard replaces that per-run ceiling.
    result["max_requests"]=7500
    include_cups = value.get("include_cups", True)
    if not isinstance(include_cups, bool):
        raise ValueError("Opzione coppe non valida.")
    result["include_cups"] = include_cups
    for name in ("diretta_history_repair", "diretta_force_ratings"):
        item=value.get(name,False)
        if not isinstance(item,bool):
            raise ValueError("Opzione recupero Diretta non valida.")
        result[name]=item
    return result


def next_slot(schedule, after=None):
    now = after or datetime.now(timezone.utc)
    local = now.astimezone(ROME)
    for offset in range(9):
        day = local.date() + timedelta(days=offset)
        if day.weekday() not in schedule["weekdays"]:
            continue
        for value in sorted(schedule["times"]):
            hour, minute = map(int, value.split(":"))
            candidate = datetime(day.year, day.month, day.day, hour, minute, tzinfo=ROME)
            utc = candidate.astimezone(timezone.utc)
            if utc.astimezone(ROME).replace(tzinfo=None) != candidate.replace(tzinfo=None):
                continue
            if utc > now:
                return utc
    return None


class ImportAutomationService:
    def schedules(self):
        with engine.connect() as c:
            rows = [dict(r) for r in c.execute(text(
                "SELECT * FROM import_schedules WHERE deleted_at IS NULL ORDER BY created_at")).mappings()]
        for row in rows:
            row["next_run_at"] = next_slot(row) if row["enabled"] else None
        return rows

    def save_schedule(self, value, schedule_id=None):
        name = str(value.get("name", "")).strip()
        days, times = value.get("weekdays"), value.get("times")
        if not name or len(name) > 100:
            raise ValueError("Indica un nome entro 100 caratteri.")
        if not isinstance(days, list) or not days or any(type(d) is not int or d not in range(7) for d in days):
            raise ValueError("Seleziona almeno un giorno.")
        if not isinstance(times, list) or not 1 <= len(times) <= 12 or any(
                not isinstance(t, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", t) for t in times):
            raise ValueError("Indica da 1 a 12 orari nel formato HH:MM.")
        season = value.get("season") or None
        if season:
            football_season_date_range(season)
        enabled = value.get("enabled", False)
        if not isinstance(enabled, bool):
            raise ValueError("Stato del programma non valido.")
        config = validate_config(value.get("config") or {})
        params = {"id": schedule_id or uuid4().hex, "name": name, "enabled": enabled, "season": season,
                  "days": json.dumps(sorted(set(days))), "times": json.dumps(sorted(set(times))),
                  "config": json.dumps(config)}
        with engine.begin() as c:
            if schedule_id:
                found = c.execute(text("""UPDATE import_schedules SET name=:name,enabled=:enabled,season=:season,
                    weekdays=CAST(:days AS JSONB),times=CAST(:times AS JSONB),config=CAST(:config AS JSONB),updated_at=NOW()
                    WHERE id=:id AND deleted_at IS NULL RETURNING id"""), params).scalar()
                if not found:
                    raise ValueError("Programma non trovato.")
            else:
                c.execute(text("""INSERT INTO import_schedules(id,name,enabled,season,weekdays,times,config)
                    VALUES(:id,:name,:enabled,:season,CAST(:days AS JSONB),CAST(:times AS JSONB),CAST(:config AS JSONB))"""), params)
        return next(r for r in self.schedules() if r["id"] == params["id"])

    def delete_schedule(self, schedule_id):
        with engine.begin() as c:
            c.execute(text("UPDATE import_schedules SET enabled=FALSE,deleted_at=NOW() WHERE id=:id"), {"id": schedule_id})

    def history(self, season=None):
        self.reconcile()
        with engine.connect() as c:
            return [dict(r) for r in c.execute(text("""SELECT r.*,s.name AS schedule_name FROM import_workflow_runs r
                LEFT JOIN import_schedules s ON s.id=r.schedule_id
                WHERE (:season IS NULL OR r.season=:season) ORDER BY r.started_at DESC LIMIT 60"""),
                {"season": season}).mappings()]

    def update(self, run_id, **values):
        allowed = {"status", "stages", "pid", "finished_at", "message"}
        if not values or not set(values).issubset(allowed):
            raise ValueError("Aggiornamento import non valido.")
        setters = [k + ("=CAST(:" + k + " AS JSONB)" if k == "stages" else "=:" + k) for k in values]
        if "stages" in values:
            values["stages"] = json.dumps(values["stages"], default=str)
        with engine.begin() as c:
            c.execute(text("UPDATE import_workflow_runs SET " + ",".join(setters) + " WHERE id=:id"), {"id": run_id, **values})

    def reconcile(self):
        with engine.connect() as c:
            rows = c.execute(text("SELECT id,pid,started_at FROM import_workflow_runs WHERE status IN ('queued','running')")).mappings().all()
        now = datetime.now(timezone.utc)
        for row in rows:
            if (now - row["started_at"]).total_seconds() < 120:
                continue
            try:
                command = Path(f"/proc/{row['pid']}/cmdline").read_bytes().decode()
                alive = "app.web.import_workflow" in command and row["id"] in command
            except (OSError, TypeError):
                alive = False
            if not alive:
                self.update(row["id"], status="interrupted", finished_at=now,
                            message="Processo interrotto; i dati già salvati sono conservati.")

    def launch(self, config, season=None, schedule_id=None, slot_key=None):
        from app.services.web_job_service import WebJobService
        config = validate_config(config)
        season = season or football_season_from_date(datetime.now(ROME).date())
        football_season_date_range(season)
        self.reconcile()
        run_id = uuid4().hex
        with engine.begin() as c:
            c.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": START_LOCK})
            if schedule_id is not None:
                schedule = c.execute(text("SELECT config,season FROM import_schedules WHERE id=:id AND enabled=TRUE AND deleted_at IS NULL FOR UPDATE"),
                                     {"id":schedule_id}).mappings().first()
                if not schedule:
                    return None
                config = validate_config(schedule["config"])
                season = schedule["season"] or football_season_from_date(datetime.now(ROME).date())
            busy = c.execute(text("SELECT EXISTS(SELECT 1 FROM import_workflow_runs WHERE status IN ('queued','running'))")).scalar()
            busy = busy or bool(WebJobService._import_processes())
            if busy and schedule_id is None:
                raise ValueError("È già attiva un'importazione. Attendi o interrompila prima di avviarne un'altra.")
            status = "skipped" if busy else "queued"
            inserted = c.execute(text("""INSERT INTO import_workflow_runs(id,schedule_id,slot_key,season,config,status,message,finished_at)
                VALUES(:id,:schedule,:slot,:season,CAST(:config AS JSONB),:status,:message,
                CASE WHEN :status='skipped' THEN NOW() ELSE NULL END)
                ON CONFLICT(schedule_id,slot_key) DO NOTHING RETURNING id"""),
                {"id": run_id, "schedule": schedule_id, "slot": slot_key, "season": season,
                 "config": json.dumps(config), "status": status,
                 "message": "Orario saltato: importazione già attiva." if busy else None}).scalar()
        if not inserted:
            return None
        if busy:
            return {"id": run_id, "status": status}
        log_dir = Path("data/web_jobs")
        log_dir.mkdir(parents=True, exist_ok=True)
        try:
            with (log_dir / (run_id + ".log")).open("w", encoding="utf-8") as log:
                process = subprocess.Popen([sys.executable, "-m", "app.web.import_workflow", "--run-id", run_id],
                                           stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            self.update(run_id, pid=process.pid)
        except Exception:
            self.update(run_id, status="failed", message="Avvio del processo non riuscito.", finished_at=datetime.now(timezone.utc))
            raise
        return {"id": run_id, "status": "queued"}

    def detail(self, run_id):
        self.reconcile()
        with engine.connect() as c:
            found = c.execute(text("SELECT * FROM import_workflow_runs WHERE id=:id"),{"id":run_id}).mappings().first()
        row = dict(found) if found else None
        if row is None:
            raise ValueError("Importazione non trovata.")
        try:
            with Path("data/web_jobs", run_id + ".log").open("rb") as log:
                log.seek(0, 2)
                size = log.tell()
                log.seek(max(0, size - 60000))
                row["log"] = log.read().decode("utf-8", errors="replace")
        except OSError:
            row["log"] = ""
        return row

    def cancel(self, run_id):
        import signal
        row = self.detail(run_id)
        if row["status"] in {"queued", "running"}:
            try:
                command = Path(f"/proc/{row['pid']}/cmdline").read_bytes().decode()
                if run_id in command and "app.web.import_workflow" in command:
                    os.killpg(row["pid"], signal.SIGTERM)
            except (ProcessLookupError, FileNotFoundError):
                pass
            self.update(run_id, status="cancelled", finished_at=datetime.now(timezone.utc), message="Interrotto dall'amministratore.")
        return {"id": run_id, "status": "cancelled"}

    def execute(self, run_id):
        from app.services.import_workflow_executor import execute_workflow
        return execute_workflow(self, run_id)

    def source_activity(self):
        records = []
        with engine.connect() as c:
            for row in c.execute(text("""SELECT DISTINCT ON (season) season,status,finished_at,started_at
                    FROM vt90_review_import_runs ORDER BY season,started_at DESC""")).mappings():
                records.append({"source":"sofascore","season":row["season"],"status":row["status"],
                                "updated_at":row["finished_at"] or row["started_at"]})
            for row in c.execute(text("""SELECT season,MAX(captured_at) AS stamp,COUNT(DISTINCT data_type) AS types
                    FROM fantacalcio_import_runs WHERE row_count>0 GROUP BY season""")).mappings():
                records.append({"source":"fantacalcio","season":row["season"],"status":"completed" if row["types"]==2 else "partial",
                                "updated_at":row["stamp"]})
            for row in c.execute(text("""SELECT requested_seasons,status,updated_at FROM api_football_bulk_runs
                    ORDER BY updated_at DESC LIMIT 10""")).mappings():
                for season in row["requested_seasons"]:
                    if not any(r["source"]=="api_football" and r["season"]==season for r in records):
                        records.append({"source":"api_football","season":season,"status":row["status"],"updated_at":row["updated_at"]})
        from app.services.probable_lineup_consensus_service import ProbableLineupConsensusService
        probable = ProbableLineupConsensusService().get_cached()
        if probable.get("generated_at"):
            seasons = {r.get("season") for r in probable.get("fixtures",[]) if r.get("season")}
            for season in seasons:
                records.append({"source":"probable_lineups","season":season,
                                "status":"partial" if probable.get("stale") else "completed" if probable.get("status")=="ok" else "partial",
                                "updated_at":probable["generated_at"]})
        return records
