from app.services.player_injury_service import (
    PlayerInjuryService,
)
from app.services.probable_lineup_service import (
    ProbableLineupService,
)
from app.services.starter_prediction_service import (
    StarterPredictionService,
)
from app.services.recent_probable_lineup_service import (
    RecentProbableLineupService,
)
from app.services.data_quality_service import (
    DataQualityService,
)
from app.services.fixture_service import FixtureService
from app.services.formation_history_service import same_squad
from app.services.schedule_load_service import (
    ScheduleLoadService,
)
from app.services.player_availability_service import (
    PlayerAvailabilityService,
)
from app.services.tactical_role_service import TacticalRoleService
from app.models.availability import UNAVAILABLE_STATUSES


class TeamAnalysisService:

    ALGORITHM_VERSION = "api_lineup_v2_incremental_two_views"

    def analyze(self, team_name, season=None, formation='auto', **filters):
        from app.services.api_team_analysis_service import ApiTeamAnalysisService
        from app.normalization.season import football_season_from_date
        from datetime import date
        return ApiTeamAnalysisService().analyze(team_name,season or football_season_from_date(date.today()),formation=formation,**filters)

    def analyze_legacy(
        self,
        team_name,
        season=None,
        formation="auto",
        competition_scope="club",
        competition=None,
        official_only=False,
        friendlies_only=False,
        save_prediction=False,
    ):
        fixtures = FixtureService().find(
            team_name=team_name,
            season=season,
            competition_scope=competition_scope,
            competition=competition,
            official_only=official_only,
            friendlies_only=friendlies_only,
            limit=None,
        )
        fixtures = [
            fixture for fixture in fixtures
            if fixture.get("source") in {"diretta", "api_football"}
            and (same_squad(fixture.get("home_team"), team_name)
                 or same_squad(fixture.get("away_team"), team_name))
        ][:1]
        target_match_id = (
            fixtures[0]["external_match_id"]
            if fixtures
            else None
        )
        lineup = ProbableLineupService().select(
            team_name=team_name,
            season=season,
            formation=formation,
            competition_scope=competition_scope,
            competition=competition,
            official_only=official_only,
            friendlies_only=friendlies_only,
            target_external_match_id=target_match_id,
        )
        formation_history = lineup.get("formation_analysis") or {}
        if formation in {None, "auto"}:
            lineup = self._choose_formation(
                lineup, ProbableLineupService().select,
                formation_history,
                dict(
                    team_name=team_name, season=season,
                    competition_scope=competition_scope, competition=competition,
                    official_only=official_only, friendlies_only=friendlies_only,
                    target_external_match_id=target_match_id,
                ),
            )

        recent_lineup = RecentProbableLineupService().select(
            team_name=team_name,
            season=season,
            formation=lineup["formation"],
            competition_scope=competition_scope,
            competition=competition,
            official_only=official_only,
            friendlies_only=friendlies_only,
            target_external_match_id=target_match_id,
        )
        recent_lineup["formation_analysis"] = formation_history
        if formation in {None, "auto"}:
            recent_lineup.update(ProbableLineupService._formation_metadata(formation_history))
        recent_lineup["formation_selection_reason"] = lineup.get(
            "formation_selection_reason", "observed_formation_history",
        )
        if formation in {None, "auto"}:
            recent_lineup = self._choose_formation(
                recent_lineup, RecentProbableLineupService().select,
                formation_history,
                dict(
                    team_name=team_name, season=season,
                    competition_scope=competition_scope, competition=competition,
                    official_only=official_only, friendlies_only=friendlies_only,
                    target_external_match_id=target_match_id,
                ),
            )
        predictions = StarterPredictionService().predict(
            team_name=team_name,
            season=season,
            competition_scope=competition_scope,
            competition=competition,
            official_only=official_only,
            friendlies_only=friendlies_only,
            include_no_data=True,
            target_external_match_id=target_match_id,
            save_snapshot=save_prediction,
        )
        tactical_profiles = {
            row["player_id"]: row
            for row in TacticalRoleService().find_for_players(
                [row["player_id"] for row in predictions]
            )
        }
        for row in predictions:
            tactical = tactical_profiles.get(row.get("player_id"), {})
            row["tactical_position"] = tactical.get("primary_position")
            row["tactical_positions"] = tactical.get("positions", [])
            row["tactical_source"] = tactical.get("source")

        schedule_load = (
            ScheduleLoadService().analyze(
                team_name=team_name,
                target_external_match_id=target_match_id,
                season=season,
            )
            if target_match_id
            else None
        )
        load_by_player = {
            row["player"]: row
            for row in (
                schedule_load["players"]
                if schedule_load
                else []
            )
        }
        for row in predictions:
            row["schedule_load"] = load_by_player.get(
                row["player"]
            )
        for row in lineup["starters"]:
            row["schedule_load"] = load_by_player.get(
                row["player"]
            )
        for row in recent_lineup["starters"]:
            row["schedule_load"] = load_by_player.get(
                row["player"]
            )
        active_injuries = PlayerInjuryService().find(
            team_name=team_name,
            active_only=True,
        )
        cleared_injury_players = {
            row["player"]
            for row in predictions
            if row.get("status_source") == "played_after_injury"
        }
        if cleared_injury_players:
            active_injuries = [
                injury
                for injury in active_injuries
                if injury["player"] not in cleared_injury_players
            ]
        next_match_date = (
            fixtures[0]["kickoff_at"][:10]
            if (
                fixtures
                and fixtures[0]["kickoff_at"]
            )
            else None
        )
        for injury in active_injuries:
            injury["available_for_next_match"] = (
                bool(
                    next_match_date
                    and injury["end_date"]
                    and injury["end_date"]
                    < next_match_date
                )
            )
        active_availability = (
            PlayerAvailabilityService().find(
                team_name=team_name,
                active_only=True,
                on_date=next_match_date,
            )
        )
        data_quality = DataQualityService().audit(
            team_name,
            season,
        )
        starter_names = {
            row["player"]
            for row in lineup["starters"]
        }
        alternatives = [
            row
            for row in predictions
            if (
                row["player"] not in starter_names
                and row["current_status"]
                not in UNAVAILABLE_STATUSES
            )
        ][:7]
        alerts = self._alerts(
            lineup,
            predictions,
            active_injuries,
            data_quality,
            schedule_load,
            active_availability,
        )

        return {
            "algorithm_version": self.ALGORITHM_VERSION,
            "team": team_name,
            "season": season,
            "lineup": lineup,
            "recent_lineup": recent_lineup,
            "predictions": predictions,
            "alternatives": alternatives,
            "active_injuries": active_injuries,
            "active_availability": active_availability,
            "alerts": alerts,
            "players_analyzed": len(predictions),
            "data_quality": data_quality,
            "next_match": fixtures[0] if fixtures else None,
            "schedule_load": schedule_load,
        }

    @classmethod
    def _choose_formation(cls, initial, select, history, filters):
        if history.get("selection_reason") == "latest_observed_lineup" and history.get("formation"):
            return initial
        starters = initial.get("starters", [])
        adaptations = sum(bool(row.get("role_fallback")) for row in starters)
        if len(starters) == 11 and not adaptations and history.get("formation"):
            return initial

        observed = {
            row["formation"] for row in history.get("history", [])
        }
        candidates = [initial]
        for shape in ProbableLineupService.FORMATIONS:
            if shape == initial["formation"]:
                continue
            # A complete historical shape can change only for better role fit
            # within observed tactical alternatives. Shortages justify exploration.
            if len(starters) == 11 and observed and shape not in observed:
                continue
            candidates.append(select(formation=shape, **filters))

        def score(candidate):
            rows = candidate.get("starters", [])
            return (
                len(rows),
                -sum(bool(row.get("role_fallback")) for row in rows),
                candidate["formation"] == history.get("formation"),
                candidate["formation"] in observed,
                cls._lineup_selection_score(candidate),
            )
        chosen = max(candidates, key=score)
        chosen["formation_analysis"] = history
        chosen.update(ProbableLineupService._formation_metadata(history))
        if not history.get("formation"):
            chosen["formation_selection_reason"] = "fallback_no_formation_history"
        elif chosen["formation"] != initial["formation"]:
            chosen["formation_selection_reason"] = (
                "historical_formation_shortages"
                if len(starters) < 11 else "observed_alternative_better_role_fit"
            )
        return chosen

    @staticmethod
    def _lineup_selection_score(lineup):
        starters = lineup.get("starters", [])
        return (
            len(starters),
            -sum(bool(row.get("role_fallback")) for row in starters),
            sum(ProbableLineupService._selection_probability(row) for row in starters),
        )

    @staticmethod
    def _alerts(
        lineup,
        predictions,
        injuries,
        data_quality,
        schedule_load=None,
        availability=None,
    ):
        alerts = []
        history = lineup.get("formation_analysis") or {}
        if history:
            coverage = history.get("coverage") or {}
            latest = history.get("latest_observation_date") or "nessuna"
            age = history.get("evidence_age_days")
            age_text = f", età {age} giorni" if age is not None else ""
            alerts.append(
                "Modulo: ultima osservazione "
                f"{latest}{age_text}; copertura "
                f'{coverage.get("matches_with_formation", 0)}/'
                f'{coverage.get("eligible_matches", 0)} gare. '
                "L'accordo storico non è certezza attuale."
            )
        if lineup.get("formation_is_fallback"):
            alerts.append(
                "Modulo di ripiego: storico insufficiente nei filtri richiesti; "
                "nessuna confidenza tattica attribuita al modulo predefinito."
            )
        adapted = sum(bool(row.get("role_fallback")) for row in lineup["starters"])
        if adapted:
            alerts.append(f"{adapted} ruoli adattati o non verificati nell'undici stimato.")
        low_confidence = sum(
            row["confidence"] < 40
            for row in lineup["starters"]
        )
        no_sample = sum(
            row["sample_size"] == 0
            for row in predictions
        )

        if low_confidence:
            alerts.append(
                (
                    "1 titolare stimato con confidenza bassa."
                    if low_confidence == 1
                    else (
                        f"{low_confidence} titolari stimati "
                        "con confidenza bassa."
                    )
                )
            )
        if no_sample:
            alerts.append(
                (
                    "1 giocatore senza un campione utile "
                    "nel periodo."
                    if no_sample == 1
                    else (
                        f"{no_sample} giocatori senza un "
                        "campione utile nel periodo."
                    )
                )
            )
        if injuries:
            alerts.append(
                (
                    "1 infortunio attualmente aperto."
                    if len(injuries) == 1
                    else (
                        f"{len(injuries)} infortuni "
                        "attualmente aperti."
                    )
                )
            )
            expected_returns = sum(
                injury.get(
                    "available_for_next_match",
                    False,
                )
                for injury in injuries
            )
            if expected_returns:
                alerts.append(
                    (
                        "1 infortunato ha un rientro indicato "
                        "prima della prossima partita."
                        if expected_returns == 1
                        else (
                            f"{expected_returns} infortunati "
                            "hanno un rientro indicato prima "
                            "della prossima partita."
                        )
                    )
                )
        if availability:
            alerts.append(
                (
                    "1 indisponibilità non medica "
                    "per la prossima partita."
                    if len(availability) == 1
                    else (
                        f"{len(availability)} indisponibilità "
                        "non mediche per la prossima partita."
                    )
                )
            )
        if lineup["shortages"]:
            alerts.append(
                "Rosa insufficiente per il modulo: "
                f'{lineup["shortages"]}.'
            )
        if (
            schedule_load
            and schedule_load["team_rotation_risk"]
            in {"medium", "high"}
        ):
            alerts.append(
                "Rischio rotazione squadra: "
                f'{schedule_load["team_rotation_risk"]}; '
                f'{schedule_load["rest_days"]} giorni di riposo, '
                f'{schedule_load["matches_last_7_days"]} '
                "gare negli ultimi 7 giorni."
            )
        if data_quality["legacy_records"]:
            alerts.append(
                f'{len(data_quality["legacy_records"])} '
                "record legacy esclusi dall'analisi."
            )
        if data_quality["possible_duplicate_groups"]:
            alerts.append(
                f'{len(data_quality["possible_duplicate_groups"])} '
                "possibili duplicati segnalati dall'audit."
            )

        return alerts
