from pathlib import Path

from app.collectors.diretta.player_collector import PlayerCollector
from app.collectors.diretta.player_parser import PlayerParser
from app.normalization.season import (
    classify_competition_scope,
)
from app.models.player_data import PlayerData
from app.normalization.season import (
    normalize_football_season,
    football_season_date_range,
)


CAPTURE = Path(
    "network_captures/20260729_111353/initial_page.html"
)
player = PlayerData(
    name="Alex Meret",
    external_source="diretta",
    external_id="EBsz2tTd",
)

assert football_season_date_range("2026-2027") == (
    "2026-07-01",
    "2027-06-30",
)
result = PlayerParser().parse(
    CAPTURE.read_text(encoding="utf-8"),
    "Alex Meret Statistiche",
    player,
)

carrarese = next(
    match
    for match in result.matches
    if match.external_match_id == "CvizueT8"
)

assert carrarese.source_season == "2026-2026"
assert carrarese.football_season == "2026-2027"
assert carrarese.season == "2026-2027"
assert carrarese.competition_type == "friendly"
assert carrarese.is_friendly is True
assert PlayerCollector._matches_filters(
    carrarese,
    friendlies_only=True,
    from_date="2026-07-01",
    to_date="2026-08-31",
)

assert classify_competition_scope(
    "CF",
    "Amichevoli per Club",
) == "club"
assert classify_competition_scope(
    "WC",
    "Mondiali (Mondo)",
) == "national"
assert not PlayerCollector._matches_filters(
    carrarese,
    from_date="2026-08-01",
)

udinese = next(
    match
    for match in result.matches
    if match.external_match_id == "2kS4uVhK"
)

assert udinese.source_season == "2025-2026"
assert udinese.football_season == "2025-2026"
assert udinese.competition_type == "official"
assert udinese.is_friendly is False

assert normalize_football_season(
    "2027-2027",
    "15.01.27",
    "friendly",
) == "2026-2027"

print(carrarese)
print(udinese)
