from fastapi import APIRouter
from sqlalchemy import text

from app.database.connection import SessionLocal


router = APIRouter(prefix="/api/players")


@router.get("/{player_id}/external-history")
def external_history(player_id: int, season: str | None = None):
    db = SessionLocal()
    try:
        rows = db.execute(text("""
            SELECT season, team_name, team_country, competition_name,
                   appearances, starts, minutes, goals, assists,
                   average_rating, source, verification_status
            FROM player_external_season_stats
            WHERE player_id = :player_id
              AND (:season IS NULL OR season = :season)
              AND verification_status = 'verified'
            ORDER BY season DESC, appearances DESC, team_name
        """), {"player_id": player_id, "season": season}).mappings().all()
        return {
            "player_id": player_id,
            "season": season,
            "isolated": True,
            "usage": "fallback_model_only",
            "rows": [dict(row) for row in rows],
        }
    finally:
        db.close()
