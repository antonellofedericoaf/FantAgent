from app.collectors.base.base_collector import BaseCollector


class SocialCollector(BaseCollector):

    def collect(self, team_name: str):

        return {
            "source": "social",
            "team": team_name,
            "status": "collector ready"
        }