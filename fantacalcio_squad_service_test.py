from app.services.fantacalcio_squad_service import FantacalcioSquadService


class FakeSquadService(FantacalcioSquadService):
    def __init__(self):
        pass

    def pool(self, season):
        rows = []
        identifier = 1
        for role, required in self.ROLE_LIMITS.items():
            for index in range(required):
                for tier, price, score in (
                    ("base", 1, 50.0),
                    ("top", 2, 80.0),
                ):
                    rows.append({
                        "external_player_id": identifier,
                        "player_id": identifier,
                        "player_name": f"{role.upper()} {index} {tier}",
                        "team_code": "TST",
                        "classic_role": role,
                        "classic_current": price,
                        "quality_score": score,
                        "components": {},
                        "confidence": 100,
                        "deal_score": score,
                        "recommendation": "test",
                    })
                    identifier += 1
        return rows


service = FakeSquadService()
cheap = service.optimize("2026-2027", 25)
assert cheap["cost"] == 25
assert len(cheap["players"]) == 25
assert cheap["average_quality"] == 50.0
assert all(
    len(cheap["by_role"][role]) == required
    for role, required in service.ROLE_LIMITS.items()
)

best = service.optimize("2026-2027", 50)
assert best["cost"] == 50
assert best["average_quality"] == 80.0

evaluation = service.evaluate(
    "2026-2027",
    [row["external_player_id"] for row in cheap["players"]],
    budget=50,
)
assert evaluation["complete"] is True
assert evaluation["quality_gap"] == 30.0
assert evaluation["suggestions"]
print("[OK] ottimizzazione e valutazione rosa Fantacalcio")
