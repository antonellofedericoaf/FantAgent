from app.analysis.recent_starter_probability import (
    RecentStarterProbabilityEngine,
)


def row(starter, minutes=None):
    return {
        "starter": starter,
        "played": True,
        "minutes": (
            minutes
            if minutes is not None
            else (90 if starter else 30)
        ),
        "absence_status": None,
        "on_bench": False,
    }


engine = RecentStarterProbabilityEngine()
hot = engine.calculate(
    [row(True) for _ in range(3)]
    + [row(False) for _ in range(5)]
)
cold = engine.calculate(
    [row(False) for _ in range(3)]
    + [row(True) for _ in range(5)]
)

assert hot["starter_probability"] > cold["starter_probability"]
assert hot["recent_3_score"] > cold["recent_3_score"]
assert hot["window_weights"] == {"3": 60, "5": 40}
assert engine.calculate(
    [row(True) for _ in range(8)],
    current_status="injured",
)["starter_probability"] == 0
print("[OK] modello forma recente")