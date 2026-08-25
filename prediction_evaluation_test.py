from app.services.prediction_evaluation_service import (
    PredictionEvaluationService,
)


details = [
    {
        "predicted_starter": True,
        "actual_starter": True,
        "squared_error": 0.04,
    },
    {
        "predicted_starter": False,
        "actual_starter": True,
        "squared_error": 0.36,
    },
]

metrics = PredictionEvaluationService._metrics(
    details,
    total=4,
)

assert metrics == {
    "predictions": 4,
    "evaluated": 2,
    "coverage": 50.0,
    "accuracy": 50.0,
    "brier_score": 0.2,
}

perfect = PredictionEvaluationService._metrics(
    [{
        "predicted_starter": True,
        "actual_starter": True,
        "squared_error": 0.01,
    }],
    total=1,
)
assert perfect["accuracy"] == 100.0
assert perfect["brier_score"] == 0.01
