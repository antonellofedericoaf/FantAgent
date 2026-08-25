from app.services.prediction_evaluation_service import (
    PredictionEvaluationService,
)
from app.services.prediction_snapshot_service import (
    PredictionSnapshotService,
)
from app.services.data_freshness_service import (
    DataFreshnessService,
)


class PredictionCycleService:

    def __init__(
        self,
        snapshot_service=None,
        evaluation_service=None,
        freshness_service=None,
    ):
        self.snapshot_service = (
            snapshot_service
            or PredictionSnapshotService()
        )
        self.evaluation_service = (
            evaluation_service
            or PredictionEvaluationService()
        )
        self.freshness_service = (
            freshness_service
            or DataFreshnessService()
        )

    def run(
        self,
        team_name=None,
        season=None,
        within_hours=72,
        minimum_appearances=11,
        apply=False,
        require_fresh=True,
        max_age_days=7,
    ):
        ready_snapshots = self.snapshot_service.ready(
            team_name=team_name,
            season=season,
            within_hours=within_hours,
        )
        freshness = self.freshness_service.check(
            {
                row.get("team")
                for row in ready_snapshots
                if row.get("team")
            },
            max_age_days=max_age_days,
        )
        if apply and require_fresh and not freshness["fresh"]:
            teams = ", ".join(freshness["blocking_teams"])
            raise RuntimeError(
                "Dati non abbastanza aggiornati per: "
                f"{teams}. Esegui la raccolta oppure usa "
                "--allow-stale consapevolmente."
            )

        if apply:
            snapshots = (
                self.snapshot_service.generate_ready(
                    team_name=team_name,
                    season=season,
                    within_hours=within_hours,
                )
            )
            evaluations = (
                self.evaluation_service.evaluate_ready(
                    team_name=team_name,
                    season=season,
                    minimum_appearances=(
                        minimum_appearances
                    ),
                )
            )
        else:
            snapshots = ready_snapshots
            evaluations = self.evaluation_service.ready(
                team_name=team_name,
                season=season,
                minimum_appearances=minimum_appearances,
            )

        metrics = self.evaluation_service.dashboard(
            team_name=team_name,
            season=season,
        )
        return {
            "mode": "apply" if apply else "preview",
            "snapshots": snapshots,
            "evaluations": evaluations,
            "metrics": metrics["summary"],
            "freshness": freshness,
            "summary": self._summary(
                snapshots,
                evaluations,
                apply,
            ),
        }

    @staticmethod
    def _summary(snapshots, evaluations, apply):
        return {
            "snapshots_ready": sum(
                row["status"] == "ready"
                for row in snapshots
            ),
            "snapshots_created": sum(
                row["status"] == "created"
                for row in snapshots
            ),
            "snapshots_existing": sum(
                row["status"] == "already_exists"
                for row in snapshots
            ),
            "snapshot_failures": sum(
                row["status"] == "failed"
                for row in snapshots
            ),
            (
                "evaluations_saved"
                if apply
                else "evaluations_ready"
            ): len(evaluations),
        }
