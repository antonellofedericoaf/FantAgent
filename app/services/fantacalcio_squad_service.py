from collections import defaultdict

from app.services.fantacalcio_service import FantacalcioService
from app.services.player_form_service import PlayerFormService


class FantacalcioSquadService:
    ROLE_LIMITS = {"p": 3, "d": 8, "c": 8, "a": 6}
    ROLE_LABELS = {
        "p": "Portieri",
        "d": "Difensori",
        "c": "Centrocampisti",
        "a": "Attaccanti",
    }
    MODEL_VERSION = "fantacalcio_squad_v1.0"

    def __init__(self, fantacalcio=None, form=None):
        self.fantacalcio = fantacalcio or FantacalcioService()
        self.form = form or PlayerFormService()

    def pool(self, season):
        quotes = self.fantacalcio.latest("quotations", season)["rows"]
        stats = self.fantacalcio.latest("statistics", season)["rows"]
        stats_by_external = {
            int(row["external_player_id"]): row for row in stats
        }
        internal = self.fantacalcio._internal_metrics(
            [row["player_id"] for row in quotes if row.get("player_id")],
            season,
        )
        form_scores = self._form_scores(season)
        rows = []
        for quote in quotes:
            role = str(quote.get("classic_role") or "").casefold()
            price = quote.get("classic_current")
            if role not in self.ROLE_LIMITS or not price or price <= 0:
                continue
            external_id = int(quote["external_player_id"])
            fc_stats = stats_by_external.get(external_id, {})
            metrics = internal.get(quote.get("player_id"), {})
            assessment = self.fantacalcio._assessment(
                quote, fc_stats, metrics
            )
            score, components = self._quality_score(
                role,
                fc_stats,
                metrics,
                form_scores.get(quote.get("player_id")),
                assessment,
            )
            rows.append({
                "external_player_id": external_id,
                "player_id": quote.get("player_id"),
                "player_name": quote["player_name"],
                "team_code": quote.get("team_code"),
                "classic_role": role,
                "classic_current": int(price),
                "quality_score": score,
                "components": components,
                "confidence": assessment["confidence"],
                "deal_score": assessment["deal_score"],
                "recommendation": assessment["recommendation"],
            })
        return sorted(
            rows,
            key=lambda row: (
                row["classic_role"],
                -row["quality_score"],
                row["classic_current"],
            ),
        )

    def optimize(self, season, budget):
        budget = int(budget)
        if budget <= 0:
            raise ValueError("Il budget deve essere maggiore di zero.")
        players = self.pool(season)
        grouped = defaultdict(list)
        for player in players:
            grouped[player["classic_role"]].append(player)
        missing = [
            self.ROLE_LABELS[role]
            for role, count in self.ROLE_LIMITS.items()
            if len(grouped[role]) < count
        ]
        if missing:
            raise ValueError(
                "Quotazioni insufficienti per: " + ", ".join(missing)
            )
        minimum_budget = sum(
            sum(sorted(
                player["classic_current"] for player in grouped[role]
            )[:count])
            for role, count in self.ROLE_LIMITS.items()
        )
        if budget < minimum_budget:
            raise ValueError(
                f"Budget insufficiente: servono almeno {minimum_budget} milioni."
            )

        combined = {0: (0.0, [])}
        for role, count in self.ROLE_LIMITS.items():
            frontier = self._role_frontier(grouped[role], count, budget)
            next_combined = {}
            for base_cost, (base_score, base_players) in combined.items():
                for role_cost, (role_score, role_players) in frontier.items():
                    cost = base_cost + role_cost
                    if cost > budget:
                        continue
                    score = base_score + role_score
                    current = next_combined.get(cost)
                    if current is None or score > current[0]:
                        next_combined[cost] = (
                            score, base_players + role_players
                        )
            combined = self._prune_frontier(next_combined)
        if not combined:
            raise ValueError("Non è stato possibile creare una rosa nel budget.")
        cost, (_, selected) = max(
            combined.items(), key=lambda item: (item[1][0], -item[0])
        )
        return self._squad_result(
            season, budget, cost, selected,
            "Rosa ottimizzata per rendimento complessivo entro il budget.",
        )

    def evaluate(self, season, external_player_ids, budget=None):
        identifiers = list(dict.fromkeys(int(value) for value in external_player_ids))
        players = self.pool(season)
        by_id = {row["external_player_id"]: row for row in players}
        unknown = [value for value in identifiers if value not in by_id]
        if unknown:
            raise ValueError(
                "Calciatori non presenti nelle ultime quotazioni: "
                + ", ".join(map(str, unknown))
            )
        selected = [by_id[value] for value in identifiers]
        total_cost = sum(row["classic_current"] for row in selected)
        comparison_budget = int(budget) if budget is not None else total_cost
        if comparison_budget < total_cost:
            raise ValueError(
                f"La rosa costa {total_cost}, oltre il budget di {comparison_budget}."
            )
        counts = {
            role: sum(row["classic_role"] == role for row in selected)
            for role in self.ROLE_LIMITS
        }
        complete = all(
            counts[role] == required
            for role, required in self.ROLE_LIMITS.items()
        ) and len(selected) == sum(self.ROLE_LIMITS.values())
        score = self._average_score(selected)
        benchmark = None
        gap = None
        if complete:
            benchmark = self.optimize(season, comparison_budget)
            gap = round(benchmark["average_quality"] - score, 1)
        remaining = comparison_budget - total_cost
        selected_ids = set(identifiers)
        suggestions = []
        for outgoing in selected:
            affordable = outgoing["classic_current"] + remaining
            candidates = [
                candidate for candidate in players
                if candidate["classic_role"] == outgoing["classic_role"]
                and candidate["external_player_id"] not in selected_ids
                and candidate["classic_current"] <= affordable
                and candidate["quality_score"] > outgoing["quality_score"] + 0.5
            ]
            if not candidates:
                continue
            incoming = max(
                candidates,
                key=lambda row: (
                    row["quality_score"] - outgoing["quality_score"],
                    -row["classic_current"],
                ),
            )
            suggestions.append({
                "out": outgoing,
                "in": incoming,
                "quality_gain": round(
                    incoming["quality_score"] - outgoing["quality_score"], 1
                ),
                "cost_change": (
                    incoming["classic_current"] - outgoing["classic_current"]
                ),
            })
        suggestions.sort(key=lambda row: row["quality_gain"], reverse=True)
        if not complete:
            opinion = "Rosa incompleta: completa i reparti prima del confronto definitivo."
        elif gap is not None and gap <= 1.5:
            opinion = "Rosa molto competitiva: è vicina alla migliore ottenibile con questo budget."
        elif gap is not None and gap <= 4:
            opinion = "Buona rosa, ma sono disponibili alcuni miglioramenti mirati."
        else:
            opinion = "La rosa può essere migliorata sensibilmente a parità di budget."
        return {
            **self._squad_result(
                season, comparison_budget, total_cost, selected, opinion
            ),
            "complete": complete,
            "role_counts": counts,
            "role_limits": self.ROLE_LIMITS,
            "quality_gap": gap,
            "benchmark": benchmark,
            "suggestions": suggestions[:8],
        }

    def _quality_score(self, role, stats, metrics, form_score, assessment):
        starts = self._clamp(metrics.get("recent_starter_rate", 0))
        appearances = max(
            int(metrics.get("appearances", 0) or 0),
            int(stats.get("appearances", 0) or 0),
        )
        rating = metrics.get("average_rating") or stats.get("average_rating")
        rating_score = self._clamp(((rating or 5.5) - 5.5) / 1.8)
        fantasy_average = stats.get("fantasy_average")
        fantasy_score = self._clamp(
            ((fantasy_average or rating or 5.5) - 5.5) / 2.8
        )
        goals = max(
            int(metrics.get("goals", 0) or 0),
            int(stats.get("goals", 0) or 0),
        )
        assists = max(
            int(metrics.get("assists", 0) or 0),
            int(stats.get("assists", 0) or 0),
        )
        production = (goals + assists) / max(appearances, 1)
        role_target = {"p": 0.12, "d": 0.30, "c": 0.55, "a": 0.75}[role]
        bonus_score = self._clamp(production / role_target)
        if role == "p":
            saves = int(stats.get("penalties_saved", 0) or 0)
            bonus_score = max(
                bonus_score, self._clamp(saves / max(appearances, 1) * 4)
            )
        form_value = (
            self._clamp(form_score / 100)
            if form_score is not None
            else self._clamp(assessment["performance_score"] / 100)
        )
        sample = self._clamp(appearances / 8)
        score = round(100 * (
            starts * 0.25
            + form_value * 0.20
            + bonus_score * 0.20
            + rating_score * 0.15
            + fantasy_score * 0.15
            + sample * 0.05
        ), 1)
        return score, {
            "form": round(form_value * 100, 1),
            "starter": round(starts * 100, 1),
            "bonuses": round(bonus_score * 100, 1),
            "rating": round(rating_score * 100, 1),
            "fantasy_average": round(fantasy_score * 100, 1),
            "sample": round(sample * 100, 1),
            "appearances": appearances,
            "goals": goals,
            "assists": assists,
            "average_rating": rating,
            "fantasy_average_value": fantasy_average,
        }

    def _form_scores(self, season):
        try:
            rows = self.form.rank(season=season, window=3)
        except Exception:
            return {}
        return {
            row["player_id"]: row["form_score"]
            for row in rows if row.get("player_id") is not None
        }

    @staticmethod
    def _role_frontier(players, required, budget):
        states = {(0, 0): (0.0, [])}
        for player in players:
            price = player["classic_current"]
            score = player["quality_score"]
            updated = dict(states)
            for (count, cost), (total, selected) in states.items():
                next_count = count + 1
                next_cost = cost + price
                if next_count > required or next_cost > budget:
                    continue
                key = (next_count, next_cost)
                candidate = (total + score, selected + [player])
                if key not in updated or candidate[0] > updated[key][0]:
                    updated[key] = candidate
            states = updated
        frontier = {
            cost: value
            for (count, cost), value in states.items()
            if count == required
        }
        return FantacalcioSquadService._prune_frontier(frontier)

    @staticmethod
    def _prune_frontier(frontier):
        result = {}
        best_score = float("-inf")
        for cost in sorted(frontier):
            score, players = frontier[cost]
            if score > best_score:
                result[cost] = (score, players)
                best_score = score
        return result

    def _squad_result(self, season, budget, cost, selected, opinion):
        grouped = {
            role: sorted(
                [row for row in selected if row["classic_role"] == role],
                key=lambda row: row["quality_score"],
                reverse=True,
            )
            for role in self.ROLE_LIMITS
        }
        return {
            "season": season,
            "model_version": self.MODEL_VERSION,
            "budget": budget,
            "cost": cost,
            "remaining_budget": budget - cost,
            "average_quality": self._average_score(selected),
            "opinion": opinion,
            "role_limits": self.ROLE_LIMITS,
            "players": selected,
            "by_role": grouped,
        }

    @staticmethod
    def _average_score(players):
        return round(
            sum(row["quality_score"] for row in players) / max(len(players), 1),
            1,
        )

    @staticmethod
    def _clamp(value):
        return max(0.0, min(1.0, float(value)))
