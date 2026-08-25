from app.services.rotation_validation_service import (
    RotationValidationService,
)


records = [
    {
        "player_risk": "low",
        "rotated": index == 0,
    }
    for index in range(10)
] + [
    {
        "player_risk": "medium",
        "rotated": index < 4,
    }
    for index in range(10)
]

levels = RotationValidationService.summarize(records)
assert levels["low"] == {
    "observations": 10,
    "rotations": 1,
    "rotation_rate": 10.0,
}
assert levels["medium"]["rotation_rate"] == 40.0
assert (
    RotationValidationService._conclusion(
        levels,
        minimum_samples=10,
    )
    == "risk_supported"
)
assert (
    RotationValidationService._conclusion(
        levels,
        minimum_samples=20,
    )
    == "insufficient_data"
)

print("[OK] rotation validation")
