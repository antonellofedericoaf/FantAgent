from collections import defaultdict

from app.database.connection import SessionLocal
from app.database.models import (
    Appearance,
    Event,
    Lineup,
    Player,
    PlayerExternalIdentity,
    PlayerInjury,
    PlayerMerge,
    PlayerScore,
    PlayerStat,
    PlayerTeamMembership,
    StarterPrediction,
    Team,
)
from app.services.data_quality_service import (
    DataQualityService,
)


class PlayerReconciliationService:

    RELATIONS = {
        "appearances": Appearance,
        "injuries": PlayerInjury,
        "events": Event,
        "scores": PlayerScore,
        "lineups": Lineup,
        "predictions": StarterPrediction,
        "identities": PlayerExternalIdentity,
        "memberships": PlayerTeamMembership,
    }

    def preview(self, team_name):
        db = SessionLocal()
        try:
            pairs = self._candidate_pairs(db, team_name)
            rows = [
                self._describe_pair(db, source, target)
                for source, target in pairs
            ]
            paired_ids = {
                source.id
                for source, _ in pairs
            }
            rows.extend(
                self._describe_deactivation(player)
                for player in self._unmatched_legacy(
                    db,
                    team_name,
                    paired_ids,
                )
            )
            return rows
        finally:
            db.close()

    def apply(self, team_name):
        db = SessionLocal()
        try:
            pairs = self._candidate_pairs(db, team_name)
            results = []
            paired_ids = {
                source.id
                for source, _ in pairs
            }

            for source, target in pairs:
                details = self._merge_pair(
                    db,
                    source,
                    target,
                )
                results.append({
                    "source": source.name,
                    "target": target.name,
                    **details,
                })

            for player in self._unmatched_legacy(
                db,
                team_name,
                paired_ids,
            ):
                player.status = "INACTIVE"
                results.append({
                    "source": player.name,
                    "target": "Fuori rosa",
                    "action": "deactivate",
                    "moved": {},
                    "deduplicated": {},
                })

            db.commit()
            return results
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _candidate_pairs(db, team_name):
        players = (
            db.query(Player)
            .join(Team, Team.id == Player.team_id)
            .filter(
                Team.name.ilike(team_name),
                Player.status == "ACTIVE",
            )
            .all()
        )
        grouped = defaultdict(list)
        for player in players:
            grouped[
                DataQualityService._canonical_name(
                    player.name
                )
            ].append(player)

        pairs = []
        for group in grouped.values():
            legacy = [
                player
                for player in group
                if (
                    not player.external_source
                    or not player.external_id
                )
            ]
            canonical = [
                player
                for player in group
                if (
                    player.external_source
                    and player.external_id
                )
            ]
            if len(legacy) == 1 and len(canonical) == 1:
                pairs.append((legacy[0], canonical[0]))

        return sorted(
            pairs,
            key=lambda pair: pair[0].name,
        )

    def _describe_pair(self, db, source, target):
        counts = {
            name: db.query(model).filter(
                model.player_id == source.id
            ).count()
            for name, model in self.RELATIONS.items()
        }
        return {
            "source_id": source.id,
            "source": source.name,
            "target_id": target.id,
            "target": target.name,
            "target_external_id": target.external_id,
            "records_to_move": counts,
            "total_records": sum(counts.values()),
            "action": "merge",
        }

    @staticmethod
    def _describe_deactivation(player):
        return {
            "source_id": player.id,
            "source": player.name,
            "target_id": None,
            "target": "Fuori rosa",
            "target_external_id": None,
            "records_to_move": {},
            "total_records": 0,
            "action": "deactivate",
        }

    @staticmethod
    def _unmatched_legacy(
        db,
        team_name,
        paired_ids,
    ):
        return (
            db.query(Player)
            .join(Team, Team.id == Player.team_id)
            .filter(
                Team.name.ilike(team_name),
                Player.status == "ACTIVE",
                Player.id.notin_(paired_ids),
                (
                    Player.external_source.is_(None)
                    | Player.external_id.is_(None)
                ),
            )
            .order_by(Player.name)
            .all()
        )

    def _merge_pair(self, db, source, target):
        moved = defaultdict(int)
        deduplicated = defaultdict(int)

        self._merge_appearances(
            db,
            source.id,
            target.id,
            moved,
            deduplicated,
        )
        self._merge_injuries(
            db,
            source.id,
            target.id,
            moved,
            deduplicated,
        )
        self._merge_identities(
            db,
            source.id,
            target.id,
            moved,
            deduplicated,
        )
        self._merge_memberships(
            db,
            source.id,
            target.id,
            moved,
            deduplicated,
        )

        for name, model in (
            ("events", Event),
            ("scores", PlayerScore),
            ("lineups", Lineup),
            ("predictions", StarterPrediction),
        ):
            count = (
                db.query(model)
                .filter(model.player_id == source.id)
                .update(
                    {"player_id": target.id},
                    synchronize_session=False,
                )
            )
            moved[name] += count

        source.status = "MERGED"
        db.add(PlayerMerge(
            source_player_id=source.id,
            target_player_id=target.id,
            reason="canonical_name_and_external_identity",
            details={
                "moved": dict(moved),
                "deduplicated": dict(deduplicated),
            },
        ))
        db.flush()

        return {
            "moved": dict(moved),
            "deduplicated": dict(deduplicated),
        }

    @staticmethod
    def _merge_appearances(
        db,
        source_id,
        target_id,
        moved,
        deduplicated,
    ):
        appearances = (
            db.query(Appearance)
            .filter(Appearance.player_id == source_id)
            .all()
        )
        for appearance in appearances:
            target = (
                db.query(Appearance)
                .filter(
                    Appearance.player_id == target_id,
                    Appearance.match_id
                    == appearance.match_id,
                    Appearance.source == appearance.source,
                )
                .first()
            )
            if target is None:
                appearance.player_id = target_id
                moved["appearances"] += 1
                continue

            source_stats = (
                db.query(PlayerStat)
                .filter(
                    PlayerStat.appearance_id
                    == appearance.id
                )
                .first()
            )
            target_stats = (
                db.query(PlayerStat)
                .filter(
                    PlayerStat.appearance_id == target.id
                )
                .first()
            )
            if source_stats and not target_stats:
                source_stats.appearance_id = target.id
                moved["stats"] += 1
            elif source_stats:
                db.delete(source_stats)
                deduplicated["stats"] += 1

            db.delete(appearance)
            deduplicated["appearances"] += 1

    @staticmethod
    def _merge_injuries(
        db,
        source_id,
        target_id,
        moved,
        deduplicated,
    ):
        injuries = (
            db.query(PlayerInjury)
            .filter(PlayerInjury.player_id == source_id)
            .all()
        )
        for injury in injuries:
            duplicate = (
                db.query(PlayerInjury)
                .filter(
                    PlayerInjury.player_id == target_id,
                    PlayerInjury.source == injury.source,
                    PlayerInjury.start_date
                    == injury.start_date,
                    PlayerInjury.end_date
                    == injury.end_date,
                    PlayerInjury.injury_type
                    == injury.injury_type,
                )
                .first()
            )
            if duplicate:
                db.delete(injury)
                deduplicated["injuries"] += 1
            else:
                injury.player_id = target_id
                moved["injuries"] += 1

    @staticmethod
    def _merge_identities(
        db,
        source_id,
        target_id,
        moved,
        deduplicated,
    ):
        identities = (
            db.query(PlayerExternalIdentity)
            .filter(
                PlayerExternalIdentity.player_id == source_id
            )
            .all()
        )
        for identity in identities:
            duplicate = (
                db.query(PlayerExternalIdentity)
                .filter(
                    PlayerExternalIdentity.player_id
                    == target_id,
                    PlayerExternalIdentity.source
                    == identity.source,
                )
                .first()
            )
            if duplicate:
                db.delete(identity)
                deduplicated["identities"] += 1
            else:
                identity.player_id = target_id
                moved["identities"] += 1

    @staticmethod
    def _merge_memberships(
        db,
        source_id,
        target_id,
        moved,
        deduplicated,
    ):
        memberships = (
            db.query(PlayerTeamMembership)
            .filter(
                PlayerTeamMembership.player_id == source_id
            )
            .all()
        )
        for membership in memberships:
            active_target = (
                db.query(PlayerTeamMembership)
                .filter(
                    PlayerTeamMembership.player_id
                    == target_id,
                    PlayerTeamMembership.source
                    == membership.source,
                    PlayerTeamMembership.is_active.is_(True),
                )
                .first()
            )
            if membership.is_active and active_target:
                membership.is_active = False
                membership.last_seen_on = (
                    active_target.first_seen_on
                )
            membership.player_id = target_id
            moved["memberships"] += 1
