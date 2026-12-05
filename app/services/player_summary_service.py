from app.normalization.player_names import TRANSLITERATION
from collections import defaultdict
from datetime import date
import unicodedata

from sqlalchemy import text

from app.normalization.availability import (
    STATUS_INJURED,
    STATUS_NOT_CALLED,
    STATUS_SUSPENDED,
    STATUS_UNUSED_BENCH,
    availability_status,
)
from app.database.connection import SessionLocal
from app.database.models import (
    Appearance,
    Match,
    MatchTeamLineup,
    Player,
    PlayerTeamMembership,
    Team,
)
from app.normalization.season import football_season_date_range
from app.normalization.season import parse_diretta_date
from app.normalization.team_names import (
    canonical_team_name,
    same_team,
)
from app.services.match_query_service import MatchQueryService
from app.services.team_match_service import TeamMatchService


class PlayerSummaryService:

    SORT_FIELDS = {
        "minutes": "minutes",
        "starts": "starts",
        "goals": "goals",
        'penalty_goals': 'penalty_goals',
        "rating": "average_rating",
        "vt90": "vt90", "vt90_calibrated": "vt90_calibrated",
        "saves": "saves",
        "appearances": "appearances",
        "minutes_coverage": "minutes_coverage",
        "average_minutes": "average_minutes",
        "starter_percentage": "starter_percentage",
        "missed_matches": "missed_matches",
        "position": "position",
    }

    def summarize(
        self,
        team_name: str,
        season=None,
        player_name=None,
        friendlies_only=False,
        official_only=False,
        competition_scope="club",
        competition=None,
        from_date=None,
        to_date=None,
        sort_by="minutes",
        position=None,
    ):
        rows = MatchQueryService().find(
            team_name=team_name,
            player_name=player_name,
            season=season,
            friendlies_only=friendlies_only,
            official_only=official_only,
            competition_scope=competition_scope,
            competition=competition,
            from_date=from_date,
            to_date=to_date,
            active_only=not bool(season),
            all_teams=bool(season),
        )
        rows = [
            row for row in rows
            if (
                same_team(row.get("home_team"), team_name)
                or same_team(row.get("away_team"), team_name)
            )
        ]
        rows = self._include_lineup_only_starters(
            rows,
            team_name=team_name,
            season=season,
            player_name=player_name,
            friendlies_only=friendlies_only,
            official_only=official_only,
            competition_scope=competition_scope,
            competition=competition,
            from_date=from_date,
            to_date=to_date,
        )
        from app.services.roster_identity_service import RosterIdentityService
        roster = RosterIdentityService.team(RosterIdentityService().load(season), team_name) if season else None
        rows = RosterIdentityService.normalize(rows, roster)
        team_match_count = self._team_match_count(
            team_name=team_name,
            season=season,
            competition_scope=competition_scope,
            competition=competition,
            friendlies_only=friendlies_only,
            official_only=official_only,
            from_date=from_date,
            to_date=to_date,
        )
        grouped = {}
        for row in rows:
            player = row["player"]
            canonical = next(
                (known for known in grouped if self._same_person(known, player)),
                player,
            )
            grouped.setdefault(canonical, []).append(row)

        summaries = [
            self._summarize_player(
                player,
                self._dedupe_match_rows(player_rows),
                team_matches=team_match_count,
            )
            for player, player_rows in grouped.items()
        ]
        if season:
            summaries = [summary for summary in summaries if not (summary["appearances"] == 1 and summary["minutes"] == 0 and summary["minutes_sample_size"] == 0)]
        if not summaries:
            return []
        db = SessionLocal()
        try:
            roster_players = (
                db.query(Player)
                .join(Team, Team.id == Player.team_id)
                .filter(
                    Team.name.ilike(team_name),
                    Player.status == "ACTIVE",
                )
                .all()
            )
        finally:
            db.close()
        for summary in summaries:
            if summary.get("player_id") is not None:
                continue
            match = next((
                player for player in roster_players
                if self._same_person(player.name, summary["player"])
            ), None)
            if match:
                summary["player_id"] = match.id
        roster_context = self._roster_context(
            team_name,
            season,
            player_names={
                summary["player"] for summary in summaries
            },
        )
        for summary in summaries:
            summary.update(
                roster_context.get(summary["player"], {
                    "is_new_signing": False,
                    "from_team": None,
                    "joined_on": None,
                })
            )
        if position:
            summaries = [
                summary
                for summary in summaries
                if self._position_group(
                    summary.get("position")
                ) == position.casefold()
            ]
        verified_statuses = self._verified_statuses(
            team_name
        )

        for summary in summaries:
            verified = verified_statuses.get(
                summary["player"]
            )
            if not verified:
                continue

            summary["current_status"] = verified["status"]
            summary["currently_injured"] = (
                verified["status"] == STATUS_INJURED
            )
            summary["availability_source"] = (
                "injury_history"
            )
            summary["availability_checked_at"] = (
                verified["checked_at"]
            )

        sort_field = self.SORT_FIELDS.get(
            sort_by,
            "minutes",
        )

        if sort_by == "position":
            return sorted(
                summaries,
                key=lambda item: (
                    self._position_rank(
                        item.get("position")
                    ),
                    item["player"].casefold(),
                ),
            )

        return sorted(
            summaries,
            key=lambda item: (
                item[sort_field] is not None,
                item[sort_field] or 0,
                item["minutes"],
                item["player"],
            ),
            reverse=True,
        )

    @staticmethod
    def _name_tokens(value):
        text = unicodedata.normalize("NFKD", (value or "").translate(TRANSLITERATION))
        text = "".join(character for character in text if not unicodedata.combining(character)).casefold()
        text = text.translate(str.maketrans({"ø": "o", "ł": "l", "đ": "d", "ð": "d", "þ": "th", "æ": "ae", "œ": "oe", "ı": "i"}))
        return {token for token in "".join(character if character.isalnum() else " " for character in text).split() if len(token) > 1}

    @classmethod
    def _same_person(cls, left, right):
        left_tokens = cls._name_tokens(left)
        right_tokens = cls._name_tokens(right)
        if len(left_tokens) < 2 or len(right_tokens) < 2:
            return left_tokens == right_tokens
        return left_tokens == right_tokens or left_tokens.issubset(right_tokens) or right_tokens.issubset(left_tokens)

    @staticmethod
    def _dedupe_match_rows(rows):
        """Keep the richest row across equivalent source fixtures."""
        selected = []
        for row in rows:
            quality = (
                row.get("minutes") is not None,
                row.get("player_id") is not None,
                row.get("rating") is not None,
                not str(row.get("source") or "").endswith("_lineup"),
            )
            equivalent_index = next((
                index
                for index, (_, current) in enumerate(selected)
                if row.get("date") == current.get("date")
                and (
                    (
                        same_team(row.get("home_team"), current.get("home_team"))
                        and same_team(row.get("away_team"), current.get("away_team"))
                    )
                    or (
                        same_team(row.get("home_team"), current.get("away_team"))
                        and same_team(row.get("away_team"), current.get("home_team"))
                    )
                )
            ), None)
            if equivalent_index is None:
                selected.append((quality, row))
            else:
                current_quality, current = selected[equivalent_index]
                merged = dict(current)
                TeamMatchService._merge_player(merged, row)
                merged_quality = (
                    merged.get("minutes") is not None,
                    merged.get("player_id") is not None,
                    merged.get("rating") is not None,
                    not str(merged.get("source") or "").endswith("_lineup"),
                )
                selected[equivalent_index] = (
                    max(current_quality, quality, merged_quality),
                    merged,
                )
        return [item[1] for item in selected]

    @staticmethod
    def _season_roster_names(team_name, season):
        db = SessionLocal()
        try:
            values = db.execute(text("""
                SELECT p.name
                FROM player_team_seasons pts
                JOIN teams t ON t.id = pts.team_id
                JOIN players p ON p.id = pts.player_id
                WHERE lower(t.name) = lower(:team_name)
                  AND pts.season = :season
                  AND pts.appearances >= 2
            """), {"team_name": team_name, "season": season}).all()
            return {value[0] for value in values}
        finally:
            db.close()

    @staticmethod
    def _is_historical_season(season):
        if not season:
            return False
        try:
            end_year = int(str(season).split("-")[1])
        except (IndexError, TypeError, ValueError):
            return False
        return date.today() > date(end_year, 7, 31)

    @classmethod
    def _include_lineup_only_starters(
        cls,
        rows,
        team_name,
        season=None,
        player_name=None,
        friendlies_only=False,
        official_only=False,
        competition_scope="club",
        competition=None,
        from_date=None,
        to_date=None,
    ):
        """Add confirmed starters that have no linked Appearance yet.

        Match detail can display these players directly from a source lineup.
        Adding equivalent lightweight rows here keeps season totals coherent
        without inventing minutes or other statistics that were not supplied.
        """
        db = SessionLocal()
        try:
            query = (
                db.query(Match, MatchTeamLineup)
                .join(
                    MatchTeamLineup,
                    MatchTeamLineup.match_id == Match.id,
                )
                .filter(MatchTeamLineup.source != "sofascore")
            )
            if season:
                query = query.filter(Match.football_season == season)
            if competition_scope != "all":
                query = query.filter(
                    Match.competition_scope == competition_scope
                )
            if competition:
                query = query.filter(
                    Match.competition.ilike(f"%{competition}%")
                )
            if friendlies_only:
                query = query.filter(Match.is_friendly.is_(True))
            if official_only:
                query = query.filter(Match.is_friendly.is_(False))

            start = MatchQueryService._parse_iso_date(from_date)
            end = MatchQueryService._parse_iso_date(to_date)
            existing_by_match = defaultdict(list)
            for row in rows:
                key = MatchQueryService._lineup_match_key(
                    row.get("date"),
                    row.get("home_team"),
                    row.get("away_team"),
                    row.get("score"),
                )
                existing_by_match[key].append({
                    "name": row["player"],
                })

            from app.services.lineup_identity_service import LineupIdentityService
            identity = LineupIdentityService(db)
            added = set()
            for match, lineup in query.all():
                if not same_team(lineup.team_name, team_name):
                    continue
                match_date = parse_diretta_date(match.date)
                if start and (not match_date or match_date < start):
                    continue
                if end and (not match_date or match_date > end):
                    continue
                key = MatchQueryService._lineup_match_key(
                    match.date,
                    match.home_team,
                    match.away_team,
                    MatchQueryService._score(match),
                )
                candidates = existing_by_match[key]
                for item in (lineup.raw_data or {}).get("players", []):
                    if item.get("substitute", False):
                        continue
                    source_player = item.get("player") or {}
                    name = identity.player(lineup.source, source_player)["name"]
                    if not name:
                        continue
                    if player_name and (
                        not cls._same_person(player_name, name)
                    ):
                        continue
                    if TeamMatchService._find_lineup_player(
                        name,
                        candidates,
                    ):
                        continue
                    synthetic_key = (key, canonical_team_name(name))
                    if synthetic_key in added:
                        continue
                    added.add(synthetic_key)
                    candidates.append({"name": name})
                    rows.append({
                        "player_id": identity.player(lineup.source, source_player)["player_id"],
                        "player": name,
                        "position": (
                            item.get("position")
                            or source_player.get("position")
                        ),
                        "date": match.date,
                        "competition": match.competition,
                        "competition_scope": match.competition_scope,
                        "season": match.football_season,
                        "home_team": match.home_team,
                        "away_team": match.away_team,
                        "score": MatchQueryService._score(match),
                        "starter": True,
                        "played": True,
                        "on_bench": False,
                        "absence_status": None,
                        "minutes": None,
                        "rating": None,
                        "substituted_in_minute": None,
                        "substituted_out_minute": None,
                        "goals": None,
                        "assists": None,
                        "yellow_cards": None,
                        "red_cards": None,
                        "saves": None,
                        "source": f"{lineup.source}_lineup",
                        "match_id": match.id,
                    })
            return rows
        finally:
            db.close()

    @staticmethod
    def _roster_context(team_name, season, player_names=None):
        db = SessionLocal()
        try:
            team = db.query(Team).filter(
                Team.name.ilike(team_name)
            ).first()
            if team is None:
                return {}
            start = None
            if season:
                start = football_season_date_range(
                    season
                )[0]
            player_query = db.query(Player).filter(
                Player.team_id == team.id,
                Player.status == "ACTIVE",
            )
            if player_names:
                player_query = player_query.filter(
                    Player.name.in_(player_names)
                )
            players = player_query.all()
            previous_match_teams = (
                PlayerSummaryService
                ._previous_teams_from_matches(
                    db,
                    [player.id for player in players],
                    team.name,
                    season,
                )
            )
            player_ids = [player.id for player in players]
            current_memberships = {
                membership.player_id: membership
                for membership in (
                    db.query(PlayerTeamMembership)
                    .filter(
                        PlayerTeamMembership.player_id.in_(
                            player_ids
                        ),
                        PlayerTeamMembership.team_id == team.id,
                        PlayerTeamMembership.is_active.is_(True),
                    )
                    .order_by(
                        PlayerTeamMembership.first_seen_on.desc()
                    )
                    .all()
                )
            }
            previous_memberships = {}
            for membership, previous_team_row in (
                db.query(PlayerTeamMembership, Team)
                .join(
                    Team,
                    Team.id == PlayerTeamMembership.team_id,
                )
                .filter(
                    PlayerTeamMembership.player_id.in_(player_ids),
                    PlayerTeamMembership.team_id != team.id,
                    PlayerTeamMembership.is_active.is_(False),
                )
                .order_by(
                    PlayerTeamMembership.last_seen_on.desc(),
                    PlayerTeamMembership.first_seen_on.desc(),
                )
                .all()
            ):
                previous_memberships.setdefault(
                    membership.player_id,
                    (membership, previous_team_row),
                )
            context = {}
            for player in players:
                current = current_memberships.get(player.id)
                previous = previous_memberships.get(player.id)
                joined_on = (
                    current.first_seen_on.isoformat()
                    if current else None
                )
                previous_match_team = (
                    previous_match_teams.get(player.id)
                )
                previous_team = (
                    previous_match_team
                    or (previous[1].name if previous else None)
                )
                is_new = bool(
                    current
                    and previous_team
                    and not same_team(previous_team, team.name)
                    and (start is None or joined_on >= start)
                )
                context[player.name] = {
                    "is_new_signing": is_new,
                    "from_team": (
                        previous_team
                        if is_new else None
                    ),
                    "joined_on": joined_on,
                }
            return context
        finally:
            db.close()

    @staticmethod
    def _previous_team_from_matches(
        db,
        player_id,
        current_team,
        season,
    ):
        return PlayerSummaryService._previous_teams_from_matches(
            db,
            [player_id],
            current_team,
            season,
        ).get(player_id)

    @staticmethod
    def _previous_teams_from_matches(
        db,
        player_ids,
        current_team,
        season,
    ):
        if not season or not player_ids:
            return {}
        try:
            start_year = int(season.split("-")[0])
        except (TypeError, ValueError):
            return {}
        previous_season = f"{start_year - 1}-{start_year}"
        rows = (
            db.query(Appearance.player_id, Match)
            .join(
                Match,
                Match.id == Appearance.match_id,
            )
            .filter(
                Appearance.player_id.in_(player_ids),
                Appearance.played.is_(True),
                Match.football_season == previous_season,
                Match.competition_scope == "club",
            )
            .all()
        )
        grouped = defaultdict(list)
        for player_id, match in rows:
            grouped[player_id].append(match)
        return {
            player_id: PlayerSummaryService._infer_previous_team(
                matches,
                current_team,
            )
            for player_id, matches in grouped.items()
        }

    @staticmethod
    def _infer_previous_team(records, current_team):
        if not records:
            return None

        counts = defaultdict(int)
        for match in records:
            for name in (match.home_team, match.away_team):
                canonical = canonical_team_name(name)
                if not canonical:
                    continue
                counts[canonical] += 1

        ordered = sorted(
            records,
            key=lambda match: (
                parse_diretta_date(match.date)
                or date.min
            ),
            reverse=True,
        )
        latest = ordered[0]
        if (
            same_team(latest.home_team, current_team)
            or same_team(latest.away_team, current_team)
        ):
            return current_team
        candidates = [
            name
            for name in (latest.home_team, latest.away_team)
            if not same_team(name, current_team)
        ]
        if not candidates:
            return current_team
        return max(
            candidates,
            key=lambda name: counts.get(
                canonical_team_name(name), 0
            ),
        )

    @staticmethod
    def _position_group(value):
        normalized = (value or "").casefold()
        if normalized in {"g", "p"} or any(
            word in normalized
            for word in ("port", "goalkeeper")
        ):
            return "goalkeeper"
        if normalized == "d" or any(
            word in normalized
            for word in ("dif", "defender", "back")
        ):
            return "defender"
        if normalized in {"c", "m"} or any(
            word in normalized
            for word in ("centr", "midfield")
        ):
            return "midfielder"
        if normalized in {"a", "f"} or any(
            word in normalized
            for word in ("att", "forward", "striker")
        ):
            return "forward"
        return "other"

    @classmethod
    def _position_rank(cls, value):
        return {
            "goalkeeper": 0,
            "defender": 1,
            "midfielder": 2,
            "forward": 3,
            "other": 4,
        }[cls._position_group(value)]

    @staticmethod
    def _team_match_count(
        team_name,
        season=None,
        competition_scope="club",
        competition=None,
        friendlies_only=False,
        official_only=False,
        from_date=None,
        to_date=None,
    ):
        from app.services.statistics_match_service import competition_key
        start = date.fromisoformat(from_date) if from_date else None
        end = date.fromisoformat(to_date) if to_date else None
        matches = TeamMatchService().list(
            team_name, season=season, scope=competition_scope,
        )
        selected = []
        for match in matches:
            if friendlies_only and not match.get("friendly"):
                continue
            if official_only and match.get("friendly"):
                continue
            if (
                competition
                and competition_key(match.get("competition"))
                != competition_key(competition)
            ):
                continue
            match_date = parse_diretta_date(match.get("date"))
            if start and (not match_date or match_date < start):
                continue
            if end and (not match_date or match_date > end):
                continue
            selected.append(match)
        return len(selected)

    @staticmethod
    def _summarize_player(player, rows, team_matches=None):
        latest_row = rows[0]
        team_matches = (
            len(rows) if team_matches is None
            else team_matches
        )
        latest_status = availability_status(latest_row)
        statuses = [
            availability_status(row)
            for row in rows
        ]
        played = [
            row
            for row in rows
            if row["played"]
        ]
        ratings = [
            row["rating"]
            for row in played
            if row["rating"] is not None
        ]
        appearances = len(played)
        starts = sum(
            row["starter"] is True
            for row in played
        )
        minutes_rows = [
            row
            for row in played
            if (
                row["minutes"] is not None
                and row["minutes"] > 0
            )
        ]
        minutes = sum(
            row["minutes"] for row in minutes_rows
        )
        missed_injured = sum(
            status == STATUS_INJURED for status in statuses
        )
        missed_suspended = sum(
            status == STATUS_SUSPENDED for status in statuses
        )
        missed_not_called = sum(
            status == STATUS_NOT_CALLED for status in statuses
        )
        missed_unused_bench = sum(
            status == STATUS_UNUSED_BENCH for status in statuses
        )
        missed_matches = (
            missed_injured
            + missed_suspended
            + missed_not_called
            + missed_unused_bench
        )

        from app.services.vt90_service import Vt90Service
        return {
            **Vt90Service.averages(played),
            "player_id": next((
                row.get("player_id") for row in rows
                if row.get("player_id") is not None
            ), None),
            "player": player,
            "position": rows[0]["position"],
            "observed_matches": len(rows),
            "team_matches": team_matches,
            "appearances": appearances,
            "starts": starts,
            "substitute_appearances": sum(
                row["starter"] is False
                for row in played
            ),
            "minutes": minutes,
            "minutes_sample_size": len(minutes_rows),
            "minutes_coverage": (
                round(
                    len(minutes_rows) / team_matches * 100,
                    1,
                )
                if team_matches
                else None
            ),
            "average_minutes": (
                round(minutes / len(minutes_rows), 1)
                if minutes_rows
                else None
            ),
            "starter_percentage": (
                round(starts / appearances * 100, 1)
                if appearances
                else None
            ),
            "missed_matches": missed_matches,
            "missed_technical_choice": (
                missed_not_called + missed_unused_bench
            ),
            "missed_injured": missed_injured,
            "missed_suspended": missed_suspended,
            "missed_not_called": missed_not_called,
            "missed_unused_bench": missed_unused_bench,
            "missed_reasons": {
                "technical_choice": (
                    missed_not_called + missed_unused_bench
                ),
                "injury": missed_injured,
                "suspension": missed_suspended,
                "not_called": missed_not_called,
                "unused_bench": missed_unused_bench,
            },
            "goals": sum(
                row["goals"] or 0
                for row in played
            ),
            'penalty_goals': sum(
                row.get('penalty_goals') or 0
                for row in played
            ),
            "assists": sum(
                row["assists"] or 0
                for row in played
            ),
            "yellow_cards": sum(
                row["yellow_cards"] or 0
                for row in played
            ),
            "red_cards": sum(
                row["red_cards"] or 0
                for row in played
            ),
            "saves": PlayerSummaryService._optional_sum(
                played,
                "saves",
            ),
            "average_rating": (
                round(sum(ratings) / len(ratings), 2)
                if ratings
                else None
            ),
            "not_called": sum(
                status == STATUS_NOT_CALLED
                for status in statuses
            ),
            "injured": sum(
                status == STATUS_INJURED
                for status in statuses
            ),
            "suspended": sum(
                status == STATUS_SUSPENDED
                for status in statuses
            ),
            "currently_injured": (
                latest_status == STATUS_INJURED
            ),
            "current_status": latest_status,
            "availability_source": "matches",
            "availability_checked_at": None,
            "unused_bench": sum(
                status == STATUS_UNUSED_BENCH
                for status in statuses
            ),
        }

    @staticmethod
    def _optional_sum(rows, field):
        values = [
            row[field]
            for row in rows
            if row[field] is not None
        ]

        return sum(values) if values else None

    @staticmethod
    def _verified_statuses(team_name):
        db = SessionLocal()
        try:
            from app.services.api_football_availability_service import ApiFootballAvailabilityService
            return ApiFootballAvailabilityService(db.get_bind()).current_statuses(team_name)
        finally:
            db.close()
