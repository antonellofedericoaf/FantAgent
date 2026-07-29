from app.collectors.manager import CollectorManager
from app.collectors.diretta.player_collector import PlayerCollector

from app.database.connection import SessionLocal

from app.database.repositories import (
    TeamRepository,
    PlayerRepository,
    PlayerMatchRepository,
    PlayerInjuryRepository,
    FixtureRepository,
)


class CollectService:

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
    ):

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
            matched_player_names = []

            player_collector = (
                PlayerCollector()
                if (
                    collect_player_matches
                    or collect_injuries
                )
                else None
            )

            if player_collector:
                player_collector.start()

            for collector in results:

                result = collector["result"]

                players = result.get("players")
                fixtures = result.get("fixtures") or []

                if fixtures:
                    fixture_inserted, fixture_updated = (
                        fixture_repo.save_all(fixtures)
                    )
                    fixtures_collected += len(fixtures)
                    fixture_rows_inserted += fixture_inserted
                    fixture_rows_updated += fixture_updated

                if not players:
                    continue

                for player in players:

                    profile_collected = False

                    if (
                        player_collector
                        and player.external_source == "diretta"
                        and player.profile_url
                        and (
                            player_limit is None
                            or players_processed < player_limit
                        )
                        and (
                            player_name is None
                            or player_name.casefold()
                            in player.name.casefold()
                        )
                    ):
                        try:
                            player_collector.collect(
                                player,
                                season=season,
                                friendlies_only=friendlies_only,
                                official_only=official_only,
                                competition_scope=competition_scope,
                                from_date=from_date,
                                to_date=to_date,
                                collect_injuries=collect_injuries,
                                collect_matches=(
                                    collect_player_matches
                                ),
                            )
                            players_processed += 1
                            profile_collected = True
                            matched_player_names.append(
                                player.name
                            )
                            matches_collected += len(
                                player.matches
                            )
                            injuries_collected += len(
                                player.injuries
                            )
                        except Exception as error:
                            player_errors.append({
                                "player": player.name,
                                "error": str(error),
                            })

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
                        match_rows_inserted += match_inserted
                        match_rows_updated += match_updated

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
                        injury_rows_inserted += injury_inserted
                        injury_rows_updated += injury_updated

                    if collect_injuries and profile_collected:
                        db_player = (
                            player_repo.get_by_external_id(
                                player.external_source,
                                player.external_id,
                            )
                        )
                        injury_repo.mark_checked(db_player.id)

                    if created:
                        inserted += 1
                    else:
                        updated += 1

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
                roster_activated += activated
                roster_deactivated += deactivated

            player_repo.commit()

            return {
                "team": team.name,
                "inserted": inserted,
                "updated": updated,
                "players_processed": players_processed,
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
                "matched_players": matched_player_names,
                "player_errors": player_errors,
            }

        finally:

            if player_collector:
                player_collector.close()

            db.close()
