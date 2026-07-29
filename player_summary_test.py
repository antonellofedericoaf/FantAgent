from app.services.player_summary_service import (
    PlayerSummaryService,
)


rows = PlayerSummaryService().summarize(
    team_name="Napoli",
    season="2026-2027",
    friendlies_only=True,
    from_date="2026-07-01",
    to_date="2026-08-31",
)
by_player = {
    row["player"]: row
    for row in rows
}

meret = by_player["Meret Alex"]
assert meret["appearances"] == 2
assert meret["starts"] == 2
assert meret["minutes"] == 106
assert meret["average_minutes"] == 53.0
assert meret["starter_percentage"] == 100.0
assert meret["saves"] is None

politano = by_player["Politano Matteo"]
assert politano["appearances"] == 2
assert politano["starts"] == 1
assert politano["substitute_appearances"] == 1
assert politano["minutes"] == 112
assert politano["goals"] == 1
assert politano["starter_percentage"] == 50.0

gilmour = by_player["Gilmour Billy"]
assert gilmour["appearances"] == 0
assert gilmour["injured"] == 2
assert gilmour["minutes"] == 0
