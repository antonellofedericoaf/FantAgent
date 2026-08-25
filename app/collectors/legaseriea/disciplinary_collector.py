from datetime import date

import requests
from bs4 import BeautifulSoup

from app.collectors.legaseriea.disciplinary_parser import (
    DisciplinaryParser,
)


class DisciplinaryCollector:

    NEWS_URL = "https://www.legaseriea.it/serie-a/news"

    def __init__(self, session=None):
        self.session = session or requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (compatible; FantAgent/0.2)"
            ),
        })
        self.parser = DisciplinaryParser()

    def collect(self, article_url=None):
        url = article_url or self.latest_url()
        response = self.session.get(url, timeout=30)
        response.raise_for_status()
        soup = BeautifulSoup(
            response.text,
            "html.parser",
        )
        parsed = self.parser.parse(
            soup.get_text(" ", strip=True)
        )
        published = self._published_date(soup)
        return {
            **parsed,
            "article_url": url,
            "published_date": published,
        }

    def latest_url(self):
        response = self.session.get(
            self.NEWS_URL,
            timeout=30,
        )
        response.raise_for_status()
        soup = BeautifulSoup(
            response.text,
            "html.parser",
        )
        for anchor in soup.find_all("a", href=True):
            label = anchor.get_text(
                " ",
                strip=True,
            ).casefold()
            href = anchor["href"]
            if (
                "decisioni del giudice sportivo"
                in label
                and "/serie-a/news/" in href
            ):
                return requests.compat.urljoin(
                    self.NEWS_URL,
                    href,
                )
        raise ValueError(
            "Ultimo comunicato del Giudice Sportivo "
            "non trovato. Usa --url."
        )

    @staticmethod
    def _published_date(soup):
        for attrs in (
            {"property": "article:published_time"},
            {"name": "date"},
        ):
            node = soup.find("meta", attrs=attrs)
            if node and node.get("content"):
                return node["content"][:10]
        return date.today().isoformat()
