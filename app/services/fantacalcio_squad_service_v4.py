from sqlalchemy import text

from app.database.connection import SessionLocal
from app.normalization.team_names import same_team
from app.services.fantacalcio_squad_service_v3 import (
    FantacalcioStrategicSquadService as StrategicV3,
)


class FantacalcioStrategicSquadService(StrategicV3):
    MODEL_VERSION = "fantacalcio_squad_v3.1"

    @staticmethod
    def _match_count(season):
        """Conta solo gare delle squadre censite per quella stagione."""
        db = SessionLocal()
        try:
            teams = [row[0] for row in db.execute(text("""
                SELECT DISTINCT t.name
                FROM player_team_seasons pts
                JOIN teams t ON t.id = pts.team_id
                WHERE pts.season = :season
            """), {"season": season})]
            matches = db.execute(text("""
                SELECT id, home_team, away_team
                FROM matches
                WHERE football_season = :season
                  AND home_score IS NOT NULL
                  AND away_score IS NOT NULL
            """), {"season": season}).all()
            return sum(
                1 for _, home, away in matches
                if any(
                    same_team(home, team) or same_team(away, team)
                    for team in teams
                )
            )
        finally:
            db.close()
