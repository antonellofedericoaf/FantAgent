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

    # Common multi-line shapes use the same positional depth constraints.
    for _shape in ("4-4-1-1", "4-1-4-1", "4-3-2-1", "4-1-3-2", "3-4-1-2", "3-3-3-1", "5-3-2", "5-4-1"):
        _lines = [int(value) for value in _shape.split("-")]
        FORMATIONS.setdefault(_shape, {"goalkeeper":1,"defender":_lines[0],"midfielder":sum(_lines[1:-1]),"forward":_lines[-1]})
        _slots = [("GK", {"goalkeeper"}, "goalkeeper")]
        for _index in range(_lines[0]):
            _slots.append(("DEF", {"centre_back", "left_back", "right_back", "left_wing_back", "right_wing_back"}, "defender"))
        for _index in range(sum(_lines[1:-1])):
            _slots.append(("MID", {"central_midfield", "defensive_midfield", "attacking_midfield", "left_midfield", "right_midfield"}, "midfielder"))
        for _index in range(_lines[-1]):
            _slots.append(("ATT", {"centre_forward", "striker", "left_winger", "right_winger", "second_striker"}, "forward"))
        TACTICAL_SLOTS.setdefault(_shape, tuple(_slots))

    def select(
        self, team_name, season=None, formation="auto", official_only=False,
        friendlies_only=False, competition_scope="club", competition=None,
        target_external_match_id=None,
    ):
        filters = dict(
            season=season, competition_scope=competition_scope,
            competition=competition, official_only=official_only,
            friendlies_only=friendlies_only,
            target_external_match_id=target_external_match_id,
        )
        analysis = None
        if formation in {None, "auto"}:
            analysis = FormationHistoryService().predict(
                team_name, supported=self.FORMATIONS, **filters,
            )
            formation = analysis["formation"] or "4-3-3"
        candidates = self._prediction_candidates(team_name, **filters)
        result = self._select_candidates(candidates, formation, "minutes_10")
        return {
            "team": team_name, "formation": formation,
            "formation_analysis": analysis,
            **self._formation_metadata(analysis),
            "formation_selection_reason": (
                analysis["selection_reason"] if analysis and analysis.get("formation")
                else "fallback_no_formation_history" if analysis
                else "requested_formation"
            ),
            **result,
        }

    @staticmethod
    def _formation_metadata(analysis):
        if analysis is None:
            return {
                "formation_status": "requested_formation",
                "formation_source": "requested",
                "formation_is_fallback": False,
                "formation_forecast_confidence": None,
            }
        supported = bool(analysis.get("formation"))
        return {
            "formation_status": "historical_evidence" if supported else "insufficient_data",
            "formation_source": "observed_history" if supported else "fallback_without_history",
            "formation_is_fallback": not supported,
            # Historical agreement is not a calibrated forecast probability.
            "formation_forecast_confidence": None if supported else 0.0,
        }

    @classmethod
    def _prediction_candidates(cls, team_name, engine=None, **filters):
        from app.services.starter_prediction_service import StarterPredictionService
        from app.services.tactical_role_service import TacticalRoleService
        from app.services.recent_tactical_role_service import RecentTacticalRoleService

        predictions = StarterPredictionService().predict(
            team_name, include_no_data=True, engine=engine, **filters,
        )
        from app.services.serie_a_eligibility_service import SerieAEligibilityService
        from app.normalization.season import football_season_from_date
        from datetime import date
        current_season = football_season_from_date(date.today())
        flags = SerieAEligibilityService.statuses(current_season) if filters.get("season", current_season) == current_season else {}
        predictions = [row for row in predictions if flags.get(row["player_id"], {}).get("eligible") is not False]
        tactical = {
            row["player_id"]: row
            for row in TacticalRoleService().find_for_players(
                [row["player_id"] for row in predictions]
            )
        }
        recent = FormationHistoryService().recent_roles(team_name, **filters)
        from app.database.connection import engine as identity_engine
        from sqlalchemy import text
        with identity_engine.connect() as connection:
            aliases = dict(connection.execute(text('SELECT source_player_id,target_player_id FROM player_merges')).all())
        def canonical(identifier):
            seen = set()
            while identifier in aliases and identifier not in seen:
                seen.add(identifier); identifier = aliases[identifier]
            return identifier
        rows = []
        for prediction in predictions:
            profile = tactical.get(prediction["player_id"], {})
            observed = recent.get(
                RecentTacticalRoleService.normalize_name(prediction["player"]), {},
            )
            rows.append({
                **prediction, **observed, "canonical_player_id":canonical(prediction["player_id"]),
                "tactical_position": profile.get("primary_position"),
                "tactical_positions": profile.get("positions", []),
                "tactical_source": profile.get("source"),
            })
        return rows

    @classmethod
    def _role_fit(cls, player, compatible, broad_position):
        score = cls._role_score(player, compatible, broad_position)
        if score >= 4:
            return 3, "observed_or_primary_role"
        if cls._alternative_role_score(player, compatible):
            return 2, "declared_secondary_role"
        if player.get("position") == broad_position:
            return 1, (
                "adapted_broad_role" if player.get("tactical_position")
                else "unverified_tactical_role"
            )
        return 0, "incompatible_role"

    @classmethod
    def _select_candidates(cls, candidates, formation, minutes_field):
        if formation not in cls.TACTICAL_SLOTS:
            raise ValueError(f"Modulo non supportato: {formation}")
        # A small appearance does not override the minimum minutes requirement.
        # In particular, previous-team appearances cannot activate a fallback.
        eligible = [
            row for row in candidates
            if row.get("sample_size", 0) > 0
            and row.get("current_team_sample_size", 0) > 0
            and row.get(minutes_field, 0) >= 20
            and row["current_status"] not in UNAVAILABLE_STATUSES
        ]
        selected_ids = set()
        selected = []
        shortages = {}
        pending = list(enumerate(cls.TACTICAL_SLOTS[formation]))
        while pending:
            def available(item):
                _, (_, compatible, broad) = item
                return [
                    row for row in eligible
                    if row.get("canonical_player_id", row["player_id"]) not in selected_ids
                    and cls._role_fit(row, compatible, broad)[0] > 0
                ]

            def priority(item):
                _, (_, compatible, broad) = item
                rows = available(item)
                # Fill scarce natural roles before versatile players are consumed.
                natural = sum(
                    cls._role_fit(row, compatible, broad)[0] == 3 for row in rows
                )
                best_fit = max(
                    (cls._role_fit(row, compatible, broad)[0] for row in rows),
                    default=0,
                )
                return (-best_fit, natural, len(rows), item[0])

            pending.sort(key=priority)
            index, (slot, compatible, broad) = item = pending.pop(0)
            rows = available(item)
            if not rows:
                shortages[slot] = shortages.get(slot, 0) + 1
                continue
            rows.sort(key=lambda row: (
                cls._role_fit(row, compatible, broad)[0],
                cls._selection_probability(row),
                row["starter_probability"], row["confidence"],
            ), reverse=True)
            player = rows[0]
            tier, reason = cls._role_fit(player, compatible, broad)
            selected.append((index, {
                **player, "lineup_slot": slot, "lineup_slot_index":index,
                "role_fallback": tier < 3,
                "role_fit": reason,
                "role_selection_priority": tier,
            }))
            selected_ids.add(player.get("canonical_player_id", player["player_id"]))
        starters = [row for _, row in sorted(selected, key=lambda item: item[0])]
        return {
            "starters": starters,
            "reserves": [row for row in eligible if row.get("canonical_player_id", row["player_id"]) not in selected_ids],
            "shortages": shortages,
            "average_probability": (
                round(sum(row["starter_probability"] for row in starters) / len(starters), 1)
                if starters else 0
            ),
            "role_selection_policy": "primary_then_declared_secondary_then_broad_role",
            "evidence_explanation": (
                "Ruoli naturali prima degli adattamenti; richiesti campione della squadra "
                "e almeno il 20% dei minuti ponderati nella finestra. Carenze lasciate visibili."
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
