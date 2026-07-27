from app.analysis.player_score import PlayerScoreEngine


engine = PlayerScoreEngine()


result = engine.calculate(1)


print("==============================")
print("PLAYER ANALYSIS")
print("==============================")

for key, value in result.items():

    print(
        f"{key}: {value}"
    )