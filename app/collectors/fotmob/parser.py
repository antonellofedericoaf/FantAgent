import json
import re

from bs4 import BeautifulSoup

from app.models.tactical_role_data import (
    TacticalRoleData,
)


class FotmobSquadParser:

    POSITION_MAP = {
        "GK": "goalkeeper",
        "CB": "centre_back",
        "LB": "left_back",
        "RB": "right_back",
        "LWB": "left_wing_back",
        "RWB": "right_wing_back",
        "DM": "defensive_midfield",
        "CM": "central_midfield",
        "AM": "attacking_midfield",
        "LM": "left_midfield",
        "RM": "right_midfield",
        "LW": "left_winger",
        "RW": "right_winger",
        "CF": "centre_forward",
        "ST": "centre_forward",
    }

    def parse(self, html):
        soup = BeautifulSoup(html, "html.parser")
        players = []

        for row in soup.find_all("tr"):
            link = row.find(
                "a",
                href=lambda value: (
                    value
                    and re.match(
                        r"^/players/\d+/",
                        value,
                    )
                ),
            )
            cells = row.find_all("td")
            if not link or len(cells) < 2:
                continue

            raw_codes = [
                code.strip().upper()
                for code in cells[1]
                .get_text(" ", strip=True)
                .split(",")
                if code.strip()
            ]
            positions = [
                self.POSITION_MAP[code]
                for code in raw_codes
                if code in self.POSITION_MAP
            ]
            if not positions:
                continue

            external_id = link["href"].split("/")[2]
            name_node = link.find(
                "span",
                class_=lambda value: (
                    value
                    and "SquadPlayerName" in value
                ),
            )
            players.append(TacticalRoleData(
                name=(
                    name_node.get_text(" ", strip=True)
                    if name_node
                    else link.get_text(" ", strip=True)
                ),
                external_id=external_id,
                primary_position=positions[0],
                positions=list(dict.fromkeys(positions)),
                raw_positions=raw_codes,
                profile_url=link["href"],
            ))

        return players

    def parse_profile(self, html, name, external_id, profile_url):
        marker = '"positionDescription":'
        start = html.find(marker)
        if start < 0:
            raise ValueError("Ruoli FotMob non trovati nel profilo.")
        payload, _ = json.JSONDecoder().raw_decode(
            html[start + len(marker):]
        )
        raw_positions = []
        main_code = None
        for item in payload.get("positions") or []:
            code = (
                (item.get("strPosShort") or {}).get("label") or ""
            ).strip().upper()
            if code not in self.POSITION_MAP:
                continue
            if code not in raw_positions:
                raw_positions.append(code)
            if item.get("isMainPosition"):
                main_code = code
        if not raw_positions:
            broad_code = {
                "forward": "ST",
                "midfielder": "CM",
                "defender": "CB",
                "goalkeeper": "GK",
                "keeper": "GK",
            }.get(
                (
                    (payload.get("primaryPosition") or {}).get("label")
                    or ""
                ).casefold()
            )
            if broad_code:
                raw_positions = [broad_code]
            else:
                raise ValueError("Nessun ruolo FotMob valido nel profilo.")

        if main_code:
            raw_positions = [
                main_code,
                *[code for code in raw_positions if code != main_code],
            ]
        positions = [
            self.POSITION_MAP[code]
            for code in raw_positions
        ]
        return TacticalRoleData(
            name=name,
            external_id=str(external_id),
            primary_position=positions[0],
            positions=positions,
            raw_positions=raw_positions,
            profile_url=profile_url,
        )
