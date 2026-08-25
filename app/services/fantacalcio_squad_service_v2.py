from collections import defaultdict
from itertools import combinations

from app.services.fantacalcio_squad_service import FantacalcioSquadService


class FantacalcioStrategicSquadService(FantacalcioSquadService):
    ROLE_BUDGET_SHARES = {"p": 0.08, "d": 0.17, "c": 0.35, "a": 0.40}
    STARTER_LIMITS = {"p": 1, "d": 3, "c": 4, "a": 3}
    CURRENT_SEASON_WEIGHT = 0.70
    PREVIOUS_SEASON_WEIGHT = 0.30
    MODEL_VERSION = "fantacalcio_squad_v2.0"

    def pool(self, season):
        rows = super().pool(season)
        previous_season = self._previous_season(season)
        previous = self.fantacalcio._internal_metrics(
            [row["player_id"] for row in rows if row.get("player_id")],
            previous_season,
        )
        enriched = []
        for row in rows:
            historical = previous.get(row.get("player_id"), {})
            previous_score = self._previous_score(historical)
            current_score = row["quality_score"]
            if historical.get("appearances", 0) > 0:
                blended = round(
                    current_score * self.CURRENT_SEASON_WEIGHT
                    + previous_score * self.PREVIOUS_SEASON_WEIGHT,
                    1,
                )
            else:
                blended = current_score
            enriched.append({
                **row,
                "quality_score": blended,
                "current_season_score": current_score,
                "previous_season_score": previous_score,
                "previous_season": previous_season,
                "previous_season_appearances": historical.get(
                    "appearances", 0
                ),
                "components": {
                    **row["components"],
                    "previous_season": previous_score,
                },
            })
        return enriched

    def optimize(self, season, budget):
        budget = int(budget)
        if budget <= 0:
            raise ValueError("Il budget deve essere maggiore di zero.")
        players = self.pool(season)
        grouped = defaultdict(list)
        for player in players:
            grouped[player["classic_role"]].append(player)
        for role, required in self.ROLE_LIMITS.items():
            if len(grouped[role]) < required:
                raise ValueError(
                    f"Quotazioni insufficienti per {self.ROLE_LABELS[role]}."
                )
        minimums = {
            role: sum(sorted(
                player["classic_current"] for player in grouped[role]
            )[:required])
            for role, required in self.ROLE_LIMITS.items()
        }
        minimum_budget = sum(minimums.values())
        if budget < minimum_budget:
            raise ValueError(
                f"Budget insufficiente: servono almeno {minimum_budget} milioni."
            )
        allocations = self._budget_allocations(budget, minimums)
        selected = []
        role_spending = {}
        for role, required in self.ROLE_LIMITS.items():
            cap = allocations[role]
            if role == "p":
                frontier = self._goalkeeper_frontier(grouped[role], cap)
            else:
                frontier = self._slot_frontier(
                    grouped[role],
                    required,
                    self.STARTER_LIMITS[role],
                    cap,
                )
            if not frontier:
                raise ValueError(
                    f"Nessuna combinazione valida per {self.ROLE_LABELS[role]} "
                    f"nel budget assegnato di {cap}."
                )
            cost, (_, role_players) = max(
                frontier.items(), key=lambda item: (item[0], item[1][0])
            )
            selected.extend(role_players)
            role_spending[role] = cost
        total_cost = sum(role_spending.values())
        result = self._squad_result(
            season,
            budget,
            total_cost,
            selected,
            "Rosa costruita per il 3-4-3: priorità agli 11 titolari, "
            "riserve a costo decrescente e blocco portieri favorito.",
        )
        result.update({
            "formation": "3-4-3",
            "starter_limits": self.STARTER_LIMITS,
            "budget_allocations": allocations,
            "role_spending": role_spending,
            "budget_shares": self.ROLE_BUDGET_SHARES,
            "current_season_weight": self.CURRENT_SEASON_WEIGHT,
            "previous_season_weight": self.PREVIOUS_SEASON_WEIGHT,
        })
        return result

    @classmethod
    def _slot_frontier(
        cls, players, required, starter_required, budget
    ):
        states = {(0, 0, 0): (0.0, [])}
        for player in players:
            updated = dict(states)
            for (count, starters, cost), (score, selected) in states.items():
                next_cost = cost + player["classic_current"]
                if count >= required or next_cost > budget:
                    continue
                reserve_key = (count + 1, starters, next_cost)
                reserve_player = {**player, "squad_slot": "reserve"}
                reserve_value = (
                    score + player["quality_score"] * 0.32
                )
                if (
                    reserve_key not in updated
                    or reserve_value > updated[reserve_key][0]
                ):
                    updated[reserve_key] = (
                        reserve_value, selected + [reserve_player]
                    )
                if starters < starter_required:
                    starter_key = (count + 1, starters + 1, next_cost)
                    starter_player = {**player, "squad_slot": "starter"}
                    starter_value = score + player["quality_score"]
                    if (
                        starter_key not in updated
                        or starter_value > updated[starter_key][0]
                    ):
                        updated[starter_key] = (
                            starter_value, selected + [starter_player]
                        )
            states = updated
        frontier = {
            cost: value
            for (count, starters, cost), value in states.items()
            if count == required and starters == starter_required
        }
        return frontier

    @classmethod
    def _goalkeeper_frontier(cls, players, budget):
        frontier = {}
        for trio in combinations(players, 3):
            cost = sum(player["classic_current"] for player in trio)
            if cost > budget:
                continue
            if len({row.get("team_code") for row in trio}) != 1:
                continue
            ordered = sorted(
                trio,
                key=lambda row: (row["classic_current"], row["quality_score"]),
                reverse=True,
            )
            primary = {**ordered[0], "squad_slot": "starter"}
            reserves = [
                {**row, "squad_slot": "reserve"} for row in ordered[1:]
            ]
            same_team = len({row.get("team_code") for row in trio}) == 1
            cheap_reserves = sum(
                max(0, 3 - row["classic_current"]) for row in reserves
            )
            score = (
                primary["quality_score"]
                + sum(row["quality_score"] * 0.18 for row in reserves)
                + (14 if same_team else 0)
                + cheap_reserves * 1.5
            )
            current = frontier.get(cost)
            selected = [primary, *reserves]
            if current is None or score > current[0]:
                frontier[cost] = (score, selected)
        return frontier

    @classmethod
    def _budget_allocations(cls, budget, minimums):
        allocations = {
            role: max(
                minimums[role],
                int(round(budget * cls.ROLE_BUDGET_SHARES[role])),
            )
            for role in cls.ROLE_LIMITS
        }
        excess = sum(allocations.values()) - budget
        while excess > 0:
            reducible = [
                role for role in ("p", "d", "c", "a")
                if allocations[role] > minimums[role]
            ]
            if not reducible:
                break
            role = max(
                reducible,
                key=lambda value: allocations[value] - minimums[value],
            )
            allocations[role] -= 1
            excess -= 1
        remaining = budget - sum(allocations.values())
        order = ("a", "c", "d", "p")
        for index in range(remaining):
            allocations[order[index % len(order)]] += 1
        return allocations

    @classmethod
    def _previous_score(cls, metrics):
        appearances = int(metrics.get("appearances", 0) or 0)
        if not appearances:
            return 0.0
        starts = cls._clamp(metrics.get("recent_starter_rate", 0))
        rating = metrics.get("average_rating")
        rating_score = cls._clamp(((rating or 5.5) - 5.5) / 1.8)
        production = (
            (metrics.get("goals", 0) or 0)
            + (metrics.get("assists", 0) or 0)
        ) / max(appearances, 1)
        production_score = cls._clamp(production / 0.65)
        sample = cls._clamp(appearances / 12)
        return round(100 * (
            starts * 0.35
            + rating_score * 0.25
            + production_score * 0.25
            + sample * 0.15
        ), 1)

    @staticmethod
    def _previous_season(season):
        try:
            start = int(str(season).split("-")[0])
        except (TypeError, ValueError):
            return season
        return f"{start - 1}-{start}"
