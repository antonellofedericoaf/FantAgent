from app.analysis.player_ranking import PlayerRankingEngine
from app.services.player_ranking_service import (
    PlayerRankingService,
)


rows = PlayerRankingService().rank(
    team_name="Napoli",
    season="2026-2027",
    friendlies_only=True,
    from_date="2026-07-01",
    to_date="2026-08-31",
    min_appearances=1,
)
by_player = {
    row["player"]: row
    for row in rows
}

politano = by_player["Politano Matteo"]
assert politano["ranking_score"] == 74.2
assert politano["confidence"] == 20.0
assert politano["confidence_label"] == "Bassa"
assert politano["contribution_score"] == 100.0
assert politano["performance_score"] is None

meret = by_player["Meret Alex"]
assert meret["ranking_score"] == 86.3
assert meret["contribution_score"] is None

assert PlayerRankingEngine.WEIGHTS == {
    "availability": 0.25,
    "starter": 0.25,
    "minutes": 0.25,
    "performance": 0.15,
    "contribution": 0.10,
}
