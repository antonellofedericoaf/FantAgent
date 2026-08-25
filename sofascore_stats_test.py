from types import SimpleNamespace

from app.services.sofascore_stats_service import (
    SofascoreStatsService,
)


row = SofascoreStatsService._serialize(
    SimpleNamespace(
        id=4008,
        date="25.07.26",
        kickoff_at="2026-07-25T16:00:00",
        home_team="Celtic",
        away_team="AC Milan",
        competition="Club Friendly Games",
    ),
    SimpleNamespace(name="Camarda Francesco"),
    SimpleNamespace(
        starter=False,
        minutes=45,
        goals=2,
        assists=0,
    ),
    SimpleNamespace(
        rating=8.3,
        passes_attempted=7,
        passes_completed=3,
        passes_failed=4,
        key_passes=None,
        shots=4,
        shots_on_target=3,
        tackles=None,
        interceptions=None,
        duels_won=2,
        raw_stats={'saves': None, 'penaltyGoals': 1},
    ),
)
assert row["match_id"] == 4008
assert row["passes_failed"] == 4
assert row["shots"] == 4
assert row["goals"] == 2
assert row['penalty_goals'] == 1
assert row["position"] is None

sorted_rows = SofascoreStatsService._sort(
    [
        {"rating": None},
        {"rating": 6.5},
        {"rating": 8.3},
    ],
    sort_by="rating",
    order="desc",
)
assert [item["rating"] for item in sorted_rows] == [
    8.3,
    6.5,
    None,
]

service = SofascoreStatsService()
service.list = lambda **kwargs: [
    {
        'player': 'Test Player', 'position': 'M', 'minutes': 80,
        'goals': 1, 'penalty_goals': 1, 'assists': 0, 'rating': 7.0,
        "passes_attempted": 20, "passes_completed": 16,
        "passes_failed": 4, "key_passes": 2, "shots": 1,
        "shots_on_target": 1, "tackles": 3, "interceptions": 1,
        "duels_won": 4, "saves": None,
    },
    {
        'player': 'Test Player', 'position': 'M', 'minutes': 90,
        'goals': 0, 'penalty_goals': 0, 'assists': 1, 'rating': 8.0,
        "passes_attempted": 30, "passes_completed": 24,
        "passes_failed": 6, "key_passes": 3, "shots": 2,
        "shots_on_target": 1, "tackles": 2, "interceptions": 2,
        "duels_won": 5, "saves": None,
    },
]
aggregate = service.aggregate("Test", "2026-2027")[0]
assert aggregate["appearances"] == 2
assert aggregate["minutes"] == 170
assert aggregate["rating"] == 7.5
assert aggregate['penalty_goals'] == 1
assert aggregate["pass_accuracy"] == 80.0

print("[OK] SofaScore stats view")
