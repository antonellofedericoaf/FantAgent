from app.collectors.base.base_collector import BaseCollector


class DirettaCollector(BaseCollector):

    def collect(self, team_name: str):

        return {
            "source": "diretta.it",
            "team": team_name,
            "status": "collector ready"
        }