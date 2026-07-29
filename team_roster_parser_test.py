from pathlib import Path

from app.collectors.diretta.parser import DirettaParser


html = Path("debug_diretta.html").read_text(
    encoding="utf-8"
)
result = DirettaParser().parse(
    html,
    "Napoli",
    "https://www.diretta.it/squadra/napoli/",
)

players = result["players"]
players_by_name = {
    player.name: player
    for player in players
}

assert len(players) == 34
assert "Allegri Massimiliano" not in players_by_name
assert players_by_name["Meret Alex"].position == "goalkeeper"
assert (
    players_by_name["Politano Matteo"].position
    == "forward"
)
