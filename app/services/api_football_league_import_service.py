from datetime import date, datetime, timezone
import json
from pathlib import Path

from sqlalchemy import func

from app.collectors.api_football.client import ApiFootballError
from app.collectors.api_football.team_resolver import ApiFootballTeamResolver
from app.database.models import Appearance, AppearanceAdvancedStat, MatchExternalIdentity, MatchTeamLineup
from app.services.api_football_import_service import ApiFootballImportService


class ApiFootballLeagueImportService:
    CHECKPOINT_DIR = Path("data/api_football_checkpoints")

    def __init__(self, importer=None, resolver=None, session_factory=None):
        self.importer = importer or ApiFootballImportService(session_factory=session_factory)
        self.resolver = resolver or ApiFootballTeamResolver(client=self.importer.collector.client)
        self.session_factory = session_factory or self.importer.session_factory

    def collect(self, league, season, since=None, full=False, resume=False,
                team_limit=None, event_limit=None, dry_run=False, progress=None):
        client = self.importer.collector.client
        client.require_configured()
        since_date = self._parse_since(since)
        year = self.resolver.season_year(season)
        catalog = client.get("leagues", id=self.resolver.LEAGUE_ID, season=year)
        seasons = [s for item in catalog for s in item.get("seasons", []) if s.get("year") == year]
        if not seasons:
            raise ApiFootballError("Stagione non disponibile nel piano API-Football.")
        coverage = (seasons[0].get("coverage") or {}).get("fixtures") or {}
        if not coverage.get("lineups") or not coverage.get("statistics_players"):
            raise ApiFootballError("Il piano/stagione API-Football non offre formazioni e statistiche giocatori richieste.")
        teams = self.resolver.league(league, season=season, remote=True)
        if team_limit:
            teams = teams[:team_limit]
        events = [self.importer.collector.event(row) for row in client.get("fixtures", league=self.resolver.LEAGUE_ID, season=year)]
        path = self._checkpoint_path(league, season)
        checkpoint = self._read_checkpoint(path) if resume else self._new_checkpoint(league, season)
        known_ids = self._complete_event_ids()
        processed = set()
        results = []
        # Store the official fixture calendar too, for date/time in lineup views.
        if not dry_run:
            for event in events:
                if any(event[f"{side}Team"].get("id") in {team.team_id for team in teams} for side in ("home", "away")):
                    self.importer.store_fixture(event)
        for index, team in enumerate(teams, 1):
            team_events = [event for event in events if any(event[f"{side}Team"].get("id") == team.team_id for side in ("home", "away"))]
            selected = [event for event in self._select_events(team_events, season, since_date, known_ids, full) if str(event["id"]) not in processed]
            if event_limit:
                selected = selected[:event_limit]
            imported = []
            for event in selected if not dry_run else []:
                # Stop promptly once the configured request budget is exhausted.
                if client.requests_made >= client.max_requests or client.remaining == 0 or client.rate_remaining == 0:
                    imported.append({"event_id": str(event["id"]), "error": "Quota API-Football esaurita; riprendi pi? tardi."})
                    break
                try:
                    result = self.importer.collect_event(event["id"])
                    if not result.get("details_complete"):
                        result["error"] = "Dati partita parziali: verr? ricontrollata al prossimo aggiornamento."
                    imported.append(result)
                    if "error" not in result:
                        known_ids.add(str(event["id"]))
                except (RuntimeError, ValueError) as error:
                    imported.append({"event_id": str(event["id"]), "error": str(error)})
                processed.add(str(event["id"]))
            failed = sum("error" in row for row in imported)
            row = {"team": team.name, "status": "preview" if dry_run else ("partial" if failed else "completed"),
                   "events_found": len(team_events), "selected": len(selected),
                   "imported": sum("error" not in item for item in imported), "failed": failed,
                   "events": imported, "event_ids": [str(event["id"]) for event in selected]}
            results.append(row)
            checkpoint["teams"][team.name] = row
            checkpoint["status"] = "running"
            checkpoint["updated_at"] = self._now()
            if not dry_run:
                self._write_checkpoint(path, checkpoint)
            if progress:
                progress(index, len(teams), row)
            if failed and (client.requests_made >= client.max_requests or client.remaining == 0 or client.rate_remaining == 0):
                break
        checkpoint["status"] = "preview" if dry_run else ("partial" if any(row["failed"] for row in results) or len(results) != len(teams) else "completed")
        checkpoint["updated_at"] = self._now()
        if not dry_run:
            self._write_checkpoint(path, checkpoint)
        return {"league": league, "season": season, "mode": "full" if full else "delta",
                "since": since_date.isoformat() if since_date else None, "dry_run": dry_run,
                "status": checkpoint["status"], "teams": len(teams),
                "selected": sum(row["selected"] for row in results),
                "imported": sum(row["imported"] for row in results),
                "failed": sum(row["failed"] for row in results),
                "checkpoint": str(path), "requests_made": client.requests_made,
                "requests_remaining": client.remaining, "results": results}

    def _complete_event_ids(self):
        db = self.session_factory()
        try:
            rows = (db.query(MatchExternalIdentity.external_id)
                    .join(MatchTeamLineup, MatchTeamLineup.match_id == MatchExternalIdentity.match_id)
                    .join(Appearance, Appearance.match_id == MatchExternalIdentity.match_id)
                    .join(AppearanceAdvancedStat, AppearanceAdvancedStat.appearance_id == Appearance.id)
                    .filter(MatchExternalIdentity.source == self.importer.SOURCE,
                            MatchTeamLineup.source == self.importer.SOURCE,
                            Appearance.source == self.importer.SOURCE,
                            AppearanceAdvancedStat.source == self.importer.SOURCE,
                            Appearance.minutes.isnot(None))
                    .group_by(MatchExternalIdentity.external_id)
                    .having(func.count(func.distinct(MatchTeamLineup.team_name)) >= 2,
                            func.count(func.distinct(Appearance.id)) >= 22).all())
            return {str(row[0]) for row in rows}
        finally:
            db.close()

    @staticmethod
    def _select_events(events, season, since_date, known_ids, full):
        # API-Football uses the start year of the competition season.
        year = ApiFootballTeamResolver.season_year(season)
        selected = []
        for event in events:
            if event.get("status", {}).get("type") != "finished":
                continue
            kickoff = datetime.fromtimestamp(event["startTimestamp"], tz=timezone.utc).date()
            if not date(year, 7, 1) <= kickoff < date(year + 1, 7, 1):
                continue
            if since_date and kickoff < since_date:
                continue
            if not full and str(event["id"]) in known_ids:
                continue
            selected.append(event)
        return sorted(selected, key=lambda item: item["startTimestamp"], reverse=True)

    @staticmethod
    def _event_url(event):
        from app.collectors.api_football.collector import ApiFootballCollector
        return ApiFootballCollector.fixture_url(event["id"])

    @staticmethod
    def _parse_since(value):
        if value is None or isinstance(value, date):
            return value
        try:
            return date.fromisoformat(value)
        except ValueError:
            raise ValueError("--since deve usare il formato YYYY-MM-DD.") from None

    @classmethod
    def _checkpoint_path(cls, league, season):
        slug = "-".join(ApiFootballTeamResolver._normalize(league).split())
        return cls.CHECKPOINT_DIR / f"{slug}-{season}.json"

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    @classmethod
    def _new_checkpoint(cls, league, season):
        return {"league": league, "season": season, "source": "api_football",
                "status": "running", "created_at": cls._now(), "updated_at": cls._now(), "teams": {}}

    @staticmethod
    def _read_checkpoint(path):
        if not path.exists():
            raise ValueError(f"Checkpoint API-Football non trovato: {path}")
        return json.loads(path.read_text(encoding="utf-8"))

    @classmethod
    def _write_checkpoint(cls, path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(content, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        temporary.replace(path)
