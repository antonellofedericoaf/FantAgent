from app.analysis.recent_starter_probability import (
    RecentStarterProbabilityEngine,
)
from app.models.availability import UNAVAILABLE_STATUSES
from app.services.formation_history_service import (
    FormationHistoryService,
)
from app.services.probable_lineup_service import (
    ProbableLineupService,
)
from app.services.starter_prediction_service import (
    StarterPredictionService,
)
from app.services.recent_tactical_role_service import (
    RecentTacticalRoleService,
)
from app.services.tactical_role_service import (
    TacticalRoleService,
)


class RecentProbableLineupService:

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
        if formation in {None, "auto"}:
            analysis = FormationHistoryService().predict(
                team_name,
                season=season,
                supported=ProbableLineupService.FORMATIONS,
            )
            formation = analysis["formation"] or "4-3-3"

        predictions = StarterPredictionService().predict(
            team_name=team_name,
            season=season,
            official_only=official_only,
            friendlies_only=friendlies_only,
            competition_scope=competition_scope,
            competition=competition,
            include_no_data=True,
            target_external_match_id=target_external_match_id,
            engine=RecentStarterProbabilityEngine(),
        )
        tactical_profiles = {
            row["player_id"]: row
            for row in TacticalRoleService().find(team_name)
        }
        recent_role_service = RecentTacticalRoleService()
        recent_profiles = recent_role_service.find(team_name, season)
        candidates = []
        for prediction in predictions:
            player_id = prediction.get("player_id")
            tactical = tactical_profiles.get(
                player_id,
                {},
            )
            candidates.append({
                **recent_profiles.get(
                    recent_role_service.normalize_name(
                        prediction["player"]
                    ),
                    {},
                ),
                **prediction,
                "player_id": (player_id or "name:" + recent_role_service.normalize_name(prediction["player"])),
                "tactical_position": tactical.get(
                    "primary_position"
                ),
                "tactical_positions": tactical.get(
                    "positions", []
                ),
                "tactical_source": tactical.get("source"),
            })

        starters = []
        selected_ids = set()
        shortages = {}
        pending_slots = list(enumerate(
            ProbableLineupService.TACTICAL_SLOTS[formation]
        ))
        selected_rows = []
        while pending_slots:
            def available_for(item):
                _, (_, compatible, broad_position) = item
                return [
                    player
                    for player in candidates
                    if (
                        player["player_id"] not in selected_ids
                        and player.get("sample_size", 1) > 0
                        and player.get("minutes_5", 20) >= 20
                        and player["current_status"] not in UNAVAILABLE_STATUSES
                        and ProbableLineupService._role_score(
                            player, compatible, broad_position,
                        ) > 0
                    )
                ]

            def slot_priority(item):
                available = available_for(item)
                scores = sorted(
                    (
                        ProbableLineupService._selection_probability(player)
                        for player in available
                    ),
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
            available = [
                player
                for player in candidates
                if (
                    player["player_id"] not in selected_ids
                    and player.get("sample_size", 1) > 0
                    and player.get("minutes_5", 20) >= 20
                    and player["current_status"]
                    not in UNAVAILABLE_STATUSES
                    and ProbableLineupService._role_score(
                        player,
                        compatible,
                        broad_position,
                    ) > 0
                )
            ]
            available.sort(
                key=lambda player: (
                    ProbableLineupService._selection_probability(player),
                    player["starter_probability"],
                    ProbableLineupService._role_score(
                        player, compatible, broad_position,
                    ),
                    player["confidence"],
                ),
                reverse=True,
            )
            role_fallback = False
            if not available:
                available = [
                    player
                    for player in candidates
                    if (
                        player["player_id"] not in selected_ids
                        and player.get("sample_size", 1) > 0
                        and player.get("minutes_5", 20) >= 20
                        and player.get("starter_probability", 0) >= 35
                        and player["current_status"]
                        not in UNAVAILABLE_STATUSES
                        and ProbableLineupService._alternative_role_score(
                            player, compatible,
                        ) > 0
                    )
                ]
                available.sort(
                    key=lambda player: (
                        ProbableLineupService._alternative_role_score(
                            player, compatible,
                        ),
                        ProbableLineupService._selection_probability(player),
                        player["starter_probability"],
                    ),
                    reverse=True,
                )
                role_fallback = bool(available)
                if not available:
                    available = [
                        player
                        for player in candidates
                        if (
                            player["player_id"] not in selected_ids
                            and player.get("sample_size", 1) > 0
                            and player.get("minutes_5", 20) >= 20
                            and player["current_status"]
                            not in UNAVAILABLE_STATUSES
                            and player.get("position") == broad_position
                        )
                    ]
                    available.sort(
                        key=lambda player: (
                            ProbableLineupService._selection_probability(player),
                            player["starter_probability"],
                            player["confidence"],
                        ),
                        reverse=True,
                    )
                    role_fallback = bool(available)
                    if not available:
                        available = [
                            player
                            for player in candidates
                            if (
                                player["player_id"] not in selected_ids
                                and player.get("sample_size", 1) > 0
                                and player.get("appearances_5", 0) > 0
                                and player["current_status"]
                                not in UNAVAILABLE_STATUSES
                                and ProbableLineupService._role_score(
                                    player, compatible, broad_position,
                                ) > 0
                            )
                        ]
                        available.sort(
                            key=lambda player: (
                                ProbableLineupService._selection_probability(player),
                                player["starter_probability"],
                                player["confidence"],
                            ),
                            reverse=True,
                        )
                        role_fallback = bool(available)
                    if not available:
                        shortages[slot] = shortages.get(slot, 0) + 1
                        continue
            selected = {
                **available[0],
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
            for player in candidates
            if (
                player["player_id"] not in selected_ids
                and player.get("sample_size", 1) > 0
                and player.get("minutes_5", 20) >= 20
                and player["current_status"]
                not in UNAVAILABLE_STATUSES
            )
        ]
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
            "model_version": (
                RecentStarterProbabilityEngine.MODEL_VERSION
            ),
            "window_weights": {
                "3": 60,
                "5": 40,
            },
        }
