from app.collectors.diretta.collector import DirettaCollector
from app.collectors.diretta.player_collector import PlayerCollector


team = DirettaCollector().collect("Napoli")

player = team["players"][1]

collector = PlayerCollector()

collector.collect(player)