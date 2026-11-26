from dataclasses import dataclass
import re
import unicodedata

from app.collectors.api_football.client import ApiFootballClient, ApiFootballError
from app.normalization.team_names import canonical_team_name, same_team


@dataclass(frozen=True)
class ApiFootballTeam:
    name: str
    team_id: int | None = None

    @property
    def url(self):
        return f"https://v3.football.api-sports.io/teams?id={self.team_id}" if self.team_id else ""


class ApiFootballTeamResolver:
    LEAGUE_ID = 135
    # Used only by existing offline views; ingestion always resolves official IDs.
    LOCAL_NAMES = ("Atalanta", "Bologna", "Cagliari", "Como", "Fiorentina", "Frosinone",
                   "Genoa", "Inter", "Juventus", "Lazio", "Lecce", "Milan", "Monza",
                   "Napoli", "Parma", "Roma", "Sassuolo", "Torino", "Udinese", "Venezia")

    def __init__(self, client=None):
        self.client = client or ApiFootballClient()

    def league(self, league_name, season=None, remote=False):
        if self._normalize(league_name) != "serie a":
            raise ValueError(f"Campionato API-Football non configurato: {league_name}")
        if not remote:
            from datetime import datetime
            from zoneinfo import ZoneInfo
            from app.database.connection import SessionLocal
            from app.database.models import Team, Match, MatchExternalIdentity
            from app.normalization.season import football_season_from_date
            selected_season = season or football_season_from_date(datetime.now(ZoneInfo("Europe/Rome")).date())
            self.season_year(selected_season)
            db = SessionLocal()
            try:
                # Imported fixtures define membership for each season. Team.league
                # is sparse/global metadata and can contain only promoted clubs.
                fixtures = db.query(Match.home_team,Match.away_team).join(
                    MatchExternalIdentity,MatchExternalIdentity.match_id==Match.id,
                ).filter(MatchExternalIdentity.source=="api_football",
                         Match.football_season==selected_season,
                         Match.competition.ilike("Serie A%"),
                         Match.competition_scope=="club").distinct().all()
                local = {}
                for (name,) in db.query(Team.name).order_by(Team.id).all():
                    local.setdefault(canonical_team_name(name),name)
                names = {local.get(canonical_team_name(name),name) for sides in fixtures for name in sides if name}
            finally:
                db.close()
            return [ApiFootballTeam(name) for name in (sorted(names,key=str.casefold) or self.LOCAL_NAMES)]
        year = self.season_year(season)
        rows = self.client.get("teams", league=self.LEAGUE_ID, season=year)
        teams = [ApiFootballTeam(next((name for name in self.LOCAL_NAMES if same_team(name, row["team"]["name"])), row["team"]["name"]), int(row["team"]["id"])) for row in rows if row.get("team", {}).get("id")]
        if not teams:
            raise ApiFootballError("API-Football non restituisce squadre per questa stagione. Verifica la copertura del piano.")
        return teams

    def resolve(self, name, season):
        matches = [team for team in self.league("Serie A", season, remote=True) if same_team(team.name, name)]
        if len(matches) != 1:
            raise ValueError(f"Squadra API-Football non univoca: {name}")
        return matches[0]

    @staticmethod
    def season_year(season):
        match = re.fullmatch(r"(\d{4})-(\d{4})", str(season or ""))
        if not match or int(match[2]) != int(match[1]) + 1:
            raise ValueError("La stagione deve usare il formato YYYY-YYYY.")
        return int(match[1])

    @staticmethod
    def _normalize(value):
        value = unicodedata.normalize("NFKD", value.casefold().replace("-", " "))
        return " ".join("".join(c for c in value if not unicodedata.combining(c)).split())
