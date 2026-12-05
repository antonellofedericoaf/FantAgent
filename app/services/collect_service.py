from app.normalization.player_names import TRANSLITERATION
from datetime import date, datetime, timedelta
import re
from time import sleep
import unicodedata

from app.services.diretta_lineup_service import (
    DirettaLineupService,
)
from app.collectors.manager import CollectorManager
from app.collectors.diretta.player_collector import PlayerCollector

from app.database.connection import SessionLocal
from sqlalchemy import or_
from app.database.models import Match, Appearance, Player, PlayerExternalIdentity

from app.database.repositories import (
    TeamRepository,
    PlayerRepository,
    PlayerMatchRepository,
    PlayerInjuryRepository,
    FixtureRepository,
)
from app.normalization.season import (
    football_season_date_range, parse_diretta_date,
)


class CollectService:

    MATCH_OVERLAP_DAYS = 3
    INJURY_OVERLAP_DAYS = 3
    INJURY_TTL_HOURS = 12

    def collect_team(
        self,
        team_name: str,
        collect_player_matches=False,
        season=None,
        friendlies_only=False,
        official_only=False,
        competition_scope="club",
        from_date=None,
        to_date=None,
        player_limit=None,
        player_name=None,
        collect_injuries=False,
        injury_from_date=None,
        injury_to_date=None,
        incremental=False,
        retries=2,
        delay=1.0,
    ):
        if collect_injuries and season:
            season_start, season_end = (
                football_season_date_range(season)
            )
            injury_from_date = (
                injury_from_date or season_start
            )
            injury_to_date = injury_to_date or season_end

        db = SessionLocal()
        player_collector = None

        try:

            manager = CollectorManager()

            results = manager.collect_team(team_name)

            team_repo = TeamRepository(db)
            player_repo = PlayerRepository(db)
            match_repo = PlayerMatchRepository(db)
            injury_repo = PlayerInjuryRepository(db)
            fixture_repo = FixtureRepository(db)

            team = team_repo.get_or_create(team_name)

            inserted = 0
            updated = 0
            players_processed = 0
            players_selected = 0
            players_succeeded = 0
            matches_collected = 0
            player_errors = []
            match_rows_inserted = 0
            match_rows_updated = 0
            injuries_collected = 0
            injury_rows_inserted = 0
            injury_rows_updated = 0
            fixtures_collected = 0
            fixture_rows_inserted = 0
            fixture_rows_updated = 0
            roster_activated = 0
            roster_deactivated = 0
            lineup_reconciliation = {
                "matches_requested": 0,
                "matches_reconciled": 0,
                "starters_created": 0,
                "starters_corrected": 0,
                "bench_corrected": 0,
                "players_created": 0,
                "unmatched_players": [],
                "errors": [],
                "lineups_unavailable": [],
            }
            new_completed_matches = 0
            matches_missing_ratings = 0
            profiles_skipped_no_new_match = 0
            matched_player_names = []

            player_collector = (
                PlayerCollector()
                if (
                    collect_player_matches
                    or collect_injuries
                )
                else None
            )

            for collector in results:
                collected_match_ids = set()

                result = collector["result"]

                players = result.get("players")
                fixtures = result.get("fixtures") or []
                recent_result_ids = (
                    result.get("recent_result_ids") or []
                )
                collect_all_profiles = True
                rating_repair_from = None
                if (
                    incremental
                    and collect_player_matches
                    and recent_result_ids
                ):
                    completed_dates = dict(
                        db.query(Match.external_id, Match.date).filter(
                            Match.external_source == "diretta",
                            Match.external_id.in_(recent_result_ids),
                            Match.status == "completed",
                        ).all()
                    )
                    known_completed = set(completed_dates)
                    unknown_results = self._new_result_ids(recent_result_ids, known_completed)
                    rated_results = self._rated_result_ids(db, recent_result_ids, players or [])
                    missing_ratings = known_completed - rated_results
                    matches_missing_ratings += len(missing_ratings)
                    new_completed_matches += len(unknown_results)
                    collect_all_profiles = bool(unknown_results or missing_ratings)
                    # A calendar row proves a result, not that this team's votes
                    # were collected. Reopen older gaps beyond the usual overlap.
                    missing_dates = [parsed for fid in missing_ratings
                                     if (parsed := parse_diretta_date(completed_dates[fid]))]
                    if missing_dates:
                        rating_repair_from = self._overlap_date(
                            min(missing_dates), self.MATCH_OVERLAP_DAYS,
                        ).isoformat()

                if fixtures:
                    fixture_inserted, fixture_updated = (
                        fixture_repo.save_all(fixtures)
                    )
                    fixtures_collected += len(fixtures)
                    fixture_rows_inserted += fixture_inserted
                    fixture_rows_updated += fixture_updated
                    db.commit()

                if not players:
                    continue

                for player in players:

                    profile_collected = False
                    effective_collect_injuries = False
                    existing_player = (
                        player_repo.get_by_external_id(
                            player.external_source,
                            player.external_id,
                        )
                    )
                    collect_this_profile = (
                        collect_all_profiles
                        or existing_player is None
                    )
                    selected = (
                        player_collector
                        and collect_this_profile
                        and player.external_source == "diretta"
                        and player.profile_url
                        and (
                            player_limit is None
                            or players_selected < player_limit
                        )
                        and (
                            player_name is None
                            or self._matches_player_name(
                                player_name,
                                player.name,
                            )
                        )
                    )

                    if selected:
                        if player_collector.browser.page is None:
                            player_collector.start()
                        players_selected += 1
                        attempts = 0
                        try:
                            effective_from_date = from_date
                            if (
                                incremental
                                and effective_from_date is None
                            ):
                                if existing_player:
                                    latest_date = (
                                        match_repo.latest_date(
                                            existing_player.id,
                                            season=season,
                                            source="diretta",
                                            competition_scope=(
                                                competition_scope
                                            ),
                                        )
                                    )
                                    if latest_date:
                                        effective_from_date = (
                                            self._overlap_date(
                                                latest_date,
                                                self.MATCH_OVERLAP_DAYS,
                                            ).isoformat()
                                        )
                            if incremental and from_date is None and rating_repair_from:
                                effective_from_date = min(effective_from_date, rating_repair_from) if effective_from_date else rating_repair_from
                            effective_collect_injuries = (
                                collect_injuries
                                and collect_all_profiles
                            )
                            effective_injury_from_date = (
                                injury_from_date
                            )
                            if (
                                incremental
                                and collect_injuries
                                and existing_player
                                and existing_player.injuries_checked_at
                            ):
                                checked_at = (
                                    existing_player.injuries_checked_at
                                )
                                if self._is_recent(
                                    checked_at,
                                    self.INJURY_TTL_HOURS,
                                ):
                                    effective_collect_injuries = False
                                else:
                                    delta_start = self._overlap_date(
                                        checked_at.date(),
                                        self.INJURY_OVERLAP_DAYS,
                                    )
                                    effective_injury_from_date = (
                                        self._latest_start(
                                            injury_from_date,
                                            delta_start,
                                        )
                                    )
                            attempts = self._collect_player_with_retry(
                                player_collector,
                                player,
                                retries=retries,
                                season=season,
                                friendlies_only=friendlies_only,
                                official_only=official_only,
                                competition_scope=competition_scope,
                                from_date=effective_from_date,
                                to_date=to_date,
                                collect_injuries=(
                                    effective_collect_injuries
                                ),
                                injury_from_date=(
                                    effective_injury_from_date
                                ),
                                injury_to_date=injury_to_date,
                                collect_matches=collect_player_matches,
                            )
                            players_processed += 1
                            profile_collected = True
                            matched_player_names.append(
                                player.name
                            )
                            matches_collected += len(
                                player.matches
                            )
                            collected_match_ids.update(
                                match.external_match_id
                                for match in player.matches
                            )
                            injuries_collected += len(
                                player.injuries
                            )
                        except Exception as error:
                            player_errors.append({
                                "player": player.name,
                                "stage": "collection",
                                "attempts": attempts or retries + 1,
                                "error": str(error),
                            })

                    try:
                        player_match_inserted = 0
                        player_match_updated = 0
                        player_injury_inserted = 0
                        player_injury_updated = 0

                        created = player_repo.save(
                            player,
                            team.id
                        )

                        db.flush()

                        if player.matches:
                            db_player = (
                                player_repo.get_by_external_id(
                                    player.external_source,
                                    player.external_id,
                                )
                            )
                            match_inserted, match_updated = (
                                match_repo.save_all(
                                    db_player.id,
                                    player.matches,
                                )
                            )
                            player_match_inserted = match_inserted
                            player_match_updated = match_updated

                        if player.injuries:
                            db_player = (
                                player_repo.get_by_external_id(
                                    player.external_source,
                                    player.external_id,
                                )
                            )
                            injury_inserted, injury_updated = (
                                injury_repo.save_all(
                                    db_player.id,
                                    player.injuries,
                                )
                            )
                            player_injury_inserted = injury_inserted
                            player_injury_updated = injury_updated

                        if (
                            effective_collect_injuries
                            and profile_collected
                        ):
                            db_player = (
                                player_repo.get_by_external_id(
                                    player.external_source,
                                    player.external_id,
                                )
                            )
                            injury_repo.mark_checked(db_player.id)

                        db.commit()

                        match_rows_inserted += player_match_inserted
                        match_rows_updated += player_match_updated
                        injury_rows_inserted += player_injury_inserted
                        injury_rows_updated += player_injury_updated

                        if created:
                            inserted += 1
                        else:
                            updated += 1

                        if selected and profile_collected:
                            players_succeeded += 1

                    except Exception as error:
                        db.rollback()
                        player_errors.append({
                            "player": player.name,
                            "stage": "persistence",
                            "attempts": 1,
                            "error": str(error),
                        })

                    if selected and delay:
                        sleep(delay)
                    elif (
                        player_collector
                        and not collect_this_profile
                    ):
                        profiles_skipped_no_new_match += 1

                roster_source = players[0].external_source

                activated, deactivated = (
                    player_repo.sync_roster(
                        team.id,
                        roster_source,
                        {
                            player.external_id
                            for player in players
                        },
                    )
                )
                if (
                    player_collector
                    and collected_match_ids
                    and roster_source == "diretta"
                ):
                    reconciliation = (
                        DirettaLineupService().reconcile_matches(
                            collected_match_ids,
                            team_name=team.name,
                        )
                    )
                    for key, value in reconciliation.items():
                        if isinstance(value, list):
                            lineup_reconciliation[key].extend(value)
                        else:
                            lineup_reconciliation[key] += value
                roster_activated += activated
                roster_deactivated += deactivated

            player_repo.commit()

            return {
                "team": team.name,
                "inserted": inserted,
                "updated": updated,
                "players_processed": players_processed,
                "players_selected": players_selected,
                "players_succeeded": players_succeeded,
                "matches_collected": matches_collected,
                "match_rows_inserted": match_rows_inserted,
                "match_rows_updated": match_rows_updated,
                "injuries_collected": injuries_collected,
                "injury_rows_inserted": injury_rows_inserted,
                "injury_rows_updated": injury_rows_updated,
                "fixtures_collected": fixtures_collected,
                "fixture_rows_inserted": fixture_rows_inserted,
                "fixture_rows_updated": fixture_rows_updated,
                "roster_activated": roster_activated,
                "roster_deactivated": roster_deactivated,
                "new_completed_matches": new_completed_matches,
                "matches_missing_ratings": matches_missing_ratings,
                "profiles_skipped_no_new_match": (
                    profiles_skipped_no_new_match
                ),
                "matched_players": matched_player_names,
                "player_errors": player_errors,
                "lineup_reconciliation": lineup_reconciliation,
            }

        finally:

            if player_collector:
                player_collector.close()

            db.close()

    @staticmethod
    def _rated_result_ids(db, result_ids, players):
        """Results with actual Diretta votes for this roster, across merged IDs.

        API votes, the opponent's votes, bench zeros and calendar rows cannot
        make an uncollected team look complete.
        """
        external_ids = [str(p.external_id) for p in players
                        if p.external_source == "diretta" and p.external_id]
        if not external_ids or not result_ids:
            return set()
        identities = db.query(PlayerExternalIdentity.player_id).filter(
            PlayerExternalIdentity.source == "diretta",
            PlayerExternalIdentity.external_id.in_(external_ids),
        )
        legacy = db.query(Player.id).filter(
            Player.external_source == "diretta", Player.external_id.in_(external_ids),
        )
        return {external_id for (external_id,) in db.query(Match.external_id).join(
            Appearance, Appearance.match_id == Match.id,
        ).filter(
            Match.external_source == "diretta", Match.external_id.in_(result_ids),
            Match.status == "completed", Appearance.source == "diretta",
            Appearance.rating.is_not(None),
            or_(Appearance.played.is_(True), Appearance.minutes > 0),
            or_(Appearance.player_id.in_(identities), Appearance.player_id.in_(legacy)),
        ).distinct().all()}

    @staticmethod
    def _overlap_date(value, days):
        return value - timedelta(days=days)

    @staticmethod
    def _new_result_ids(recent_result_ids, known_completed):
        return set(recent_result_ids) - set(known_completed)

    @staticmethod
    def _matches_player_name(query, candidate):
        def tokens(value):
            normalized = unicodedata.normalize(
                "NFKD", (value or "").translate(TRANSLITERATION).casefold()
            )
            plain = "".join(
                char for char in normalized
                if not unicodedata.combining(char)
            )
            return set(re.findall(r"[a-z0-9]+", plain))

        requested = tokens(query)
        available = tokens(candidate)
        return bool(requested and requested <= available)

    @staticmethod
    def _is_recent(value, hours, now=None):
        now = now or datetime.utcnow()
        return value >= now - timedelta(hours=hours)

    @staticmethod
    def _latest_start(configured, delta_start):
        if configured is None:
            return delta_start
        if isinstance(configured, str):
            configured = date.fromisoformat(configured)
        return max(configured, delta_start)

    @staticmethod
    def _collect_player_with_retry(
        collector,
        player,
        retries=2,
        **options,
    ):
        last_error = None

        for attempt in range(1, retries + 2):
            try:
                collector.collect(player, **options)
                return attempt
            except Exception as error:
                last_error = error
                if attempt <= retries:
                    collector.close()
                    collector.start()

        raise last_error
