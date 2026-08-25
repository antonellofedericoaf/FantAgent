import json
import re
import unicodedata

from sqlalchemy import text

from app.core.browser import BrowserManager
from app.database.connection import SessionLocal
from app.services.fantacalcio_service import FantacalcioService


class ExternalPlayerHistoryService:
    """Importa statistiche estere nell'archivio isolato «Altri»."""

    SOURCE = "sofascore"

    def __init__(self, session_factory=None, browser_factory=None):
        self.session_factory = session_factory or SessionLocal
        self.browser_factory = browser_factory or BrowserManager

    def list_rows(self, season=None):
        db = self.session_factory()
        try:
            rows = db.execute(text("""
                SELECT s.*, p.name AS player_name
                FROM player_external_season_stats s
                JOIN players p ON p.id = s.player_id
                WHERE (:season IS NULL OR s.season = :season)
                ORDER BY p.name, s.season DESC, s.appearances DESC
            """), {"season": season}).mappings().all()
            return [dict(row) for row in rows]
        finally:
            db.close()

    def import_missing_previous(self, current_season, limit=None):
        previous = self.previous_season(current_season)
        quotes = FantacalcioService().latest("quotations", current_season)["rows"]
        targets = self._missing_targets(quotes, previous)
        if limit:
            targets = targets[:int(limit)]
        browser = self.browser_factory()
        page = browser.start()
        imported = []
        unresolved = []
        try:
            for target in targets:
                identity = self._resolve_identity(page, target["player_name"])
                if identity is None:
                    unresolved.append({**target, "reason": "identita_non_univoca"})
                    continue
                seasons = self._json(page, (
                    "https://www.sofascore.com/api/v1/player/"
                    f"{identity['id']}/statistics"
                )).get("seasons", [])
                rows = self._domestic_rows(seasons, previous)
                if not rows:
                    unresolved.append({**target, "reason": "nessun_campionato_utile"})
                    continue
                count = self._store(target["player_id"], identity, previous, rows)
                imported.append({
                    **target,
                    "sofascore_player_id": identity["id"],
                    "rows": count,
                    "old_teams": sorted({row["team"]["name"] for row in rows}),
                })
        finally:
            browser.close()
        return {
            "season": previous,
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

    def _resolve_identity(self, page, player_name):
        query = re.sub(r"\s+", "%20", player_name.strip())
        payload = self._json(
            page, f"https://www.sofascore.com/api/v1/search/all?q={query}"
        )
        expected = self._normal_name(player_name)
        candidates = []
        for item in payload.get("results", []):
            if item.get("type") != "player":
                continue
            entity = item.get("entity") or {}
            if self._normal_name(entity.get("name")) == expected:
                candidates.append(entity)
        unique = {candidate.get("id"): candidate for candidate in candidates}
        return next(iter(unique.values())) if len(unique) == 1 else None

    @staticmethod
    def _domestic_rows(rows, season):
        start = int(season.split("-")[0])
        end = int(season.split("-")[1])
        result = []
        for row in rows:
            tournament = row.get("uniqueTournament") or {}
            team = row.get("team") or {}
            stats = row.get("statistics") or {}
            if row.get("startYear") != start or row.get("endYear") != end:
                continue
            if tournament.get("competitionType") != "domestic-league":
                continue
            if team.get("national") or not stats.get("appearances"):
                continue
            result.append(row)
        return result

    def _store(self, player_id, identity, season, rows):
        db = self.session_factory()
        try:
            for row in rows:
                stats = row["statistics"]
                team = row["team"]
                tournament = row["uniqueTournament"]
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
                        appearances = EXCLUDED.appearances,
                        starts = EXCLUDED.starts,
                        minutes = EXCLUDED.minutes,
                        goals = EXCLUDED.goals,
                        assists = EXCLUDED.assists,
                        average_rating = EXCLUDED.average_rating,
                        raw_stats = EXCLUDED.raw_stats,
                        updated_at = NOW()
                """), {
                    "player_id": player_id,
                    "source": self.SOURCE,
                    "external_player_id": str(identity["id"]),
                    "season": season,
                    "team_name": team["name"],
                    "team_country": (tournament.get("category") or {}).get("name"),
                    "competition_name": tournament["name"],
                    "competition_id": tournament.get("id"),
                    "appearances": int(stats.get("appearances", 0) or 0),
                    "starts": int(stats.get("starts", 0) or 0),
                    "minutes": int(stats.get("minutesPlayed", 0) or 0),
                    "goals": int(stats.get("goals", 0) or 0),
                    "assists": int(stats.get("assists", 0) or 0),
                    "average_rating": stats.get("rating"),
                    "raw_stats": json.dumps(stats),
                })
            db.commit()
            return len(rows)
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _json(page, url):
        response = page.goto(url, wait_until="domcontentloaded", timeout=60000)
        if response is None or response.status != 200:
            return {}
        return json.loads(page.locator("body").inner_text())

    @staticmethod
    def _normal_name(value):
        value = unicodedata.normalize("NFKD", str(value or ""))
        value = "".join(char for char in value if not unicodedata.combining(char))
        return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))

    @staticmethod
    def previous_season(season):
        start = int(str(season).split("-")[0])
        return f"{start - 1}-{start}"
