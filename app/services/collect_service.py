from app.normalization.player_names import TRANSLITERATION
from datetime import date, datetime, timedelta
import re
from time import sleep, perf_counter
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
        history_repair=False,
        force_ratings=False,
        repair_days=7,
    ):
        started = perf_counter()
        timings = {name:0.0 for name in ('roster','planning','profiles','persistence','lineups','checks','pauses')}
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

            roster_started = perf_counter()
            results = manager.collect_team(team_name)
            timings['roster'] += perf_counter()-roster_started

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
            deferred_history = deferred_cooldown = api_narrowed = profiles_skipped_api = 0
            match_rows_unchanged = fixture_rows_unchanged = 0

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
                missing_ratings = unknown_results = set()
                repair = plan = None
                successful = {}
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
                    fixture_rows_unchanged += getattr(fixture_repo, 'unchanged', 0)
                    db.commit()

                if (incremental and collect_player_matches and season and recent_result_ids
                        and from_date is None and to_date is None and player_name is None):
                    from app.services.diretta_repair_service import DirettaRepairService
                    planning_started = perf_counter()
                    repair = DirettaRepairService(db, season, team_name)
                    candidates = set(recent_result_ids) if force_ratings else unknown_results | missing_ratings
                    if history_repair:
                        from app.normalization.team_names import canonical_team_name
                        historical_ids = {m.external_id for m in db.query(Match).filter(
                            Match.external_source=="diretta", Match.football_season==season,
                            Match.status=="completed",
                        ).all() if m.external_id and canonical_team_name(team_name) in {
                            canonical_team_name(m.home_team),canonical_team_name(m.away_team)}}
                        candidates |= historical_ids if force_ratings else historical_ids - self._rated_result_ids(
                            db,list(historical_ids),players or [])
                    plan = repair.plan(candidates, players or [],
                        history=history_repair, force=force_ratings, recent_days=repair_days)
                    collect_all_profiles = bool(plan.fixtures)
                    rating_repair_from = plan.from_date
                    deferred_history += plan.deferred_history
                    deferred_cooldown += plan.deferred_cooldown
                    api_narrowed += plan.api_narrowed
                    timings['planning'] += perf_counter()-planning_started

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
                    targets = plan.targets_for(player) if plan is not None else None
                    collect_this_profile = bool(targets) if plan is not None else (
                        collect_all_profiles or existing_player is None
                    )
                    if plan is not None and plan.fixtures and not targets:
                        profiles_skipped_api += 1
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
                        profile_started = perf_counter()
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
                            if plan is not None:
                                dates = [parse_diretta_date(plan.fixtures[fid].date)
                                         for fid in targets if plan.fixtures[fid]]
                                dates = [d for d in dates if d]
                                effective_from_date = (min(dates)-timedelta(days=3)).isoformat() if dates else plan.from_date
                            elif incremental and from_date is None:
                                if not history_repair:
                                    floor = (date.today()-timedelta(days=repair_days)).isoformat()
                                    effective_from_date = max(effective_from_date, floor) if effective_from_date else floor
                                elif rating_repair_from:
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
                                **({'target_match_ids':targets} if plan is not None else {}),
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

                    if selected:
                        timings['profiles'] += perf_counter()-profile_started

                    persistence_started = perf_counter()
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
                            match_rows_unchanged += getattr(match_repo, 'unchanged', 0)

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
                            successful[str(player.external_id)] = targets or {m.external_match_id for m in player.matches}

                    except Exception as error:
                        db.rollback()
                        player_errors.append({
                            "player": player.name,
                            "stage": "persistence",
                            "attempts": 1,
                            "error": str(error),
                        })

                    timings['persistence'] += perf_counter()-persistence_started
                    if selected and delay:
                        pause_started = perf_counter()
                        sleep(delay)
                        timings['pauses'] += perf_counter()-pause_started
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
                    lineups_started = perf_counter()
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
                    timings['lineups'] += perf_counter()-lineups_started
                if repair is not None:
                    checks_started = perf_counter()
                    rated_now = self._rated_result_ids(db, list(plan.fixtures), players)
                    repair.finish(plan, players, successful, player_errors, rated_now,
                                  limited=player_limit is not None)
                    timings['checks'] += perf_counter()-checks_started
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
                "match_rows_unchanged": match_rows_unchanged,
                "fixture_rows_unchanged": fixture_rows_unchanged,
                "rating_repairs_deferred_history": deferred_history,
                "rating_repairs_deferred_cooldown": deferred_cooldown,
                "rating_repairs_api_narrowed": api_narrowed,
                "profiles_skipped_not_participant": profiles_skipped_api,
                "phase_seconds": {k:round(v,3) for k,v in timings.items()},
                "elapsed_seconds": round(perf_counter()-started,3),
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
