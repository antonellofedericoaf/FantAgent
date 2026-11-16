from dataclasses import dataclass
import re
import unicodedata

from app.core.browser import BrowserManager


@dataclass(frozen=True)
class SofascoreTeam:
    name: str
    team_id: int
    slug: str

    @property
    def url(self):
        return (
            "https://www.sofascore.com/football/team/"
            f"{self.slug}/{self.team_id}"
        )


class SofascoreTeamResolver:

    TOURNAMENT_ID = 23
    NAME_ALIASES = {
        "ac milan": "Milan",
        "as roma": "Roma",
        "ssc napoli": "Napoli",
        "hellas verona": "Verona",
    }
    # The current project season is also configured locally.  SofaScore's
    # season catalog is occasionally unavailable (or published with a delay),
    # but the form and statistics views can still use these known team IDs.
    LOCAL_FALLBACK_SEASONS = {"2026-2027"}
    _season_cache = {}
    LEAGUES = {
        "serie a": (
            SofascoreTeam("Atalanta", 2686, "atalanta"),
            SofascoreTeam("Bologna", 2685, "bologna"),
            SofascoreTeam("Cagliari", 2719, "cagliari"),
            SofascoreTeam("Como", 2704, "como"),
            SofascoreTeam("Fiorentina", 2693, "fiorentina"),
            SofascoreTeam("Frosinone", 2801, "frosinone"),
            SofascoreTeam("Genoa", 2713, "genoa"),
            SofascoreTeam("Inter", 2697, "inter"),
            SofascoreTeam("Juventus", 2687, "juventus"),
            SofascoreTeam("Lazio", 2699, "lazio"),
            SofascoreTeam("Lecce", 2689, "lecce"),
            SofascoreTeam("Milan", 2692, "milan"),
            SofascoreTeam("Monza", 2729, "monza"),
            SofascoreTeam("Napoli", 2714, "napoli"),
            SofascoreTeam("Parma", 2690, "parma"),
            SofascoreTeam("Roma", 2702, "roma"),
            SofascoreTeam("Sassuolo", 2793, "sassuolo"),
            SofascoreTeam("Torino", 2696, "torino"),
            SofascoreTeam("Udinese", 2695, "udinese"),
            SofascoreTeam("Venezia", 2688, "venezia"),
        ),
    }

    def league(self, league_name, season=None):
        key = self._normalize(league_name)
        if key not in self.LEAGUES:
            raise ValueError(
                "Campionato SofaScore non configurato: "
                f"{league_name}"
            )
        if not season:
            return list(self.LEAGUES[key])
        cache_key = (key, season)
        if cache_key not in self._season_cache:
            try:
                discovered = self._discover_season(season)
            except ValueError:
                if season not in self.LOCAL_FALLBACK_SEASONS:
                    raise
                discovered = self.LEAGUES[key]
            self._season_cache[cache_key] = tuple(discovered)
        return list(self._season_cache[cache_key])

    def _discover_season(self, season):
        match = re.fullmatch(r"(\d{4})-(\d{4})", season or "")
        if not match:
            raise ValueError(
                "Stagione non valida: usa il formato YYYY-YYYY."
            )
        start, end = match.groups()
        label = f"{start[-2:]}/{end[-2:]}"
        browser = BrowserManager()
        page = browser.start()
        try:
            response = page.goto(
                "https://www.sofascore.com/api/v1/"
                f"unique-tournament/{self.TOURNAMENT_ID}/seasons",
                wait_until="domcontentloaded",
            )
            if not response or not response.ok:
                raise ValueError(
                    "Catalogo stagioni SofaScore non disponibile."
                )
            season_row = next(
                (
                    row
                    for row in response.json().get("seasons", [])
                    if label in str(row.get("name") or "")
                ),
                None,
            )
            if season_row is None:
                raise ValueError(
                    f"La stagione {season} non e ancora pubblicata "
                    "da SofaScore."
                )
            response = page.goto(
                "https://www.sofascore.com/api/v1/"
                f"unique-tournament/{self.TOURNAMENT_ID}/season/"
                f"{season_row['id']}/standings/total",
                wait_until="domcontentloaded",
            )
            if not response or not response.ok:
                raise ValueError(
                    f"Classifica SofaScore {season} non disponibile."
                )
            standings = response.json().get("standings", [])
            rows = standings[0].get("rows", []) if standings else []
            teams = {}
            for row in rows:
                team = row.get("team") or {}
                team_id = team.get("id")
                slug = team.get("slug")
                source_name = team.get("name")
                if not team_id or not slug or not source_name:
                    continue
                name = self.NAME_ALIASES.get(
                    self._normalize(source_name),
                    source_name,
                )
                teams[str(team_id)] = SofascoreTeam(
                    name=name,
                    team_id=int(team_id),
                    slug=slug,
                )
            if not teams:
                raise ValueError(
                    f"Nessuna squadra SofaScore trovata per {season}."
                )
            return sorted(
                teams.values(),
                key=lambda team: team.name.casefold(),
            )
        finally:
            browser.close()

    @staticmethod
    def _normalize(value):
        normalized = unicodedata.normalize(
            "NFKD",
            (value or "").casefold(),
        )
        plain = "".join(
            char
            for char in normalized
            if not unicodedata.combining(char)
        )
        return " ".join(
            plain.replace("-", " ").split()
        )
