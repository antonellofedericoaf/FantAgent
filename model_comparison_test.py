from app.services.prediction_evaluation_service import (
    PredictionEvaluationService,
)


def row(model, match, accuracy, brier):
    return {
        "model_version": model,
        "target_match_id": match,
        "predictions": 20,
        "evaluated": 10,
        "accuracy": accuracy,
        "brier_score": brier,
    }


rows = [
    row("v1", 1, 70.0, 0.22),
    row("v1", 2, 80.0, 0.18),
    row("v1", 3, 100.0, 0.05),
    row("v2", 1, 80.0, 0.16),
    row("v2", 2, 90.0, 0.12),
    row("v2", 4, 10.0, 0.80),
]
result = PredictionEvaluationService._compare_records(rows)

assert result["common_matches"] == 2
assert result["comparable"] is True
assert result["winner_by_brier"] == "v2"
assert result["models"][0]["accuracy"] == 75.0
assert result["models"][1]["accuracy"] == 85.0
assert len(result["runs"]) == 4

single = PredictionEvaluationService._compare_records(
    [row("v1", 1, 70.0, 0.2)]
)
assert single["comparable"] is False
assert single["winner_by_brier"] is None

print("[OK] model comparison")
