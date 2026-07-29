from app.database.connection import SessionLocal
from app.database.models import Match


class FixtureService:

    def find(
        self,
        team_name,
        season=None,
        competition_scope="club",
        limit=20,
    ):
        db = SessionLocal()
        try:
            query = (
                db.query(Match)
                .filter(
                    Match.status == "scheduled",
                    (
                        Match.home_team.ilike(
                            f"%{team_name}%"
                        )
                        | Match.away_team.ilike(
                            f"%{team_name}%"
                        )
                    ),
                )
            )
            if season:
                query = query.filter(
                    Match.football_season == season
                )
            if competition_scope != "all":
                query = query.filter(
                    Match.competition_scope
                    == competition_scope
                )

            matches = (
                query.order_by(Match.kickoff_at.asc())
                .limit(limit)
                .all()
            )
            return [
                {
                    "external_match_id": match.external_id,
                    "date": match.date,
                    "kickoff_at": match.kickoff_at,
                    "competition": match.competition,
                    "scope": match.competition_scope,
                    "home_team": match.home_team,
                    "away_team": match.away_team,
                    "is_friendly": match.is_friendly,
                    "source": match.external_source,
                }
                for match in matches
            ]
        finally:
            db.close()
