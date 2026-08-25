from collections import defaultdict
from datetime import datetime

from sqlalchemy.exc import ProgrammingError

from app.database.connection import SessionLocal
from app.database.models import Match, MatchTeamLineup


class FormationHistoryService:

    def predict(
        self,
        team_name,
        season=None,
        limit=8,
        supported=None,
    ):
        db = SessionLocal()
        try:
            query = (
                db.query(MatchTeamLineup, Match)
                .join(
                    Match,
                    Match.id == MatchTeamLineup.match_id,
                )
                .filter(
                    MatchTeamLineup.team_name.ilike(team_name),
                    MatchTeamLineup.confirmed.is_(True),
                    Match.status == "completed",
                    Match.competition_scope == "club",
                )
            )
            if season:
                query = query.filter(
                    Match.football_season == season
                )
            rows = query.all()
        except ProgrammingError:
            db.rollback()
            rows = []
        finally:
            db.close()

        dated = sorted(
            (
                (self._date(match), lineup, match)
                for lineup, match in rows
                if (
                    lineup.formation
                    and self._date(match) is not None
                    and (
                        not supported
                        or lineup.formation in supported
                    )
                )
            ),
            key=lambda item: item[0],
            reverse=True,
        )[:limit]
        scores = defaultdict(float)
        history = []
        for index, (_, lineup, match) in enumerate(dated):
            recency = 0.72 ** index
            competition = (
                0.8 if match.is_friendly else 1.0
            )
            weight = recency * competition
            scores[lineup.formation] += weight
            history.append({
                "formation": lineup.formation,
                "date": match.date,
                "competition": match.competition,
                "weight": round(weight, 3),
            })

        total = sum(scores.values())
        ranked = sorted(
            scores.items(),
            key=lambda item: item[1],
            reverse=True,
        )
        return {
            "team": team_name,
            "formation": (
                ranked[0][0] if ranked else None
            ),
            "confidence": (
                round(ranked[0][1] / total * 100, 1)
                if ranked and total
                else 0.0
            ),
            "alternatives": [
                {
                    "formation": formation,
                    "probability": round(
                        score / total * 100,
                        1,
                    ),
                }
                for formation, score in ranked[1:3]
            ],
            "sample_size": len(history),
            "history": history,
        }

    @staticmethod
    def _date(match):
        try:
            return datetime.strptime(
                match.date,
                "%d.%m.%y",
            ).date()
        except (TypeError, ValueError):
            return None
