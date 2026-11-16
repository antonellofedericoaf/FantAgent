from collections import defaultdict

from app.services.starter_prediction_service import (
    StarterPredictionService,
)
from app.services.recent_tactical_role_service import (
    RecentTacticalRoleService,
)
from app.services.tactical_role_service import (
    TacticalRoleService,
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
        competition=None,
        target_external_match_id=None,
    ):
        predictions = StarterPredictionService().predict(
            team_name=team_name,
            season=season,
            official_only=official_only,
            friendlies_only=friendlies_only,
            competition_scope=competition_scope,
            competition=competition,
            include_no_data=True,
            target_external_match_id=target_external_match_id,
        )
        grouped = defaultdict(list)
        tactical_profiles = {
            row["player_id"]: row
            for row in TacticalRoleService().find_for_players(
                [row["player_id"] for row in predictions]
            )
        }

        recent_role_service = RecentTacticalRoleService()
        recent_profiles = recent_role_service.find(team_name, season)

        for prediction in predictions:
            tactical = tactical_profiles.get(
                prediction["player_id"],
                {},
            )
            prediction = {
                **recent_profiles.get(
                    recent_role_service.normalize_name(
                        prediction["player"]
                    ),
                    {},
                ),
                **prediction,
                "tactical_position": tactical.get(
                    "primary_position"
                ),
                "tactical_positions": tactical.get(
                    "positions",
                    [],
                ),
                "tactical_source": tactical.get(
                    "source"
                ),
            }
            grouped[prediction["position"]].append(
                prediction
            )

        rows = []
        for position, players in grouped.items():
            players.sort(
                key=lambda row: (
                    row["current_status"]
                    not in UNAVAILABLE_STATUSES,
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

        tactical_groups = defaultdict(list)
        for row in rows:
            tactical_groups[
                row["tactical_position"]
                or row["position"]
            ].append(row)

        for players in tactical_groups.values():
            players.sort(
                key=lambda row: (
                    row["current_status"]
                    not in UNAVAILABLE_STATUSES,
                    row["starter_probability"],
                    row["confidence"],
                ),
                reverse=True,
            )
            for order, player in enumerate(
                players,
                start=1,
            ):
                player["tactical_depth_order"] = order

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
from app.models.availability import UNAVAILABLE_STATUSES
