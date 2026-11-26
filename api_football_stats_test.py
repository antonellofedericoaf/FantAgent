from types import SimpleNamespace

from app.services.api_football_stats_service import (
    ApiFootballStatsService,
)


row = ApiFootballStatsService._serialize(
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

sorted_rows = ApiFootballStatsService._sort(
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

service = ApiFootballStatsService()
service.list = lambda **kwargs: [
    {
        'player': 'Test Player', 'position': 'M', 'minutes': 80,
        'goals': 1, 'penalty_goals': 1, 'assists': 0, 'rating': 7.0,
        "passes_attempted": 20, "passes_completed": 16,
        "passes_failed": 4, "key_passes": 2, "shots": 1,
        "shots_on_target": 1, "tackles": 3, "interceptions": 1,
        "duels_won": 4, "saves": None,
        "touches": 40, "unsuccessful_touches": 2,
        "possession_lost": 5, "dispossessed": 1,
        "ball_recoveries": 4, "dribbles_attempted": 4,
        "dribbles_successful": 2, "fouls_committed": 1,
        "fouls_suffered": 3, "crosses_attempted": 5,
        "crosses_accurate": 2, "carry_distance": 80.25,
    },
    {
        'player': 'Test Player', 'position': 'M', 'minutes': 90,
        'goals': 0, 'penalty_goals': 0, 'assists': 1, 'rating': 8.0,
        "passes_attempted": 30, "passes_completed": 24,
        "passes_failed": 6, "key_passes": 3, "shots": 2,
        "shots_on_target": 1, "tackles": 2, "interceptions": 2,
        "duels_won": 5, "saves": None,
        "touches": 30, "unsuccessful_touches": None,
        "possession_lost": 4, "dispossessed": 2,
        "ball_recoveries": 3, "dribbles_attempted": 2,
        "dribbles_successful": 1, "fouls_committed": 2,
        "fouls_suffered": 1, "crosses_attempted": 3,
        "crosses_accurate": 1, "carry_distance": 40.25,
    },
]
aggregate = service.aggregate("Test", "2026-2027")[0]
assert aggregate["appearances"] == 2
assert aggregate["minutes"] == 170
assert aggregate["rating"] == 7.5
assert aggregate['penalty_goals'] == 1
assert aggregate["pass_accuracy"] == 80.0

print("[OK] API-Football stats view")
assert aggregate["shot_accuracy"] == 66.7
assert aggregate["shot_conversion"] == 50.0
assert aggregate["touches"] == 70
assert aggregate["touches_sample_size"] == 2
assert aggregate["unsuccessful_touches_sample_size"] == 1
assert aggregate["dribble_accuracy"] == 50.0
assert aggregate["cross_accuracy"] == 37.5
assert aggregate["carry_distance"] == 120.5
assert aggregate["fouls_committed"] == 3
assert aggregate["fouls_suffered"] == 4
