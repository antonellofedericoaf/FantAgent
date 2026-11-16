from app.analysis.starter_probability import (
    StarterProbabilityEngine,
)
from app.models.availability import UNAVAILABLE_STATUSES


class RecentStarterProbabilityEngine(StarterProbabilityEngine):

    MODEL_VERSION = "recent_starter_probability_v1.1"
    WINDOW_WEIGHTS = {
        3: 0.60,
        5: 0.40,
    }
    SIGNAL_WEIGHTS = {
        "starts": 0.55,
        "appearances": 0.15,
        "minutes": 0.30,
    }

    def calculate(self, rows, current_status="active"):
        windows = {
            size: self._window_metrics(
                self._eligible(rows[:size])
            )
            for size in (3, 5, 8)
        }
        base_probability = sum(
            windows[size]["score"] * weight
            for size, weight in self.WINDOW_WEIGHTS.items()
        )
        unavailable = current_status in UNAVAILABLE_STATUSES
        probability = 0 if unavailable else base_probability
        eligible_8 = self._eligible(rows[:8])
        confidence = self._evidence_confidence(eligible_8)
        appearances_5 = sum(
            bool(row["played"])
            for row in self._eligible(rows[:5])
        )

        return {
            "starter_probability": round(probability * 100, 1),
            "base_probability": round(
                base_probability * 100,
                1,
            ),
            "confidence": round(confidence * 100, 1),
            "confidence_label": self._confidence_label(
                confidence
            ),
            "sample_size": len(eligible_8),
            "starts_3": round(
                windows[3]["starts"] * 100,
                1,
            ),
            "minutes_3": round(
                windows[3]["minutes"] * 100,
                1,
            ),
            "minutes_5": round(
                windows[5]["minutes"] * 100,
                1,
            ),
            "appearances_5": appearances_5,
            "recent_3_score": round(
                windows[3]["score"] * 100,
                1,
            ),
            "recent_5_score": round(
                windows[5]["score"] * 100,
                1,
            ),
            "recent_8_score": round(
                windows[8]["score"] * 100,
                1,
            ),
            "window_weights": {
                str(size): round(weight * 100)
                for size, weight in self.WINDOW_WEIGHTS.items()
            },
            "model_version": self.MODEL_VERSION,
        }

    def _window_metrics(self, rows):
        starts = self._weighted_rate(
            rows,
            lambda row: row["starter"] is True,
        )
        appearances = self._weighted_rate(
            rows,
            lambda row: bool(row["played"]),
        )
        minutes = self._weighted_rate(
            rows,
            lambda row: min(
                (row["minutes"] or 0) / 90,
                1,
            ),
        )
        score = (
            starts * self.SIGNAL_WEIGHTS["starts"]
            + appearances
            * self.SIGNAL_WEIGHTS["appearances"]
            + minutes * self.SIGNAL_WEIGHTS["minutes"]
        )
        return {
            "starts": starts,
            "appearances": appearances,
            "minutes": minutes,
            "score": score,
        }
