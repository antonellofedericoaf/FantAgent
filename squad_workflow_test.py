"""Budget-safe alternatives and exact, bounded transfer search."""
from itertools import combinations, product
from unittest.mock import patch
import random

from app.services.fantacalcio_squad_service_v13 import FantacalcioStrategicSquadService as Service


class SyntheticService(Service):
    def __init__(self, *args):
        self.fantacalcio = object()
        self.form = object()
        self._last_weighting = {"current_weight": .5, "historical_weight": .5}

    def pool(self, season):
        rows = []
        for role, count in self.ROLE_LIMITS.items():
            for index in range(count + 3):
                rows.append({"external_player_id": len(rows) + 1, "player_name": f"{role}-{index}",
                             "classic_role": role, "classic_current": 1, "team_code": "TST",
                             "quality_score": 60 + index / 100, "components": {}})
        return rows


def test_alternatives_vary_without_changing_budget_roles_or_displayed_scores():
    service = SyntheticService()
    original = service.pool("2026-2027")
    with patch("app.services.fantacalcio_squad_service_v13.secrets.randbits", side_effect=[1, 2, 3]):
        results = [service.optimize("2026-2027", 50, diversify=True) for _ in range(3)]
    identities = set()
    scores = {p["external_player_id"]: p["quality_score"] for p in original}
    for result in results:
        players = result["players"]
        assert len(players) == len({p["external_player_id"] for p in players}) == 25
        assert result["cost"] <= 50
        for role, count in service.ROLE_LIMITS.items():
            assert len(result["by_role"][role]) == count
        assert all(p["quality_score"] == scores[p["external_player_id"]] for p in players)
        identities.add(tuple(sorted(p["external_player_id"] for p in players)))
    assert len(identities) > 1
    assert service.pool("2026-2027") == original
    baseline = service.optimize("2026-2027", 50)
    assert baseline == service.optimize("2026-2027", 50)


def test_role_frontiers_match_exhaustive_search_including_forced_targets():
    rng = random.Random(42)
    candidates = {role: [{"classic_current": rng.randint(1, 15), "quality_score": rng.randint(1, 100)}
                         for _ in range(7)] for role in ("d", "c", "a")}
    signature = (("d", 1), ("c", 2), ("a", 1))
    for targets in [(), ({"classic_current": 9, "quality_score": 51},)]:
        front = Service._incoming_frontier(candidates, signature, targets)
        exhaustive = []
        for groups in product(*(combinations(candidates[role], count) for role, count in signature)):
            rows = tuple(targets) + tuple(row for group in groups for row in group)
            exhaustive.append((sum(r["classic_current"] for r in rows), sum(r["quality_score"] for r in rows)))
        for budget in range(1, 70):
            expected = max((score for cost, score in exhaustive if cost <= budget), default=None)
            actual = max((score for cost, score, _ in front if cost <= budget), default=None)
            assert actual == expected
