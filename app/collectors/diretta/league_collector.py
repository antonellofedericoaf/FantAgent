from dataclasses import dataclass
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from app.core.browser import BrowserManager


@dataclass(frozen=True)
class LeagueTeam:
    name: str
    url: str


class DirettaLeagueCollector:

    LEAGUES = {
        "serie a": (
            "https://www.diretta.it/"
            "serie-a/classifiche/"
        ),
    }

    def __init__(self):
        self.browser = BrowserManager(headless=True)

    def collect(self, league_name):
        url = self.resolve_url(league_name)
        self.browser.start()
        try:
            self.browser.goto(url)
            self.browser.page.wait_for_selector(
                ".ui-table__row",
                timeout=30000,
            )
            return self.parse(
                self.browser.html(),
                base_url=url,
            )
        finally:
            self.browser.close()

    @classmethod
    def resolve_url(cls, league_name):
        key = " ".join(
            league_name.casefold().split()
        )
        if key not in cls.LEAGUES:
            supported = ", ".join(
                sorted(cls.LEAGUES)
            )
            raise ValueError(
                f"Campionato non supportato: {league_name}. "
                f"Disponibili: {supported}"
            )
        return cls.LEAGUES[key]

    @staticmethod
    def parse(html, base_url):
        soup = BeautifulSoup(html, "html.parser")
        teams = {}

        tables = soup.select(".ui-table")
        scope = tables[-1] if tables else soup
        for anchor in scope.select(
            'a[href*="/squadra/"]'
        ):
            href = anchor.get("href")
            name = anchor.get_text(" ", strip=True)
            if not href or not name:
                continue
            url = urljoin(base_url, href)
            path = url.split("?", 1)[0]
            if "/squadra/" not in path:
                continue
            teams[path] = LeagueTeam(
                name=name,
                url=path,
            )

        result = sorted(
            teams.values(),
            key=lambda team: team.name.casefold(),
        )
        if not result:
            raise ValueError(
                "Nessuna squadra trovata nella pagina "
                "del campionato."
            )
        return result
