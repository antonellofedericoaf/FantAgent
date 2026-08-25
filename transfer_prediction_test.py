from app.analysis.starter_probability import (
    StarterProbabilityEngine,
)
from app.services.starter_prediction_service import (
    StarterPredictionService,
)


def row(date, home, away):
    return {
        "date": date,
        "home_team": home,
        "away_team": away,
        "starter": True,
        "played": True,
        "minutes": 90,
        "absence_status": None,
        "on_bench": False,
    }


current = [row("26.07.26", "Napoli", "Carrarese")]
history = current + [
    row(f"{day:02d}.05.26", "Manchester United", "Chelsea")
    for day in range(24, 14, -1)
]

sample = StarterPredictionService._blended_sample(
    current,
    history,
)
context = StarterPredictionService._transfer_context(
    sample,
    "Napoli",
)

assert len(sample) == 10
assert context == {
    "transfer_context": "blended_after_transfer",
    "current_team_sample_size": 1,
    "previous_team_sample_size": 9,
}

engine = StarterProbabilityEngine()
result = engine.calculate(sample)

assert result["starter_probability"] == 50.2
assert result["base_probability"] == 50.2
assert result["confidence"] == 30.7
assert result["confidence_label"] == "Bassa"
