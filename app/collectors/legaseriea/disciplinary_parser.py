import re
from dataclasses import dataclass


@dataclass(frozen=True)
class SuspensionData:
    player_name: str
    team_name: str
    matches: int


class DisciplinaryParser:

    NUMBER_WORDS = {
        "un": 1,
        "una": 1,
        "uno": 1,
        "due": 2,
        "tre": 3,
        "quattro": 4,
        "cinque": 5,
    }

    def parse(self, text):
        normalized = " ".join(text.split())
        season_match = re.search(
            r"(20\d{2})/(20\d{2})",
            normalized,
        )
        matchday_match = re.search(
            r"(\d+)[ªa]\s+giornata",
            normalized,
            re.IGNORECASE,
        )

        disciplinary = normalized.split(
            "Entrano nella lista dei diffidati",
            1,
        )[0]
        disciplinary = re.split(
            r"(?:Il tecnico|Sono stati inoltre).*",
            disciplinary,
            maxsplit=1,
            flags=re.IGNORECASE,
        )[0]

        sanctions = []
        patterns = (
            (
                r"(?:è stato|sono stati)\s+"
                r"squalificat[oi]\s+per\s+"
                r"(un|una|due|tre|quattro|cinque|\d+)"
                r"\s+(?:turno|turni|giornata|giornate)"
                r"(?:\s+di campionato)?\s+(.+?)"
                r"(?=\.|Sono stati|$)",
                False,
            ),
            (
                r"(un|una|due|tre|quattro|cinque|\d+)"
                r"\s+giornat[ae]\s+di squalifica"
                r"[^,]*,\s*(?:invece,\s*)?per\s+"
                r"(.+?)(?=\.|Sono stati|$)",
                False,
            ),
        )
        for pattern, _ in patterns:
            for block in re.finditer(
                pattern,
                disciplinary,
                re.IGNORECASE,
            ):
                matches = self._number(block.group(1))
                sanctions.extend(
                    SuspensionData(
                        player_name=name.strip(),
                        team_name=team.strip(),
                        matches=matches,
                    )
                    for name, team in re.findall(
                        r"([^,.;]+?)\s*\(([^)]+)\)",
                        block.group(2),
                    )
                )

        unique = {
            (
                row.player_name.casefold(),
                row.team_name.casefold(),
            ): row
            for row in sanctions
        }
        return {
            "season": (
                f"{season_match.group(1)}-"
                f"{season_match.group(2)}"
                if season_match
                else None
            ),
            "matchday": (
                int(matchday_match.group(1))
                if matchday_match
                else None
            ),
            "suspensions": list(unique.values()),
        }

    def _number(self, value):
        normalized = value.casefold()
        return (
            int(normalized)
            if normalized.isdigit()
            else self.NUMBER_WORDS[normalized]
        )
