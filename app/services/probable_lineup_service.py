from app.services.depth_chart_service import (
    DepthChartService,
)


class ProbableLineupService:

    FORMATIONS = {
        "4-3-3": {
            "goalkeeper": 1,
            "defender": 4,
            "midfielder": 3,
            "forward": 3,
        },
        "3-4-3": {
            "goalkeeper": 1,
            "defender": 3,
            "midfielder": 4,
            "forward": 3,
        },
        "3-5-2": {
            "goalkeeper": 1,
            "defender": 3,
            "midfielder": 5,
            "forward": 2,
        },
        "4-2-3-1": {
            "goalkeeper": 1,
            "defender": 4,
            "midfielder": 2,
            "forward": 4,
        },
    }

    def select(
        self,
        team_name,
        season=None,
        formation="4-3-3",
        official_only=False,
        friendlies_only=False,
        competition_scope="club",
        target_external_match_id=None,
    ):
        requirements = self.FORMATIONS[formation]
        depth_chart = DepthChartService().build(
            team_name=team_name,
            season=season,
            official_only=official_only,
            friendlies_only=friendlies_only,
            competition_scope=competition_scope,
            target_external_match_id=target_external_match_id,
        )
        starters = []
        reserves = []
        shortages = {}

        for position, required in requirements.items():
            candidates = [
                player
                for player in depth_chart
                if (
                    player["position"] == position
                    and player["current_status"]
                    not in {"injured", "suspended"}
                )
            ]
            selected = candidates[:required]
            starters.extend(selected)
            reserves.extend(candidates[required:])

            if len(selected) < required:
                shortages[position] = (
                    required - len(selected)
                )

        return {
            "team": team_name,
            "formation": formation,
            "starters": starters,
            "reserves": reserves,
            "shortages": shortages,
            "average_probability": (
                round(
                    sum(
                        row["starter_probability"]
                        for row in starters
                    ) / len(starters),
                    1,
                )
                if starters
                else 0
            ),
        }
