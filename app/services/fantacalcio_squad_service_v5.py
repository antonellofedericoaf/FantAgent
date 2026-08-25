from app.services.fantacalcio_squad_service_v4 import (
    FantacalcioStrategicSquadService as StrategicV4,
)


class FantacalcioStrategicSquadService(StrategicV4):
    MODEL_VERSION = "fantacalcio_squad_v3.2"

    @staticmethod
    def _external_metrics(player_ids, season):
        rows = StrategicV4._external_metrics(player_ids, season)
        for metrics in rows.values():
            if metrics.get("average_rating") is not None:
                metrics["average_rating"] = float(metrics["average_rating"])
        return rows
