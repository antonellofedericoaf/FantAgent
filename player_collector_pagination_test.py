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
    season="2025-2026",
)
match_ids = [
    match.external_match_id
    for match in result.matches
]

assert len(match_ids) > 10
assert len(match_ids) == len(set(match_ids))
assert all(
    match.season == "2025-2026"
    for match in result.matches
)

print("Partite totali:", len(match_ids))
print("Prima:", result.matches[0])
print("Ultima:", result.matches[-1])
