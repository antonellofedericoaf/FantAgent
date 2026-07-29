from datetime import date

from app.database.connection import SessionLocal
from app.database.repositories import AppearanceRepository
from app.normalization.season import parse_diretta_date


class MatchQueryService:

    def find(
        self,
        team_name: str,
        player_name=None,
        season=None,
        friendlies_only=False,
        official_only=False,
        competition_scope="club",
        from_date=None,
        to_date=None,
    ):
        start = self._parse_iso_date(from_date)
        end = self._parse_iso_date(to_date)
        db = SessionLocal()

        try:
            rows = AppearanceRepository(db).find(
                team_name=team_name,
                player_name=player_name,
                season=season,
                friendlies_only=friendlies_only,
                official_only=official_only,
                competition_scope=competition_scope,
            )

            results = []

            for _, player, match, appearance, stats in rows:
                match_date = parse_diretta_date(
                    match.date
                )

                if start and (
                    not match_date
                    or match_date < start
                ):
                    continue

                if end and (
                    not match_date
                    or match_date > end
                ):
                    continue

                results.append({
                    "player": player.name,
                    "position": player.position,
                    "date": match.date,
                    "competition": match.competition,
                    "competition_scope": (
                        match.competition_scope
                    ),
                    "season": match.football_season,
                    "home_team": match.home_team,
                    "away_team": match.away_team,
                    "score": self._score(match),
                    "starter": appearance.starter,
                    "played": appearance.played,
                    "on_bench": appearance.on_bench,
                    "absence_status": (
                        appearance.absence_status
                    ),
                    "minutes": appearance.minutes,
                    "rating": appearance.rating,
                    "substituted_in_minute": (
                        appearance.substituted_in_minute
                    ),
                    "substituted_out_minute": (
                        appearance.substituted_out_minute
                    ),
                    "goals": stats.goals if stats else None,
                    "assists": (
                        stats.assists if stats else None
                    ),
                    "yellow_cards": (
                        stats.yellow_cards if stats else None
                    ),
                    "red_cards": (
                        stats.red_cards if stats else None
                    ),
                    "saves": stats.saves if stats else None,
                })

            return sorted(
                results,
                key=lambda item: (
                    parse_diretta_date(item["date"])
                    or date.min,
                    item["player"],
                ),
                reverse=True,
            )
        finally:
            db.close()

    @staticmethod
    def _parse_iso_date(value):
        if value is None or isinstance(value, date):
            return value
        return date.fromisoformat(value)

    @staticmethod
    def _score(match):
        if (
            match.home_score is None
            or match.away_score is None
        ):
            return "-"

        return (
            f"{match.home_score}-"
            f"{match.away_score}"
        )
