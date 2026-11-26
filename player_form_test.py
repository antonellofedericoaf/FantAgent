from types import SimpleNamespace

from app.services.player_form_service import PlayerFormService


class FakeResolver:
    def league(self, name):
        return [
            SimpleNamespace(name="Alpha"),
            SimpleNamespace(name="Beta"),
        ]

class FakeStats:
    def __init__(self):
        self.aggregate_calls = []

    def list(self, team_name, **kwargs):
        base = {
            "player_id": 1 if team_name == "Alpha" else 2,
            "player": "Player " + team_name,
            "position": "F",
            "source": "api_football",
            "football_season": "2025-2026",
            "competition_scope": "club",
            "minutes": 90,
            "goals": 1 if team_name == "Alpha" else 0,
            "assists": 0,
            "rating": 8 if team_name == "Alpha" else 6,
            "passes_attempted": 20,
            "passes_completed": 16,
            "key_passes": 2 if team_name == "Alpha" else 0,
            "shots_on_target": 2 if team_name == "Alpha" else 0,
            "tackles": 0,
            "interceptions": 0,
            "duels_won": 1,
            "saves": 0,
        }
        return [
            {
                **base,
                "match_id": index + 1,
                "date": f"0{index + 1}.01.26",
            }
            for index in range(5)
        ]

    def aggregate(self, team_name, **kwargs):
        self.aggregate_calls.append({"team_name": team_name, **kwargs})
        return [{
            "player": "Player " + team_name,
            "shots_on_target": (
                1 if team_name == "Alpha" else 5
            ),
        }]


fixtures = [
    {
        "match_id": index + 1, "date": f"0{index + 1}.01.26",
        "source": "api_football", "football_season": "2025-2026",
        "competition_scope": "club", "status": "completed",
        "home_team": "Alpha", "away_team": "Beta",
    }
    for index in range(5)
]
service = PlayerFormService(
    FakeStats(), FakeResolver(), fixture_loader=lambda season: fixtures,
)
rows = service.rank("2025-2026", role="forward", window=5)
assert len(rows) == 2
assert rows[0]["team"] == "Alpha"
assert rows[0]["form_score"] > rows[1]["form_score"]
assert rows[0]["goals_per90"] == 1
assert rows[0]["confidence"] == 100
assert service.rank('2025-2026', role='forward', window=8) == []
aggregate = service.league_aggregate("2025-2026")
assert {row["team"] for row in aggregate} == {"Alpha", "Beta"}
service.stats.aggregate_calls.clear()
service.league_aggregate(
    "2025-2026",
    competition="Serie A",
    official_only=True,
    sort_by="minutes",
    order="asc",
)
assert len(service.stats.aggregate_calls) == 2
assert all(
    call["competition"] == "Serie A"
    and call["official_only"] is True
    and call["sort_by"] == "minutes"
    and call["order"] == "asc"
    for call in service.stats.aggregate_calls
)
ordered = service.league_aggregate(
    "2025-2026",
    sort_by="shots_on_target",
    order="desc",
)
assert ordered[0]["team"] == "Beta"
assert ordered[0]["shots_on_target"] == 5

print("[OK] player form")
