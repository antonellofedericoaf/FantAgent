from datetime import datetime
import os
import signal
import subprocess
import sys
import shlex
from pathlib import Path
from threading import Lock
from uuid import uuid4

from app.services.local_retention_service import (
    LocalRetentionService,
)
from app.collectors.api_football.team_resolver import (
    ApiFootballTeamResolver,
)


class WebJobService:

    LOG_DIR = Path("data/web_jobs")
    _jobs = {}
    _lock = Lock()
    STALE_AFTER_SECONDS = 20 * 60
    MAX_RUNTIME_SECONDS = 8 * 60 * 60

    COMMANDS = {
        "update-all": (
            "-m",
            "app.web.update_all",
        ),
        "update-league": (
            "collect-league",
            "Serie A",
            "--full",
            "--incremental",
        ),
        "full-league": (
            "collect-league",
            "Serie A",
            "--full",
        ),
        "resume-league": (
            "collect-league",
            "Serie A",
            "--full",
            "--incremental",
            "--resume",
        ),
        "retry-league": (
            "collect-league",
            "Serie A",
            "--full",
            "--incremental",
            "--resume",
            "--retries",
            "5",
        ),
        "update-api-football": (
            "collect-api-football-league",
            "Serie-A",
        ),
        "refresh-api-football": (
            "collect-api-football-league",
            "Serie-A",
            "--full",
        ),
        "full-api-football": (
            "collect-api-football-league",
            "Serie-A",
            "--full",
        ),
    }
    CLI_COMMANDS = {
        "collect", "collect-league", "prune-injuries",
        "league-status", "collect-api-football",
        "collect-api-football-team", "collect-api-football-league",
        "api-football-matches", "api-football-stats", "matches",
        "summary", "ranking", "injuries", "roster-history",
        "reconcile-players", "tactical-roles", "availability",
        "suspensions", "predict-starters", "depth-chart",
        "lineup", "schedule-load", "validate-rotation",
        "analyze", "fixtures", "prediction-history",
        "evaluate-predictions", "evaluate-ready",
        "prediction-metrics", "compare-models",
        "snapshot-ready", "prediction-cycle",
        "data-freshness", "prediction-cycle-history",
        "other-sources-search",
        "audit", "doctor",
    }

    def start(self, *args, **kwargs):
        from sqlalchemy import text
        from app.database.connection import engine
        from app.services.import_automation_service import START_LOCK
        with engine.begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": START_LOCK})
            return self._start_locked(*args, **kwargs)

    def _start_locked(
        self,
        kind,
        season,
        team=None,
        since=None,
        team_limit=None,
        event_limit=None,
        player_limit=None,
        retries=None,
        delay=None,
        team_delay=None,
    ):
        if (
            kind not in self.COMMANDS
            and kind not in {
                "update-team",
                "update-tactical-missing",
            }
        ):
            raise ValueError(f"Operazione non consentita: {kind}")
        self._validate_filters(
            team_limit=team_limit,
            event_limit=event_limit,
            player_limit=player_limit,
            retries=retries,
            delay=delay,
            team_delay=team_delay,
        )
        from app.services.import_automation_service import ImportAutomationService
        if any(row['status'] in {'queued','running'} for row in ImportAutomationService().history()):
            raise ValueError("È attivo un aggiornamento globale. Attendi o interrompilo da Importazioni.")
        conflicts = self._import_processes()
        requested_sources = {
            "update-all": {"api_football"},
            "update-team": {"api_football"},
            "update-tactical-missing": {"tactical"},
            "update-league": {"diretta"},
            "full-league": {"diretta"},
            "resume-league": {"diretta"},
            "retry-league": {"diretta"},
            "update-api-football": {"api_football"},
            "refresh-api-football": {"api_football"},
            "full-api-football": {"api_football"},
        }[kind]
        busy = requested_sources.intersection(conflicts)
        if busy:
            labels = ", ".join(sorted(busy))
            raise ValueError(
                "Aggiornamento non avviato: è già attivo un "
                f"processo per {labels}."
            )
        if "api_football" in requested_sources:
            from app.collectors.api_football.client import ApiFootballClient
            ApiFootballClient().require_configured()
        LocalRetentionService().cleanup()
        if kind in {
            "update-team",
            "update-tactical-missing",
        }:
            selected = self._resolve_team(team, season)
            if kind == "update-team":
                command = [
                    sys.executable,
                    "-m",
                    "app.web.update_team",
                    "--team",
                    selected.name,
                    "--season",
                    season,
                ]
            else:
                command = [
                    sys.executable,
                    "fantagent.py",
                    "tactical-roles",
                    selected.name,
                    "--missing-only",
                    "--season",
                    season,
                ]
        else:
            command = [
                sys.executable,
                *self.COMMANDS[kind],
                "--season",
                season,
            ]
            if kind != "update-all":
                command.insert(1, "fantagent.py")

        if kind in {
            "update-league", "full-league", "resume-league", "retry-league"
        }:
            if team_limit is not None:
                command += ["--team-limit", str(team_limit)]
            if player_limit is not None:
                command += ["--player-limit", str(player_limit)]
            if kind == "retry-league" and retries is not None:
                retry_index = command.index("--retries") + 1
                command[retry_index] = str(retries)
            elif retries is not None:
                command += ["--retries", str(retries)]
            if delay is not None:
                command += ["--delay", str(delay)]
            if team_delay is not None:
                command += ["--team-delay", str(team_delay)]

        if kind in {
            "update-api-football", "refresh-api-football", "full-api-football"
        }:
            if since:
                command += ["--since", since]
            if team_limit is not None:
                command += ["--team-limit", str(team_limit)]
            if event_limit is not None:
                command += ["--event-limit", str(event_limit)]

        return self._spawn(
            command,
            kind=kind,
            season=season,
        )

    @staticmethod
    def _validate_filters(**filters):
        ranges = {
            "team_limit": (1, 20),
            "event_limit": (1, 100),
            "player_limit": (1, 100),
            "retries": (0, 5),
            "delay": (0, 30),
            "team_delay": (0, 60),
        }
        for name, value in filters.items():
            if value is None:
                continue
            minimum, maximum = ranges[name]
            if not minimum <= value <= maximum:
                raise ValueError(
                    f"{name} deve essere compreso tra "
                    f"{minimum} e {maximum}."
                )

    @staticmethod
    def _import_processes():
        found = set()
        proc = Path("/proc")
        if not proc.exists():
            return found

        for entry in proc.iterdir():
            if not entry.name.isdigit():
                continue
            try:
                command = (
                    entry / "cmdline"
                ).read_bytes().replace(b"\0", b" ").decode(
                    "utf-8",
                    errors="replace",
                )
            except (OSError, PermissionError):
                continue
            if "app.web.import_workflow" in command:
                found.update({"diretta", "api_football", "sofascore", "probable_lineups"})
            if "collect-league" in command or "fantagent.py collect " in command:
                found.add("diretta")
            if "collect-api-football-league" in command or "import_api_football_full.py" in command or "app.web.update_all" in command or "app.web.update_team" in command:
                found.add("api_football")
        return found

    @staticmethod
    def _resolve_team(team, season=None):
        requested = (team or "").casefold().strip()
        if not requested:
            raise ValueError("Seleziona una squadra da aggiornare.")
        teams = ApiFootballTeamResolver().league(
            "Serie-A", season=season
        )
        for candidate in teams:
            if candidate.name.casefold() == requested:
                return candidate
        raise ValueError(f"Squadra non configurata: {team}")

    def start_command(self, command_name, arguments=""):
        from sqlalchemy import text
        from app.database.connection import engine
        from app.services.import_automation_service import ImportAutomationService, START_LOCK
        with engine.begin() as connection:
            connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": START_LOCK})
            if command_name.startswith("collect"):
                active = any(r["status"] in {"queued","running"} for r in ImportAutomationService().history())
                if active or self._import_processes():
                    raise ValueError("Un import è già attivo. Attendi o interrompilo da Importazioni.")
            return self._start_command_locked(command_name, arguments)

    def _start_command_locked(self, command_name, arguments=""):
        if command_name not in self.CLI_COMMANDS:
            raise ValueError(
                f"Comando non consentito: {command_name}"
            )
        try:
            parsed = shlex.split(arguments or "")
        except ValueError as error:
            raise ValueError(
                f"Argomenti non validi: {error}"
            ) from erro
        if len(parsed) > 40:
            raise ValueError("Troppi argomenti.")
        command = [
            sys.executable,
            "fantagent.py",
            command_name,
            *parsed,
        ]
        return self._spawn(
            command,
            kind=f"cli:{command_name}",
            season=None,
        )

    def catalog(self):
        return sorted(self.CLI_COMMANDS)

    def start_vt90_drafts(self,season,round_number=None,force=False):
        from app.normalization.season import football_season_date_range
        football_season_date_range(season)
        if round_number is not None and not 1<=round_number<=38:raise ValueError('Giornata non valida.')
        command=[sys.executable,'-m','app.web.import_vt90_drafts','--season',season]
        if round_number is not None:command+=['--round',str(round_number)]
        if force:command+=['--force']
        return self._spawn(command,kind='vt90-drafts',season=season)

    def _spawn(self, command, kind, season):
        source_imports={'update-all','update-team','update-league','full-league','resume-league','retry-league',
            'update-api-football','refresh-api-football','full-api-football','cli:collect','cli:collect-league',
            'cli:collect-api-football','cli:collect-api-football-team','cli:collect-api-football-league'}
        if kind in source_imports:
            if season is None and '--season' in command:
                index=command.index('--season')
                if index+1<len(command):season=command[index+1]
            if season is None:
                from zoneinfo import ZoneInfo
                from app.normalization.season import football_season_from_date
                season=football_season_from_date(datetime.now(ZoneInfo('Europe/Rome')).date())
            if season:
                command=[sys.executable,'-m','app.web.import_with_review','--season',season,'--',*command]
        job_id = uuid4().hex[:12]
        self.LOG_DIR.mkdir(parents=True, exist_ok=True)
        log_path = self.LOG_DIR / f"{job_id}.log"
        log = log_path.open("w", encoding="utf-8")
        process = subprocess.Popen(
            command,
            cwd=Path.cwd(),
            stdout=log,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )
        row = {
            "id": job_id,
            "kind": kind,
            "season": season,
            "command": command[2:],
            "status": "running",
            "pid": process.pid,
            "started_at": datetime.now().isoformat(
                timespec="seconds"
            ),
            "finished_at": None,
            "returncode": None,
            "last_output_at": None,
            "health": "starting",
            "log_path": str(log_path),
            "_process": process,
            "_log": log,
        }
        with self._lock:
            self._jobs[job_id] = row
        return self._public(row)

    def list(self):
        with self._lock:
            rows = list(self._jobs.values())
        return [
            self._refresh(row)
            for row in sorted(
                rows,
                key=lambda item: item["started_at"],
                reverse=True,
            )
        ]

    def get(self, job_id):
        with self._lock:
            row = self._jobs.get(job_id)
        if row is None:
            raise ValueError(f"Job non trovato: {job_id}")
        public = self._refresh(row)
        path = Path(row["log_path"])
        public["log"] = (
            path.read_text(
                encoding="utf-8",
                errors="replace",
            )[-20000:]
            if path.exists()
            else ""
        )
        return public

    def cancel(self, job_id):
        with self._lock:
            row = self._jobs.get(job_id)
        if row is None:
            raise ValueError(f"Job non trovato: {job_id}")
        self._refresh(row)
        if row["status"] != "running":
            raise ValueError(
                "Il job non è più in esecuzione."
            )
        process = row["_process"]
        try:
            os.killpg(
                os.getpgid(process.pid),
                signal.SIGTERM,
            )
        except ProcessLookupError:
            pass
        row["status"] = "cancelled"
        row["finished_at"] = datetime.now().isoformat(
            timespec="seconds"
        )
        row["returncode"] = process.poll()
        row["_log"].close()
        return self._public(row)

    def cancel_all_imports(self):
        from app.services.import_automation_service import ImportAutomationService
        service = ImportAutomationService()
        for run in service.history():
            if run["status"] in {"queued", "running"}:
                service.cancel(run["id"])

        process_groups = set()
        proc = Path("/proc")
        if proc.exists():
            for entry in proc.iterdir():
                if not entry.name.isdigit():
                    continue
                try:
                    command = (
                        entry / "cmdline"
                    ).read_bytes().replace(b"\0", b" ").decode(
                        "utf-8",
                        errors="replace",
                    )
                    if not any(marker in command for marker in (
                        "collect-league",
                        "collect-api-football-league",
                        "app.web.update_all",
                    )):
                        continue
                    process_groups.add(
                        os.getpgid(int(entry.name))
                    )
                except (
                    OSError,
                    PermissionError,
                    ProcessLookupError,
                ):
                    continue
        for group_id in process_groups:
            try:
                os.killpg(group_id, signal.SIGTERM)
            except ProcessLookupError:
                continue
        return {
            "status": "stopping",
            "process_groups": len(process_groups),
        }

    def _refresh(self, row):
        process = row["_process"]
        returncode = process.poll()
        now = datetime.now()
        started = datetime.fromisoformat(row["started_at"])
        runtime_seconds = max(0, int((now - started).total_seconds()))
        row["runtime_seconds"] = runtime_seconds
        path = Path(row["log_path"])
        if path.exists() and path.stat().st_size:
            modified = datetime.fromtimestamp(path.stat().st_mtime)
            row["last_output_at"] = modified.isoformat(timespec="seconds")
            idle_seconds = max(0, int((now - modified).total_seconds()))
        else:
            idle_seconds = runtime_seconds
        row["idle_seconds"] = idle_seconds
        if returncode is None:
            if runtime_seconds >= self.MAX_RUNTIME_SECONDS:
                try:
                    os.killpg(os.getpgid(process.pid), signal.SIGTERM)
                except ProcessLookupError:
                    pass
                row["status"] = "timed_out"
                row["health"] = "overdue"
                row["finished_at"] = now.isoformat(timespec="seconds")
                row["returncode"] = process.poll()
                row["_log"].close()
                return self._public(row)
            row["health"] = (
                "stalled" if idle_seconds >= self.STALE_AFTER_SECONDS
                else "healthy"
            )
        if returncode is not None and row["status"] == "running":
            row["returncode"] = returncode
            row["status"] = (
                "completed" if returncode == 0 else "failed"
            )
            row["finished_at"] = datetime.now().isoformat(
                timespec="seconds"
            )
            row["health"] = "finished"
            row["_log"].close()
        return self._public(row)

    @staticmethod
    def _public(row):
        return {
            key: value
            for key, value in row.items()
            if not key.startswith("_")
        }
