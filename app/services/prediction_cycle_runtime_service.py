from datetime import datetime, timezone
import json
import os
from pathlib import Path
import uuid

from app.services.prediction_cycle_service import (
    PredictionCycleService,
)


class PredictionCycleRuntimeService:

    RUNTIME_DIR = Path("data/runtime")
    LOCK_PATH = RUNTIME_DIR / "prediction_cycle.lock"
    HISTORY_PATH = (
        RUNTIME_DIR / "prediction_cycle_history.jsonl"
    )

    def __init__(self, cycle_service=None):
        self.cycle_service = (
            cycle_service or PredictionCycleService()
        )

    def execute(self, **options):
        apply = options.get("apply", False)
        if not apply:
            return self.cycle_service.run(**options)

        execution_id = uuid.uuid4().hex
        started_at = datetime.now(timezone.utc)
        self._acquire(execution_id, started_at)
        try:
            result = self.cycle_service.run(**options)
            self._record(
                execution_id,
                started_at,
                status="completed",
                options=options,
                summary=result.get("summary"),
            )
            result["execution_id"] = execution_id
            return result
        except Exception as error:
            self._record(
                execution_id,
                started_at,
                status="failed",
                options=options,
                error=f"{type(error).__name__}: {error}",
            )
            raise
        finally:
            self._release(execution_id)

    def history(self, limit=20):
        if not self.HISTORY_PATH.exists():
            return []
        rows = []
        for line in self.HISTORY_PATH.read_text(
            encoding="utf-8"
        ).splitlines():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return rows[-limit:][::-1]

    def _acquire(self, execution_id, started_at):
        self.RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({
            "execution_id": execution_id,
            "pid": os.getpid(),
            "started_at": started_at.isoformat(),
        })
        try:
            descriptor = os.open(
                self.LOCK_PATH,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
            )
        except FileExistsError:
            if self._clear_stale_lock():
                return self._acquire(execution_id, started_at)
            raise RuntimeError(
                "Un altro prediction-cycle è già in esecuzione."
            )
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            file.write(payload)

    def _clear_stale_lock(self):
        try:
            payload = json.loads(
                self.LOCK_PATH.read_text(encoding="utf-8")
            )
            pid = int(payload["pid"])
            os.kill(pid, 0)
            return False
        except ProcessLookupError:
            self.LOCK_PATH.unlink(missing_ok=True)
            return True
        except (ValueError, KeyError, json.JSONDecodeError):
            self.LOCK_PATH.unlink(missing_ok=True)
            return True
        except PermissionError:
            return False

    def _release(self, execution_id):
        try:
            payload = json.loads(
                self.LOCK_PATH.read_text(encoding="utf-8")
            )
            if payload.get("execution_id") == execution_id:
                self.LOCK_PATH.unlink(missing_ok=True)
        except (FileNotFoundError, json.JSONDecodeError):
            pass

    def _record(
        self,
        execution_id,
        started_at,
        status,
        options,
        summary=None,
        error=None,
    ):
        finished_at = datetime.now(timezone.utc)
        row = {
            "execution_id": execution_id,
            "status": status,
            "started_at": started_at.isoformat(),
            "finished_at": finished_at.isoformat(),
            "duration_seconds": round(
                (finished_at - started_at).total_seconds(),
                3,
            ),
            "options": options,
            "summary": summary,
            "error": error,
        }
        self.RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
        with self.HISTORY_PATH.open(
            "a",
            encoding="utf-8",
        ) as file:
            file.write(json.dumps(row, default=str) + "\n")
