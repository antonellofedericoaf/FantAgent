from sqlalchemy import text

from app.database.connection import SessionLocal
from app.normalization.team_names import same_team
from app.services.fantacalcio_squad_service_v5 import (
    FantacalcioStrategicSquadService as StrategicV5,
)


class FantacalcioStrategicSquadService(StrategicV5):
    MODEL_VERSION = "fantacalcio_squad_v3.3"

    @staticmethod
    def _match_count(season):
        from functools import cache
        same_club = cache(same_team)
        db = SessionLocal()
        try:
            membership_season = db.execute(text("""
                SELECT MAX(season)
                FROM player_team_seasons
                WHERE season <= :season
            """), {"season": season}).scalar()
            teams = [row[0] for row in db.execute(text("""
                SELECT DISTINCT t.name
                FROM player_team_seasons pts
                JOIN teams t ON t.id = pts.team_id
                WHERE pts.season = :membership_season
            """), {"membership_season": membership_season})]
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
                    same_club(home, team) or same_club(away, team)
                    for team in teams
                )
            )
        finally:
            db.close()
