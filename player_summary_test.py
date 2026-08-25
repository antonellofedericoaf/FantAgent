from app.services.player_summary_service import (
    PlayerSummaryService,
)


assert PlayerSummaryService._position_rank("Portiere") == 0
assert PlayerSummaryService._position_rank("Difensore") == 1
assert PlayerSummaryService._position_rank("Centrocampista") == 2
assert PlayerSummaryService._position_rank("Attaccante") == 3


class HistoricalMatch:
    def __init__(self, date, home, away):
        self.date = date
        self.home_team = home
        self.away_team = away


history = [
    HistoricalMatch("30.05.26", "PSG", "Arsenal"),
    HistoricalMatch("17.05.26", "Paris FC", "PSG"),
    HistoricalMatch("10.05.26", "PSG", "Brest"),
]
assert PlayerSummaryService._infer_previous_team(
    history, "Milan"
) == "PSG"
assert PlayerSummaryService._infer_previous_team(
    [HistoricalMatch("30.05.26", "Milan", "Arsenal")],
    "Milan",
) == "Milan"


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
