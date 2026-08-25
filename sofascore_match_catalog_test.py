from types import SimpleNamespace

from app.services.sofascore_match_catalog_service import (
    SofascoreMatchCatalogService,
)


match = SimpleNamespace(
    kickoff_at="2026-07-25T16:00:00",
    date="25.07.26",
    home_score=2,
    away_score=2,
)
assert (
    SofascoreMatchCatalogService._match_date(match).isoformat()
    == "2026-07-25"
)
assert SofascoreMatchCatalogService._score(match) == "2-2"
assert SofascoreMatchCatalogService.TEAM_ALIASES["milan"] == (
    "Milan",
    "AC Milan",
)
assert "Alcione Milano" not in (
    SofascoreMatchCatalogService.TEAM_ALIASES["milan"]
)

rows = [
    {"players_with_stats": 4},
    {"players_with_stats": None},
    {"players_with_stats": 20},
]
ordered = SofascoreMatchCatalogService._sort(
    rows,
    sort_by="players_with_stats",
    order="desc",
)
assert [row["players_with_stats"] for row in ordered] == [
    20,
    4,
    None,
]

print("[OK] SofaScore match catalog")
