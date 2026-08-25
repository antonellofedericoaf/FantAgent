import json

from app.collectors.diretta.league_collector import (
    DirettaLeagueCollector,
)
from app.database.connection import SessionLocal
from app.database.models import (
    Appearance,
    Match,
    Player,
    PlayerInjury,
    PlayerTacticalProfile,
    Team,
)
from app.services.league_collect_service import (
    LeagueCollectService,
)


class LeagueStatusService:

    def find(
        self,
        league_name,
        season=None,
        team_name=None,
        errors_only=False,
        incomplete_only=False,
        checkpoint_only=False,
        league_teams=None,
        database_rows=None,
    ):
        path = LeagueCollectService._checkpoint_path(
            league_name,
            season,
        )
        checkpoint = (
            json.loads(path.read_text(encoding="utf-8"))
            if path.exists()
            else {
                "league": league_name,
                "season": season,
                "status": None,
                "teams": {},
            }
        )
        checkpoint_teams = checkpoint.get("teams", {})

        if checkpoint_only:
            names = list(checkpoint_teams)
            database = {}
        else:
            discovered = (
                league_teams
                if league_teams is not None
                else [
                    team.name
                    for team in (
                        DirettaLeagueCollector().collect(
                            league_name
                        )
                    )
                ]
            )
            names = list(dict.fromkeys(
                [*discovered, *checkpoint_teams]
            ))
            database = (
                database_rows
                if database_rows is not None
                else self._database_rows(names, season)
            )

        rows = []
        for name in names:
            checkpoint_data = checkpoint_teams.get(
                name,
                {},
            )
            db_data = database.get(name, {})
            status = checkpoint_data.get("status")
            if not status:
                status = (
                    "imported_before_checkpoint"
                    if db_data.get("active_players", 0)
                    else "not_imported"
                )

            row = {
                "team": name,
                "status": status,
                "source": (
                    "checkpoint"
                    if checkpoint_data
                    else (
                        "database"
                        if db_data
                        else "none"
                    )
                ),
                "active_players": self._prefer(
                    db_data,
                    checkpoint_data,
                    "active_players",
                ),
                "players_succeeded": self._prefer(
                    checkpoint_data,
                    db_data,
                    "players_succeeded",
                    default=0,
                ),
                "matches_collected": self._prefer(
                    checkpoint_data,
                    db_data,
                    "matches_collected",
                    default=0,
                ),
                "season_profiles": db_data.get(
                    "players_succeeded",
                ),
                "season_matches": db_data.get(
                    "matches_collected",
                ),
                "season_coverage": db_data.get(
                    "data_coverage",
                ),
                "previous_season": db_data.get(
                    "previous_season",
                ),
                "previous_season_profiles": db_data.get(
                    "previous_season_profiles",
                ),
                "previous_season_matches": db_data.get(
                    "previous_season_matches",
                ),
                "previous_season_coverage": db_data.get(
                    "previous_season_coverage",
                ),
                "injuries_collected": self._prefer(
                    db_data,
                    checkpoint_data,
                    "injuries_collected",
                    default=0,
                ),
                "tactical_matched": self._prefer(
                    db_data,
                    checkpoint_data,
                    "tactical_matched",
                    default=0,
                ),
                "data_coverage": self._prefer(
                    checkpoint_data,
                    db_data,
                    "data_coverage",
                ),
                "player_errors": checkpoint_data.get(
                    "player_errors",
                    0,
                ),
                "tactical_error": checkpoint_data.get(
                    "tactical_error"
                ),
                "error": checkpoint_data.get("error"),
                "started_at": checkpoint_data.get(
                    "started_at"
                ),
                "finished_at": checkpoint_data.get(
                    "finished_at"
                ),
            }
            if (
                team_name
                and team_name.casefold()
                not in name.casefold()
            ):
                continue
            if errors_only and not self._has_errors(row):
                continue
            if (
                incomplete_only
                and status in {
                    "completed",
                    "imported_before_checkpoint",
                }
            ):
                continue
            rows.append(row)

        rows.sort(key=lambda row: row["team"].casefold())
        statuses = (
            "completed",
            "imported_before_checkpoint",
            "not_imported",
            "partial",
            "failed",
            "running",
        )
        counts = {
            status: sum(
                row["status"] == status
                for row in rows
            )
            for status in statuses
        }
        return {
            "league": checkpoint.get(
                "league",
                league_name,
            ),
            "season": checkpoint.get(
                "season",
                season,
            ),
            "run_status": checkpoint.get("status"),
            "created_at": checkpoint.get("created_at"),
            "updated_at": checkpoint.get("updated_at"),
            "checkpoint": str(path),
            "checkpoint_exists": path.exists(),
            "counts": counts,
            "teams": rows,
        }

    @staticmethod
    def _prefer(
        database,
        checkpoint,
        key,
        default=None,
    ):
        if key in database:
            return database[key]
        return checkpoint.get(key, default)

    @staticmethod
    def _database_rows(team_names, season):
        db = SessionLocal()
        try:
            results = {}
            for name in team_names:
                team = (
                    db.query(Team)
                    .filter(Team.name.ilike(name))
                    .first()
                )
                if team is None:
                    continue

                players = (
                    db.query(Player.id)
                    .filter(
                        Player.team_id == team.id,
                        Player.status == "ACTIVE",
                        Player.external_source == "diretta",
                    )
                    .all()
                )
                player_ids = [row[0] for row in players]
                if not player_ids:
                    continue

                appearances = (
                    db.query(
                        Appearance.player_id,
                        Appearance.id,
                    )
                    .join(
                        Match,
                        Match.id == Appearance.match_id,
                    )
                    .filter(
                        Appearance.player_id.in_(
                            player_ids
                        ),
                        Match.status == "completed",
                        Match.competition_scope == "club",
                    )
                )
                if season:
                    appearances = appearances.filter(
                        Match.football_season == season
                    )
                appearance_rows = appearances.all()
                profiles = len({
                    row[0]
                    for row in appearance_rows
                })
                active = len(player_ids)
                previous_season = (
                    LeagueCollectService._previous_season(
                        season
                    )
                    if season
                    else None
                )
                previous_rows = []
                if previous_season:
                    previous_rows = (
                        db.query(
                            Appearance.player_id,
                            Appearance.id,
                        )
                        .join(
                            Match,
                            Match.id == Appearance.match_id,
                        )
                        .filter(
                            Appearance.player_id.in_(
                                player_ids
                            ),
                            Match.status == "completed",
                            Match.competition_scope == "club",
                            Match.football_season
                            == previous_season,
                        )
                        .all()
                    )
                previous_profiles = len({
                    row[0]
                    for row in previous_rows
                })
                results[name] = {
                    "active_players": active,
                    "players_succeeded": profiles,
                    "matches_collected": len(
                        appearance_rows
                    ),
                    "injuries_collected": (
                        db.query(PlayerInjury)
                        .filter(
                            PlayerInjury.player_id.in_(
                                player_ids
                            )
                        )
                        .count()
                    ),
                    "tactical_matched": (
                        db.query(PlayerTacticalProfile)
                        .filter(
                            PlayerTacticalProfile.player_id.in_(
                                player_ids
                            )
                        )
                        .count()
                    ),
                    "data_coverage": round(
                        profiles / active * 100,
                        1,
                    ),
                    "previous_season": previous_season,
                    "previous_season_profiles": (
                        previous_profiles
                    ),
                    "previous_season_matches": len(
                        previous_rows
                    ),
                    "previous_season_coverage": round(
                        previous_profiles / active * 100,
                        1,
                    ),
                }
            return results
        finally:
            db.close()

    @staticmethod
    def _has_errors(row):
        return bool(
            row["status"] in {"partial", "failed"}
            or row["player_errors"]
            or row["tactical_error"]
            or row["error"]
        )
