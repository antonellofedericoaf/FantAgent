from app.core.browser import BrowserManager
from app.core.team_resolver import TeamResolver
from app.collectors.diretta.parser import DirettaParser


class DirettaCollector:

    def __init__(self):

        self.browser = BrowserManager(
            headless=True
        )

        self.team_resolver = TeamResolver()

        self.parser = DirettaParser()


    def collect(self, team):

        url = self.team_resolver.get_team_url(
            "diretta",
            team
        )

        if not url:
            return {
                "status": "error",
                "message": f"Team {team} not found"
            }


        self.browser.start()

        try:
            self.browser.goto(url)
            html = self.browser.html()
            title = self.browser.title()

            return self.parser.parse(
                html,
                title,
                url
            )
        finally:
            self.browser.close()
