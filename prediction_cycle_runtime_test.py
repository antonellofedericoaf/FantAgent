from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from app.services.prediction_cycle_runtime_service import (
    PredictionCycleRuntimeService,
)


class Cycle:
    def run(self, **options):
        return {
            "mode": "apply",
            "summary": {"snapshots_created": 1},
        }


with TemporaryDirectory() as directory:
    service = PredictionCycleRuntimeService(Cycle())
    service.RUNTIME_DIR = Path(directory)
    service.LOCK_PATH = service.RUNTIME_DIR / "cycle.lock"
    service.HISTORY_PATH = service.RUNTIME_DIR / "history.jsonl"

    result = service.execute(
        season="2026-2027",
        apply=True,
    )
    assert result["execution_id"]
    assert not service.LOCK_PATH.exists()
    history = service.history()
    assert len(history) == 1
    assert history[0]["status"] == "completed"
    assert history[0]["summary"]["snapshots_created"] == 1

    service._acquire("first", datetime.now(timezone.utc))
    try:
        service._acquire(
            "second",
            datetime.now(timezone.utc),
        )
    except RuntimeError:
        pass
    else:
        raise AssertionError("Lock concorrente accettato")
    finally:
        service._release("first")

print("[OK] prediction cycle runtime")
