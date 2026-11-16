import unicodedata
from collections import defaultdict
from datetime import date

from app.analysis.starter_probability import (
    StarterProbabilityEngine,
)
from app.database.connection import SessionLocal
from app.database.models import (
    Player, PlayerTeamMembership, Team,
)
from app.database.models import Match
from app.database.repositories import (
    PlayerInjuryRepository,
    StarterPredictionRepository,
)
from app.services.season_roster_service import SeasonRosterService
from app.services.match_query_service import MatchQueryService
from app.services.player_availability_service import (
    PlayerAvailabilityService,
)
from app.normalization.team_names import same_team
from app.normalization.season import parse_diretta_date


class StarterPredictionService:

    MIN_PREVIOUS_TEAM_SAMPLE = 3
    def predict(
        self,
        team_name,
        season=None,
        official_only=False,
        friendlies_only=False,
        competition_scope="club",
        competition=None,
        position=None,
        include_no_data=False,
        save_snapshot=False,
        target_external_match_id=None,
        limit=None,
        engine=None,
    ):
        historical_season = self._is_historical_season(season)
        if historical_season:
            SeasonRosterService().sync(team_name, season)
        match_rows = MatchQueryService().find(
            team_name=team_name,
            season=season,
            official_only=official_only,
            friendlies_only=friendlies_only,
            competition_scope=competition_scope,
            competition=competition,
            active_only=True,
            historical_roster=historical_season,
        )
        grouped = defaultdict(list)
        for row in match_rows:
            grouped[row["player"]].append(row)

        historical_grouped = grouped
        if season:
            historical_rows = MatchQueryService().find(
                team_name=team_name,
                season=None,
                official_only=official_only,
                friendlies_only=friendlies_only,
                competition_scope=competition_scope,
                competition=competition,
                active_only=True,
            )
            historical_grouped = defaultdict(list)
            for row in historical_rows:
                historical_grouped[row["player"]].append(
                    row
                )

        db = SessionLocal()
        try:
            historical_season = False
            eligible_player_ids = set()
            if season:
                try:
                    start_year, end_year = map(int, season.split("-"))
                    season_start = date(start_year, 7, 1)
                    season_end = date(end_year, 6, 30)
                    historical_season = season_end < date.today()
                except (TypeError, ValueError):
                    season_start = season_end = None
                if historical_season:
                    eligible_player_ids = {
                        player_id
                        for (player_id,) in (
                            db.query(PlayerTeamMembership.player_id)
                            .join(Team, Team.id == PlayerTeamMembership.team_id)
                            .filter(
                                Team.name.ilike(team_name),
                                PlayerTeamMembership.first_seen_on <= season_end,
                                (PlayerTeamMembership.last_seen_on.is_(None))
                                | (PlayerTeamMembership.last_seen_on >= season_start),
                            )
                            .all()
                        )
                    }
            target_match = None
            if target_external_match_id:
                target_match = (
                    db.query(Match)
                    .filter(
                        Match.external_id
                        == target_external_match_id
                    )
                    .first()
                )
                if target_match is None:
                    raise ValueError(
                        "Partita bersaglio non trovata: "
                        f"{target_external_match_id}"
                    )

            if historical_season:
                player_ids = {
                    row["player_id"]
                    for row in match_rows
                }
                players = (
                    db.query(Player)
                    .filter(Player.id.in_(player_ids))
                    .all()
                )
            else:
                players = (
                    db.query(Player)
                    .join(Team, Player.team_id == Team.id)
                    .filter(
                        Team.name.ilike(team_name),
                        Player.status == "ACTIVE",
                        Player.external_source == "diretta",
                    )
                    .all()
                )
            target_team_id = (
                db.query(Team.id)
                .filter(Team.name.ilike(team_name))
                .scalar()
            )
            all_players = db.query(Player).all()
            deduplicated_players = []
            for candidate in players:
                duplicate_index = next((
                    index
                    for index, current in enumerate(deduplicated_players)
                    if self._same_person(candidate.name, current.name)
                ), None)
                if duplicate_index is None:
                    deduplicated_players.append(candidate)
                    continue
                current = deduplicated_players[duplicate_index]
                candidate_priority = (
                    candidate.external_source == "diretta",
                    candidate.team_id == target_team_id,
                    len(candidate.name or ""),
                )
                current_priority = (
                    current.external_source == "diretta",
                    current.team_id == target_team_id,
                    len(current.name or ""),
                )
                if candidate_priority > current_priority:
                    deduplicated_players[duplicate_index] = candidate
            players = deduplicated_players
            display_names = {}
            for selected_player in players:
                aliases = [
                    candidate
                    for candidate in all_players
                    if self._same_person(
                        selected_player.name, candidate.name
                    )
                ]
                if not aliases:
                    aliases = [selected_player]
                sofa_aliases = [
                    candidate for candidate in aliases
                    if candidate.external_source == "sofascore"
                ]
                display_player = max(
                    sofa_aliases or aliases,
                    key=lambda candidate: len(candidate.name or ""),
                )
                display_parts = (display_player.name or "").split()
                display_names[selected_player.id] = (
                    " ".join(display_parts[-1:] + display_parts[:-1])
                    if sofa_aliases and len(display_parts) > 1
                    else display_player.name
                )
        finally:
            db.close()

        statuses = PlayerAvailabilityService(
        ).current_statuses(
            team_name,
            on_date=(
                target_match.kickoff_at[:10]
                if (
                    target_match
                    and target_match.kickoff_at
                )
                else None
            ),
        )
        injury_reference_date = (
            target_match.kickoff_at[:10]
            if target_match and target_match.kickoff_at
            else date.today().isoformat()
        )
        injury_starts = {}
        db = SessionLocal()
        try:
            for _, injured_player, injury in PlayerInjuryRepository(db).find(
                team_name,
            ):
                if (
                    injury.start_date <= injury_reference_date
                    and (
                        injury.end_date is None
                        or injury.end_date >= injury_reference_date
                    )
                    and injured_player.name not in injury_starts
                ):
                    injury_starts[injured_player.name] = injury.start_date
        finally:
            db.close()
        engine = engine or StarterProbabilityEngine()
        predictions = []

        for player in players:
            if position and player.position != position:
                continue

            verified = statuses.get(player.name)
            current_status = (
                verified["status"]
                if verified
                else "active"
            )
            season_rows = self._rows_for_player(grouped, player.name)
            if (
                current_status == "injured"
                and verified
                and self._played_after_injury(
                    season_rows,
                    injury_starts.get(player.name),
                )
            ):
                current_status = "active"
                verified = {
                    **verified,
                    "source": "played_after_injury",
                }
            if historical_season and len(season_rows) < 2:
                continue
            if historical_season:
                recent_team = self._recent_team(season_rows)
                if not recent_team or recent_team.casefold() != team_name.casefold():
                    continue
            player_rows = self._blended_sample(
                season_rows,
                self._rows_for_player(historical_grouped, player.name),
            )

            if (
                not player_rows
                and current_status == "active"
                and not include_no_data
            ):
                continue

            transfer_context = self._transfer_context(
                player_rows,
                team_name,
            )
            insufficient_previous_data = (
                transfer_context["transfer_context"]
                == "previous_team_only"
                and transfer_context["previous_team_sample_size"]
                < self.MIN_PREVIOUS_TEAM_SAMPLE
            )
            if insufficient_previous_data:
                transfer_context["transfer_context"] = (
                    "insufficient_previous_team_data"
                )
            result = engine.calculate(
                [] if insufficient_previous_data else player_rows,
                current_status=current_status,
            )
            result = self._adjust_for_transfer_sample(
                result,
                transfer_context,
            )
            predictions.append({
                "player_id": player.id,
                "player": player.name,
                "display_name": display_names.get(player.id, player.name),
                "position": player.position,
                "current_status": current_status,
                "status_source": (
                    verified.get(
                        "source",
                        "injury_history",
                    )
                    if verified
                    else "unverified"
                ),
                "availability_date": (
                    verified["reference_date"]
                    if verified
                    else None
                ),
                **transfer_context,
                **result,
            })

        predictions.sort(
            key=lambda row: (
                row["starter_probability"],
                row["confidence"],
                row["player"],
            ),
            reverse=True,
        )
        selected = (
            predictions[:limit]
            if limit
            else predictions
        )

        if save_snapshot:
            db = SessionLocal()
            try:
                StarterPredictionRepository(db).save_all(
                    predictions,
                    team_name=team_name,
                    season=season,
                    competition_scope=competition_scope,
                    model_version=(
                        StarterProbabilityEngine.MODEL_VERSION
                    ),
                    target_external_match_id=(
                        target_external_match_id
                    ),
                )
            finally:
                db.close()

        return selected

    @staticmethod
    def _played_after_injury(rows, injury_start):
        if not injury_start:
            return False
        try:
            start = date.fromisoformat(injury_start)
        except (TypeError, ValueError):
            return False
        return any(
            row.get("played")
            and (
                parse_diretta_date(row.get("date"))
                or date.min
            ) > start
            for row in rows
        )

    @staticmethod
    def _adjust_for_transfer_sample(result, transfer_context):
        """Shrink new-team estimates until five observations are available."""
        if transfer_context.get("transfer_context") != "blended_after_transfer":
            return result
        current_sample = transfer_context.get("current_team_sample_size") or 0
        if current_sample >= 5:
            return result

        reliability = max(0, current_sample) / 5
        baseline = 25.0
        return {
            **result,
            "starter_probability": round(
                baseline
                + reliability
                * (result["starter_probability"] - baseline),
                1,
            ),
            "base_probability": round(
                baseline
                + reliability
                * (result["base_probability"] - baseline),
                1,
            ),
        }
    @staticmethod
    def _name_tokens(name):

        value = (name or "").translate(str.maketrans({
            248: "o", 216: "O", 322: "l", 321: "L",
            273: "d", 272: "D", 240: "d", 208: "D",
            254: "th", 222: "Th", 305: "i",
        }))
        normalized = unicodedata.normalize(
            "NFKD", value
        ).encode("ascii", "ignore").decode().casefold()
        return frozenset(normalized.split())

    @classmethod
    def _same_person(cls, left, right):
        left_tokens = cls._name_tokens(left)
        right_tokens = cls._name_tokens(right)
        if len(left_tokens) < 2 or len(right_tokens) < 2:
            return False
        smaller, larger = sorted(
            (left_tokens, right_tokens), key=len
        )
        return smaller.issubset(larger)

    @classmethod
    def _rows_for_player(cls, grouped, player_name):
        selected = {}
        for candidate_name, rows in grouped.items():
            if not cls._same_person(player_name, candidate_name):
                continue
            for row in rows:
                key = (
                    row.get("date"),
                    row.get("home_team"),
                    row.get("away_team"),
                )
                current = selected.get(key)
                priority = (
                    bool(row.get("starter")),
                    bool(row.get("played")),
                    row.get("minutes") or 0,
                )
                current_priority = (
                    bool(current.get("starter")),
                    bool(current.get("played")),
                    current.get("minutes") or 0,
                ) if current else (-1, -1, -1)
                if current is None or priority > current_priority:
                    selected[key] = row
        return list(selected.values())

    @staticmethod
    def _is_historical_season(season):
        if not season:
            return False
        try:
            _, end_year = map(int, season.split("-"))
            return date(end_year, 6, 30) < date.today()
        except (TypeError, ValueError):
            return False


    @staticmethod
    def _recent_team(rows, window=5):
        counts = defaultdict(int)
        names = {}
        for row in rows[:window]:
            for field in ("home_team", "away_team"):
                value = row.get(field)
                if value:
                    key = value.casefold()
                    counts[key] += 1
                    names[key] = value
        if not counts:
            return None
        key = max(counts, key=counts.get)
        return names[key]

    @staticmethod
    def _blended_sample(
        season_rows,
        historical_rows,
        sample_limit=10,
    ):
        selected = [
            {
                **row,
                "_sample_origin": "current_season",
            }
            for row in season_rows[:sample_limit]
        ]
        selected_keys = {
            (
                row["date"],
                row["home_team"],
                row["away_team"],
            )
            for row in selected
        }

        for row in historical_rows:
            key = (
                row["date"],
                row["home_team"],
                row["away_team"],
            )
            if key in selected_keys:
                continue
            selected.append({
                **row,
                "_sample_origin": "history",
            })
            selected_keys.add(key)
            if len(selected) >= sample_limit:
                break

        return selected

    @staticmethod
    def _transfer_context(rows, team_name):
        def involves_current_team(row):
            return same_team(row.get("home_team"), team_name) or (
                same_team(row.get("away_team"), team_name)
            )

        historical_team_rows = [
            row
            for row in rows
            if (
                row.get("_sample_origin") == "history"
                and involves_current_team(row)
            )
        ]
        established_history = (
            len(historical_team_rows) >= 5
        )
        for row in rows:
            row["_current_team_observation"] = (
                involves_current_team(row)
                and (
                row.get("_sample_origin")
                == "current_season"
                or established_history
            )
            )

        current_team_sample = sum(
            row["_current_team_observation"]
            for row in rows
        )
        previous_team_sample = (
            len(rows) - current_team_sample
        )

        if previous_team_sample and not current_team_sample:
            context = "previous_team_only"
        elif previous_team_sample:
            context = "blended_after_transfer"
        elif current_team_sample:
            context = "current_team"
        else:
            context = "no_data"

        return {
            "transfer_context": context,
            "current_team_sample_size": current_team_sample,
            "previous_team_sample_size": previous_team_sample,
        }
