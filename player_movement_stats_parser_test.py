from pathlib import Path

from app.collectors.diretta.player_parser import PlayerParser
from app.models.player_data import PlayerData


CAPTURE = Path(
    "network_captures/20260729_113057/initial_page.html"
)

player = PlayerData(
    name="Giovanni Di Lorenzo",
    external_source="diretta",
    external_id="MP69NX2i",
)

result = PlayerParser().parse(
    CAPTURE.read_text(encoding="utf-8"),
    "Giovanni Di Lorenzo Statistiche",
    player,
)

udinese = next(
    match
    for match in result.matches
    if match.external_match_id == "2kS4uVhK"
)

assert udinese.rating == 7.0
assert udinese.minutes == 90
assert udinese.goals == 0
assert udinese.assists == 0
assert udinese.yellow_cards == 0
assert udinese.red_cards == 0
assert udinese.saves is None

bologna = next(
    match
    for match in result.matches
    if match.external_match_id == "SGJCqskU"
)

assert bologna.minutes == 90
assert bologna.goals == 1
assert bologna.assists == 0
assert bologna.rating == 6.5

injured = next(
    match
    for match in result.matches
    if match.external_match_id == "Uo5hVVCM"
)

assert injured.absence_status == "infortunato"
assert injured.minutes is None

print(udinese)
print(bologna)
print("Statistiche carriera:", len(result.career_stats))
print("Ultime partite:", len(result.matches))
