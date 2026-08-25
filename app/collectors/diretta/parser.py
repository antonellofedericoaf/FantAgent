from bs4 import BeautifulSoup
from app.models.player_data import PlayerData
from app.collectors.diretta.fixture_parser import FixtureParser


class DirettaParser:

    POSITION_BY_SECTION = {
        "portieri": "goalkeeper",
        "difensori": "defender",
        "centrocampisti": "midfielder",
        "attaccanti": "forward",
    }

    def __init__(self):
        self.fixture_parser = FixtureParser()

    def parse(self, html, title, url):

        soup = BeautifulSoup(
            html,
            "html.parser"
        )

        players = []


        for table in soup.select(".lineupTable"):
            section = table.select_one(
                ".lineupTable__title"
            )
            section_name = (
                section.get_text(" ", strip=True).lower()
                if section
                else ""
            )
            position = self.POSITION_BY_SECTION.get(
                section_name
            )

            if position is None:
                continue

            for player in table.select(
                ".lineupTable__cell--name"
            ):
                name = player.text.strip()
                href = player.get("href")

                if not href:
                    continue

                external_id = (
                    href.rstrip("/").split("/")[-1]
                )

                players.append(
                    PlayerData(
                        name=name,
                        external_source="diretta",
                        external_id=external_id,
                        position=position,
                        profile_url=href,
                    )
                )


        return {
            "source": "diretta.it",
            "title": title,
            "url": url,
            "players": players,
            "players_count": len(players),
            "fixtures": (
                self.fixture_parser.parse(html)
                + self.fixture_parser.parse_results(html)
            ),
            "recent_result_ids": (
                self.fixture_parser.parse_result_ids(html)
            ),
            "status": "parsed"
        }
