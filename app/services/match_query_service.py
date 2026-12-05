from app.core.data_sources import ADVANCED_SOURCES, source_priority
from datetime import date
from app.normalization.team_names import (
    canonical_team_name,
    same_team,
)

from app.database.connection import SessionLocal
from app.database.models import (
    AppearanceAdvancedStat, Match, MatchTeamLineup, Player, Team,
)
from app.database.repositories import AppearanceRepository
from app.normalization.season import parse_diretta_date
from app.services.team_match_service import TeamMatchService


class MatchQueryService:

    def find(
        self,
        team_name: str,
        player_name=None,
        season=None,
        friendlies_only=False,
        official_only=False,
        competition_scope="club",
        competition=None,
        from_date=None,
        to_date=None,
        active_only=False,
        historical_roster=False,
        all_teams=False,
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
                competition=competition,
                active_only=active_only,
                historical_roster=historical_roster,
                all_teams=all_teams,
                fixture_team_name=(team_name if all_teams else None),
            )

            appearance_ids = [row[3].id for row in rows]
            advanced_rows = db.query(AppearanceAdvancedStat).filter(
                AppearanceAdvancedStat.appearance_id.in_(appearance_ids),
                AppearanceAdvancedStat.source.in_(ADVANCED_SOURCES),
            ).all()
            penalty_by_appearance = {
                row.appearance_id: (row.raw_stats or {}).get(
                    'penaltyGoals', 0
                )
                for row in advanced_rows
            }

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
                    "player_id": player.id,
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
                    "goals": self._best_count(
                        appearance,
                        stats,
                        "goals",
                    ),
                    'penalty_goals': penalty_by_appearance.get(
                        appearance.id
                    ),
                    "assists": self._best_count(
                        appearance,
                        stats,
                        "assists",
                    ),
                    "yellow_cards": (
                        stats.yellow_cards if stats else None
                    ),
                    "red_cards": (
                        stats.red_cards if stats else None
                    ),
                    "saves": stats.saves if stats else None,
                    "source": appearance.source,
                    "match_id": match.id,
                })

            self._enrich_from_lineups(
                db,
                results,
                season=season,
                competition_scope=competition_scope,
            )

            if all_teams:
                results = self._filter_team_players(
                    db, results, team_name
                )

            ordered = sorted(
                results,
                key=lambda item: (
                    parse_diretta_date(item["date"])
                    or date.min,
                    item["player"],
                    item["source"] == "diretta",
                ),
                reverse=True,
            )
            deduplicated = []
            seen = {}
            fallback_seen = {}
            for row in ordered:
                key = (
                    row["player"],
                    row["date"],
                    tuple(sorted((
                        canonical_team_name(row["home_team"]),
                        canonical_team_name(row["away_team"]),
                    ))),
                )
                fallback_key = (
                    row["player"],
                    row["date"],
                    row["score"],
                    row["competition_scope"],
                )
                existing = (
                    seen.get(key)
                    or fallback_seen.get(fallback_key)
                )
                if existing is not None:
                    existing_sources = set(
                        existing["source"].split("+")
                    )
                    row_sources = set(row["source"].split("+"))
                    if existing_sources != row_sources:
                        self._merge_sources(existing, row)
                        seen[key] = existing
                        continue
                seen[key] = row
                fallback_seen[fallback_key] = row
                deduplicated.append(row)
            from app.services.vt90_service import Vt90Service
            Vt90Service(db.get_bind()).enrich(deduplicated,season)
            return deduplicated
        finally:
            db.close()

    @staticmethod
    def _filter_team_players(db, rows, team_name):
        if not rows:
            return rows
        match_ids = {row["match_id"] for row in rows}
        from app.services.lineup_identity_service import LineupIdentityService
        identity = LineupIdentityService(db)
        lineups = {}
        for lineup in (
            db.query(MatchTeamLineup)
            .filter(MatchTeamLineup.match_id.in_(match_ids))
            .all()
        ):
            if not same_team(lineup.team_name, team_name):
                continue
            players = lineups.setdefault(lineup.match_id, [])
            for item in (lineup.raw_data or {}).get("players", []):
                source_player = item.get("player") or {}
                name = identity.player(lineup.source, source_player)["name"]
                if name:
                    players.append({"name": name})

        player_ids = {row["player_id"] for row in rows}
        current_teams = {
            player.id: team.name
            for player, team in (
                db.query(Player, Team)
                .join(Team, Team.id == Player.team_id)
                .filter(Player.id.in_(player_ids))
                .all()
            )
        }
        selected = []
        for row in rows:
            lineup_players = lineups.get(row["match_id"])
            if lineup_players:
                belongs = TeamMatchService._find_lineup_player(
                    row["player"], lineup_players
                )
            else:
                belongs = same_team(
                    current_teams.get(row["player_id"]), team_name
                )
            if belongs:
                selected.append(row)
        return selected

    @classmethod
    def _enrich_from_lineups(
        cls,
        db,
        rows,
        season=None,
        competition_scope="club",
    ):
        if not rows:
            return
        query = (
            db.query(Match, MatchTeamLineup)
            .join(
                MatchTeamLineup,
                MatchTeamLineup.match_id == Match.id,
            )
            .filter(MatchTeamLineup.source != "sofascore")
        )
        if season:
            query = query.filter(
                Match.football_season == season
            )
        if competition_scope != "all":
            query = query.filter(
                Match.competition_scope == competition_scope
            )
        from app.services.lineup_identity_service import LineupIdentityService
        identity = LineupIdentityService(db)
        lineups = {}
        for match, lineup in query.all():
            key = cls._lineup_match_key(
                match.date,
                match.home_team,
                match.away_team,
                cls._score(match),
            )
            target = lineups.setdefault(key, [])
            for index, item in enumerate(
                (lineup.raw_data or {}).get("players", [])
            ):
                source_player = item.get("player") or {}
                name = identity.player(lineup.source, source_player)["name"]
                if not name:
                    continue
                target.append({
                    "name": name,
                    "team": lineup.team_name,
                    "lineup_order": index,
                    "source": lineup.source,
                    "lineup_position": (
                        item.get("position")
                        or source_player.get("position")
                    ),
                    "substitute": bool(
                        item.get("substitute", False)
                    ),
                })

        for row in rows:
            key = cls._lineup_match_key(
                row.get("date"),
                row.get("home_team"),
                row.get("away_team"),
                row.get("score"),
            )
            lineup_player = TeamMatchService._find_lineup_player(
                row.get("player"),
                lineups.get(key, []),
            )
            if not lineup_player:
                continue
            is_starter = not lineup_player["substitute"]
            row["starter"] = is_starter
            if is_starter:
                row["played"] = True
                row["on_bench"] = False
            elif row.get("played"):
                row["on_bench"] = False
            else:
                row["on_bench"] = True
            row["lineup_source"] = lineup_player["source"]
            row["lineup_order"] = lineup_player[
                "lineup_order"
            ]

    @staticmethod
    def _lineup_match_key(date_value, home, away, score):
        return (
            date_value,
            tuple(sorted((
                canonical_team_name(home),
                canonical_team_name(away),
            ))),
            score,
        )

    @staticmethod
    def _parse_iso_date(value):
        if value is None or isinstance(value, date):
            return value
        return date.fromisoformat(value)

    @staticmethod
    def _best_count(appearance, stats, field):
        values = [
            value
            for value in (
                getattr(appearance, field, None),
                getattr(stats, field, None) if stats else None,
            )
            if value is not None
        ]
        return max(values) if values else None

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

    @staticmethod
    def _merge_sources(primary, secondary):
        primary["played"] = bool(primary.get("played") or secondary.get("played"))
        if primary["played"]:
            primary["on_bench"] = False
        if secondary.get("starter") is True:
            primary["starter"] = True
            primary["on_bench"] = False
        if (
            (primary.get("minutes") or 0) == 0
            and (secondary.get("minutes") or 0) > 0
        ):
            primary["minutes"] = secondary["minutes"]
        for field in (
            "rating",
            "goals",
            'penalty_goals',
            "assists",
            "yellow_cards",
            "red_cards",
            "saves",
            "substituted_in_minute",
            "substituted_out_minute",
        ):
            if (
                primary.get(field) is None
                and secondary.get(field) is not None
            ):
                primary[field] = secondary[field]
        sources = {
            *str(primary.get("source") or "").split("+"),
            *str(secondary.get("source") or "").split("+"),
        }
        primary["source"] = "+".join(
            sorted(source for source in sources if source)
        )
