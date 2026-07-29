from app.collectors.diretta.player_collector import PlayerCollector
from app.models.player_data import PlayerData


player = PlayerData(
    name="Alex Meret",
    external_source="diretta",
    external_id="EBsz2tTd",
    profile_url="/giocatore/meret-alex/EBsz2tTd/",
)

result = PlayerCollector().collect(
    player,
    season="2026-2027",
    friendlies_only=True,
    from_date="2026-07-01",
    to_date="2026-08-31",
)

assert result.matches
assert all(
    match.football_season == "2026-2027"
    and match.is_friendly
    for match in result.matches
)

print(
    "Amichevoli estive 2026-2027:",
    len(result.matches),
)

for match in result.matches:
    print(
        match.date,
        match.home_team,
        match.home_score,
        "-",
        match.away_score,
        match.away_team,
        f"(source: {match.source_season})",
    )
