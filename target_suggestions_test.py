from collections import Counter

from app.services.fantacalcio_squad_service_v13 import (
    FantacalcioStrategicSquadService,
)


def player(identifier, role, price, score, label):
    return {
        "external_player_id": identifier,
        "player_name": label,
        "classic_role": role,
        "classic_current": price,
        "quality_score": score,
    }


service = FantacalcioStrategicSquadService.__new__(
    FantacalcioStrategicSquadService
)
selected = []
identifier = 1
for role, required in service.ROLE_LIMITS.items():
    for index in range(required):
        selected.append(player(
            identifier, role, 10, 40 + index,
            f"{role.upper()} titolare {index}",
        ))
        identifier += 1

outside = []
for role in service.ROLE_LIMITS:
    for index in range(4):
        outside.append(player(
            identifier, role, 10, 60 + index,
            f"{role.upper()} alternativa {index}",
        ))
        identifier += 1

target = player(identifier, "a", 12, 95, "Obiettivo")
pool = selected + outside + [target]
budget = sum(row["classic_current"] for row in selected) + 2

proposals = service._targeted_changes(
    pool, selected, budget, [target]
)
counts = Counter(row["changes"] for row in proposals)

assert len(proposals) == 12
assert counts == {1: 3, 2: 3, 3: 3, 4: 3}
assert [row["changes"] for row in proposals] == [
    1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4,
]
assert all(
    target["external_player_id"] in {
        row["external_player_id"] for row in proposal["in"]
    }
    for proposal in proposals
)

print("[OK] proposte obiettivo distribuite per numero di cambi")
