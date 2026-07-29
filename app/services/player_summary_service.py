from collections import defaultdict

from app.normalization.availability import (
    STATUS_INJURED,
    STATUS_NOT_CALLED,
    STATUS_SUSPENDED,
    STATUS_UNUSED_BENCH,
    availability_status,
)
from app.database.connection import SessionLocal
from app.database.repositories import PlayerInjuryRepository
from app.services.match_query_service import MatchQueryService


class PlayerSummaryService:

    SORT_FIELDS = {
        "minutes": "minutes",
        "starts": "starts",
        "goals": "goals",
        "rating": "average_rating",
        "saves": "saves",
        "appearances": "appearances",
    }

    def summarize(
        self,
        team_name: str,
        season=None,
        player_name=None,
        friendlies_only=False,
        official_only=False,
        competition_scope="club",
        from_date=None,
        to_date=None,
        sort_by="minutes",
    ):
        rows = MatchQueryService().find(
            team_name=team_name,
            player_name=player_name,
            season=season,
            friendlies_only=friendlies_only,
            official_only=official_only,
            competition_scope=competition_scope,
            from_date=from_date,
            to_date=to_date,
        )
        grouped = defaultdict(list)

        for row in rows:
            grouped[row["player"]].append(row)

        summaries = [
            self._summarize_player(
                player,
                player_rows,
            )
            for player, player_rows in grouped.items()
        ]
        verified_statuses = self._verified_statuses(
            team_name
        )

        for summary in summaries:
            verified = verified_statuses.get(
                summary["player"]
            )
            if not verified:
                continue

            summary["current_status"] = verified["status"]
            summary["currently_injured"] = (
                verified["status"] == STATUS_INJURED
            )
            summary["availability_source"] = (
                "injury_history"
            )
            summary["availability_checked_at"] = (
                verified["checked_at"]
            )

        sort_field = self.SORT_FIELDS.get(
            sort_by,
            "minutes",
        )

        return sorted(
            summaries,
            key=lambda item: (
                item[sort_field] is not None,
                item[sort_field] or 0,
                item["minutes"],
                item["player"],
            ),
            reverse=True,
        )

    @staticmethod
    def _summarize_player(player, rows):
        latest_row = rows[0]
        latest_status = availability_status(latest_row)
        statuses = [
            availability_status(row)
            for row in rows
        ]
        played = [
            row
            for row in rows
            if row["played"]
        ]
        ratings = [
            row["rating"]
            for row in played
            if row["rating"] is not None
        ]
        appearances = len(played)
        starts = sum(
            row["starter"] is True
            for row in played
        )
        minutes = sum(
            row["minutes"] or 0
            for row in played
        )

        return {
            "player": player,
            "position": rows[0]["position"],
            "observed_matches": len(rows),
            "appearances": appearances,
            "starts": starts,
            "substitute_appearances": sum(
                row["starter"] is False
                for row in played
            ),
            "minutes": minutes,
            "average_minutes": (
                round(minutes / appearances, 1)
                if appearances
                else None
            ),
            "starter_percentage": (
                round(starts / appearances * 100, 1)
                if appearances
                else None
            ),
            "goals": sum(
                row["goals"] or 0
                for row in played
            ),
            "assists": sum(
                row["assists"] or 0
                for row in played
            ),
            "yellow_cards": sum(
                row["yellow_cards"] or 0
                for row in played
            ),
            "red_cards": sum(
                row["red_cards"] or 0
                for row in played
            ),
            "saves": PlayerSummaryService._optional_sum(
                played,
                "saves",
            ),
            "average_rating": (
                round(sum(ratings) / len(ratings), 2)
                if ratings
                else None
            ),
            "not_called": sum(
                status == STATUS_NOT_CALLED
                for status in statuses
            ),
            "injured": sum(
                status == STATUS_INJURED
                for status in statuses
            ),
            "suspended": sum(
                status == STATUS_SUSPENDED
                for status in statuses
            ),
            "currently_injured": (
                latest_status == STATUS_INJURED
            ),
            "current_status": latest_status,
            "availability_source": "matches",
            "availability_checked_at": None,
            "unused_bench": sum(
                status == STATUS_UNUSED_BENCH
                for status in statuses
            ),
        }

    @staticmethod
    def _optional_sum(rows, field):
        values = [
            row[field]
            for row in rows
            if row[field] is not None
        ]

        return sum(values) if values else None

    @staticmethod
    def _verified_statuses(team_name):
        db = SessionLocal()
        try:
            return PlayerInjuryRepository(
                db
            ).current_statuses(team_name)
        finally:
            db.close()
