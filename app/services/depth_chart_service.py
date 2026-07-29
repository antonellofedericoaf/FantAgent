from collections import defaultdict

from app.services.starter_prediction_service import (
    StarterPredictionService,
)


class DepthChartService:

    POSITION_ORDER = {
        "goalkeeper": 0,
        "defender": 1,
        "midfielder": 2,
        "forward": 3,
    }

    def build(
        self,
        team_name,
        season=None,
        official_only=False,
        friendlies_only=False,
        competition_scope="club",
        target_external_match_id=None,
    ):
        predictions = StarterPredictionService().predict(
            team_name=team_name,
            season=season,
            official_only=official_only,
            friendlies_only=friendlies_only,
            competition_scope=competition_scope,
            include_no_data=True,
            target_external_match_id=target_external_match_id,
        )
        grouped = defaultdict(list)

        for prediction in predictions:
            grouped[prediction["position"]].append(
                prediction
            )

        rows = []
        for position, players in grouped.items():
            players.sort(
                key=lambda row: (
                    row["current_status"] != "injured",
                    row["starter_probability"],
                    row["confidence"],
                    row["player"],
                ),
                reverse=True,
            )
            for order, player in enumerate(
                players,
                start=1,
            ):
                rows.append({
                    **player,
                    "depth_order": order,
                })

        return sorted(
            rows,
            key=lambda row: (
                self.POSITION_ORDER.get(
                    row["position"],
                    99,
                ),
                row["depth_order"],
            ),
        )
