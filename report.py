from app.services.statistics import player_statistics


data = player_statistics("Napoli")


print("\n==============================")
print("FantAgent Report")
print("==============================\n")


for player in data:

    print(
        f"{player['player']:20}"
        f" Minuti: {player['minutes']:3}"
        f" Gol: {player['goals']}"
        f" Assist: {player['assists']}"
    )