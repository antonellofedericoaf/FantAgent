from app.analysis.recent_starter_probability import RecentStarterProbabilityEngine
from app.services.formation_history_service import FormationHistoryService
from app.services.probable_lineup_service import ProbableLineupService


class RecentProbableLineupService:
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
                team_name, supported=ProbableLineupService.FORMATIONS, **filters,
            )
            formation = analysis["formation"] or "4-3-3"
        candidates = ProbableLineupService._prediction_candidates(
            team_name, engine=RecentStarterProbabilityEngine(), **filters,
        )
        return {
            "team": team_name, "formation": formation,
            "formation_analysis": analysis,
            **ProbableLineupService._formation_metadata(analysis),
            "formation_selection_reason": (
                analysis["selection_reason"] if analysis and analysis.get("formation")
                else "fallback_no_formation_history" if analysis
                else "requested_formation"
            ),
            **ProbableLineupService._select_candidates(
                candidates, formation, "minutes_5",
            ),
            "model_version": RecentStarterProbabilityEngine.MODEL_VERSION,
            "window_weights": {"3": 60, "5": 40},
        }
