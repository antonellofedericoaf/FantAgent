"""Isolated external history using only the authorized API-Football client.

GET readers never construct a network client. Imports must be invoked explicitly.
Endpoint reference: https://www.api-football.com/documentation-v3
"""
from app.normalization.player_names import TRANSLITERATION
import json
import math
import re
import unicodedata

from sqlalchemy import text

from app.collectors.api_football.client import ApiFootballClient, ApiFootballError
from app.database.connection import SessionLocal
from app.services.fantacalcio_service import FantacalcioService


class ApiFootballHistoryAdapter:
    """Resolve exact identities, then fetch covered domestic season statistics."""

    METRICS = ("appearances", "starts", "minutes", "goals", "assists", "average_rating")

    def __init__(self, client=None):
        self.client = client if client is not None else ApiFootballClient()
        self._leagues = {}

    def require_configured(self):
        self.client.require_configured()

    def resolve_identity(self, player_name):
        expected = ExternalPlayerHistoryService._normal_name(player_name)
        tokens = expected.split()
        # Profiles search requires a lastname of at least four characters.
        # Short/abbreviated identities need manual resolution, never fuzzy import.
        if not tokens or len(tokens[-1]) < 4:
            return None
        candidates = {}
        for row in self.client.get("players/profiles", search=tokens[-1]):
            player = row.get("player") or {}
            names = (
                player.get("name"),
                " ".join(filter(None, (player.get("firstname"), player.get("lastname")))),
            )
            if player.get("id") and any(
                ExternalPlayerHistoryService._normal_name(name) == expected
                for name in names
            ):
                candidates[player["id"]] = player
        return next(iter(candidates.values())) if len(candidates) == 1 else None

    def history(self, player_id, season):
        year = ExternalPlayerHistoryService.season_year(season)
        result = []
        for item in self.client.get("players", id=int(player_id), season=year):
            if str((item.get("player") or {}).get("id")) != str(player_id):
                raise ApiFootballError("Identita nella risposta API-Football non valida.")
            for stats in item.get("statistics") or []:
                league = stats.get("league") or {}
                team = stats.get("team") or {}
                # Calendar-year leagues cannot be relabelled as a split-year season.
                if league.get("season") != year or not league.get("id"):
                    continue
                metadata = self._league(league["id"], year)
                if not metadata:
                    raise ApiFootballError("Copertura stagione API-Football non disponibile.")
                competition = metadata.get("league") or {}
                if competition.get("type") != "League" or (metadata.get("country") or {}).get("name") == "World":
                    continue
                if (metadata.get("coverage") or {}).get("players") is not True:
                    raise ApiFootballError("Statistiche giocatori non coperte da API-Football per questa stagione.")
                if not str(metadata.get("season_start") or "").startswith(f"{year}-") or not str(metadata.get("season_end") or "").startswith(f"{year + 1}-"):
                    raise ApiFootballError("La stagione API-Football non corrisponde agli anni richiesti; nessuna statistica importata.")
                games = stats.get("games") or {}
                appearances = self._number(games.get("appearences"), integer=True)
                if appearances is None or appearances <= 0:
                    continue
                if not team.get("id") or not team.get("name") or not competition.get("name"):
                    raise ApiFootballError("Squadra o campionato mancanti nella risposta API-Football.")
                values = {
                    "appearances": appearances,
                    "starts": self._number(games.get("lineups"), integer=True),
                    "minutes": self._number(games.get("minutes"), integer=True),
                    "goals": self._number((stats.get("goals") or {}).get("total"), integer=True),
                    "assists": self._number((stats.get("goals") or {}).get("assists"), integer=True),
                    "average_rating": self._number(games.get("rating")),
                }
                result.append({
                    "team_name": team["name"],
                    "team_country": (metadata.get("country") or {}).get("name"),
                    "competition_name": competition["name"],
                    "competition_id": league["id"],
                    **values,
                    "source": ExternalPlayerHistoryService.SOURCE,
                    "missing_metrics": [key for key, value in values.items() if value is None],
                    "raw_stats": stats,
                })
        if not result:
            raise ApiFootballError("Nessuna statistica di campionato disponibile da API-Football per la stagione richiesta.")
        return result

    def _league(self, league_id, year):
        key = (league_id, year)
        if key not in self._leagues:
            matches = []
            for item in self.client.get("leagues", id=league_id, season=year):
                if (item.get("league") or {}).get("id") != league_id:
                    continue
                for season in item.get("seasons") or []:
                    if season.get("year") == year:
                        matches.append({**item, "coverage": season.get("coverage"),
                                        "season_start": season.get("start"), "season_end": season.get("end")})
            if len(matches) > 1:
                raise ApiFootballError("Copertura campionato API-Football non univoca.")
            self._leagues[key] = matches[0] if matches else None
        return self._leagues[key]

    @staticmethod
    def _number(value, integer=False):
        if value is None or isinstance(value, bool):
            return None
        try:
            number = float(value)
            if not math.isfinite(number) or number < 0 or (integer and not number.is_integer()):
                return None
            return int(number) if integer else number
        except (ValueError, TypeError, OverflowError):
            return None


