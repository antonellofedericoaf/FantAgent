from datetime import date, datetime
import json
from pathlib import Path

from sqlalchemy import func

from app.collectors.sofascore.team_resolver import (
    SofascoreTeamResolver,
)
from app.database.connection import SessionLocal
from app.database.models import (
    Appearance,
    MatchExternalIdentity,
    MatchTeamLineup,
)
from app.normalization.season import football_season_from_date
from app.services.sofascore_import_service import (
    SofascoreImportService,
)


class SofascoreLeagueImportService:

    CHECKPOINT_DIR = Path("data/sofascore_checkpoints")

    def __init__(
        self,
        importer=None,
        resolver=None,
        session_factory=None,
    ):
        self.importer = importer or SofascoreImportService()
        self.resolver = resolver or SofascoreTeamResolver()
        self.session_factory = session_factory or SessionLocal

    def collect(
        self,
        league,
        season,
        since=None,
        full=False,
        resume=False,
        team_limit=None,
        event_limit=None,
        dry_run=False,
        progress=None,
    ):
        since_date = self._parse_since(since)
        teams = self.resolver.league(league, season=season)
        if team_limit:
            teams = teams[:team_limit]
        # Retry events that were first seen before both lineups were available.
        known_ids = self._complete_event_ids()
        processed_ids = set()
        checkpoint_path = self._checkpoint_path(
            league,
            season,
        )
        checkpoint = (
            self._read_checkpoint(checkpoint_path)
            if resume
            else self._new_checkpoint(league, season)
        )
        results = []

        for index, team in enumerate(teams, start=1):
            old = checkpoint["teams"].get(team.name, {})
            if (
                resume
                and old.get("status") == "completed"
                and old.get("events_found", 0) > 0
            ):
                row = {
                    "team": team.name,
                    "status": "skipped",
                    "reason": "checkpoint",
                    "selected": 0,
                    "imported": 0,
                    "failed": 0,
                }
                results.append(row)
                if progress:
                    progress(index, len(teams), row)
                continue

            try:
                events = self.importer.collector.discover_team_events(
                    team.team_id,
                    team.url,
                )
                selected = self._select_events(
                    events=events,
                    season=season,
                    since_date=since_date,
                    known_ids=known_ids,
                    full=full,
                )
                selected = [
                    event
                    for event in selected
                    if str(event["id"]) not in processed_ids
                ]
                if event_limit:
                    selected = selected[:event_limit]
                event_results = []
                if not dry_run:
                    for event in selected:
                        try:
                            imported = self.importer.collect_event(
                                self._event_url(event)
                            )
                            event_results.append(imported)
                            known_ids.add(str(event["id"]))
                        except Exception as error:
                            event_results.append({
                                "event_id": str(event["id"]),
                                "error": str(error),
                            })
                processed_ids.update(
                    str(event["id"]) for event in selected
                )
                failed = sum(
                    "error" in item for item in event_results
                )
                no_events = not events
                row = {
                    "team": team.name,
                    "status": (
                        "preview"
                        if dry_run
                        else (
                            "failed"
                            if no_events
                            else (
                                "partial"
                                if failed
                                else "completed"
                            )
                        )
                    ),
                    "events_found": len(events),
                    "selected": len(selected),
                    "imported": (
                        0
                        if dry_run
                        else len(event_results) - failed
                    ),
                    "failed": failed,
                    "event_ids": [
                        str(event["id"]) for event in selected
                    ],
                    "events": event_results,
                }
                if no_events and not dry_run:
                    row["failed"] = 1
                    row["error"] = (
                        "SofaScore non ha restituito eventi per la squadra."
                    )
            except Exception as error:
                row = {
                    "team": team.name,
                    "status": "failed",
                    "selected": 0,
                    "imported": 0,
                    "failed": 1,
                    "error": str(error),
                }

            results.append(row)
            checkpoint["teams"][team.name] = row
            checkpoint["status"] = "running"
            checkpoint["updated_at"] = self._now()
            self._write_checkpoint(
                checkpoint_path,
                checkpoint,
            )
            if progress:
                progress(index, len(teams), row)

        checkpoint["status"] = (
            "preview"
            if dry_run
            else (
                "partial"
                if any(
                    row["status"] in {"failed", "partial"}
                    for row in results
                )
                else "completed"
            )
        )
        checkpoint["updated_at"] = self._now()
        self._write_checkpoint(checkpoint_path, checkpoint)
        return {
            "league": league,
            "season": season,
            "mode": (
                "full"
                if full
                else "delta"
            ),
            "since": (
                since_date.isoformat()
                if since_date
                else None
            ),
            "dry_run": dry_run,
            "teams": len(teams),
            "selected": sum(
                row.get("selected", 0) for row in results
            ),
            "imported": sum(
                row.get("imported", 0) for row in results
            ),
            "failed": sum(
                row.get("failed", 0) for row in results
            ),
            "checkpoint": str(checkpoint_path),
            "results": results,
        }

    def _complete_event_ids(self):
        db = self.session_factory()
        try:
            rows = (
                db.query(MatchExternalIdentity.external_id)
                .join(
                    MatchTeamLineup,
                    MatchTeamLineup.match_id
                    == MatchExternalIdentity.match_id,
                )
                .join(
                    Appearance,
                    Appearance.match_id
                    == MatchExternalIdentity.match_id,
                )
                .filter(
                    MatchExternalIdentity.source == self.importer.SOURCE,
                    MatchTeamLineup.source == self.importer.SOURCE,
                    Appearance.source == self.importer.SOURCE,
                )
                .group_by(MatchExternalIdentity.external_id)
                .having(
                    func.count(
                        func.distinct(MatchTeamLineup.team_name)
                    ) >= 2,
                    func.count(
                        func.distinct(Appearance.id)
                    ) >= 20,
                )
                .all()
            )
            return {str(row[0]) for row in rows}
        finally:
            db.close()

    @staticmethod
    def _select_events(
        events,
        season,
        since_date,
        known_ids,
        full,
    ):
        selected = []
        for event in events:
            if event.get("status", {}).get("type") != "finished":
                continue
            kickoff = datetime.fromtimestamp(
                event["startTimestamp"]
            )
            if football_season_from_date(
                kickoff.date()
            ) != season:
                continue
            if since_date and kickoff.date() < since_date:
                continue
            if not full and str(event["id"]) in known_ids:
                continue
            selected.append(event)
        selected.sort(
            key=lambda item: item["startTimestamp"]
        )
        return selected

    @staticmethod
    def _event_url(event):
        home = event["homeTeam"].get("slug", "home")
        away = event["awayTeam"].get("slug", "away")
        custom_id = event.get("customId")
        event_id = event.get('id')
        if not custom_id:
            raise ValueError(
                f'Evento {event["id"]} senza customId.'
            )
        return (
            "https://www.sofascore.com/football/match/"
            f'{home}-{away}/{custom_id}#id:{event_id}'
        )

    @staticmethod
    def _parse_since(value):
        if value is None:
            return None
        if isinstance(value, date):
            return value
        try:
            return date.fromisoformat(value)
        except ValueError as error:
            raise ValueError(
                "--since deve usare il formato YYYY-MM-DD."
            ) from error

    @classmethod
    def _checkpoint_path(cls, league, season):
        slug = "-".join(
            SofascoreTeamResolver._normalize(league).split()
        )
        return cls.CHECKPOINT_DIR / f"{slug}-{season}.json"

    @staticmethod
    def _new_checkpoint(league, season):
        now = SofascoreLeagueImportService._now()
        return {
            "league": league,
            "season": season,
            "source": "sofascore",
            "status": "running",
            "created_at": now,
            "updated_at": now,
            "teams": {},
        }

    @staticmethod
    def _read_checkpoint(path):
        if not path.exists():
            raise ValueError(
                f"Checkpoint SofaScore non trovato: {path}"
            )
        return json.loads(path.read_text(encoding="utf-8"))

    @classmethod
    def _write_checkpoint(cls, path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(
                content,
                ensure_ascii=False,
                indent=2,
                default=str,
            ),
            encoding="utf-8",
        )
        temporary.replace(path)

    @staticmethod
    def _now():
        return datetime.now().isoformat(timespec="seconds")
