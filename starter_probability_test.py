from app.analysis.starter_probability import (
    StarterProbabilityEngine,
)


def row(
    starter,
    played=True,
    minutes=90,
    absence_status=None,
):
    return {
        "starter": starter,
        "played": played,
        "minutes": minutes,
        "absence_status": absence_status,
        "on_bench": absence_status == "in panchina",
    }


engine = StarterProbabilityEngine()
regular = engine.calculate([
    row(True),
    row(True),
    row(True),
    row(False, minutes=30),
    row(False, played=False, minutes=0, absence_status="in panchina"),
])

assert regular["starter_probability"] == 64.0
assert regular["recent_starts"] == 60.0
assert regular["sample_size"] == 5
assert regular["confidence"] == 50.0

injured = engine.calculate(
    [row(True) for _ in range(10)],
    current_status="injured",
)
assert injured["base_probability"] == 100.0
assert injured["starter_probability"] == 0.0

returned = engine.calculate([
    row(True),
    row(False, played=False, minutes=0, absence_status="infortunato"),
])
assert returned["sample_size"] == 1
assert returned["starter_probability"] == 100.0
