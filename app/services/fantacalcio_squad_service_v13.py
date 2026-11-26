from bisect import bisect_right
from copy import deepcopy
import random
import secrets
from collections import Counter
from itertools import combinations

from app.services.fantacalcio_squad_service_v12 import (
    FantacalcioStrategicSquadService as StrategicV12,
)


class FantacalcioStrategicSquadService(StrategicV12):
    MODEL_VERSION = "fantacalcio_squad_v4.4"

    TARGET_PROPOSAL_LIMITS = {
        1: {1: 3, 2: 3, 3: 3, 4: 3},
        2: {2: 4, 3: 3, 4: 3},
    }

    def pool(self, season):
        from app.services.derived_result_service import DerivedResultService
        cached = getattr(self, "_request_pools", {})
        if season not in cached:
            # Only football inputs are shared; user squads never enter this cache.
            cached[season] = DerivedResultService.get_or_compute(
                "squad-pool", {"season": season, "model": self.MODEL_VERSION},
                lambda: self._eligible_pool(season),
            )
            self._request_pools = cached
        rows = cached[season]
        if rows:
            self._last_weighting = rows[0]["season_weighting"]
            self.CURRENT_SEASON_WEIGHT = self._last_weighting["current_weight"]
            self.PREVIOUS_SEASON_WEIGHT = self._last_weighting["historical_weight"]
        from app.services.vt90_service import Vt90Service
        store=Vt90Service();index=store.summary_index(store.load(season))
        history_indexes={}
        decorated=[]
        for row in rows:
            item={**row,"components":{**(row.get("components") or {}),**index.get(row.get("player_id"),{})}}
            histories=[]
            for history in row.get("season_history") or []:
                historic=history.get("season")
                if historic not in history_indexes:history_indexes[historic]=store.summary_index(store.load(historic)) if historic else {}
                histories.append({**history,**history_indexes[historic].get(row.get("player_id"),{})})
            item["season_history"]=histories;decorated.append(item)
        return [row for row in decorated if row.get("serie_a_eligible", True)] if getattr(self, "_for_optimization", False) else decorated

    def _eligible_pool(self, season):
        from app.services.serie_a_eligibility_service import SerieAEligibilityService
        rows = super().pool(season)
        statuses = SerieAEligibilityService.statuses(season)
        for row in rows:
            status = statuses.get(row.get("player_id"), {})
            row["serie_a_eligible"] = status.get("eligible") is True
            row["serie_a_reason"] = status.get("reason", "Identità da verificare")
            if not row["serie_a_eligible"]:
                row["archived_quality_score"] = row["quality_score"]
                row["quality_score"] = 0
        return rows

    def _form_scores(self, season):
        from app.services.derived_result_service import DerivedResultService
        from app.services.form_snapshot_service import FormSnapshotService
        params={"season":season,"role":None,"window":3,"trend":None,"competitions":"all"}
        rows=DerivedResultService.get_or_compute("player-form-v2-sources",params,
            lambda:FormSnapshotService().build(season,window=3,competitions="all"),read_only=True)
        return {row["player_id"]:row.get("legacy_performance_score",row["form_score"]) for row in rows if row.get("player_id") is not None and row.get("legacy_performance_score",row.get("form_score")) is not None}

    def optimize(self, season, budget, budget_shares=None, *, diversify=False):
        if budget_shares is not None:
            shares = self._validated_budget_shares(budget_shares)
            configured = type("ConfiguredFantacalcioSquadService", (type(self),),
                              {"ROLE_BUDGET_SHARES": shares})
            service = configured(self.fantacalcio, self.form)
            service._request_pools = getattr(self, "_request_pools", {})
            result = service.optimize(season, budget, diversify=diversify)
            result["custom_budget_shares"] = True
            return result
        if not diversify:
            previous = getattr(self, "_for_optimization", False)
            self._for_optimization = True
            try:
                return super().optimize(season, budget)
            finally:
                self._for_optimization = previous
        original = [row for row in self.pool(season) if row.get("serie_a_eligible", True)]
        rng = random.Random(secrets.randbits(128))
        varied = deepcopy(original)
        for row in varied:
            row["quality_score"] += rng.uniform(-3, 3)
        varied.sort(key=lambda r: (r["classic_role"], -r["quality_score"], r["classic_current"]))
        configured = type("AlternativeSquadService", (type(self),),
                          {"pool": lambda instance, value: varied})
        service = configured(self.fantacalcio, self.form)
        service._last_weighting = self._last_weighting
        service.CURRENT_SEASON_WEIGHT = self.CURRENT_SEASON_WEIGHT
        service.PREVIOUS_SEASON_WEIGHT = self.PREVIOUS_SEASON_WEIGHT
        result = service.optimize(season, budget)
        scores = {r["external_player_id"]: r["quality_score"] for r in original}
        # Keep the displayed quality and benchmarks on the unmodified model.
        for row in result["players"]:
            row["quality_score"] = scores[row["external_player_id"]]
        result["average_quality"] = self._average_score(result["players"])
        result["alternative"] = True
        return result

    def evaluate(self, season, external_player_ids, budget=None):
        pool = self.pool(season)
        by_id = {row["external_player_id"]: row for row in pool}
        selected = [by_id[value] for value in external_player_ids if value in by_id]
        current_cost = sum(row["classic_current"] for row in selected)
        initial_budget = int(budget) if budget is not None else current_cost
        result = super().evaluate(season, external_player_ids, max(initial_budget, current_cost))
        # Le proposte singole sono alternative tra loro: non mostrare lo
        # stesso acquisto più volte contro calciatori diversi.
        unique_suggestions = []
        used_incoming = set()
        for suggestion in result.get("suggestions", []):
            incoming_id = suggestion["in"]["external_player_id"]
            if incoming_id in used_incoming:
                continue
            used_incoming.add(incoming_id)
            unique_suggestions.append(suggestion)
        result["suggestions"] = []
        result.update({
            "budget": initial_budget, "current_cost": current_cost,
            "remaining_budget": initial_budget - current_cost,
            "over_budget": current_cost > initial_budget,
            "multi_change_suggestions": self._multi_changes(pool, selected, initial_budget),
        })
        if result["over_budget"]:
            result["opinion"] = (
                f"Le QA attuali portano la rosa a {current_cost}, oltre il budget "
                f"iniziale di {initial_budget}. I cambi proposti riportano la rosa entro budget."
            )
        from app.services.squad_quality_service import SquadQualityService
        result["quality_review"] = SquadQualityService.review(result)
        return result

    def target_suggestions(
        self, season, external_player_ids, budget, target_player_ids,
    ):
        pool = self.pool(season)
        by_id = {row["external_player_id"]: row for row in pool}
        selected_ids = set(int(value) for value in external_player_ids)
        target_ids = list(dict.fromkeys(
            int(value) for value in target_player_ids
        ))
        if not 1 <= len(target_ids) <= 2:
            raise ValueError("Seleziona uno o due calciatori da acquistare.")
        missing = [value for value in target_ids if value not in by_id or not by_id[value].get("serie_a_eligible", True)]
        if missing:
            raise ValueError("Uno degli obiettivi non è presente nell'ultimo listone.")
        already_owned = [by_id[value]["player_name"] for value in target_ids if value in selected_ids]
        if already_owned:
            raise ValueError(
                "Hai già in rosa: " + ", ".join(already_owned)
            )
        selected = [by_id[value] for value in selected_ids if value in by_id]
        if len(selected) != sum(self.ROLE_LIMITS.values()):
            raise ValueError("Carica prima una rosa completa da 25 calciatori.")
        targets = [by_id[value] for value in target_ids]
        proposals = self._targeted_changes(
            pool, selected, int(budget), targets
        )
        return {
            "budget": int(budget),
            "current_cost": sum(row["classic_current"] for row in selected),
            "targets": [self._suggestion_player(row) for row in targets],
            "proposals": proposals,
        }

    def _targeted_changes(self, pool, selected, budget, targets):
        selected_ids = {row["external_player_id"] for row in selected}
        target_ids = {row["external_player_id"] for row in targets}
        target_roles = Counter(row["classic_role"] for row in targets)
        candidates = {}
        for role in self.ROLE_LIMITS:
            rows = [
                row for row in pool
                if row["classic_role"] == role
                and row["external_player_id"] not in selected_ids
                and row["external_player_id"] not in target_ids
                and row.get("serie_a_eligible", True)
            ]
            candidates[role] = sorted(
                rows,
                key=lambda row: (
                    row.get("quality_score", 0),
                    -row["classic_current"],
                ),
                reverse=True,
            )[:20]
        target_price = sum(row["classic_current"] for row in targets)
        target_score = sum(row.get("quality_score", 0) for row in targets)
        current_cost = sum(row["classic_current"] for row in selected)
        frontier_cache = {}
        proposals = []
        for size in range(len(targets), 5):
            for outgoing in combinations(selected, size):
                outgoing_roles = Counter(
                    row["classic_role"] for row in outgoing
                )
                if any(
                    outgoing_roles[role] < count
                    for role, count in target_roles.items()
                ):
                    continue
                fillers = outgoing_roles - target_roles
                signature = tuple(sorted(fillers.items()))
                frontier = frontier_cache.get(signature)
                if frontier is None:
                    frontier = self._incoming_frontier(candidates, signature, targets)
                    frontier_cache[signature] = frontier
                if not frontier:
                    continue
                outgoing_price = sum(
                    row["classic_current"] for row in outgoing
                )
                capacity = budget - current_cost + outgoing_price
                index = bisect_right(
                    [item[0] for item in frontier], capacity
                ) - 1
                if index < 0:
                    continue
                incoming_price, incoming_score, incoming = frontier[index]
                outgoing_score = sum(
                    row.get("quality_score", 0) for row in outgoing
                )
                proposals.append({
                    "changes": size,
                    "out": [
                        self._suggestion_player(row) for row in outgoing
                    ],
                    "in": [
                        self._suggestion_player(row) for row in incoming
                    ],
                    "score_gain": round(incoming_score - outgoing_score, 2),
                    "credits_freed": outgoing_price - incoming_price,
                    "final_cost": (
                        current_cost - outgoing_price + incoming_price
                    ),
                })
        proposals.sort(key=self._target_proposal_sort_key)
        unique_by_size = {
            size: [] for size in range(len(targets), 5)
        }
        seen = set()
        for proposal in proposals:
            key = self._target_proposal_key(proposal)
            if key in seen:
                continue
            seen.add(key)
            unique_by_size[proposal["changes"]].append(proposal)

        limits = self.TARGET_PROPOSAL_LIMITS[len(targets)]
        proposal_limit = sum(limits.values())
        selected_proposals = []
        selected_keys = set()
        for size, limit in limits.items():
            for proposal in unique_by_size.get(size, [])[:limit]:
                selected_proposals.append(proposal)
                selected_keys.add(
                    self._target_proposal_key(proposal)
                )

        # Se una fascia non contiene abbastanza combinazioni sostenibili,
        # completa comunque l'elenco privilegiando il minor numero di cambi.
        for proposal in sorted(
            proposals,
            key=lambda row: (
                row["changes"],
                *self._target_proposal_sort_key(row),
            ),
        ):
            key = self._target_proposal_key(proposal)
            if len(selected_proposals) >= proposal_limit:
                break
            if key in selected_keys:
                continue
            selected_proposals.append(proposal)
            selected_keys.add(key)
            if len(selected_proposals) == proposal_limit:
                break
        return selected_proposals[:proposal_limit]

    @staticmethod
    def _target_proposal_sort_key(proposal):
        return (
            -proposal["score_gain"],
            -proposal["credits_freed"],
            proposal["final_cost"],
        )

    @staticmethod
    def _target_proposal_key(proposal):
        return (
            tuple(sorted(
                row["external_player_id"] for row in proposal["out"]
            )),
            tuple(sorted(
                row["external_player_id"] for row in proposal["in"]
            )),
        )

    def _multi_changes(self, pool, selected, budget):
        selected_ids = {row["external_player_id"] for row in selected}
        outside = [row for row in pool if row["external_player_id"] not in selected_ids and row.get("serie_a_eligible", True)]
        candidates = {}
        for role in self.ROLE_LIMITS:
            role_rows = [row for row in outside if row["classic_role"] == role]
            candidates[role] = sorted(
                role_rows,
                key=lambda row: (row.get("quality_score", 0), -row["classic_current"]),
                reverse=True,
            )[:18]
        current_cost = sum(row["classic_current"] for row in selected)
        frontier_cache = {}
        proposals = []
        for size in (2, 3, 4):
            for outgoing in combinations(selected, size):
                signature = tuple(sorted(Counter(row["classic_role"] for row in outgoing).items()))
                frontier = frontier_cache.get(signature)
                if frontier is None:
                    frontier = self._incoming_frontier(candidates, signature)
                    frontier_cache[signature] = frontier
                if not frontier:
                    continue
                outgoing_price = sum(row["classic_current"] for row in outgoing)
                capacity = budget - current_cost + outgoing_price
                index = bisect_right([item[0] for item in frontier], capacity) - 1
                if index < 0:
                    continue
                incoming_price, incoming_score, incoming = frontier[index]
                gain = incoming_score - sum(row.get("quality_score", 0) for row in outgoing)
                if gain <= 0.5:
                    continue
                proposals.append({
                    "changes": size,
                    "out": [self._suggestion_player(row) for row in outgoing],
                    "in": [self._suggestion_player(row) for row in incoming],
                    "score_gain": round(gain, 2),
                    "credits_freed": outgoing_price - incoming_price,
                    "final_cost": current_cost - outgoing_price + incoming_price,
                })
        proposals.sort(
            key=lambda row: (row["score_gain"], -row["changes"], row["credits_freed"]),
            reverse=True,
        )
        unique_proposals = []
        seen_incoming_sets = set()
        for proposal in proposals:
            incoming_set = tuple(sorted(
                row["external_player_id"] for row in proposal["in"]
            ))
            if incoming_set in seen_incoming_sets:
                continue
            seen_incoming_sets.add(incoming_set)
            unique_proposals.append(proposal)
            # Sono strategie alternative, non cambi da sommare. Ogni
            # proposta contiene esclusivamente da due a quattro operazioni.
            if len(unique_proposals) == 10:
                break
        return unique_proposals

    @staticmethod
    def _incoming_frontier(candidates, signature, targets=()):
        """Combine Pareto fronts per role, preserving the exact best affordable score."""
        def prune(options):
            best = float("-inf")
            result = []
            for price, score, rows in sorted(options, key=lambda item: (item[0], -item[1])):
                if score > best:
                    result.append((price, score, rows))
                    best = score
            return result

        frontier = [(sum(r["classic_current"] for r in targets),
                     sum(r.get("quality_score", 0) for r in targets), tuple(targets))]
        for role, count in signature:
            role_front = prune((sum(r["classic_current"] for r in group),
                                sum(r.get("quality_score", 0) for r in group), group)
                               for group in combinations(candidates[role], count))
            frontier = prune((price + other_price, score + other_score, rows + other_rows)
                             for price, score, rows in frontier
                             for other_price, other_score, other_rows in role_front)
        return frontier

    @staticmethod
    def _suggestion_player(row):
        return {
            "external_player_id": row["external_player_id"],
            "player_name": row["player_name"],
            "classic_role": row["classic_role"],
            "classic_current": row["classic_current"],
            "quality_score": round(row.get("quality_score", 0), 2),
        }

    @classmethod
    def _validated_budget_shares(cls, values):
        if set(values) != set(cls.ROLE_LIMITS):
            raise ValueError(
                "Indica le percentuali per P, D, C e A."
            )
        try:
            shares = {role: float(values[role]) for role in cls.ROLE_LIMITS}
        except (TypeError, ValueError) as error:
            raise ValueError("Le percentuali devono essere numeriche.") from error
        if any(value <= 0 for value in shares.values()):
            raise ValueError("Ogni reparto deve avere una percentuale positiva.")
        total = sum(shares.values())
        if abs(total - 100.0) <= 0.01:
            shares = {role: value / 100.0 for role, value in shares.items()}
        elif abs(total - 1.0) > 0.0001:
            raise ValueError(
                f"Le percentuali devono totalizzare 100% (ora {total:g}%)."
            )
        return shares
