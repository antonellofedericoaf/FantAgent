from app.collectors.base.base_collector import BaseCollector


class OptaCollector(BaseCollector):

    def collect(self, team_name: str):

        return {
            "source": "Opta StatsPerform",
            "team": team_name,
            "status": "collector ready"
        }