from app.normalization.availability import (
    STATUS_INJURED,
    availability_status,
)


class StarterProbabilityEngine:

    MODEL_VERSION = "starter_probability_v1.1"

    WEIGHTS = {
        "recent_starts": 0.50,
        "starts_10": 0.20,
        "appearances_10": 0.15,
        "minutes_10": 0.15,
    }

    def calculate(self, rows, current_status="active"):
        latest_10 = rows[:10]
        latest_5 = rows[:5]

        recent_eligible = self._eligible(latest_5)
        eligible_10 = self._eligible(latest_10)

        metrics = {
            "recent_starts": self._start_rate(
                recent_eligible
            ),
            "starts_10": self._start_rate(eligible_10),
            "appearances_10": self._appearance_rate(
                eligible_10
            ),
            "minutes_10": self._minutes_rate(
                eligible_10
            ),
        }

        base_probability = sum(
            metrics[name] * weight
            for name, weight in self.WEIGHTS.items()
        )
        unavailable = current_status in {
            STATUS_INJURED,
            "suspended",
        }
        probability = 0 if unavailable else base_probability
        sample_size = len(eligible_10)
        confidence = min(sample_size / 10, 1)

        return {
            "starter_probability": round(
                probability * 100,
                1,
            ),
            "base_probability": round(
                base_probability * 100,
                1,
            ),
            "confidence": round(confidence * 100, 1),
            "confidence_label": self._confidence_label(
                confidence
            ),
            "sample_size": sample_size,
            "recent_starts": round(
                metrics["recent_starts"] * 100,
                1,
            ),
            "starts_10": round(
                metrics["starts_10"] * 100,
                1,
            ),
            "appearances_10": round(
                metrics["appearances_10"] * 100,
                1,
            ),
            "minutes_10": round(
                metrics["minutes_10"] * 100,
                1,
            ),
        }

    @staticmethod
    def _eligible(rows):
        return [
            row
            for row in rows
            if availability_status(row) != STATUS_INJURED
        ]

    @staticmethod
    def _start_rate(rows):
        if not rows:
            return 0
        return sum(
            row["starter"] is True
            for row in rows
        ) / len(rows)

    @staticmethod
    def _appearance_rate(rows):
        if not rows:
            return 0
        return sum(row["played"] for row in rows) / len(rows)

    @staticmethod
    def _minutes_rate(rows):
        if not rows:
            return 0
        minutes = sum(row["minutes"] or 0 for row in rows)
        return min(minutes / (len(rows) * 90), 1)

    @staticmethod
    def _confidence_label(value):
        if value < 0.4:
            return "Bassa"
        if value < 0.7:
            return "Media"
        return "Alta"
