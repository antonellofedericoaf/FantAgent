from app.collectors.official.collector import OfficialCollector
from app.collectors.diretta.collector import DirettaCollector
from app.collectors.opta.collector import OptaCollector
from app.collectors.social.collector import SocialCollector


class CollectorManager:

    def __init__(self):
        self.collectors = [
            OfficialCollector(),
            DirettaCollector(),
            OptaCollector(),
            SocialCollector()
        ]


    def collect_team(self, team_name: str):

        results = []

        for collector in self.collectors:

            result = collector.collect(team_name)

            results.append({
                "source": collector.__class__.__name__,
                "result": result
            })


        return results