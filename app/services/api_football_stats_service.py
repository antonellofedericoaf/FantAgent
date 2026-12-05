from contextlib import contextmanager
from copy import copy

from sqlalchemy import or_, and_

from app.core.data_sources import ADVANCED_SOURCES, source_priority
from app.database.connection import SessionLocal
from app.database.models import (
    Appearance,
    AppearanceAdvancedStat,
    Match,
    Player,
    MatchTeamLineup,
    PlayerExternalIdentity,
    Team,
)
from collections import defaultdict
from app.normalization.team_names import same_team
from app.services.player_summary_service import PlayerSummaryService
from app.services.team_match_service import TeamMatchService


class ApiFootballStatsService:

    SORT_FIELDS = {
        "vt90", "vt90_calibrated",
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
        "duels_won", "duels_total", "duels_lost", "duels_won_percentage",
        "saves",
        "touches", "unsuccessful_touches", "possession_lost",
        "dispossessed", "ball_recoveries", "dribbles_attempted",
        "dribbles_successful", "dribble_accuracy", "fouls_committed", "fouls_suffered",
        "crosses_attempted", "crosses_accurate", "carry_distance", "blocks", "clearances", "dribbled_past", "offsides", "yellow_cards", "red_cards", "diretta_rating", "api_rating", "pass_accuracy", "shot_accuracy",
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
        batch = getattr(self, "_batch_snapshot", None)
        if player_id is None and batch is not None and batch[0] == (
            season, match_id, competition, friendlies_only, official_only,
        ):
            return self._select_rows(
                *batch[1], team_name, player_name, sort_by, order, limit,
            )
        db = SessionLocal()
        try:
            target_player_name = player_name
            if player_id is not None:
                target_player = db.get(Player, player_id)
                if target_player is None:
                    return []
                target_player_name = target_player.name

            dataset = self._load_dataset(
                db, season, match_id, competition,
                friendlies_only, official_only,
            )
            from app.services.roster_identity_service import RosterIdentityService
            from app.services.rating_comparison_service import RatingComparisonService
            reader=copy(self)
            reader._rosters=RosterIdentityService(db.get_bind()).load(season) if season else []
            reader._diretta_ratings=RatingComparisonService(db.get_bind()).load(season) if season else {}
            from app.services.vt90_service import Vt90Service
            reader._vt90_ratings=Vt90Service(db.get_bind()).load(season) if season else {}
            return reader._select_rows(
                *dataset, team_name, target_player_name, sort_by, order, limit,
            )
        finally:
            db.close()

    @contextmanager
    def read_batch(
        self, season=None, competition=None,
        friendlies_only=False, official_only=False,
    ):
        """Share one read snapshot across team views within this context only."""
        db = SessionLocal()
        try:
            dataset = self._load_dataset(
                db, season, None, competition,
                friendlies_only, official_only,
            )
        finally:
            db.close()
        reader = copy(self)
        from app.services.roster_identity_service import RosterIdentityService
        reader._rosters = RosterIdentityService(db.get_bind()).load(season) if season else []
        from app.services.rating_comparison_service import RatingComparisonService
        reader._diretta_ratings = RatingComparisonService(db.get_bind()).load(season) if season else {}
        from app.services.vt90_service import Vt90Service
        reader._vt90_ratings=Vt90Service(db.get_bind()).load(season) if season else {}
        reader._batch_snapshot = (
            (season, None, competition, friendlies_only, official_only),
            dataset,
        )
        try:
            yield reader
        finally:
            reader._batch_snapshot = None

    @staticmethod
    def _load_dataset(
        db, season, match_id, competition, friendlies_only, official_only,
    ):
        query = (
            db.query(
                Match,
                Player,
                Appearance,
                AppearanceAdvancedStat,
                PlayerExternalIdentity.external_id,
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
            .outerjoin(
                PlayerExternalIdentity,
                and_(PlayerExternalIdentity.player_id == Player.id,
                     PlayerExternalIdentity.source == Appearance.source),
            )
            .filter(
                Appearance.source.in_(ADVANCED_SOURCES),
                AppearanceAdvancedStat.source == Appearance.source,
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
        # Resolve the actual provider identity without extra per-player queries.
        # Player.external_id may still belong to another source after migration.
        identity_players = {
            (row[2].source, str(row[4])): row[1].id for row in rows if row[4] is not None
        }
        rows = [tuple(row[:4]) for row in rows]
        # Choose one provider for each stored match/player, retaining the
        # existing SQL ordering of the chosen rows.
        preferred = {}
        for row in rows:
            key = (row[0].id, row[1].id)
            current = preferred.get(key)
            if current is None or source_priority(row[2].source) < source_priority(current[2].source):
                preferred[key] = row
        rows = [
            row for row in rows
            if preferred[(row[0].id, row[1].id)] is row
        ]
        # Keep the lineup ownership explicit for every side of every
        # match.  Looking only at the requested team's lineup and then
        # falling back to Player.team_id can leak an opponent's stats
        # when the player's current team differs from the match lineup.
        team_lineups = defaultdict(list)
        match_ids = {row[0].id for row in rows}
        if match_ids:
            lineup_rows = (
                db.query(MatchTeamLineup)
                .filter(
                    MatchTeamLineup.match_id.in_(match_ids),
                    MatchTeamLineup.source.in_(ADVANCED_SOURCES),
                )
                .all()
            )
            for lineup in lineup_rows:
                for item in (lineup.raw_data or {}).get("players", []):
                    source_player = item.get("player") or {}
                    name = source_player.get("name")
                    if name:
                        team_lineups[(lineup.match_id, lineup.source)].append({
                            "name": name,
                            "player_id": identity_players.get((lineup.source, str(source_player.get("id")))),
                            "source_id": str(source_player.get("id"))
                            if source_player.get("id") is not None
                            else None,
                            "team": lineup.team_name,
                        })
        team_names = {
            team.id: team.name for team in db.query(Team).all()
        }

        return rows, team_lineups, team_names

    def _select_rows(
        self, rows, team_lineups, team_names, team_name,
        target_player_name, sort_by, order, limit,
    ):
        def belongs_to_team(match, player, appearance_source):
            lineup_players = []
            lineup_source = None
            providers = [appearance_source] + [
                source for source in sorted(ADVANCED_SOURCES, key=source_priority)
                if source != appearance_source
            ]
            for source in providers:
                candidates = team_lineups.get((match.id, source), [])
                if candidates:
                    lineup_players = candidates
                    lineup_source = source
                    break
            if lineup_players:
                player_source_id = (
                    str(player.external_id)
                    if player.external_source == lineup_source
                    and player.external_id is not None
                    else None
                )
                matching_rows = (
                    [row for row in lineup_players if row.get("player_id") == player.id]
                    or [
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
                # A stored provider lineup is authoritative for the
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
                and belongs_to_team(row[0], row[1], row[2].source)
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
        from app.services.roster_identity_service import RosterIdentityService
        season = getattr(rows[0][0], 'football_season', None) if rows else None
        rosters = getattr(self, '_rosters', None)
        if rosters is None:
            rosters = RosterIdentityService().load(season) if season else []
        serialized = RosterIdentityService.normalize(serialized, RosterIdentityService.team(rosters, team_name))
        from app.services.rating_comparison_service import RatingComparisonService
        ratings = getattr(self, '_diretta_ratings', None)
        if ratings is None:
            ratings = RatingComparisonService().load(season) if season else {}
        for row in serialized:
            row['diretta_rating'] = ratings.get(RatingComparisonService.key(row['player_id'], row['date'], row['home_team'], row['away_team']))
            row['api_rating'] = row['rating']
        from app.services.vt90_service import Vt90Service
        Vt90Service().enrich(serialized,season,lookup=getattr(self,'_vt90_ratings',None))
        unique = {}
        for row in serialized:
            key = (row['match_id'], row['player_id'])
            quality = sum(v is not None for v in row.values())
            if key not in unique or quality > unique[key][0]:
                unique[key] = (quality, row)
        serialized = [r for _, r in unique.values()]
        return self._sort(
            serialized,
            sort_by=sort_by,
            order=order,
        )[:limit]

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
            "dribble_accuracy", "duels_total", "duels_lost", "duels_won_percentage", "fouls_committed",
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
        rows=[r for r in rows if r.get('played') is True or (r.get('minutes') or 0)>0]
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
            "duels_won", "duels_total", "duels_lost", "saves", "touches", "unsuccessful_touches",
            "possession_lost", "dispossessed", "ball_recoveries",
            "dribbles_attempted", "dribbles_successful",
            "fouls_committed", "fouls_suffered", "crosses_attempted",
            "crosses_accurate", "carry_distance", "blocks", "clearances", "dribbled_past", "offsides", "yellow_cards", "red_cards", "goals_conceded",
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
            direct = [r['diretta_rating'] for r in player_rows if r.get('diretta_rating') is not None]
            result['diretta_rating'] = round(sum(direct)/len(direct),2) if direct else None
            result['diretta_rating_sample_size'] = len(direct)
            result['api_rating'] = result['rating']
            from app.services.vt90_service import Vt90Service
            result.update(Vt90Service.averages(player_rows))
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
            paired = [row for row in player_rows if row.get("duels_total") is not None and row.get("duels_won") is not None and 0 <= row["duels_won"] <= row["duels_total"]]
            denominator = sum(row["duels_total"] for row in paired)
            result["duels_won_percentage"] = round(100 * sum(row["duels_won"] for row in paired) / denominator, 1) if denominator else None
            result["duels_won_percentage_sample_size"] = len(paired)
            dribbles = result.get("dribbles_attempted")
            dribbles_won = result.get("dribbles_successful")
            result["dribble_accuracy"] = (
                round(dribbles_won / dribbles * 100, 1)
                if dribbles and dribbles_won is not None
                else None
            )
            crosses = result.get("crosses_attempted")
            crosses_accurate = result.get("crosses_accurate")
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
        duel = (raw.get("api_football") or {}).get("duels") or {}
        duel_total = raw.get("duelsTotal", duel.get("total"))
        if not isinstance(duel_total, (int,float)) or isinstance(duel_total,bool) or duel_total < 0:
            duel_total = None
        duel_won = stats.duels_won
        duel_valid = duel_total is not None and duel_won is not None and 0 <= duel_won <= duel_total

        games = (raw.get("api_football") or {}).get("games") or {}
        explicit_sv = ("rating" in games and games["rating"] is None
                       and (appearance.minutes or 0) > 0 and stats.rating is None)
        result = {
            "api_vote_status": "sv" if explicit_sv else "rated" if stats.rating is not None else "missing",
            "match_id": match.id,
            "source": getattr(appearance, "source", None),
            "home_team": match.home_team,
            "away_team": match.away_team,
            "football_season": getattr(match, "football_season", None),
            "played": getattr(appearance, "played", None),
            "player_status": getattr(player, "status", None),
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
            "duels_won": duel_won,
            "duels_total": duel_total,
            "duels_lost": duel_total-duel_won if duel_valid else None,
            "duels_won_percentage": round(100*duel_won/duel_total,1) if duel_valid and duel_total else None,
            'penalty_goals': raw.get('penaltyGoals', 0),
            "touches": raw.get("touches"),
            "unsuccessful_touches": raw.get("unsuccessfulTouch"),
            "possession_lost": raw.get("possessionLostCtrl"),
            "dispossessed": raw.get("dispossessed"),
            "ball_recoveries": raw.get("ballRecovery"),
            "dribbles_attempted": raw.get("totalContest"),
            "dribbles_successful": raw.get("wonContest"),
            "dribble_accuracy": round(100*raw["wonContest"]/raw["totalContest"],1) if raw.get("totalContest") and raw.get("wonContest") is not None else None,
            "fouls_committed": raw.get("fouls"),
            "fouls_suffered": raw.get("wasFouled"),
            "crosses_attempted": raw.get("totalCross"),
            "crosses_accurate": raw.get("accurateCross"),
            "carry_distance": raw.get("totalBallCarriesDistance"),
            "saves": raw.get("saves"),
            "goals_conceded": ((raw.get("api_football") or {}).get("goals") or {}).get("conceded"),
        }

        from app.services.football_display_service import player_statistics
        metrics = player_statistics(raw.get('api_football') or {}, {'minutes':appearance.minutes,'rating':stats.rating})
        for field in ['passes_completed','passes_failed','pass_accuracy_percentage','shots_on_target_percentage',
                      'blocks','clearances','dribbled_past','offsides','yellow_cards','red_cards']:
            if field in {'passes_completed','passes_failed'} and not raw.get('api_football'):
                continue
            result[field] = metrics.get(field)
        for field in ['dribbles_attempted','dribbles_successful','fouls_committed','fouls_suffered','saves','goals_conceded']:
            if metrics.get(field) is not None:result[field] = metrics[field]
        result['pass_accuracy'] = metrics.get('pass_accuracy_percentage')
        result['shot_accuracy'] = metrics.get('shots_on_target_percentage')
        return result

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
