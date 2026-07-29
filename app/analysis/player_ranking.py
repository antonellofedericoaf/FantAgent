class PlayerRankingEngine:

    WEIGHTS = {
        "availability": 0.25,
        "starter": 0.25,
        "minutes": 0.25,
        "performance": 0.15,
        "contribution": 0.10,
    }

    def calculate(self, summary):
        observed = summary["observed_matches"]
        appearances = summary["appearances"]
        eligible_matches = max(
            observed - summary["injured"],
            0,
        )

        metrics = {
            "availability": self._ratio(
                appearances,
                eligible_matches,
            ),
            "starter": self._ratio(
                summary["starts"],
                appearances,
            ),
            "minutes": self._ratio(
                summary["minutes"],
                appearances * 90,
            ),
            "performance": self._rating(
                summary["average_rating"]
            ),
            "contribution": self._contribution(
                summary
            ),
        }

        available_weight = sum(
            self.WEIGHTS[name]
            for name, value in metrics.items()
            if value is not None
        )
        weighted_score = sum(
            metrics[name] * self.WEIGHTS[name]
            for name in metrics
            if metrics[name] is not None
        )
        discipline_penalty = min(
            summary["yellow_cards"]
            + summary["red_cards"] * 4,
            10,
        )
        score = (
            weighted_score / available_weight * 100
            if available_weight
            else 0
        )
        confidence = min(observed / 10, 1) * 100

        return {
            **summary,
            "ranking_score": round(
                max(score - discipline_penalty, 0),
                1,
            ),
            "confidence": round(confidence, 1),
            "confidence_label": self._confidence_label(
                confidence
            ),
            "availability_score": self._percentage(
                metrics["availability"]
            ),
            "starter_score": self._percentage(
                metrics["starter"]
            ),
            "minutes_score": self._percentage(
                metrics["minutes"]
            ),
            "performance_score": self._percentage(
                metrics["performance"]
            ),
            "contribution_score": self._percentage(
                metrics["contribution"]
            ),
            "discipline_penalty": discipline_penalty,
            "eligible_matches": eligible_matches,
        }

    @staticmethod
    def _ratio(value, maximum):
        if not maximum:
            return 0
        return min(max(value / maximum, 0), 1)

    @staticmethod
    def _rating(value):
        if value is None:
            return None
        return min(max(value / 10, 0), 1)

    def _contribution(self, summary):
        appearances = summary["appearances"]

        if not appearances:
            return 0

        if summary["position"] == "goalkeeper":
            if summary["saves"] is None:
                return None
            return self._ratio(
                summary["saves"],
                appearances * 4,
            )

        return self._ratio(
            summary["goals"] + summary["assists"],
            appearances * 0.5,
        )

    @staticmethod
    def _percentage(value):
        if value is None:
            return None
        return round(value * 100, 1)

    @staticmethod
    def _confidence_label(value):
        if value < 40:
            return "Bassa"
        if value < 70:
            return "Media"
        return "Alta"
