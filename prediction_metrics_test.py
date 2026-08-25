from app.services.prediction_evaluation_service import (
    PredictionEvaluationService,
)


rows = [
    {
        "predictions": 20,
        "evaluated": 10,
        "accuracy": 80.0,
        "brier_score": 0.1,
    },
    {
        "predictions": 10,
        "evaluated": 5,
        "accuracy": 40.0,
        "brier_score": 0.4,
    },
]

summary = PredictionEvaluationService._aggregate(rows)
assert summary == {
    "runs": 2,
    "predictions": 30,
    "evaluated": 15,
    "coverage": 50.0,
    "accuracy": 66.7,
    "brier_score": 0.2,
}
assert PredictionEvaluationService._aggregate([]) == {
    "runs": 0,
    "predictions": 0,
    "evaluated": 0,
    "coverage": 0,
    "accuracy": None,
    "brier_score": None,
}

print("[OK] prediction metrics")
