from app.services.depth_chart_service import (
    DepthChartService,
)
from app.models.availability import UNAVAILABLE_STATUSES
from app.services.formation_history_service import (
    FormationHistoryService,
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
        "4-4-2": {
            "goalkeeper": 1,
            "defender": 4,
            "midfielder": 4,
            "forward": 2,
        },
        "3-4-2-1": {
            "goalkeeper": 1,
            "defender": 3,
            "midfielder": 4,
            "forward": 3,
        },
    }
    TACTICAL_SLOTS = {
        "4-3-3": (
            ("GK", {"goalkeeper"}, "goalkeeper"),
            ("RB", {"right_back", "right_wing_back"}, "defender"),
            ("CB", {"centre_back"}, "defender"),
            ("CB", {"centre_back"}, "defender"),
            ("LB", {"left_back", "left_wing_back"}, "defender"),
            (
                "MID",
                {
                    "defensive_midfield",
                    "central_midfield",
                },
                "midfielder",
            ),
            (
                "MID",
                {
                    "defensive_midfield",
                    "central_midfield",
                },
                "midfielder",
            ),
            (
                "MID",
                {
                    "defensive_midfield",
                    "central_midfield",
                },
                "midfielder",
            ),
            (
                "RW",
                {
                    "right_winger",
                    "attacking_midfield",
                },
                "forward",
            ),
            ("CF", {"centre_forward"}, "forward"),
            (
                "LW",
                {
                    "left_winger",
                    "attacking_midfield",
                },
                "forward",
            ),
        ),
        "3-4-3": (
            ("GK", {"goalkeeper"}, "goalkeeper"),
            ("CB", {"centre_back"}, "defender"),
            ("CB", {"centre_back"}, "defender"),
            ("CB", {"centre_back"}, "defender"),
            ("RWB", {"right_wing_back", "right_back"}, "midfielder"),
            (
                "MID",
                {"defensive_midfield", "central_midfield"},
                "midfielder",
            ),
            (
                "MID",
                {"central_midfield", "attacking_midfield"},
                "midfielder",
            ),
            ("LWB", {"left_wing_back", "left_back"}, "midfielder"),
            ("RW", {"right_winger"}, "forward"),
            ("CF", {"centre_forward"}, "forward"),
            ("LW", {"left_winger"}, "forward"),
        ),
        "3-5-2": (
            ("GK", {"goalkeeper"}, "goalkeeper"),
            ("CB", {"centre_back"}, "defender"),
            ("CB", {"centre_back"}, "defender"),
            ("CB", {"centre_back"}, "defender"),
            ("RWB", {"right_wing_back", "right_back", "right_midfield"}, "midfielder"),
            (
                "MID",
                {"defensive_midfield", "central_midfield"},
                "midfielder",
            ),
            (
                "MID",
                {"central_midfield", "defensive_midfield"},
                "midfielder",
            ),
            (
                "MID",
                {"central_midfield", "defensive_midfield"},
                "midfielder",
            ),
            ("LWB", {"left_wing_back", "left_back", "left_midfield"}, "midfielder"),
            ("CF", {"centre_forward", "second_striker", "attacking_midfield"}, "forward"),
            ("CF", {"centre_forward", "second_striker", "attacking_midfield"}, "forward"),
        ),
        "4-2-3-1": (
            ("GK", {"goalkeeper"}, "goalkeeper"),
            ("RB", {"right_back", "right_wing_back"}, "defender"),
            ("CB", {"centre_back"}, "defender"),
            ("CB", {"centre_back"}, "defender"),
            ("LB", {"left_back", "left_wing_back"}, "defender"),
            (
                "DM",
                {"defensive_midfield", "central_midfield"},
                "midfielder",
            ),
            (
                "DM",
                {"defensive_midfield", "central_midfield"},
                "midfielder",
            ),
            (
                "RW",
                {"right_winger", "attacking_midfield"},
                "forward",
            ),
            (
                "AM",
                {"attacking_midfield"},
                "forward",
            ),
            (
                "LW",
                {"left_winger", "attacking_midfield"},
                "forward",
            ),
            ("CF", {"centre_forward"}, "forward"),
        ),
        "4-4-2": (
            ("GK", {"goalkeeper"}, "goalkeeper"),
            ("RB", {"right_back", "right_wing_back"}, "defender"),
            ("CB", {"centre_back"}, "defender"),
            ("CB", {"centre_back"}, "defender"),
            ("LB", {"left_back", "left_wing_back"}, "defender"),
            ("RM", {"right_midfield", "right_winger", "attacking_midfield"}, "midfielder"),
            ("MID", {"central_midfield", "defensive_midfield"}, "midfielder"),
            ("MID", {"central_midfield", "defensive_midfield"}, "midfielder"),
            ("LM", {"left_midfield", "left_winger", "attacking_midfield"}, "midfielder"),
            ("CF", {"centre_forward"}, "forward"),
            ("CF", {"centre_forward"}, "forward"),
        ),
        "3-4-2-1": (
            ("GK", {"goalkeeper"}, "goalkeeper"),
            ("CB", {"centre_back"}, "defender"),
            ("CB", {"centre_back"}, "defender"),
            ("CB", {"centre_back"}, "defender"),
            ("RWB", {"right_wing_back", "right_back"}, "midfielder"),
            ("MID", {"central_midfield", "defensive_midfield"}, "midfielder"),
            ("MID", {"central_midfield", "defensive_midfield"}, "midfielder"),
            ("LWB", {"left_wing_back", "left_back"}, "midfielder"),
            ("AM", {"attacking_midfield", "right_winger"}, "forward"),
            ("AM", {"attacking_midfield", "left_winger"}, "forward"),
            ("CF", {"centre_forward"}, "forward"),
        ),
    }

    def select(
        self,
        team_name,
        season=None,
        formation="auto",
        official_only=False,
        friendlies_only=False,
        competition_scope="club",
        competition=None,
        target_external_match_id=None,
    ):
        formation_analysis = None
        if formation in {None, "auto"}:
            formation_analysis = FormationHistoryService().predict(
                team_name,
                season=season,
                supported=self.FORMATIONS,
            )
            formation = (
                formation_analysis["formation"]
                or "4-3-3"
            )

        depth_chart = DepthChartService().build(
            team_name=team_name,
            season=season,
            official_only=official_only,
            friendlies_only=friendlies_only,
            competition_scope=competition_scope,
            competition=competition,
            target_external_match_id=target_external_match_id,
        )
        starters = []
        selected_ids = set()
        shortages = {}

        pending_slots = list(enumerate(self.TACTICAL_SLOTS[formation]))
        selected_rows = []
        while pending_slots:
            def available_for(item):
                _, (_, compatible, broad_position) = item
                return [
                    player
                    for player in depth_chart
                    if (
                        player["player_id"] not in selected_ids
                        and player.get("sample_size", 1) > 0
                        and player.get("minutes_10", 20) >= 20
                        and player["current_status"] not in UNAVAILABLE_STATUSES
                        and self._role_score(
                            player, compatible, broad_position,
                        ) > 0
                    )
                ]

            def slot_priority(item):
                available = available_for(item)
                scores = sorted(
                    (self._selection_probability(player) for player in available),
                    reverse=True,
                )
                best = scores[0] if scores else 0
                alternative = scores[1] if len(scores) > 1 else 0
                return (-(best - alternative), len(available), item[0])

            pending_slots.sort(
                key=slot_priority
            )
            slot_index, (slot, compatible, broad_position) = (
                pending_slots.pop(0)
            )
            candidates = [
                player
                for player in depth_chart
                if (
                    player["player_id"] not in selected_ids
                    and player.get("sample_size", 1) > 0
                    and player.get("minutes_10", 20) >= 20
                    and player["current_status"]
                    not in UNAVAILABLE_STATUSES
                    and self._role_score(
                        player,
                        compatible,
                        broad_position,
                    ) > 0
                )
            ]
            candidates.sort(
                key=lambda player: (
                    self._selection_probability(player),
                    player["starter_probability"],
                    self._role_score(
                        player, compatible, broad_position,
                    ),
                    player["confidence"],
                ),
                reverse=True,
            )
            role_fallback = False
            if not candidates:
                candidates = [
                    player
                    for player in depth_chart
                    if (
                        player["player_id"] not in selected_ids
                        and player.get("sample_size", 1) > 0
                        and player.get("minutes_10", 20) >= 20
                        and player.get("starter_probability", 0) >= 35
                        and player["current_status"]
                        not in UNAVAILABLE_STATUSES
                        and self._alternative_role_score(
                            player, compatible,
                        ) > 0
                    )
                ]
                candidates.sort(
                    key=lambda player: (
                        self._alternative_role_score(player, compatible),
                        self._selection_probability(player),
                        player["starter_probability"],
                    ),
                    reverse=True,
                )
                role_fallback = bool(candidates)
                if not candidates:
                    candidates = [
                        player
                        for player in depth_chart
                        if (
                            player["player_id"] not in selected_ids
                            and player.get("sample_size", 1) > 0
                            and player.get("minutes_10", 20) >= 20
                            and player["current_status"]
                            not in UNAVAILABLE_STATUSES
                            and player.get("position") == broad_position
                        )
                    ]
                    candidates.sort(
                        key=lambda player: (
                            self._selection_probability(player),
                            player["starter_probability"],
                            player["confidence"],
                        ),
                        reverse=True,
                    )
                    role_fallback = bool(candidates)
                    if not candidates:
                        shortages[slot] = shortages.get(slot, 0) + 1
                        continue

            selected = {
                **candidates[0],
                "lineup_slot": slot,
                "role_fallback": role_fallback,
            }
            selected_rows.append((slot_index, selected))
            selected_ids.add(selected["player_id"])

        starters = [
            player
            for _, player in sorted(selected_rows, key=lambda row: row[0])
        ]

        reserves = [
            player
            for player in depth_chart
            if (
                player["player_id"] not in selected_ids
                and player.get("sample_size", 1) > 0
                and player.get("minutes_10", 20) >= 20
                and player["current_status"]
                not in UNAVAILABLE_STATUSES
            )
        ]

        return {
            "team": team_name,
            "formation": formation,
            "formation_analysis": formation_analysis,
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

    @staticmethod
    def _selection_probability(player):
        """Temper probabilities based on the player's current-team sample."""
        sample = min(10, max(
            0, player.get("current_team_sample_size") or 0,
        ))
        if (
            player.get("transfer_context") == "blended_after_transfer"
            and sample < 5
        ):
            reliability = sample / 5
        else:
            reliability = 0.7 + (0.3 * sample / 10)
        return player["starter_probability"] * reliability

    @staticmethod
    def _alternative_role_score(player, compatible):
        primary = player.get("tactical_position")
        alternatives = [
            role
            for role in (player.get("tactical_positions") or [])
            if role and role != primary
        ]
        for index, role in enumerate(alternatives):
            if role in compatible:
                return max(1, len(alternatives) - index)
        return 0

    @staticmethod
    def _role_score(
        player,
        compatible,
        broad_position,
    ):
        recent = player.get("recent_tactical_position")
        primary = player.get("tactical_position")
        declared_roles = list(player.get("tactical_positions") or [])
        alternatives = [
            role for role in declared_roles if role and role != primary
        ]
        recent_counts = player.get("recent_tactical_counts") or {}
        recent_is_sustained = (
            recent
            and recent != primary
            and recent in alternatives
            and recent_counts.get(recent, 0) >= 4
        )

        if recent_is_sustained:
            return 5 if recent in compatible else 0
        if primary in compatible:
            return 4

        if not primary and not alternatives and player["position"] == broad_position:
            return 1
        return 0
