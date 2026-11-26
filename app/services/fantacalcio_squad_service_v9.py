from sqlalchemy import text

from app.database.connection import SessionLocal
from app.services.fantacalcio_squad_service_v8 import (
    FantacalcioStrategicSquadService as StrategicV8,
)


class FantacalcioStrategicSquadService(StrategicV8):
    MODEL_VERSION = "fantacalcio_squad_v3.6"

    def pool(self, season):
        rows = super().pool(season)
        factors = self._external_league_factors(
            [row["player_id"] for row in rows if row.get("player_id")]
        )
        for row in rows:
            histories = row.get("season_history") or []
            changed = False
            for history in histories:
                if history.get("source") != "altri":
                    continue
                factor = factors.get(
                    (row.get("player_id"), history["season"]),
                    {"factor": 0.7, "competitions": []},
                )
                history["league_factor"] = factor["factor"]
                history["competitions"] = factor["competitions"]
                history["unadjusted_score"] = history["score"]
                history["score"] = round(
                    history["score"] * factor["factor"], 1
                )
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
                + historical_score * weights["historical_weight"],
                1,
            )
            row["components"]["history"] = round(historical_score, 1)
            row["previous_season_score"] = histories[0]["score"]
        return sorted(
            rows,
            key=lambda row: (
                row["classic_role"],
                -row["quality_score"],
                row["classic_current"],
            ),
        )

    @classmethod
    def _external_league_factors(cls, player_ids):
        if not player_ids:
            return {}
        db = SessionLocal()
        try:
            rows = db.execute(text("""
                SELECT player_id, season, competition_name, team_name,
                       appearances
                FROM player_external_season_stats
                WHERE player_id = ANY(:player_ids)
                  AND verification_status = 'verified'
                  AND source = 'api_football'
            """), {"player_ids": player_ids}).mappings().all()
        finally:
            db.close()
        grouped = {}
        for row in rows:
            key = (row["player_id"], row["season"])
            value = grouped.setdefault(key, {"weighted": 0.0, "apps": 0, "competitions": []})
            apps = max(1, int(row["appearances"] or 0))
            factor = cls._league_factor(row["competition_name"], row["team_name"])
            value["weighted"] += factor * apps
            value["apps"] += apps
            value["competitions"].append({
                "competition": row["competition_name"],
                "team": row["team_name"],
                "appearances": int(row["appearances"] or 0),
                "factor": factor,
            })
        return {
            key: {
                "factor": round(value["weighted"] / value["apps"], 3),
                "competitions": value["competitions"],
            }
            for key, value in grouped.items()
        }

    @staticmethod
    def _league_factor(competition, team):
        value = f"{competition} {team}".casefold()
        if any(token in value for token in ("u19", "u20", "u21", "u23", "primavera", "youth")):
            return 0.6
        if "premier league" in value and "women" not in value:
            return 1.1
        if any(token in value for token in ("serie a", "bundesliga", "laliga", "la liga", "ligue 1")):
            return 1.0
        if any(token in value for token in (
            "eredivisie", "pro league", "first division a", "süper lig",
            "super lig", "primeira liga", "liga portugal", "championship",
        )):
            return 0.9
        if any(token in value for token in (
            "serie b", "2. bundesliga", "segunda división", "segunda division",
            "ligue 2", "league one", "league two", "segunda liga",
        )):
            return 0.8
        return 0.7
