from app.normalization.player_names import TRANSLITERATION
from collections import defaultdict
import unicodedata
from datetime import datetime, timedelta
from sqlalchemy import func

from app.collectors.fotmob.collector import (
    FotmobTacticalCollector,
)
from app.database.connection import SessionLocal
from app.database.models import (
    Player,
    PlayerTacticalProfile,
    Team,
)
from app.database.repositories import (
    PlayerRepository,
    TacticalProfileRepository,
)


class TacticalRoleService:

    FRESH_HOURS = 24 * 30

    def collect(self, team_name, missing_only=False, season=None):
        db = SessionLocal()
        try:
            players = (
                db.query(Player)
                .join(Team, Player.team_id == Team.id)
                .filter(
                    Team.name.ilike(team_name),
                    Player.status == "ACTIVE",
                    Player.external_source == "diretta",
                )
                .all()
            )
            if season:
                from app.services.starter_prediction_service import (
                    StarterPredictionService,
                )
                predictions = StarterPredictionService().predict(
                    team_name, season=season, include_no_data=True
                )
                historical_ids = [
                    row["player_id"] for row in predictions
                ]
                players = (
                    db.query(Player)
                    .filter(Player.id.in_(historical_ids))
                    .all()
                )
            profile_repo = TacticalProfileRepository(db)
            existing_ids = {
                player.id
                for player, profile in profile_repo.find_for_team(
                    team_name
                )
                if profile.primary_position
            }
            target_players = (
                [
                    player
                    for player in players
                    if player.id not in existing_ids
                ]
                if missing_only
                else players
            )
            if not target_players:
                return {
                    "team": team_name,
                    "source": "fotmob",
                    "missing_only": missing_only,
                    "requested": 0,
                    "source_players": 0,
                    "matched": 0,
                    "inserted": 0,
                    "updated": 0,
                    "skipped_existing": len(existing_ids),
                    "unmatched_roster": [],
                    "source_only": [],
                    "squad_url": None,
                }

            result = FotmobTacticalCollector().collect(team_name)
            matches, unmatched, source_only = (
                self._match_players(
                    target_players,
                    result["players"],
                )
            )
            player_repo = PlayerRepository(db)
            inserted = 0
            updated = 0

            for player, tactical in matches:
                player_repo.save_external_identity(
                    player.id,
                    tactical.source,
                    tactical.external_id,
                    tactical.profile_url,
                )
                if profile_repo.save(
                    player.id,
                    tactical,
                ):
                    inserted += 1
                else:
                    updated += 1

            db.commit()
            return {
                "team": team_name,
                "source": "fotmob",
                "missing_only": missing_only,
                "requested": len(target_players),
                "source_players": len(result["players"]),
                "matched": len(matches),
                "inserted": inserted,
                "updated": updated,
                "skipped_existing": (
                    len(existing_ids) if missing_only else 0
                ),
                "unmatched_roster": [
                    player.name
                    for player in unmatched
                ],
                "source_only": [
                    player.name
                    for player in source_only
                ],
                "squad_url": result["squad_url"],
            }
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()


    def collect_profile(self, player_id, external_id, profile_url):
        db = SessionLocal()
        try:
            player = db.get(Player, player_id)
            if player is None:
                raise ValueError("Calciatore non trovato.")
            tactical = FotmobTacticalCollector().collect_profile(
                name=player.name,
                external_id=external_id,
                profile_url=profile_url,
            )
            PlayerRepository(db).save_external_identity(
                player.id,
                tactical.source,
                tactical.external_id,
                tactical.profile_url,
            )
            TacticalProfileRepository(db).save(
                player.id,
                tactical,
            )
            db.commit()
            return {
                "player_id": player.id,
                "player": player.name,
                "primary_position": tactical.primary_position,
                "positions": tactical.positions,
                "source": tactical.source,
            }
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    def find(self, team_name):
        db = SessionLocal()
        try:
            return [
                {
                    "player_id": player.id,
                    "player": player.name,
                    "broad_position": player.position,
                    "primary_position": (
                        profile.primary_position
                    ),
                    "positions": profile.positions,
                    "raw_positions": (
                        profile.raw_positions
                    ),
                    "source": profile.source,
                }
                for player, profile in (
                    TacticalProfileRepository(
                        db
                    ).find_for_team(team_name, source=None)
                )
            ]
        finally:
            db.close()

    ROLES = [
        "goalkeeper", "right_back", "centre_back", "left_back",
        "right_wing_back", "left_wing_back",
        "defensive_midfield", "central_midfield",
        "right_midfield", "left_midfield", "attacking_midfield",
        "right_winger", "left_winger", "second_striker",
        "centre_forward",
    ]

    def save_manual(self, player_id, positions):
        positions = list(dict.fromkeys(positions or []))
        invalid = [role for role in positions if role not in self.ROLES]
        if not positions:
            raise ValueError("Seleziona almeno un ruolo tattico.")
        if invalid:
            raise ValueError("Ruoli tattici non validi: " + ", ".join(invalid))
        db = SessionLocal()
        try:
            player = db.get(Player, player_id)
            if player is None:
                raise ValueError("Calciatore non trovato.")
            profile = (
                db.query(PlayerTacticalProfile)
                .filter(
                    PlayerTacticalProfile.player_id == player_id,
                    PlayerTacticalProfile.source == "manual",
                )
                .first()
            )
            if profile is None:
                profile = PlayerTacticalProfile(
                    player_id=player_id, source="manual"
                )
                db.add(profile)
            profile.primary_position = positions[0]
            profile.positions = positions
            profile.raw_positions = positions
            profile.profile_url = None
            profile.collected_at = datetime.utcnow()
            db.commit()
            return {
                "player_id": player.id,
                "player": player.name,
                "primary_position": positions[0],
                "positions": positions,
                "source": "manual",
            }
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def find_for_players(self, player_ids):
        if not player_ids:
            return []
        db = SessionLocal()
        try:
            rows = (
                db.query(Player, PlayerTacticalProfile)
                .join(
                    PlayerTacticalProfile,
                    PlayerTacticalProfile.player_id == Player.id,
                )
                .filter(
                    Player.id.in_(player_ids),
                    PlayerTacticalProfile.source.in_([
                        "manual", "fotmob"
                    ]),
                )
                .all()
            )
            selected = {}
            for player, profile in rows:
                current = selected.get(player.id)
                if (
                    current is None
                    or profile.source == "manual"
                ):
                    selected[player.id] = profile
            return [{
                "player_id": player_id,
                "primary_position": profile.primary_position,
                "positions": profile.positions or [],
                "source": profile.source,
            } for player_id, profile in selected.items()]
        finally:
            db.close()


    def catalog(self):
        db = SessionLocal()
        try:
            players = (
                db.query(Player, Team)
                .join(Team, Team.id == Player.team_id)
                .filter(
                    Player.status == "ACTIVE",
                    Player.external_source == "diretta",
                )
                .order_by(Team.name, Player.position, Player.name)
                .all()
            )
            player_ids = [player.id for player, _ in players]
            profiles = defaultdict(dict)
            if player_ids:
                for profile in (
                    db.query(PlayerTacticalProfile)
                    .filter(
                        PlayerTacticalProfile.player_id.in_(player_ids),
                        PlayerTacticalProfile.source.in_(["fotmob", "manual"]),
                    )
                    .all()
                ):
                    profiles[profile.player_id][profile.source] = profile
            result = []
            for player, team in players:
                by_source = profiles[player.id]
                fotmob = by_source.get("fotmob")
                manual = by_source.get("manual")
                effective = manual or fotmob
                result.append({
                    "player_id": player.id,
                    "player": player.name,
                    "team": team.name,
                    "position": player.position,
                    "fotmob_primary": fotmob.primary_position if fotmob else None,
                    "fotmob_alternatives": (fotmob.positions or [])[1:] if fotmob else [],
                    "manual_primary": manual.primary_position if manual else None,
                    "manual_alternatives": (manual.positions or [])[1:] if manual else [],
                    "primary_position": effective.primary_position if effective else None,
                    "positions": effective.positions or [] if effective else [],
                    "source": effective.source if effective else None,
                })
            return result
        finally:
            db.close()

    def is_fresh(self, team_name, hours=None):
        hours = hours or self.FRESH_HOURS
        db = SessionLocal()
        try:
            active_players = (
                db.query(Player.id)
                .join(Team, Team.id == Player.team_id)
                .filter(
                    Team.name.ilike(team_name),
                    Player.status == "ACTIVE",
                    Player.external_source == "diretta",
                )
                .count()
            )
            profile_count, oldest = (
                db.query(
                    func.count(PlayerTacticalProfile.id),
                    func.min(
                        PlayerTacticalProfile.collected_at
                    ),
                )
                .join(
                    Player,
                    Player.id
                    == PlayerTacticalProfile.player_id,
                )
                .join(Team, Team.id == Player.team_id)
                .filter(
                    Team.name.ilike(team_name),
                    Player.status == "ACTIVE",
                    Player.external_source == "diretta",
                )
                .one()
            )
            return bool(
                active_players
                and profile_count
                and oldest
                and oldest
                >= datetime.utcnow() - timedelta(hours=hours)
            )
        finally:
            db.close()

    @classmethod
    def _match_players(
        cls,
        roster_players,
        source_players,
    ):
        unmatched = list(roster_players)
        available = list(source_players)
        matches = []

        for roster in roster_players:
            candidates = [
                source
                for source in available
                if cls._same_name(
                    roster.name,
                    source.name,
                )
            ]
            if len(candidates) != 1:
                continue

            source = candidates[0]
            matches.append((roster, source))
            unmatched.remove(roster)
            available.remove(source)

        return matches, unmatched, available

    @classmethod
    def _same_name(cls, left, right):
        left_tokens = cls._tokens(left)
        right_tokens = cls._tokens(right)
        if left_tokens == right_tokens:
            return True
        smaller, larger = sorted(
            (left_tokens, right_tokens),
            key=len,
        )
        return (
            (
                len(smaller) >= 2
                or (
                    len(smaller) == 1
                    and len(next(iter(smaller))) >= 5
                )
            )
            and smaller.issubset(larger)
            and len(larger - smaller) <= 1
        )

    @staticmethod
    def _tokens(value):
        value = value.translate(TRANSLITERATION).translate(str.maketrans({
            "ø": "o",
            "Ø": "O",
            "ł": "l",
            "Ł": "L",
            "đ": "d",
            "Đ": "D",
        }))
        normalized = unicodedata.normalize(
            "NFKD",
            value.casefold(),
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
        return set(plain.split())
