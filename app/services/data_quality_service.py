from app.normalization.player_names import TRANSLITERATION
import unicodedata
from collections import defaultdict

from app.database.connection import SessionLocal
from app.database.models import (
    Player,
    PlayerExternalIdentity,
    Team,
)
from app.services.match_query_service import MatchQueryService


class DataQualityService:

    def audit(self, team_name, season=None):
        db = SessionLocal()
        try:
            players = (
                db.query(Player)
                .join(Team, Player.team_id == Team.id)
                .filter(Team.name.ilike(team_name))
                .all()
            )
            identity_player_ids = {
                row[0]
                for row in (
                    db.query(
                        PlayerExternalIdentity.player_id
                    )
                    .all()
                )
            }
        finally:
            db.close()

        active = [
            player
            for player in players
            if player.status == "ACTIVE"
        ]
        source_players = [
            player
            for player in active
            if player.external_source == "diretta"
        ]
        legacy = [
            player
            for player in active
            if (
                not player.external_source
                or not player.external_id
            )
        ]
        from app.services.api_football_availability_service import ApiFootballAvailabilityService
        availability = ApiFootballAvailabilityService().current_statuses(team_name)
        missing_injury_sync = [
            player.name for player in source_players if player.name not in availability
        ]
        missing_external_identity = [
            player.name
            for player in source_players
            if player.id not in identity_player_ids
        ]
        duplicate_groups = self._duplicates(active)

        rows = MatchQueryService().find(
            team_name=team_name,
            season=season,
            competition_scope="club",
        )
        players_with_sample = {
            row["player"]
            for row in rows
        }
        missing_sample = [
            player.name
            for player in source_players
            if player.name not in players_with_sample
        ]

        return {
            "team": team_name,
            "season": season,
            "total_records": len(players),
            "active_records": len(active),
            "source_roster": len(source_players),
            "legacy_records": [
                player.name
                for player in legacy
            ],
            "possible_duplicate_groups": duplicate_groups,
            "missing_injury_sync": missing_injury_sync,
            "missing_external_identity": (
                missing_external_identity
            ),
            "missing_match_sample": missing_sample,
            "healthy": not any((
                legacy,
                duplicate_groups,
                missing_injury_sync,
                missing_external_identity,
                missing_sample,
            )),
        }

    @classmethod
    def _duplicates(cls, players):
        grouped = defaultdict(list)
        for player in players:
            grouped[cls._canonical_name(player.name)].append(
                player.name
            )
        return [
            sorted(set(names))
            for names in grouped.values()
            if len(set(names)) > 1
        ]

    @staticmethod
    def _canonical_name(value):
        normalized = unicodedata.normalize(
            "NFKD",
            value.translate(TRANSLITERATION).casefold(),
        )
        plain = "".join(
            character
            for character in normalized
            if (
                not unicodedata.combining(character)
                and character.isalnum()
                or character.isspace()
            )
        )
        return " ".join(sorted(plain.split()))
