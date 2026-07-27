from app.collectors.base.base_collector import BaseCollector


class OfficialCollector(BaseCollector):

    def collect(self, team_name: str):

        return {
            "source": "official",
            "team": team_name,
            "status": "collector ready"
        }