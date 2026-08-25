import requests

from app.core.browser import BrowserManager
from app.core.team_resolver import TeamResolver
from app.collectors.diretta.parser import DirettaParser


class DirettaCollector:

    def __init__(self, session=None, browser=None):

        self.browser = browser or BrowserManager(headless=True)
        self.session = session or requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/138.0 Safari/537.36"
            ),
        })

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


        direct_result = self._collect_http(url, team)
        if direct_result is not None:
            return direct_result

        self.browser.start()
        try:
            self.browser.goto(url)
            html = self.browser.html()

            return self.parser.parse(
                html,
                team,
                url
            )
        finally:
            self.browser.close()

    def _collect_http(self, url, team):
        try:
            response = self.session.get(
                url,
                timeout=(10, 30),
            )
            response.raise_for_status()
            result = self.parser.parse(
                response.text,
                team,
                url,
            )
            if result["players"]:
                result["transport"] = "http"
                return result
        except requests.RequestException:
            return None
        return None
