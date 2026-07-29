from unittest.mock import patch

from app.services.team_analysis_service import (
    TeamAnalysisService,
)


prediction = {
    "player": "Player One",
    "position": "midfielder",
    "starter_probability": 80,
    "confidence": 20,
    "confidence_label": "Bassa",
    "sample_size": 2,
    "current_status": "active",
}
lineup = {
    "formation": "4-3-3",
    "starters": [prediction],
    "reserves": [],
    "shortages": {"defender": 1},
    "average_probability": 80,
}

with (
    patch(
        "app.services.team_analysis_service."
        "ProbableLineupService.select",
        return_value=lineup,
    ),
    patch(
        "app.services.team_analysis_service."
        "StarterPredictionService.predict",
        return_value=[prediction],
    ),
    patch(
        "app.services.team_analysis_service."
        "PlayerInjuryService.find",
        return_value=[{
            "player": "Injured Player",
            "end_date": None,
        }],
    ),
    patch(
        "app.services.team_analysis_service."
        "DataQualityService.audit",
        return_value={
            "legacy_records": [],
            "possible_duplicate_groups": [],
        },
    ),
    patch(
        "app.services.team_analysis_service."
        "FixtureService.find",
        return_value=[],
    ),
):
    result = TeamAnalysisService().analyze("Napoli")

assert result["players_analyzed"] == 1
assert len(result["alerts"]) == 3
assert any("confidenza bassa" in alert for alert in result["alerts"])
assert any("infortun" in alert for alert in result["alerts"])
assert any("Rosa insufficiente" in alert for alert in result["alerts"])
