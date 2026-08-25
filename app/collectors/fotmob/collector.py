import requests

from app.collectors.fotmob.parser import (
    FotmobSquadParser,
)
from app.collectors.fotmob.team_resolver import (
    FotmobTeamResolver,
)


class FotmobTacticalCollector:

    BASE_URL = "https://www.fotmob.com"

    def __init__(self, session=None):
        self.session = session or requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (compatible; FantAgent/0.2)"
            ),
        })
        self.resolver = FotmobTeamResolver(
            self.session
        )
        self.parser = FotmobSquadParser()

    def collect(self, team_name):
        overview_url = self.resolver.resolve(team_name)
        squad_url = overview_url.replace(
            "/overview/",
            "/squad/",
        )
        response = self.session.get(
            squad_url,
            timeout=30,
        )
        response.raise_for_status()
        return {
            "team_url": overview_url,
            "squad_url": squad_url,
            "players": self.parser.parse(
                response.text
            ),
        }

    def collect_profile(self, name, external_id, profile_url):
        url = (
            profile_url
            if profile_url.startswith("http")
            else self.BASE_URL + profile_url
        )
        response = self.session.get(url, timeout=30)
        response.raise_for_status()
        return self.parser.parse_profile(
            response.text,
            name=name,
            external_id=external_id,
            profile_url=profile_url,
        )
