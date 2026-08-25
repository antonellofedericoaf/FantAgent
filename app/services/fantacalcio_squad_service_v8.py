from app.services.fantacalcio_squad_service_v7 import (
    FantacalcioStrategicSquadService as StrategicV7,
)


class FantacalcioStrategicSquadService(StrategicV7):
    MODEL_VERSION = "fantacalcio_squad_v3.5"

    def pool(self, season):
        rows = super().pool(season)
        return sorted(
            rows,
            key=lambda row: (
                row["classic_role"],
                -row["quality_score"],
                row["classic_current"],
            ),
        )
