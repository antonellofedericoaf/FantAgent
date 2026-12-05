"""Execute selected sources serially; persist each result and retain partial success."""
import json
import signal
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from sqlalchemy import text
from app.database.connection import engine
from app.services.import_automation_service import RUN_LOCK, SOURCES
from app.services.response_cache import ResponseCache


def execute_workflow(service, run_id):
    with engine.connect() as lock:
        acquired = lock.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": RUN_LOCK}).scalar()
        lock.commit()
        if not acquired:
            service.update(run_id, status="skipped", message="Un altro aggiornamento è in corso.", finished_at=datetime.now(timezone.utc))
            return 1
        try:
            with engine.connect() as c:
                row = c.execute(text("SELECT * FROM import_workflow_runs WHERE id=:id"), {"id": run_id}).mappings().one()
            if row["status"] != "queued":
                return 1
            config, season, stages = row["config"], row["season"], []
            service.update(run_id, status="running")
            def interrupted(signum, frame):
                raise KeyboardInterrupt()
            signal.signal(signal.SIGTERM, interrupted)
            try:
                order = [*SOURCES]
                if any(key in config["sources"] for key in ("api_football","sofascore","diretta","fantacalcio")):
                    order.append("vt90")
                labels = {**SOURCES,"vt90":"Ricalcolo VT90 e aggiornamento viste"}
                for key in order:
                    if key!="vt90" and key not in config["sources"]:
                        continue
                    stage = {"source": key, "label": labels[key], "status": "running",
                             "started_at": datetime.now(timezone.utc).isoformat()}
                    stages.append(stage)
                    service.update(run_id, stages=stages)
                    print("\n=== " + labels[key] + " ===", flush=True)
                    try:
                        result = run_stage(key, config, season)
                        stage.update(status=result.get("status", "completed"), result=result)
                        if stage["status"] == "ok":
                            stage["status"] = "completed"
                    except Exception as error:
                        # Provider exception messages can contain request URLs; keep only the type.
                        stage.update(status="failed", message=type(error).__name__)
                        print(labels[key] + ": fase non riuscita (" + type(error).__name__ + ").", flush=True)
                    stage["finished_at"] = datetime.now(timezone.utc).isoformat()
                    service.update(run_id, stages=stages)
            except KeyboardInterrupt:
                if stages and stages[-1]["status"] == "running":
                    stages[-1]["status"] = "interrupted"
                service.update(run_id, status="cancelled", stages=stages, finished_at=datetime.now(timezone.utc))
                return 130
            good = sum(s["status"] in {"completed", "skipped", "disabled"} for s in stages)
            status = "completed" if good == len(stages) else "partial" if good else "failed"
            ResponseCache.clear_prefix("fantacalcio:")
            ResponseCache.clear_prefix("player-form:")
            ResponseCache.clear_prefix("serie-a-form:")
            ResponseCache.clear_prefix("stats-view:")
            ResponseCache.clear_prefix("fixture-identities:")
            ResponseCache.clear_prefix("vt90:")
            service.update(run_id, status=status, stages=stages, finished_at=datetime.now(timezone.utc))
            print("\nAggiornamento " + status + ": " + str(good) + "/" + str(len(stages)) + " fasi concluse.", flush=True)
            return 0 if status == "completed" else 1
        finally:
            lock.rollback()
            lock.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": RUN_LOCK})
            lock.commit()


def run_stage(key, config, season):
    if key == "vt90":
        from app.services.vt90_service import Vt90Service
        result = Vt90Service().recompute(season)
        return {"status":"completed","result":result}
    if key == "api_football":
        from app.collectors.api_football.client import ApiFootballClient
        from app.services.api_football_recent_service import ApiFootballRecentService
        client = ApiFootballClient(max_requests=config["max_requests"], minimum_interval=.5)
        service = ApiFootballRecentService(client=client, days=config["days"], event_limit=config["event_limit"],
                                          team_limit=config["team_limit"], include_cups=config["include_cups"])
        result = service.run([season])
        return {k: v for k, v in result.items() if k != "inventory"}
    if key == "sofascore":
        from app.services.vt90_draft_import_service import Vt90DraftImportService
        since = (datetime.now(timezone.utc) - timedelta(days=config["days"])).date()
        return Vt90DraftImportService().run(season, since=since, max_matches=config["event_limit"] * 10)
    if key == "diretta":
        command = [sys.executable, "fantagent.py", "collect-league", "Serie A", "--full", "--incremental",
                   "--season", season, "--delay", str(config["delay"]), "--team-delay", str(config["team_delay"])]
        for name in ("team_limit", "player_limit"):
            if config[name]:
                command += ["--" + name.replace("_", "-"), str(config[name])]
        result = subprocess.run(command, timeout=4 * 3600, check=False)
        return {"status": "completed" if result.returncode == 0 else "failed", "returncode": result.returncode}
    if key == "fantacalcio":
        from app.services.fantacalcio_service import FantacalcioService
        service = FantacalcioService()
        results = []
        for kind in ("quotations", "statistics"):
            try:
                getattr(service, "import_" + kind)(season)
                results.append({"kind": kind, "status": "completed"})
            except Exception as error:
                results.append({"kind": kind, "status": "failed", "message": type(error).__name__})
        return {"status": "completed" if all(r["status"] == "completed" for r in results) else "partial", "imports": results}
    if key == "probable_lineups":
        from app.normalization.season import football_season_from_date
        from app.services.import_automation_service import ROME
        if season != football_season_from_date(datetime.now(ROME).date()):
            return {"status":"skipped","message":"Le probabili riguardano la stagione corrente."}
        from app.services.probable_lineup_consensus_service import ProbableLineupConsensusService
        result = ProbableLineupConsensusService().refresh()
        return {"status": "completed" if result.get("status") == "ok" and not result.get("stale") else "partial",
                "fixtures": len(result.get("fixtures", [])), "sources": result.get("sources", []),
                "message": result.get("message") or result.get("warning")}
    raise ValueError("Fonte non valida.")
