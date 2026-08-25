from sqlalchemy import text

from app.database.connection import SessionLocal
from app.services.fantacalcio_squad_service_v11 import (
    FantacalcioStrategicSquadService as StrategicV11,
)


class FantacalcioStrategicSquadService(StrategicV11):
    MODEL_VERSION = "fantacalcio_squad_v3.9"

    @staticmethod
    def _slot_price_caps(required, starter_required):
        if required == 8 and starter_required == 3:
            return {6: 4, 7: 3, 8: 1}
        if required == 8 and starter_required == 4:
            return {7: 3, 8: 1}
        if required == 6 and starter_required == 3:
            return {5: 6, 6: 3}
        return {}

    def pool(self, season):
        rows = super().pool(season)
        factors = self._internal_league_factors(
            [row["player_id"] for row in rows if row.get("player_id")]
        )
        for row in rows:
            histories = row.get("season_history") or []
            changed = False
            for history in histories:
                if history.get("source") != "internal":
                    continue
                info = factors.get((row.get("player_id"), history["season"]))
                if not info:
                    continue
                history["league_factor"] = info["factor"]
                history["competitions"] = info["competitions"]
                history["unadjusted_score"] = history["score"]
                history["score"] = round(history["score"] * info["factor"], 1)
                changed = True
            if not changed:
                continue
            recency_total = sum(item["recency"] for item in histories)
            historical_score = sum(
                item["score"] * item["recency"] / recency_total
                for item in histories
            )
            weights = row["season_weighting"]
            row["historical_score"] = round(historical_score, 1)
            row["quality_score"] = round(
                row["current_season_score"] * weights["current_weight"]
                + historical_score * weights["historical_weight"], 1
            )
            row["components"]["history"] = round(historical_score, 1)
            row["previous_season_score"] = histories[0]["score"]
        return sorted(rows, key=lambda row: (
            row["classic_role"], -row["quality_score"], row["classic_current"]
        ))

    @classmethod
    def _internal_league_factors(cls, player_ids):
        if not player_ids:
            return {}
        db = SessionLocal()
        try:
            rows = db.execute(text("""
                SELECT a.player_id, m.football_season AS season,
                       m.competition, COUNT(DISTINCT m.id)::int AS appearances
                FROM appearances a
                JOIN matches m ON m.id = a.match_id
                WHERE a.player_id = ANY(:player_ids)
                  AND m.football_season IS NOT NULL
                  AND COALESCE(m.is_friendly, FALSE) = FALSE
                  AND NOT (LOWER(COALESCE(m.competition, '')) LIKE ANY(ARRAY[
                      '%coppa%', '%cup%', '%champions%', '%europa%',
                      '%conference%', '%friendly%'
                  ]))
                GROUP BY a.player_id, m.football_season, m.competition
            """), {"player_ids": player_ids}).mappings().all()
        finally:
            db.close()
        grouped = {}
        for row in rows:
            key = (row["player_id"], row["season"])
            value = grouped.setdefault(key, {
                "weighted": 0.0, "apps": 0, "competitions": []
            })
            apps = max(1, int(row["appearances"] or 0))
            factor = cls._league_factor(row["competition"], "")
            value["weighted"] += factor * apps
            value["apps"] += apps
            value["competitions"].append({
                "competition": row["competition"],
                "appearances": apps,
                "factor": factor,
            })
        return {
            key: {
                "factor": round(value["weighted"] / value["apps"], 3),
                "competitions": value["competitions"],
            }
            for key, value in grouped.items()
        }
