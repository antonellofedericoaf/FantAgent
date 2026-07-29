import json
from pathlib import Path

from app.collectors.diretta.player_collector import PlayerCollector
from app.collectors.diretta.player_parser import PlayerParser
from app.models.player_data import PlayerData


INITIAL_CAPTURE = Path(
    "network_captures/20260729_111353/initial_page.html"
)
PAGE_CAPTURE = Path(
    "network_captures/20260729_113338/"
    "042_load_more_matches_plm_EBsz2tTd_1.json"
)

player = PlayerData(
    name="Alex Meret",
    external_source="diretta",
    external_id="EBsz2tTd",
)
parser = PlayerParser()
player = parser.parse(
    INITIAL_CAPTURE.read_text(encoding="utf-8"),
    "Alex Meret Statistiche",
    player,
)
additional = parser.parse_last_matches_payload(
    json.loads(
        PAGE_CAPTURE.read_text(encoding="utf-8")
    )
)
player.matches.extend(additional)

collector = PlayerCollector()

assert collector._can_skip_pagination(
    player.matches,
    from_date="2026-04-01",
)
assert not collector._can_skip_pagination(
    player.matches,
    from_date="2025-07-01",
)
season = "2025-2026"
filtered = [
    match
    for match in player.matches
    if match.season == season
]

assert filtered
assert all(
    match.season == season
    for match in filtered
)
assert len({
    match.external_match_id
    for match in filtered
}) == len(filtered)

print(
    f"Partite {season} nelle prime due pagine:",
    len(filtered),
)
