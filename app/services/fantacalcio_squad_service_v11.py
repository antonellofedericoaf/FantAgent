from app.services.fantacalcio_squad_service_v10 import (
    FantacalcioStrategicSquadService as StrategicV10,
)


class FantacalcioStrategicSquadService(StrategicV10):
    MODEL_VERSION = "fantacalcio_squad_v3.8"

    def pool(self, season):
        rows = super().pool(season)
        player_ids = [row["player_id"] for row in rows if row.get("player_id")]
        seasons = self._historical_seasons(season, 2)
        internal = {
            value: self.fantacalcio._internal_metrics(player_ids, value)
            for value in seasons
        }
        external = {
            value: self._external_metrics(player_ids, value)
            for value in seasons
        }
        for row in rows:
            for history in row.get("season_history") or []:
                metrics = internal[history["season"]].get(row.get("player_id"), {})
                if int(metrics.get("appearances", 0) or 0) <= 0:
                    metrics = external[history["season"]].get(row.get("player_id"), {})
                history["average_rating"] = metrics.get("average_rating")
                history["goals"] = int(metrics.get("goals", 0) or 0)
                history["assists"] = int(metrics.get("assists", 0) or 0)
                history["minutes"] = int(metrics.get("minutes", 0) or 0)
        return rows