class ExternalPlayerHistoryService:
    """Read API-Football cache rows or explicitly import isolated history."""

    SOURCE = "api_football"

    def __init__(self, session_factory=None, client=None):
        self.session_factory = session_factory or SessionLocal
        self.client = client

    def list_rows(self, season=None, player_id=None):
        if season is not None:
            self.season_year(season)
        db = self.session_factory()
        try:
            rows = db.execute(text("""
                SELECT s.*, p.name AS player_name
                FROM player_external_season_stats s
                JOIN players p ON p.id = s.player_id
                WHERE (:season IS NULL OR s.season = :season)
                  AND (:player_id IS NULL OR s.player_id = :player_id)
                  AND s.source = :source
                  AND s.verification_status = 'verified'
                ORDER BY p.name, s.season DESC, s.appearances DESC
            """), {"season": season, "player_id": player_id, "source": self.SOURCE}).mappings().all()
            return [
                {**dict(row), "missing_metrics": [
                    key for key in ApiFootballHistoryAdapter.METRICS if row.get(key) is None
                ]}
                for row in rows
            ]
        finally:
            db.close()

    def import_missing_previous(self, current_season, limit=None):
        previous = self.previous_season(current_season)
        if limit is not None and (isinstance(limit, bool) or int(limit) != limit or limit < 1):
            raise ValueError("Il limite deve essere un intero positivo.")
        adapter = ApiFootballHistoryAdapter(self.client)
        # Fail before reading targets or opening database sessions when no key exists.
        adapter.require_configured()
        quotes = FantacalcioService().latest("quotations", current_season)["rows"]
        targets = self._missing_targets(quotes, previous)
        if limit is not None:
            targets = targets[:int(limit)]
        imported = []
        unresolved = []
        # Prepare all requests before writing, so coverage/quota failures do not
        # leave an unreported partially imported provider response.
        prepared = []
        for target in targets:
            identity = adapter.resolve_identity(target["player_name"])
            if identity is None:
                unresolved.append({**target, "reason": "identita_non_univoca"})
                continue
            rows = adapter.history(identity["id"], previous)
            prepared.append((target, identity, rows))
        for target, identity, rows in prepared:
            count = self._store(target["player_id"], identity, previous, rows)
            imported.append({
                **target,
                "api_football_player_id": identity["id"],
                "source": self.SOURCE,
                "rows": count,
                "old_teams": sorted({row["team_name"] for row in rows}),
                "missing_metrics": sorted({key for row in rows for key in row["missing_metrics"]}),
            })
        return {
            "season": previous,
            "source": self.SOURCE,
            "target_count": len(targets),
            "imported_count": len(imported),
            "unresolved_count": len(unresolved),
            "imported": imported,
            "unresolved": unresolved,
        }

    def _missing_targets(self, quotes, previous):
        player_ids = [row.get("player_id") for row in quotes if row.get("player_id")]
        internal = FantacalcioService()._internal_metrics(player_ids, previous)
        seen = set()
        result = []
        for row in quotes:
            player_id = row.get("player_id")
            if not player_id or player_id in seen:
                continue
            seen.add(player_id)
            if int(internal.get(player_id, {}).get("appearances", 0) or 0) > 0:
                continue
            result.append({
                "player_id": player_id,
                "player_name": row["player_name"],
                "current_team_code": row.get("team_code"),
            })
        return result

    def _store(self, player_id, identity, season, rows):
        db = self.session_factory()
        try:
            for row in rows:
                db.execute(text("""
                    INSERT INTO player_external_season_stats (
                        player_id, source, external_player_id, season,
                        team_name, team_country, competition_name,
                        competition_id, appearances, starts, minutes,
                        goals, assists, average_rating, raw_stats
                    ) VALUES (
                        :player_id, :source, :external_player_id, :season,
                        :team_name, :team_country, :competition_name,
                        :competition_id, :appearances, :starts, :minutes,
                        :goals, :assists, :average_rating, CAST(:raw_stats AS JSONB)
                    )
                    ON CONFLICT (
                        player_id, source, season, competition_id, team_name
                    ) DO UPDATE SET
                        external_player_id = EXCLUDED.external_player_id,
                        team_country = EXCLUDED.team_country,
                        competition_name = EXCLUDED.competition_name,
                        appearances = EXCLUDED.appearances,
                        starts = EXCLUDED.starts,
                        minutes = EXCLUDED.minutes,
                        goals = EXCLUDED.goals,
                        assists = EXCLUDED.assists,
                        average_rating = EXCLUDED.average_rating,
                        raw_stats = EXCLUDED.raw_stats,
                        verification_status = 'verified',
                        updated_at = NOW()
                """), {
                    **{key: value for key, value in row.items() if key != "missing_metrics"},
                    "player_id": player_id,
                    "source": self.SOURCE,
                    "external_player_id": str(identity["id"]),
                    "season": season,
                    "raw_stats": json.dumps(row["raw_stats"]),
                })
            db.commit()
            return len(rows)
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _normal_name(value):
        value = unicodedata.normalize("NFKD", str(value or "").translate(TRANSLITERATION))
        value = "".join(char for char in value if not unicodedata.combining(char))
        return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))

    @staticmethod
    def season_year(season):
        match = re.fullmatch(r"([0-9]{4})-([0-9]{4})", str(season))
        if not match or int(match[2]) != int(match[1]) + 1:
            raise ValueError("Usa una stagione nel formato YYYY-YYYY con anni consecutivi.")
        return int(match[1])

    @classmethod
    def previous_season(cls, season):
        start = cls.season_year(season)
        return f"{start - 1}-{start}"
