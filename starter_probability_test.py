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

assert regular["starter_probability"] == 71.9
assert regular["recent_starts"] == 68.4
assert regular["starts_3"] == 100.0
assert regular["minutes_3"] == 100.0
assert regular["minutes_5"] == 74.3
assert regular["sample_size"] == 5
assert regular["confidence"] == 72.7

injured = engine.calculate(
    [row(True) for _ in range(10)],
    current_status="injured",
)
assert injured["base_probability"] == 100.0
assert injured["starter_probability"] == 0.0

for unavailable_status in (
    "suspended",
    "not_called",
    "international_duty",
    "personal",
):
    unavailable = engine.calculate(
        [row(True) for _ in range(10)],
        current_status=unavailable_status,
    )
    assert unavailable["base_probability"] == 100.0
    assert unavailable["starter_probability"] == 0.0

doubtful = engine.calculate(
    [row(True) for _ in range(10)],
    current_status="doubtful",
)
assert doubtful["starter_probability"] == 100.0

returned = engine.calculate([
    row(True),
    row(False, played=False, minutes=0, absence_status="infortunato"),
])
assert returned["sample_size"] == 1
assert returned["starter_probability"] == 100.0

latest_start = [row(False) for _ in range(10)]
latest_start[0] = row(True)
oldest_start = [row(False) for _ in range(10)]
oldest_start[-1] = row(True)

assert (
    engine.calculate(latest_start)["starter_probability"]
    > engine.calculate(oldest_start)["starter_probability"]
)
