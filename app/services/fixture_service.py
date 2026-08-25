from datetime import date, datetime

from app.database.connection import SessionLocal
from app.database.models import Match
from app.normalization.team_names import same_team


class FixtureService:

    def find(
        self,
        team_name,
        season=None,
        competition_scope="club",
        competition=None,
        friendlies_only=False,
        official_only=False,
        limit=20,
    ):
        db = SessionLocal()
        try:
            query = (
                db.query(Match)
                .filter(
                    Match.status == "scheduled",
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

            if competition:
                query = query.filter(Match.competition.ilike(f"%{competition}%"))
            if friendlies_only:
                query = query.filter(Match.is_friendly.is_(True))
            if official_only:
                query = query.filter(Match.is_friendly.is_(False))

            matches = (
                query.order_by(Match.kickoff_at.asc())
                .all()
            )
            matches = [
                match
                for match in matches
                if (
                    (
                        same_team(match.home_team, team_name)
                        or same_team(match.away_team, team_name)
                    )
                    and (
                        self._fixture_date(match) is None
                        or self._fixture_date(match) >= date.today()
                    )
                )
            ][:limit]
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

    @staticmethod
    def _fixture_date(match):
        if match.kickoff_at:
            try:
                return datetime.fromisoformat(
                    match.kickoff_at
                ).date()
            except ValueError:
                pass
        if match.date:
            try:
                return datetime.strptime(
                    match.date,
                    "%d.%m.%y",
                ).date()
            except ValueError:
                pass
        return None
