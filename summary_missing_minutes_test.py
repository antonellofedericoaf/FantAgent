from app.services.player_summary_service import (
    PlayerSummaryService,
)


def row(minutes):
    return {
        "player": "Test Player",
        "position": "defender",
        "played": True,
        "starter": True,
        "on_bench": False,
        "absence_status": None,
        "minutes": minutes,
        "rating": None,
        "goals": 0,
        "assists": 0,
        "yellow_cards": 0,
        "red_cards": 0,
        "saves": None,
    }


summary = PlayerSummaryService._summarize_player(
    "Test Player",
    [row(90), row(None), row(45)],
)
assert summary["appearances"] == 3
assert summary["minutes"] == 135
assert summary["minutes_sample_size"] == 2
assert summary["minutes_coverage"] == 66.7
assert summary["average_minutes"] == 67.5

missed_rows = [
    {
        **row(None),
        "played": False,
        "starter": False,
        "on_bench": True,
    },
    {
        **row(None),
        "played": False,
        "starter": False,
        "on_bench": False,
        "absence_status": "Infortunio",
    },
    {
        **row(None),
        "played": False,
        "starter": False,
        "on_bench": False,
        "absence_status": "Non convocato",
    },
]
missed = PlayerSummaryService._summarize_player(
    "Test Player", missed_rows
)
assert missed["missed_matches"] == 3
assert missed["missed_technical_choice"] == 2
assert missed["missed_injured"] == 1
assert missed["missed_unused_bench"] == 1

team_denominator = PlayerSummaryService._summarize_player(
    "Test Player", [row(90) for _ in range(7)],
    team_matches=10,
)
assert team_denominator["team_matches"] == 10
assert team_denominator["appearances"] == 7
assert team_denominator["minutes_coverage"] == 70.0
assert team_denominator["average_minutes"] == 90.0
assert team_denominator["starter_percentage"] == 100.0

print("[OK] media minuti ignora dati mancanti")
