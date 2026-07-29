from pathlib import Path

from app.collectors.diretta.player_parser import PlayerParser
from app.models.player_data import PlayerData


CAPTURE = Path(
    "network_captures/20260729_111353/initial_page.html"
)

player = PlayerData(
    name="Alex Meret",
    external_source="diretta",
    external_id="EBsz2tTd",
)

html = CAPTURE.read_text(encoding="utf-8")
result = PlayerParser().parse(
    html,
    "Alex Meret Statistiche",
    player,
)

serie_a = next(
    stat
    for stat in result.career_stats
    if stat.season == "2025/2026"
    and stat.competition == "Serie A"
)

assert serie_a.team == "Napoli"
assert serie_a.rating == 6.8
assert serie_a.appearances == 11
assert serie_a.save_percentage == 63.6
assert serie_a.clean_sheets == 3
assert serie_a.yellow_cards == 1
assert serie_a.red_cards == 0

udinese = next(
    match
    for match in result.matches
    if match.external_match_id == "2kS4uVhK"
)

assert udinese.home_team == "Napoli"
assert udinese.away_team == "Udinese"
assert udinese.home_score == 1
assert udinese.away_score == 0
assert udinese.rating == 7.1
assert udinese.minutes == 80
assert udinese.saves == 2
assert udinese.shots_faced == 2
assert udinese.yellow_cards == 0
assert udinese.red_cards == 0
assert udinese.on_bench is False

bench_match = next(
    match
    for match in result.matches
    if match.external_match_id == "SGJCqskU"
)

assert bench_match.on_bench is True
assert bench_match.absence_status == "in panchina"
assert bench_match.minutes is None

print(serie_a)
print(udinese)
print(
    "Statistiche carriera:",
    len(result.career_stats)
)
print("Ultime partite:", len(result.matches))
