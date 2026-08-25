from datetime import date

from app.database.connection import SessionLocal
from app.database.models import Match
from app.normalization.season import football_season_from_date


class SeasonCatalogService:

    def list(self):
        current = football_season_from_date(date.today())
        start_year = int(current[:4])
        next_season = f"{start_year + 1}-{start_year + 2}"

        db = SessionLocal()
        try:
            stored = {
                row[0]
                for row in (
                    db.query(Match.football_season)
                    .filter(Match.football_season.is_not(None))
                    .distinct()
                    .all()
                )
                if self._valid(row[0])
            }
        finally:
            db.close()

        seasons = stored | {current, next_season}
        return [
            {
                "value": season,
                "label": season.replace("-", "/"),
                "has_data": season in stored,
                "is_current": season == current,
                "is_next": season == next_season,
            }
            for season in sorted(seasons, reverse=True)
        ]

    @staticmethod
    def _valid(season):
        try:
            start, end = map(int, season.split("-"))
        except (AttributeError, TypeError, ValueError):
            return False
        return end == start + 1
