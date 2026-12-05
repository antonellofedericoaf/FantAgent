from app.normalization.player_names import TRANSLITERATION
import unicodedata
from collections import defaultdict
from datetime import date

from app.analysis.starter_probability import StarterProbabilityEngine
from app.database.connection import SessionLocal
from app.database.models import (
    Appearance, Match, MatchTeamLineup, Player, PlayerTeamMembership, Team,
)
from app.database.repositories import StarterPredictionRepository
from app.services.formation_history_service import FormationHistoryService, same_squad as same_team
from app.services.player_availability_service import PlayerAvailabilityService
from app.normalization.team_names import canonical_team_name
from app.normalization.season import parse_diretta_date


class StarterPredictionService:
    MIN_PREVIOUS_TEAM_SAMPLE = 3

    def predict(
        self, team_name, season=None, official_only=False, friendlies_only=False,
        competition_scope="club", competition=None, position=None,
        include_no_data=False, save_snapshot=False, target_external_match_id=None,
        limit=None, engine=None,
    ):
        db = SessionLocal()
        try:
            target, season, cutoff = FormationHistoryService.context(
                db, team_name, season, target_external_match_id,
            )
            rows, memberships, all_players, teams, eligible_matches = self._load_evidence(
                db, team_name, season, cutoff, competition_scope, competition,
                official_only, friendlies_only,
            )
            grouped = defaultdict(list)
            for row in rows:
                grouped[row["player"]].append(row)
            historical = self._is_historical_season(season) or (
                target is not None and cutoff <= date.today()
            )
            observed_ids = {row["player_id"] for row in rows}
            membership_by_player = defaultdict(list)
            for member in memberships:
                membership_by_player[member.player_id].append(member)
            players = []
            for player in all_players:
                if player.external_source not in FormationHistoryService.EVIDENCE_SOURCES:
                    continue
                member_in_period = any(
                    member.player_id == player.id
                    and same_team(teams.get(member.team_id), team_name)
                    and member.first_seen_on <= cutoff
                    and (not season or (
                        member.first_seen_on <= date(int(season.split("-")[1]), 6, 30)
                        and (member.last_seen_on is None
                             or member.last_seen_on >= date(int(season.split("-")[0]), 7, 1))
                    ))
                    for member in membership_by_player[player.id]
                ) if historical else False
                if historical:
                    eligible = member_in_period or player.id in observed_ids
                else:
                    eligible = (
                        player.status == "ACTIVE"
                        and same_team(teams.get(player.team_id), team_name)
                    )
                if eligible and (not position or player.position == position):
                    players.append(player)

            # Prefer the roster identity, then API-Football; never choose a retired
            # SofaScore identity or merge observations before team/date validation.
            players.sort(key=lambda player: (
                player.external_source == "diretta",
                player.external_source == "api_football", len(player.name or ""),
            ), reverse=True)
            selected_players = []
            for player in players:
                if not any(self._same_person(player.name, other.name)
                           for other in selected_players):
                    selected_players.append(player)
            display_names = {}
            for player in selected_players:
                aliases = [
                    alias for alias in all_players
                    if alias.external_source in FormationHistoryService.EVIDENCE_SOURCES
                    and self._same_person(alias.name, player.name)
                    and same_team(teams.get(alias.team_id), team_name)
                ]
                display_names[player.id] = max(
                    aliases or [player], key=lambda alias: len(alias.name or ""),
                ).name
        finally:
            db.close()

        reference = (
            FormationHistoryService._date(target).isoformat()
            if target else date.today().isoformat()
        )
        statuses = PlayerAvailabilityService().current_statuses(
            team_name, on_date=reference,
        )
        db = SessionLocal()
        try:
            from app.services.api_football_availability_service import ApiFootballAvailabilityService
            injury_starts = {
                row["player"]: row["start_date"]
                for row in ApiFootballAvailabilityService(db.get_bind()).load(team_name, reference)["history"]
                if row["active"] and row["start_date"] <= reference
            }
        finally:
            db.close()
        engine = engine or StarterProbabilityEngine()
        predictions = []
        for player in selected_players:
            player_rows = sorted(
                self._rows_for_player(grouped, player.name),
                key=lambda row: parse_diretta_date(row["date"]) or date.min,
                reverse=True,
            )[:10]
            verified = statuses.get(player.name)
            status = verified["status"] if verified else "active"
            if status == "injured" and self._played_after_injury(
                player_rows, injury_starts.get(player.name),
            ):
                status = "active"
                verified = {**verified, "source": "played_after_injury"}
            if not player_rows and status == "active" and not include_no_data:
                continue
            for row in player_rows:
                row["_sample_origin"] = "current_season"
                row["_current_team_observation"] = True
            result = engine.calculate(player_rows, current_status=status)
            latest = parse_diretta_date(player_rows[0]["date"]) if player_rows else None
            recent = player_rows[:5]
            predictions.append({
                "player_id": player.id, "player": player.name,
                "display_name": display_names[player.id], "position": player.position,
                "current_status": status,
                "status_source": verified.get("source", "injury_history") if verified else "unverified",
                "availability_date": verified.get("reference_date") if verified else None,
                "transfer_context": "current_team" if player_rows else "no_data",
                "current_team_sample_size": len(player_rows),
                "previous_team_sample_size": 0,
                **result,
                "current_team_appearances_5": sum(bool(row["played"]) for row in recent),
                "current_team_starts_5": sum(row["starter"] is True for row in recent),
                "current_team_minutes_5": sum(row["minutes"] or 0 for row in recent),
                "evidence": {
                    "scope": "fixture_and_team_membership",
                    "season": season, "competition_scope": competition_scope,
                    "competition": competition,
                    "cutoff_date_exclusive": cutoff.isoformat(),
                    "latest_observation_date": latest.isoformat() if latest else None,
                    "age_days": (min(date.today(), cutoff) - latest).days if latest else None,
                    "observed_matches": len(player_rows),
                    "eligible_team_matches": len(eligible_matches),
                    "explanation": (
                        "Solo gare della squadra nei filtri richiesti; nessun riempimento da altre squadre o stagioni."
                        if player_rows else
                        "Nessuna osservazione attribuibile alla squadra nel periodo; probabilità senza evidenza."
                    ),
                },
            })
        predictions.sort(key=lambda row: (
            row["starter_probability"], row["confidence"], row["player"],
        ), reverse=True)
        if save_snapshot:
            db = SessionLocal()
            try:
                StarterPredictionRepository(db).save_all(
                    predictions, team_name=team_name, season=season,
                    competition_scope=competition_scope,
                    model_version=engine.MODEL_VERSION,
                    target_external_match_id=target_external_match_id,
                )
            finally:
                db.close()
        return predictions[:limit] if limit else predictions

    @classmethod
    def _load_evidence(
        cls, db, team_name, season, cutoff, competition_scope,
        competition, official_only, friendlies_only,
    ):
        teams = {team.id: team.name for team in db.query(Team).all()}
        players = db.query(Player).filter(
            Player.external_source.in_(FormationHistoryService.EVIDENCE_SOURCES),
        ).all()
        memberships = db.query(PlayerTeamMembership).filter(
            PlayerTeamMembership.source.in_(FormationHistoryService.EVIDENCE_SOURCES),
        ).all()
        matches_query = db.query(Match).filter(
            Match.status == "completed",
            Match.external_source.in_(FormationHistoryService.EVIDENCE_SOURCES),
        )
        if season:
            matches_query = matches_query.filter(Match.football_season == season)
        matches = [
            match for match in matches_query.all()
            if FormationHistoryService.matches_scope(
                match, team_name, season, cutoff, competition_scope,
                competition, official_only, friendlies_only,
            )
        ]
        match_ids = {match.id for match in matches}
        records = db.query(Appearance, Match, Player).join(
            Match, Match.id == Appearance.match_id,
        ).join(Player, Player.id == Appearance.player_id).filter(
            Appearance.match_id.in_(match_ids),
            Appearance.source.in_(FormationHistoryService.EVIDENCE_SOURCES),
            Player.external_source.in_(FormationHistoryService.EVIDENCE_SOURCES),
        ).all() if match_ids else []
        lineups = defaultdict(list)
        if match_ids:
            for lineup in db.query(MatchTeamLineup).filter(
                MatchTeamLineup.match_id.in_(match_ids),
                MatchTeamLineup.confirmed.is_(True),
                MatchTeamLineup.source.in_(FormationHistoryService.EVIDENCE_SOURCES),
            ).all():
                lineups[lineup.match_id].append(lineup)
        by_player = defaultdict(list)
        for membership in memberships:
            by_player[membership.player_id].append(membership)
        rows = []
        for appearance, match, player in records:
            played_on = FormationHistoryService._date(match)
            membership = any(
                same_team(teams.get(item.team_id), team_name)
                and item.first_seen_on <= played_on
                and (item.last_seen_on is None or item.last_seen_on >= played_on)
                for item in by_player[player.id]
            )
            listed_teams = [
                lineup.team_name
                for lineup in lineups[match.id]
                if any(
                    cls._same_person(
                        player.name, (item.get("player") or {}).get("name"),
                    )
                    for item in (lineup.raw_data or {}).get("players", [])
                )
            ]
            if listed_teams:
                belongs = any(same_team(value, team_name) for value in listed_teams)
                # Conflicting team attribution is not useful evidence.
                belongs = belongs and all(same_team(value, team_name) for value in listed_teams)
            else:
                belongs = membership
            if not belongs:
                continue
            rows.append({
                "player_id": player.id, "player": player.name,
                "date": played_on.strftime("%d.%m.%y"), "home_team": match.home_team,
                "away_team": match.away_team, "starter": appearance.starter,
                "played": appearance.played, "minutes": appearance.minutes,
                "on_bench": appearance.on_bench,
                "absence_status": appearance.absence_status,
                "source": appearance.source,
            })
        # Coverage includes team fixtures even when no appearance was recorded.
        eligible_matches = {
            FormationHistoryService.fixture_key(match) for match in matches
        }
        return rows, memberships, players, teams, eligible_matches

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

        value = (name or "").translate(TRANSLITERATION).translate(str.maketrans({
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
        if left_tokens and left_tokens == right_tokens:
            return True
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
                    tuple(sorted((
                        canonical_team_name(row.get("home_team")),
                        canonical_team_name(row.get("away_team")),
                    ))),
                )
                current = selected.get(key)
                priority = (
                    row.get("source") == "api_football",
                    bool(row.get("starter")),
                    bool(row.get("played")),
                    row.get("minutes") or 0,
                )
                current_priority = (
                    current.get("source") == "api_football",
                    bool(current.get("starter")),
                    bool(current.get("played")),
                    current.get("minutes") or 0,
                ) if current else (-1, -1, -1, -1)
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
