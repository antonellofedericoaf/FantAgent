from collections import defaultdict
from datetime import datetime

from app.collectors.sofascore.team_resolver import SofascoreTeamResolver
from app.services.sofascore_stats_service import SofascoreStatsService


class PlayerFormService:

    MIN_MINUTES_PER_MATCH = 45
    WINDOW = 5
    ROLE_LABELS = {
        "goalkeeper": "Portieri",
        "defender": "Difensori",
        "midfielder": "Centrocampisti",
        "forward": "Attaccanti",
    }
    WEIGHTS = {
        "goalkeeper": {
            "rating": 0.35,
            "starter_percentage": 0.10,
            "saves_per90": 0.40,
            "minutes_per_game": 0.15,
        },
        "defender": {
            "rating": 0.25,
            "starter_percentage": 0.10,
            "tackles_per90": 0.20,
            "interceptions_per90": 0.20,
            "duels_per90": 0.15,
            "contributions_per90": 0.10,
        },
        "midfielder": {
            "rating": 0.25,
            "starter_percentage": 0.10,
            "key_passes_per90": 0.20,
            "pass_accuracy": 0.15,
            "defensive_actions_per90": 0.10,
            "assists_per90": 0.10,
            "goals_per90": 0.10,
        },
        "forward": {
            "rating": 0.25,
            "starter_percentage": 0.10,
            "goals_per90": 0.25,
            "assists_per90": 0.15,
            "shots_on_target_per90": 0.15,
            "key_passes_per90": 0.10,
        },
    }

    def __init__(self, stats_service=None, resolver=None):
        self.stats = stats_service or SofascoreStatsService()
        self.resolver = resolver or SofascoreTeamResolver()

    def rank(
        self,
        season,
        role=None,
        window=WINDOW,
        trend=None,
    ):
        if role and role not in self.WEIGHTS:
            raise ValueError("Ruolo forma non valido.")
        if trend not in {None, "rising", "falling"}:
            raise ValueError("Vista andamento non valida.")
        window = max(1, min(int(window), 30))
        grouped = self._played_rows(season)
        current_players = []
        previous_players = []

        for (player_id, player, team), rows in grouped.items():
            required_team_matches = (
                window * 2 if trend else window
            )
            if rows[0]["_team_match_count"] < required_team_matches:
                continue

            current_rows = [
                row for row in rows
                if row["_team_match_index"] < window
            ]
            previous_rows = [
                row for row in rows
                if window <= row["_team_match_index"] < window * 2
            ]
            if not current_rows:
                continue
            position = current_rows[0].get("position")
            player_role = self._role(position)
            if sum(
                row.get("minutes") or 0 for row in current_rows
            ) < window * self.MIN_MINUTES_PER_MATCH:
                continue
            if trend and sum(
                row.get("minutes") or 0 for row in previous_rows
            ) < window * self.MIN_MINUTES_PER_MATCH:
                continue
            if player_role not in self.WEIGHTS:
                continue
            if role and player_role != role:
                continue
            current = self._metrics(
                player_id,
                player,
                team,
                position,
                player_role,
                current_rows,
            )
            current_players.append(current)
            if trend:
                previous = self._metrics(
                    player_id,
                    player,
                    team,
                    position,
                    player_role,
                    previous_rows,
                )
                previous_players.append(previous)

        if not trend:
            self._score(current_players)
            return sorted(
                current_players,
                key=lambda item: (
                    item["form_score"],
                    item["average_rating"] or 0,
                    item["minutes"],
                ),
                reverse=True,
            )

        self._score(current_players + previous_players)
        previous_by_player = {
            (row["player_id"], row["team"]): row
            for row in previous_players
        }
        results = []
        for current in current_players:
            previous = previous_by_player[
                (current["player_id"], current["team"])
            ]
            delta = round(
                current["form_score"] - previous["form_score"],
                1,
            )
            if trend == "rising" and delta <= 0:
                continue
            if trend == "falling" and delta >= 0:
                continue
            current["previous_score"] = previous["form_score"]
            current["previous_rating"] = previous["average_rating"]
            current["previous_starter_percentage"] = previous[
                "starter_percentage"
            ]
            current["trend_delta"] = delta
            current["trend"] = trend
            results.append(current)

        return sorted(
            results,
            key=lambda item: item["trend_delta"],
            reverse=(trend == "rising"),
        )

    def league_aggregate(
        self,
        season,
        player_name=None,
        competition=None,
        friendlies_only=False,
        official_only=False,
        sort_by="rating",
        order="desc",
    ):
        rows = []
        try:
            teams = self.resolver.league("Serie-A", season=season)
        except TypeError:
            # Compatibilit? con resolver personalizzati e test legacy.
            teams = self.resolver.league("Serie-A")
        for team in teams:
            team_rows = self.stats.aggregate(
                team_name=team.name,
                season=season,
                player_name=player_name,
                competition=competition,
                friendlies_only=friendlies_only,
                official_only=official_only,
                sort_by=sort_by,
                order=order,
            )
            for row in team_rows:
                row["team"] = team.name
            rows.extend(team_rows)
        deduplicated = {}
        for row in rows:
            key = row.get("player_id") or (
                row.get("player", "").casefold(),
                row.get("position"),
            )
            current = deduplicated.get(key)
            score = (
                row.get("appearances") or 0,
                row.get("minutes") or 0,
                row.get("rating_sample_size") or 0,
            )
            current_score = (
                current.get("appearances") or 0,
                current.get("minutes") or 0,
                current.get("rating_sample_size") or 0,
            ) if current else (-1, -1, -1)
            if score > current_score:
                deduplicated[key] = row
        return SofascoreStatsService._sort(
            list(deduplicated.values()), sort_by=sort_by, order=order,
        )
    def league_stats(self, season, player_name=None, competition=None,
                     friendlies_only=False, official_only=False,
                     sort_by="date", order="desc", limit=5000):
        try:
            teams = self.resolver.league("Serie-A", season=season)
        except TypeError:
            teams = self.resolver.league("Serie-A")
        unique = {}
        for team in teams:
            team_rows = self.stats.list(
                team_name=team.name, season=season,
                player_name=player_name, competition=competition,
                friendlies_only=friendlies_only,
                official_only=official_only,
                sort_by=sort_by, order=order, limit=1_000_000,
            )
            for row in team_rows:
                row["team"] = team.name
                key = (
                    row.get("match_id"),
                    row.get("player_id") or row.get("player"),
                )
                unique.setdefault(key, row)
        return SofascoreStatsService._sort(
            list(unique.values()), sort_by=sort_by, order=order,
        )[:limit]


    def _played_rows(self, season):
        grouped = defaultdict(list)
        try:
            teams = self.resolver.league("Serie-A", season=season)
        except TypeError:
            teams = self.resolver.league("Serie-A")
        for team in teams:
            rows = self.stats.list(
                team_name=team.name,
                season=season,
                sort_by="date",
                order="desc",
                limit=1_000_000,
            )
            eligible = [
                row for row in rows
                if row.get("competition_scope") != "national"
            ]
            team_matches = {}
            for row in eligible:
                match_key = row.get("match_id") or (
                    row.get("date"), row.get("match")
                )
                current = team_matches.get(match_key)
                if (
                    current is None
                    or self._row_date_key(row)
                    > self._row_date_key(current)
                ):
                    team_matches[match_key] = row
            ordered_matches = sorted(
                team_matches,
                key=lambda key: self._row_date_key(team_matches[key]),
                reverse=True,
            )
            match_indexes = {
                match_key: index
                for index, match_key in enumerate(ordered_matches)
            }
            unique_players = {}
            for row in eligible:
                if not (
                    (row.get("minutes") or 0) > 0
                    or row.get("rating") is not None
                ):
                    continue
                match_key = row.get("match_id") or (
                    row.get("date"), row.get("match")
                )
                player_key = (
                    row["player_id"], row["player"], team.name
                )
                unique_key = (*player_key, match_key)
                current = unique_players.get(unique_key)
                quality = (
                    row.get("minutes") is not None,
                    row.get("rating") is not None,
                )
                if current is None or quality > current[0]:
                    unique_players[unique_key] = (quality, row, player_key)
            for _, row, player_key in unique_players.values():
                grouped[player_key].append({
                    **row,
                    "team": team.name,
                    "_team_match_index": match_indexes[(
                        row.get("match_id") or (
                            row.get("date"), row.get("match")
                        )
                    )],
                    "_team_match_count": len(ordered_matches),
                })
        for rows in grouped.values():
            rows.sort(key=lambda row: row["_team_match_index"])
        return grouped

    @staticmethod
    def _row_date_key(row):
        value = row.get("kickoff_at") or row.get("date") or ""
        for pattern in (
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%d",
            "%d.%m.%y",
        ):
            try:
                return datetime.strptime(value, pattern).timestamp()
            except (TypeError, ValueError):
                continue
        return 0

    def _metrics(
        self,
        player_id,
        player,
        team,
        position,
        role,
        rows,
    ):
        appearances = len(rows)
        minutes = sum(row.get("minutes") or 0 for row in rows)
        factor = 90 / minutes if minutes else 0
        ratings = [
            row["rating"] for row in rows
            if row.get("rating") is not None
        ]
        attempted = sum(
            row.get("passes_attempted") or 0 for row in rows
        )
        completed = sum(
            row.get("passes_completed") or 0 for row in rows
        )

        def total(field):
            return sum(row.get(field) or 0 for row in rows)

        goals = total("goals")
        penalty_goals = total('penalty_goals')
        assists = total("assists")
        tackles = total("tackles")
        interceptions = total("interceptions")
        starters = sum(bool(row.get("starter")) for row in rows)
        return {
            "player_id": player_id,
            "player": player,
            "team": team,
            "position": position,
            "role": role,
            "role_label": self.ROLE_LABELS[role],
            "matches": appearances,
            "minutes": minutes,
            "minutes_per_game": round(minutes / appearances, 1),
            "starts": starters,
            "starter_percentage": round(
                starters / appearances * 100,
                1,
            ),
            "average_rating": (
                round(sum(ratings) / len(ratings), 2)
                if ratings else None
            ),
            "goals": goals,
            'penalty_goals': penalty_goals,
            "assists": assists,
            "goals_per90": round(goals * factor, 2),
            "assists_per90": round(assists * factor, 2),
            "contributions_per90": round(
                (goals + assists) * factor,
                2,
            ),
            "saves_per90": round(total("saves") * factor, 2),
            "tackles_per90": round(tackles * factor, 2),
            "interceptions_per90": round(
                interceptions * factor,
                2,
            ),
            "duels_per90": round(
                total("duels_won") * factor,
                2,
            ),
            "defensive_actions_per90": round(
                (tackles + interceptions) * factor,
                2,
            ),
            "key_passes_per90": round(
                total("key_passes") * factor,
                2,
            ),
            "shots_on_target_per90": round(
                total("shots_on_target") * factor,
                2,
            ),
            "pass_accuracy": (
                round(completed / attempted * 100, 1)
                if attempted else None
            ),
        }

    def _score(self, players):
        by_role = defaultdict(list)
        for player in players:
            by_role[player["role"]].append(player)
        for role, rows in by_role.items():
            weights = self.WEIGHTS[role]
            ranges = {}
            for metric in weights:
                values = [
                    row[metric] for row in rows
                    if row.get(metric) is not None
                ]
                ranges[metric] = (
                    (min(values), max(values))
                    if values else (0, 0)
                )
            for row in rows:
                components = {}
                score = 0
                for metric, weight in weights.items():
                    low, high = ranges[metric]
                    value = row.get(metric)
                    normalized = (
                        50
                        if value is None or high == low
                        else (value - low) / (high - low) * 100
                    )
                    components[metric] = round(normalized, 1)
                    score += normalized * weight
                row["form_score"] = round(score, 1)
                row["confidence"] = 100
                row["components"] = components

    @staticmethod
    def _role(position):
        value = (position or "").casefold()
        if (
            value in {"g", "p"}
            or "port" in value
            or "goalkeeper" in value
        ):
            return "goalkeeper"
        if value == "d" or "dif" in value or "defender" in value:
            return "defender"
        if (
            value in {"m", "c"}
            or "centr" in value
            or "midfield" in value
        ):
            return "midfielder"
        if (
            value in {"f", "a"}
            or "att" in value
            or "forward" in value
        ):
            return "forward"
        return None
