import re
import unicodedata
import warnings
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning


class FotmobTeamResolver:

    SITEMAP_INDEX = (
        "https://www.fotmob.com/sitemap/en/teams.xml"
    )
    KNOWN_TEAMS = {
        "napoli": (
            "https://www.fotmob.com/teams/"
            "9875/overview/napoli"
        ),
        "fiorentina": (
            "https://www.fotmob.com/teams/"
            "8535/overview/fiorentina"
        ),
        "genoa": (
            "https://www.fotmob.com/teams/"
            "10233/overview/genoa"
        ),
        "inter": (
            "https://www.fotmob.com/teams/"
            "8636/overview/internazionale"
        ),
        "juventus": (
            "https://www.fotmob.com/teams/"
            "9885/overview/juventus"
        ),
        "lazio": (
            "https://www.fotmob.com/teams/"
            "8543/overview/lazio"
        ),
        "milan": (
            "https://www.fotmob.com/teams/"
            "8564/overview/milan"
        ),
        "roma": (
            "https://www.fotmob.com/teams/"
            "8686/overview/roma"
        ),
        "sassuolo": (
            "https://www.fotmob.com/teams/"
            "7943/overview/sassuolo"
        ),
    }

    def __init__(self, session=None):
        self.session = session or requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (compatible; FantAgent/0.2)"
            ),
        })

    def resolve(self, team_name):
        key = self._normalize(team_name)
        if key in self.KNOWN_TEAMS:
            return self.KNOWN_TEAMS[key]

        index = self._get(self.SITEMAP_INDEX)
        chunks = self._locations(index)
        candidates = []

        for chunk in chunks:
            xml = self._get(chunk)
            for location in self._locations(xml):
                path = urlparse(location).path
                match = re.match(
                    r"^/teams/(\d+)/overview/(.+)$",
                    path,
                )
                if (
                    match
                    and self._normalize(match.group(2))
                    == key
                ):
                    candidates.append(location)

        unique = list(dict.fromkeys(candidates))
        if not unique:
            raise ValueError(
                f"Squadra FotMob non trovata: {team_name}"
            )
        if len(unique) > 1:
            raise ValueError(
                "Nome squadra FotMob ambiguo: "
                f"{team_name} ({len(unique)} risultati)"
            )
        return unique[0]

    def _get(self, url):
        response = self.session.get(url, timeout=30)
        response.raise_for_status()
        return response.text

    @staticmethod
    def _locations(xml):
        with warnings.catch_warnings():
            warnings.simplefilter(
                "ignore",
                XMLParsedAsHTMLWarning,
            )
            soup = BeautifulSoup(xml, "html.parser")
        return [
            node.get_text(strip=True)
            for node in soup.find_all("loc")
        ]

    @staticmethod
    def _normalize(value):
        normalized = unicodedata.normalize(
            "NFKD",
            value.casefold().replace("-", " "),
        )
        return " ".join(
            "".join(
                character
                for character in normalized
                if (
                    not unicodedata.combining(character)
                    and character.isalnum()
                    or character.isspace()
                )
            ).split()
        )
