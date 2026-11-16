from sqlalchemy import or_

from app.database.connection import SessionLocal
from app.database.models import (
    Appearance,
    AppearanceAdvancedStat,
    Match,
    Player,
    MatchTeamLineup,
    Team,
)
from collections import defaultdict
from app.normalization.team_names import same_team
from app.services.player_summary_service import PlayerSummaryService
from app.services.team_match_service import TeamMatchService


class SofascoreStatsService:

    SORT_FIELDS = {
        "date",
        "player",
        "position",
        "minutes",
        "goals",
        'penalty_goals',
        "assists",
        "rating",
        "passes_attempted",
        "passes_completed",
        "passes_failed",
        "key_passes",
        "shots",
        "shots_on_target",
        "tackles",
        "interceptions",
        "duels_won",
        "saves",
        "touches", "unsuccessful_touches", "possession_lost",
        "dispossessed", "ball_recoveries", "dribbles_attempted",
        "dribbles_successful", "fouls_committed", "fouls_suffered",
        "crosses_attempted", "crosses_accurate", "carry_distance",
    }

    def list(
        self,
        team_name,
        season=None,
        match_id=None,
        player_name=None,
        competition=None,
        friendlies_only=False,
        official_only=False,
        player_id=None,
        sort_by="date",
        order="desc",
        limit=100,
    ):
        self._validate_sort(sort_by, order)
        db = SessionLocal()
        try:
            target_player_name = player_name
            if player_id is not None:
                target_player = db.get(Player, player_id)
                if target_player is None:
                    return []
                target_player_name = target_player.name

            query = (
                db.query(
                    Match,
                    Player,
                    Appearance,
                    AppearanceAdvancedStat,
                )
                .join(
                    Appearance,
                    Appearance.match_id == Match.id,
                )
                .join(
                    Player,
                    Player.id == Appearance.player_id,
                )
                .join(
                    AppearanceAdvancedStat,
                    AppearanceAdvancedStat.appearance_id
                    == Appearance.id,
                )
                .filter(
                    Appearance.source == "sofascore",
                    AppearanceAdvancedStat.source
                    == "sofascore",
                )
            )
            if season:
                query = query.filter(
                    Match.football_season == season
                )
            if competition:
                query = query.filter(
                    Match.competition.ilike(f"%{competition}%")
                )
            if friendlies_only:
                query = query.filter(Match.is_friendly.is_(True))
            if official_only:
                query = query.filter(Match.is_friendly.is_(False))
            if match_id:
                query = query.filter(Match.id == match_id)
            rows = (
                query.order_by(
                    Match.kickoff_at.desc(),
                    AppearanceAdvancedStat.rating.desc(),
                    Player.name,
                )
                .all()
            )
            # Keep the lineup ownership explicit for every side of every
            # match.  Looking only at the requested team's lineup and then
            # falling back to Player.team_id can leak an opponent's stats
            # when the player's current team differs from the match lineup.
            team_lineups = defaultdict(list)
            match_ids = {row[0].id for row in rows}
            if match_ids:
                lineup_rows = (
                    db.query(MatchTeamLineup)
                    .filter(MatchTeamLineup.match_id.in_(match_ids))
                    .all()
                )
                for lineup in lineup_rows:
                    for item in (lineup.raw_data or {}).get("players", []):
                        source_player = item.get("player") or {}
                        name = source_player.get("name")
                        if name:
                            team_lineups[lineup.match_id].append({
                                "name": name,
                                "source_id": str(source_player.get("id"))
                                if source_player.get("id") is not None
                                else None,
                                "team": lineup.team_name,
                            })
            team_names = {
                team.id: team.name for team in db.query(Team).all()
            }

            def belongs_to_team(match, player):
                lineup_players = team_lineups.get(match.id, [])
                if lineup_players:
                    player_source_id = (
                        str(player.external_id)
                        if player.external_source == "sofascore"
                        and player.external_id is not None
                        else None
                    )
                    matching_rows = (
                        [
                            row for row in lineup_players
                            if player_source_id
                            and row.get("source_id") == player_source_id
                        ]
                        or [
                            row for row in lineup_players
                            if TeamMatchService._find_lineup_player(
                                player.name, [row]
                            )
                        ]
                    )
                    # A stored SofaScore lineup is authoritative for the
                    # side of the match.  Never fall back to Player.team_id
                    # when the lineup exists: that field is a current/global
                    # value and can be stale after transfers or roster syncs.
                    return any(
                        same_team(row["team"], team_name)
                        for row in matching_rows
                    )
                return same_team(
                    team_names.get(player.team_id), team_name
                )

            serialized = [
                self._serialize(*row)
                for row in rows
                if (
                    (row[3].raw_stats or {})
                    and (
                        same_team(row[0].home_team, team_name)
                        or same_team(row[0].away_team, team_name)
                    )
                    and belongs_to_team(row[0], row[1])
                    and (
                        not target_player_name
                        or PlayerSummaryService._same_person(
                            row[1].name, target_player_name
                        )
                        or target_player_name.casefold()
                        in row[1].name.casefold()
                    )
                )
            ]
            return self._sort(
                serialized,
                sort_by=sort_by,
                order=order,
            )[:limit]
        finally:
            db.close()
    def aggregate(
        self,
        team_name,
        season=None,
        player_name=None,
        competition=None,
        friendlies_only=False,
        official_only=False,
        sort_by="rating",
        player_id=None,
        order="desc",
    ):
        allowed = self.SORT_FIELDS | {
            "appearances", "position", "rating_sample_size",
            "pass_accuracy", "shot_accuracy",
            "shot_conversion", "touches", "unsuccessful_touches",
            "possession_lost", "dispossessed", "ball_recoveries",
            "dribbles_attempted", "dribbles_successful",
            "dribble_accuracy", "fouls_committed",
            "fouls_suffered", "crosses_attempted",
            "crosses_accurate", "cross_accuracy",
            "carry_distance",
        }
        if sort_by not in allowed:
            raise ValueError(
                "Ordinamento aggregato non valido. Valori: "
                + ", ".join(sorted(allowed))
            )
        if order not in {"asc", "desc"}:
            raise ValueError("--order deve essere asc o desc.")
        rows = self.list(
            team_name=team_name,
            season=season,
            player_name=player_name,
            competition=competition,
            friendlies_only=friendlies_only,
            official_only=official_only,
            limit=1_000_000,
            player_id=player_id,
        )
        grouped = defaultdict(list)
        for row in rows:
            grouped[(
                row.get("player_id"), row["player"],
                row.get("position"),
            )].append(row)

        totals = []
        summed_fields = (
            'minutes', 'goals', 'penalty_goals', 'assists', 'passes_attempted',
            "passes_completed", "passes_failed", "key_passes",
            "shots", "shots_on_target", "tackles", "interceptions",
            "duels_won", "saves", "touches", "unsuccessful_touches",
            "possession_lost", "dispossessed", "ball_recoveries",
            "dribbles_attempted", "dribbles_successful",
            "fouls_committed", "fouls_suffered", "crosses_attempted",
            "crosses_accurate", "carry_distance",
        )
        coverage_fields = (
            "key_passes", *summed_fields[14:],
        )
        for (player_id, player, position), player_rows in grouped.items():
            result = {
                "player": player,
                "position": position,
                "player_id": player_id,
                "appearances": len(player_rows),
            }
            for field in summed_fields:
                values = [
                    row.get(field)
                    for row in player_rows
                    if row.get(field) is not None
                ]
                result[field] = sum(values) if values else None
                if field in coverage_fields:
                    result[f"{field}_sample_size"] = len(values)
            ratings = [
                row["rating"]
                for row in player_rows
                if row.get("rating") is not None
            ]
            result["rating"] = (
                round(sum(ratings) / len(ratings), 2)
                if ratings else None
            )
            shots = result.get("shots")
            shots_on_target = result.get("shots_on_target")
            goals = result.get("goals")
            result["shot_accuracy"] = (
                round(shots_on_target / shots * 100, 1)
                if shots and shots_on_target is not None
                else None
            )
            result["shot_conversion"] = (
                round(goals / shots_on_target * 100, 1)
                if shots_on_target and goals is not None
                else None
            )
            result["rating_sample_size"] = len(ratings)
            attempted = result.get("passes_attempted")
            completed = result.get("passes_completed")
            result["pass_accuracy"] = (
                round(completed / attempted * 100, 1)
                if attempted and completed is not None
                else None
            )
            dribbles = result.get("dribbles_attempted")
            dribbles_won = result.get("dribbles_successful")
            if dribbles and dribbles_won is None:
                dribbles_won = 0
                result["dribbles_successful"] = 0
                result["dribbles_successful_sample_size"] = (
                    result.get("dribbles_attempted_sample_size", 0)
                )
            result["dribble_accuracy"] = (
                round(dribbles_won / dribbles * 100, 1)
                if dribbles and dribbles_won is not None
                else None
            )
            crosses = result.get("crosses_attempted")
            crosses_accurate = result.get("crosses_accurate")
            if crosses and crosses_accurate is None:
                crosses_accurate = 0
                result["crosses_accurate"] = 0
                result["crosses_accurate_sample_size"] = (
                    result.get("crosses_attempted_sample_size", 0)
                )
            result["cross_accuracy"] = (
                round(crosses_accurate / crosses * 100, 1)
                if crosses and crosses_accurate is not None
                else None
            )
            if result.get("carry_distance") is not None:
                result["carry_distance"] = round(
                    result["carry_distance"], 1
                )
            totals.append(result)
        return self._sort(totals, sort_by=sort_by, order=order)

    @staticmethod
    def _serialize(match, player, appearance, stats):
        raw = stats.raw_stats or {}
        return {
            "match_id": match.id,
            "date": match.date,
            "kickoff_at": match.kickoff_at,
            "match": (
                f"{match.home_team} - {match.away_team}"
            ),
            "competition": match.competition,
            "player": player.name,
            'competition_scope': getattr(match, 'competition_scope', 'club'),
            'player_id': getattr(player, 'id', None),
            "position": getattr(player, "position", None),
            "starter": appearance.starter,
            "minutes": appearance.minutes,
            "goals": appearance.goals,
            "assists": appearance.assists,
            "rating": stats.rating,
            "passes_attempted": stats.passes_attempted,
            "passes_completed": stats.passes_completed,
            "passes_failed": stats.passes_failed,
            "key_passes": stats.key_passes,
            "shots": stats.shots,
            "shots_on_target": stats.shots_on_target,
            "tackles": stats.tackles,
            "interceptions": stats.interceptions,
            "duels_won": stats.duels_won,
            'penalty_goals': raw.get('penaltyGoals', 0),
            "touches": raw.get("touches"),
            "unsuccessful_touches": raw.get("unsuccessfulTouch"),
            "possession_lost": raw.get("possessionLostCtrl"),
            "dispossessed": raw.get("dispossessed"),
            "ball_recoveries": raw.get("ballRecovery"),
            "dribbles_attempted": raw.get("totalContest"),
            "dribbles_successful": raw.get("wonContest"),
            "fouls_committed": raw.get("fouls"),
            "fouls_suffered": raw.get("wasFouled"),
            "crosses_attempted": raw.get("totalCross"),
            "crosses_accurate": raw.get("accurateCross"),
            "carry_distance": raw.get("totalBallCarriesDistance"),
            "saves": raw.get("saves"),
        }

    @classmethod
    def _validate_sort(cls, sort_by, order):
        if sort_by not in cls.SORT_FIELDS:
            raise ValueError(
                "Ordinamento statistiche non valido. Valori: "
                + ", ".join(sorted(cls.SORT_FIELDS))
            )
        if order not in {"asc", "desc"}:
            raise ValueError("--order deve essere asc o desc.")

    @staticmethod
    def _sort(rows, sort_by, order):
        def value(row):
            current = (
                row.get("kickoff_at")
                if sort_by == "date"
                else row.get(sort_by)
            )
            if isinstance(current, str):
                return current.casefold()
            return current

        if order == "desc":
            return sorted(
                rows,
                key=lambda row: (
                    value(row) is not None,
                    value(row),
                ),
                reverse=True,
            )
        return sorted(
            rows,
            key=lambda row: (
                value(row) is None,
                value(row),
            ),
        )
