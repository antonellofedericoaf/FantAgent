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
from app.collectors.sofascore.team_resolver import (
    SofascoreTeamResolver,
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
        "update-sofascore": (
            "collect-sofascore-league",
            "Serie-A",
        ),
        "refresh-sofascore": (
            "collect-sofascore-league",
            "Serie-A",
            "--full",
        ),
        "full-sofascore": (
            "collect-sofascore-league",
            "Serie-A",
            "--full",
        ),
    }
    CLI_COMMANDS = {
        "collect", "collect-league", "prune-injuries",
        "league-status", "collect-sofascore",
        "collect-sofascore-team", "collect-sofascore-league",
        "sofascore-matches", "sofascore-stats", "matches",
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

    def start(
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
        conflicts = self._import_processes()
        requested_sources = {
            "update-all": {"diretta", "sofascore"},
            "update-team": {"diretta", "sofascore"},
            "update-tactical-missing": {"tactical"},
            "update-league": {"diretta"},
            "full-league": {"diretta"},
            "resume-league": {"diretta"},
            "retry-league": {"diretta"},
            "update-sofascore": {"sofascore"},
            "refresh-sofascore": {"sofascore"},
            "full-sofascore": {"sofascore"},
        }[kind]
        busy = requested_sources.intersection(conflicts)
        if busy:
            labels = ", ".join(sorted(busy))
            raise ValueError(
                "Aggiornamento non avviato: è già attivo un "
                f"processo per {labels}."
            )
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
            "update-sofascore", "refresh-sofascore", "full-sofascore"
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
            if "collect-league" in command:
                found.add("diretta")
            if "collect-sofascore-league" in command:
                found.add("sofascore")
        return found

    @staticmethod
    def _resolve_team(team, season=None):
        requested = (team or "").casefold().strip()
        if not requested:
            raise ValueError("Seleziona una squadra da aggiornare.")
        teams = SofascoreTeamResolver().league(
            "Serie-A", season=season
        )
        for candidate in teams:
            if candidate.name.casefold() == requested:
                return candidate
        raise ValueError(f"Squadra non configurata: {team}")

    def start_command(self, command_name, arguments=""):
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

    def _spawn(self, command, kind, season):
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
                        "collect-sofascore-league",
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
