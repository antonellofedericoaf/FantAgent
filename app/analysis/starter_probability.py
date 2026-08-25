from app.normalization.availability import (
    STATUS_INJURED,
    availability_status,
)
from app.models.availability import UNAVAILABLE_STATUSES


class StarterProbabilityEngine:

    MODEL_VERSION = "starter_probability_v1.3"

    RECENCY_WEIGHTS = (
        1.00, 0.90, 0.80, 0.70, 0.55,
        0.45, 0.35, 0.28, 0.22, 0.18,
    )
    HISTORICAL_SEASON_FACTOR = 0.60
    PREVIOUS_TEAM_FACTOR = 0.25
    UNCERTAIN_BASELINE = 0.25

    WEIGHTS = {
        "recent_starts": 0.50,
        "starts_10": 0.20,
        "appearances_10": 0.15,
        "minutes_10": 0.15,
    }

    def calculate(self, rows, current_status="active"):
        latest_10 = rows[:10]
        latest_5 = rows[:5]
        latest_3 = rows[:3]

        recent_eligible = self._eligible(latest_5)
        eligible_3 = self._eligible(latest_3)
        eligible_10 = self._eligible(latest_10)

        metrics = {
            "starts_3": self._weighted_rate(
                eligible_3,
                lambda row: row["starter"] is True,
            ),
            "minutes_3": self._weighted_rate(
                eligible_3,
                lambda row: min(
                    (row["minutes"] or 0) / 90,
                    1,
                ),
            ),
            "minutes_5": self._weighted_rate(
                recent_eligible,
                lambda row: min(
                    (row["minutes"] or 0) / 90,
                    1,
                ),
            ),
            "recent_starts": self._weighted_rate(
                recent_eligible,
                lambda row: row["starter"] is True,
            ),
            "starts_10": self._weighted_rate(
                eligible_10,
                lambda row: row["starter"] is True,
            ),
            "appearances_10": self._weighted_rate(
                eligible_10,
                lambda row: bool(row["played"]),
            ),
            "minutes_10": self._weighted_rate(
                eligible_10,
                lambda row: min(
                    (row["minutes"] or 0) / 90,
                    1,
                ),
            ),
        }

        base_probability = sum(
            metrics[name] * weight
            for name, weight in self.WEIGHTS.items()
        )
        unavailable = current_status in UNAVAILABLE_STATUSES
        probability = 0 if unavailable else base_probability
        sample_size = len(eligible_10)
        confidence = self._evidence_confidence(
            eligible_10
        )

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
            "starts_3": round(
                metrics["starts_3"] * 100,
                1,
            ),
            "minutes_3": round(
                metrics["minutes_3"] * 100,
                1,
            ),
            "minutes_5": round(
                metrics["minutes_5"] * 100,
                1,
            ),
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

    def _weighted_rate(self, rows, value_getter):
        if not rows:
            return 0

        numerator = 0
        denominator = 0
        for index, row in enumerate(rows):
            recency = self.RECENCY_WEIGHTS[index]
            evidence = self._evidence_factor(row)
            value = float(value_getter(row))
            adjusted_value = (
                self.UNCERTAIN_BASELINE
                + evidence
                * (value - self.UNCERTAIN_BASELINE)
            )
            numerator += recency * adjusted_value
            denominator += recency

        return numerator / denominator

    def _evidence_confidence(self, rows):
        if not rows:
            return 0

        numerator = sum(
            self.RECENCY_WEIGHTS[index]
            * self._evidence_factor(row)
            for index, row in enumerate(rows)
        )
        denominator = sum(self.RECENCY_WEIGHTS)
        return min(numerator / denominator, 1)

    def _evidence_factor(self, row):
        season_factor = (
            1
            if row.get("_sample_origin")
            in {None, "current_season"}
            else self.HISTORICAL_SEASON_FACTOR
        )
        team_factor = (
            1
            if row.get(
                "_current_team_observation",
                True,
            )
            else self.PREVIOUS_TEAM_FACTOR
        )
        return season_factor * team_factor

    @staticmethod
    def _confidence_label(value):
        if value > 1:
            value /= 100
        if value < 0.4:
            return "Bassa"
        if value < 0.7:
            return "Media"
        return "Alta"
