from app.database.connection import SessionLocal
from app.database.models import (
    Appearance,
    Player,
    PredictionRun,
    StarterPrediction,
)


class PredictionEvaluationService:

    def evaluate(self, run_id):
        db = SessionLocal()
        try:
            run = (
                db.query(PredictionRun)
                .filter(PredictionRun.id == run_id)
                .first()
            )
            if run is None:
                raise ValueError(
                    f"Run non trovato: {run_id}"
                )
            if run.target_match_id is None:
                raise ValueError(
                    "Il run non ha una partita bersaglio."
                )

            predictions = (
                db.query(StarterPrediction, Player)
                .join(
                    Player,
                    Player.id
                    == StarterPrediction.player_id,
                )
                .filter(
                    StarterPrediction.prediction_run_id
                    == run.id
                )
                .all()
            )
            appearances = {
                appearance.player_id: appearance
                for appearance in (
                    db.query(Appearance)
                    .filter(
                        Appearance.match_id
                        == run.target_match_id
                    )
                    .all()
                )
            }
            details = []

            for prediction, player in predictions:
                appearance = appearances.get(player.id)
                if appearance is None:
                    continue

                actual = bool(
                    appearance.played
                    and appearance.starter
                )
                probability = prediction.probability / 100
                details.append({
                    "player": player.name,
                    "probability": prediction.probability,
                    "predicted_starter": probability >= 0.5,
                    "actual_starter": actual,
                    "squared_error": (
                        probability - int(actual)
                    ) ** 2,
                })

            evaluated = len(details)
            total = len(predictions)
            return {
                "run_id": run.id,
                "target_match_id": run.target_match_id,
                "model_version": run.model_version,
                **self._metrics(details, total),
                "details": details,
            }
        finally:
            db.close()

    @staticmethod
    def _metrics(details, total):
        evaluated = len(details)
        return {
            "predictions": total,
            "evaluated": evaluated,
            "coverage": round(
                evaluated / total * 100,
                1,
            ) if total else 0,
            "accuracy": round(
                sum(
                    row["predicted_starter"]
                    == row["actual_starter"]
                    for row in details
                ) / evaluated * 100,
                1,
            ) if evaluated else None,
            "brier_score": round(
                sum(
                    row["squared_error"]
                    for row in details
                ) / evaluated,
                4,
            ) if evaluated else None,
        }
