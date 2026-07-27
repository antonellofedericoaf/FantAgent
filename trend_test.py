from app.analysis.player_trend import PlayerTrendEngine


engine = PlayerTrendEngine()


result = engine.calculate(1)


print("==============================")
print("PLAYER TREND")
print("==============================")

for k,v in result.items():

    print(
        f"{k}: {v}"
    )