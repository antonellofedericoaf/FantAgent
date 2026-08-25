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
            team_lineups = defaultdict(list)
            match_ids = {row[0].id for row in rows}
            if match_ids:
                lineup_rows = (
                    db.query(MatchTeamLineup)
                    .filter(MatchTeamLineup.match_id.in_(match_ids))
                    .all()
                )
                for lineup in lineup_rows:
                    if not same_team(lineup.team_name, team_name):
                        continue
                    for item in (lineup.raw_data or {}).get("players", []):
                        source_player = item.get("player") or {}
                        name = source_player.get("name")
                        if name:
                            team_lineups[lineup.match_id].append(
                                {"name": name}
                            )
            team_names = {
                team.id: team.name for team in db.query(Team).all()
            }

            def belongs_to_team(match, player):
                lineup_players = team_lineups.get(match.id)
                if lineup_players:
                    return bool(TeamMatchService._find_lineup_player(
                        player.name, lineup_players
                    ))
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
            "pass_accuracy",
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
            "duels_won", "saves",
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
                    row[field]
                    for row in player_rows
                    if row.get(field) is not None
                ]
                result[field] = sum(values) if values else None
            ratings = [
                row["rating"]
                for row in player_rows
                if row.get("rating") is not None
            ]
            result["rating"] = (
                round(sum(ratings) / len(ratings), 2)
                if ratings else None
            )
            result["rating_sample_size"] = len(ratings)
            attempted = result.get("passes_attempted")
            completed = result.get("passes_completed")
            result["pass_accuracy"] = (
                round(completed / attempted * 100, 1)
                if attempted and completed is not None
                else None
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
