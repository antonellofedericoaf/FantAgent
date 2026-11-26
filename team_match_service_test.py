from app.services.team_match_service import TeamMatchService


rows = TeamMatchService._deduplicate([
    {
        "match_id": 1,
        "date": "20.07.26",
        "home_team": "Basilea",
        "away_team": "Juventus",
        "score": "1-1",
        "players": 10,
        "players_with_advanced_stats": 0,
    },
    {
        "match_id": 2,
        "date": "20.07.26",
        "home_team": "Basel",
        "away_team": "Juventus",
        "score": "1-1",
        "players": 22,
        "players_with_advanced_stats": 18,
    },
])
assert len(rows) == 1
assert rows[0]["match_id"] == 2

same_day_aliases = TeamMatchService._deduplicate([
    {
        "match_id": 3,
        "date": "26.07.26",
        "home_team": "Arminia Bielefeld",
        "away_team": "Bologna",
        "score": "1-0",
        "players": 0,
        "players_with_advanced_stats": 0,
    },
    {
        "match_id": 4,
        "date": "26.07.26",
        "home_team": "Bielefeld",
        "away_team": "Bologna",
        "score": "1-0",
        "players": 22,
        "players_with_advanced_stats": 18,
    },
])
assert len(same_day_aliases) == 1
assert same_day_aliases[0]["match_id"] == 4
palermo_juventus = TeamMatchService._deduplicate([
    {
        "match_id": 5, "date": "02.08.26",
        "home_team": "Juventus (Ita)", "away_team": "Palermo (Ita)",
        "score": "2-0", "source": "diretta",
        "players": 0, "players_with_advanced_stats": 0,
    },
    {
        "match_id": 6, "date": "02.08.26",
        "home_team": "Palermo", "away_team": "Juventus",
        "score": "0-2", "source": "api_football",
        "players": 22, "players_with_advanced_stats": 18,
    },
])
assert len(palermo_juventus) == 1
assert palermo_juventus[0]["home_team"] == "Palermo"
assert palermo_juventus[0]["away_team"] == "Juventus"
assert palermo_juventus[0]["score"] == "0-2"

assert TeamMatchService._position_rank("goalkeeper") == 0
assert TeamMatchService._position_rank("defender") == 1
assert TeamMatchService._position_rank("midfielder") == 2
assert TeamMatchService._position_rank("forward") == 3

diretta = {
    "source": "diretta",
    "played": True,
    "starter": False,
    "minutes": 30,
    "goals": 0,
    "assists": 0,
    "rating": None,
    "passes_completed": None,
    "team": "Bologna",
    "position": "forward",
    "lineup_order": None,
}
api_football = {
    "source": "api_football",
    "played": False,
    "starter": False,
    "minutes": 0,
    "goals": 0,
    "assists": 0,
    "rating": 7.1,
    "passes_completed": 18,
    "team": "Bologna",
    "position": "F",
    "lineup_order": 8,
}
TeamMatchService._merge_player(diretta, api_football)
assert diretta["source"] == "api_football+diretta"
assert diretta["played"] is True
assert diretta["minutes"] == 30
assert diretta["rating"] == 7.1
assert diretta["passes_completed"] == 18
assert diretta["lineup_order"] == 8
assert TeamMatchService._find_lineup_player(
    "Skorupski Lukasz",
    [{
        "name": "Łukasz Skorupski",
        "substitute": False,
    }],
)["substitute"] is False
assert TeamMatchService._find_lineup_player(
    "Alhassane Rahim",
    [{
        "name": "Abdel Rahim",
        "substitute": False,
    }],
)["substitute"] is False

verified_starter = {
    "source": "other_verified",
    "starter": True,
    "played": True,
    "minutes": 90,
}
api_football_substitute = {
    "source": "api_football",
    "starter": False,
    "played": True,
    "minutes": 44,
}
TeamMatchService._merge_player(
    verified_starter, api_football_substitute,
)
assert verified_starter["starter"] is False
assert verified_starter["minutes"] == 44

print("[OK] team match service")
