from app.database.connection import SessionLocal
from app.database.repositories import (
    StarterPredictionRepository,
)


class PredictionHistoryService:

    def find(
        self,
        team_name,
        player_name=None,
        season=None,
        limit=100,
    ):
        db = SessionLocal()
        try:
            records = StarterPredictionRepository(db).find(
                team_name=team_name,
                player_name=player_name,
                season=season,
                limit=limit,
            )
            return [
                {
                    "player": player.name,
                    "run_id": prediction.prediction_run_id,
                    "season": prediction.season,
                    "probability": prediction.probability,
                    "base_probability": (
                        prediction.base_probability
                    ),
                    "confidence": prediction.confidence,
                    "sample_size": prediction.sample_size,
                    "status": (
                        prediction.availability_status
                    ),
                    "model_version": (
                        prediction.model_version
                    ),
                    "generated_at": (
                        prediction.generated_at
                    ),
                }
                for player, prediction in records
            ]
        finally:
            db.close()
