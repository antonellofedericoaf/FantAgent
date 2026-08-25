from app.services.prediction_cycle_service import (
    PredictionCycleService,
)


class Snapshots:
    def ready(self, **kwargs):
        return [
            {"status": "ready"},
            {"status": "already_exists"},
        ]

    def generate_ready(self, **kwargs):
        return [
            {"status": "created"},
            {"status": "already_exists"},
            {"status": "failed"},
        ]


class Evaluations:
    def ready(self, **kwargs):
        return [{"run_id": 1}]

    def evaluate_ready(self, **kwargs):
        return [{"run_id": 1}, {"run_id": 2}]

    def dashboard(self, **kwargs):
        return {
            "summary": {
                "runs": 2,
                "predictions": 40,
                "evaluated": 20,
                "coverage": 50.0,
                "accuracy": 75.0,
                "brier_score": 0.2,
            }
        }


class Freshness:
    def __init__(self, fresh=True):
        self.fresh = fresh

    def check(self, team_names, max_age_days=7):
        return {
            "fresh": self.fresh,
            "blocking_teams": (
                [] if self.fresh else ["Napoli"]
            ),
            "teams": [],
            "checked_at": "2026-07-29T10:00:00",
            "max_age_days": max_age_days,
        }


service = PredictionCycleService(
    snapshot_service=Snapshots(),
    evaluation_service=Evaluations(),
    freshness_service=Freshness(),
)
preview = service.run(season="2026-2027")
assert preview["mode"] == "preview"
assert preview["summary"] == {
    "snapshots_ready": 1,
    "snapshots_created": 0,
    "snapshots_existing": 1,
    "snapshot_failures": 0,
    "evaluations_ready": 1,
}

applied = service.run(season="2026-2027", apply=True)
assert applied["mode"] == "apply"
assert applied["summary"]["snapshots_created"] == 1
assert applied["summary"]["snapshot_failures"] == 1
assert applied["summary"]["evaluations_saved"] == 2

blocked = PredictionCycleService(
    snapshot_service=Snapshots(),
    evaluation_service=Evaluations(),
    freshness_service=Freshness(fresh=False),
)
try:
    blocked.run(apply=True)
    raise AssertionError("Il ciclo doveva essere bloccato")
except RuntimeError as error:
    assert "Napoli" in str(error)

allowed = blocked.run(apply=True, require_fresh=False)
assert allowed["mode"] == "apply"

print("[OK] prediction cycle")
