from collections import defaultdict

from sqlalchemy import text

from app.database.connection import SessionLocal
from app.services.fantacalcio_squad_service import FantacalcioSquadService
from app.services.fantacalcio_squad_service_v2 import (
    FantacalcioStrategicSquadService as StrategicV2,
)


class FantacalcioStrategicSquadService(StrategicV2):
    """Modello strategico con massimo tre stagioni e pesi progressivi."""

    MODEL_VERSION = "fantacalcio_squad_v3.0"
    MAX_CURRENT_WEIGHT = 0.50
    HISTORY_RECENCY = (2.0, 1.0)

    def pool(self, season):
        # Salta il blend fisso v2, mantenendo il punteggio corrente v1.
        rows = FantacalcioSquadService.pool(self, season)
        player_ids = [row["player_id"] for row in rows if row.get("player_id")]
        historical_seasons = self._historical_seasons(season, 2)
        internal = {
            value: self.fantacalcio._internal_metrics(player_ids, value)
            for value in historical_seasons
        }
        external = {
            value: self._external_metrics(player_ids, value)
            for value in historical_seasons
        }
        weighting = self._season_weighting(season, historical_seasons)
        self.CURRENT_SEASON_WEIGHT = weighting["current_weight"]
        self.PREVIOUS_SEASON_WEIGHT = weighting["historical_weight"]
        self._last_weighting = weighting

        enriched = []
        for row in rows:
            histories = []
            for index, value in enumerate(historical_seasons):
                metrics = internal[value].get(row.get("player_id"), {})
                source = "internal"
                if int(metrics.get("appearances", 0) or 0) <= 0:
                    metrics = external[value].get(row.get("player_id"), {})
                    source = "altri" if metrics else None
                if not metrics or int(metrics.get("appearances", 0) or 0) <= 0:
                    continue
                histories.append({
                    "season": value,
                    "score": self._previous_score(metrics),
                    "appearances": int(metrics.get("appearances", 0) or 0),
                    "source": source,
                    "recency": self.HISTORY_RECENCY[index],
                    "teams": metrics.get("teams", []),
                })

            current_score = row["quality_score"]
            if histories:
                recency_total = sum(item["recency"] for item in histories)
                historical_score = sum(
                    item["score"] * item["recency"] / recency_total
                    for item in histories
                )
                blended = round(
                    current_score * weighting["current_weight"]
                    + historical_score * weighting["historical_weight"],
                    1,
                )
                for item in histories:
                    item["model_weight"] = round(
                        weighting["historical_weight"]
                        * item["recency"] / recency_total,
                        4,
                    )
            else:
                historical_score = None
                blended = current_score

            enriched.append({
                **row,
                "quality_score": blended,
                "current_season_score": current_score,
                "historical_score": (
                    round(historical_score, 1)
                    if historical_score is not None else None
                ),
                "season_history": histories,
                "season_weighting": weighting,
                # Compatibilità con la UI già esistente.
                "previous_season": historical_seasons[0],
                "previous_season_score": (
                    histories[0]["score"] if histories else 0.0
                ),
                "previous_season_appearances": (
                    histories[0]["appearances"] if histories else 0
                ),
                "components": {
                    **row["components"],
                    "history": round(historical_score or 0, 1),
                },
            })
        return enriched

    def optimize(self, season, budget):
        result = super().optimize(season, budget)
        result["season_weighting"] = self._last_weighting
        return result

    def evaluate(self, season, external_player_ids, budget=None):
        result = super().evaluate(season, external_player_ids, budget)
        result["season_weighting"] = self._last_weighting
        return result

    def _season_weighting(self, current, historical):
        current_matches = self._match_count(current)
        previous_matches = self._match_count(historical[0]) if historical else 0
        progress = (
            current_matches / previous_matches if previous_matches > 0 else 1.0
        )
        current_weight = round(min(self.MAX_CURRENT_WEIGHT, progress), 4)
        return {
            "method": "partite_correnti_diviso_partite_stagione_precedente",
            "current_season": current,
            "historical_seasons": historical,
            "max_seasons": 3,
            "current_matches": current_matches,
            "previous_matches": previous_matches,
            "progress": round(progress, 4),
            "current_weight": current_weight,
            "historical_weight": round(1.0 - current_weight, 4),
            "current_weight_cap": self.MAX_CURRENT_WEIGHT,
        }

    @staticmethod
    def _match_count(season):
        db = SessionLocal()
        try:
            return int(db.execute(text("""
                SELECT COUNT(DISTINCT id)
                FROM matches
                WHERE football_season = :season
                  AND home_score IS NOT NULL
                  AND away_score IS NOT NULL
            """), {"season": season}).scalar() or 0)
        finally:
            db.close()

    @staticmethod
    def _external_metrics(player_ids, season):
        if not player_ids:
            return {}
        db = SessionLocal()
        try:
            rows = db.execute(text("""
                SELECT player_id,
                       SUM(appearances)::int AS appearances,
                       SUM(starts)::int AS starts,
                       SUM(minutes)::int AS minutes,
                       SUM(goals)::int AS goals,
                       SUM(assists)::int AS assists,
                       CASE WHEN SUM(appearances) > 0 THEN
                           SUM(COALESCE(average_rating, 0) * appearances)
                           / SUM(appearances)
                       END AS average_rating,
                       ARRAY_AGG(DISTINCT team_name) AS teams
                FROM player_external_season_stats
                WHERE season = :season
                  AND player_id = ANY(:player_ids)
                  AND verification_status = 'verified'
                  AND source = 'api_football'
                GROUP BY player_id
            """), {"season": season, "player_ids": player_ids}).mappings().all()
            result = {}
            for row in rows:
                value = dict(row)
                appearances = int(value.get("appearances", 0) or 0)
                starts = int(value.get("starts", 0) or 0)
                minutes = int(value.get("minutes", 0) or 0)
                value["recent_starter_rate"] = (
                    starts / appearances
                    if starts > 0 and appearances > 0
                    else min(1.0, minutes / max(appearances * 90, 1))
                )
                result[value["player_id"]] = value
            return result
        finally:
            db.close()

    @staticmethod
    def _historical_seasons(season, count):
        start = int(str(season).split("-")[0])
        return [f"{start - offset}-{start - offset + 1}" for offset in range(1, count + 1)]
