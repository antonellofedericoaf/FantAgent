from time import perf_counter
import json
import re
from datetime import datetime
from pathlib import Path

from app.collectors.diretta.league_collector import (
    DirettaLeagueCollector,
)
from app.core.team_resolver import TeamResolver
from app.services.collect_service import CollectService
from app.services.data_quality_service import (
    DataQualityService,
)
from app.services.player_reconciliation_service import (
    PlayerReconciliationService,
)
from app.services.tactical_role_service import (
    TacticalRoleService,
)
from app.normalization.season import (
    football_season_date_range,
)


class LeagueCollectService:

    CHECKPOINT_DIR = Path("data/league_checkpoints")

    def discover(self, league_name):
        return DirettaLeagueCollector().collect(
            league_name
        )

    def collect(
        self,
        league_name,
        season=None,
        full=False,
        previous_season=False,
        incremental=False,
        resume=False,
        team_limit=None,
        player_limit=None,
        retries=2,
        delay=1.0,
        team_delay=2.0,
        progress=None,
        discoverer=None,
        skip_injuries=False,
        history_repair=False,
        force_ratings=False,
        repair_days=7,
    ):
        teams = (
            discoverer(league_name)
            if discoverer
            else self.discover(league_name)
        )
        if team_limit:
            teams = teams[:team_limit]

        checkpoint_path = self._checkpoint_path(
            league_name,
            season,
        )
        checkpoint = (
            self._read_checkpoint(checkpoint_path)
            if resume
            else self._new_checkpoint(
                league_name,
                season,
                full=full,
                previous_season=previous_season,
                incremental=incremental,
            )
        )
        if resume:
            self._validate_resume_config(
                checkpoint,
                full=full,
                previous_season=previous_season,
                incremental=incremental,
            )
        repair_options = {"history":history_repair,"force":force_ratings,"days":repair_days}
        if resume and checkpoint.get("repair_options", {"history":False,"force":False,"days":7}) != repair_options:
            raise ValueError("Il checkpoint usa opzioni di recupero diverse: avvia un nuovo controllo.")
        checkpoint["repair_options"] = repair_options
        completed = {
            name.casefold()
            for name, row in checkpoint[
                "teams"
            ].items()
            if row.get("status") == "completed"
        }

        resolver = TeamResolver()
        results = []
        for index, team in enumerate(teams, start=1):
            resolver.register_team(
                "diretta",
                team.name,
                team.url,
            )
            if team.name.casefold() in completed:
                results.append({
                    "team": team.name,
                    "status": "skipped",
                    "reason": "checkpoint",
                })
                if progress:
                    progress(index, len(teams), results[-1])
                continue

            checkpoint["teams"][team.name] = {
                "status": "running",
                "started_at": self._now(),
            }
            checkpoint["status"] = "running"
            checkpoint["updated_at"] = self._now()
            self._write_checkpoint(
                checkpoint_path,
                checkpoint,
            )

            try:
                result, team_attempts = (
                    self._collect_team_with_retry(
                    team.name,
                    season=season,
                    full=full,
                    skip_injuries=skip_injuries,
                    history_repair=history_repair,
                    force_ratings=force_ratings,
                    repair_days=repair_days,
                    previous_season=previous_season,
                    incremental=incremental,
                    player_limit=player_limit,
                    retries=retries,
                    delay=delay,
                    )
                )
                item = {
                    "team": team.name,
                    "team_attempts": team_attempts,
                    "status": (
                        "partial"
                        if (
                            result["player_errors"]
                            or result["tactical_error"]
                        )
                        else "completed"
                    ),
                    **result,
                }
            except Exception as exc:
                item = {
                    "team": team.name,
                    "status": "failed",
                    "team_attempts": retries + 1,
                    "error": str(exc),
                }

            results.append(item)
            checkpoint["teams"][team.name] = {
                **item,
                "finished_at": self._now(),
            }
            checkpoint["updated_at"] = self._now()
            self._write_checkpoint(
                checkpoint_path,
                checkpoint,
            )
            if progress:
                progress(index, len(teams), item)

            if team_delay and index < len(teams):
                from time import sleep
                sleep(team_delay)

        checkpoint["status"] = (
            "completed"
            if all(
                row["status"] in {
                    "completed",
                    "skipped",
                }
                for row in results
            )
            else "completed_with_errors"
        )
        checkpoint["updated_at"] = self._now()
        self._write_checkpoint(
            checkpoint_path,
            checkpoint,
        )
        return {
            "league": league_name,
            "season": season,
            "teams_discovered": len(teams),
            "completed": sum(
                row["status"] == "completed"
                for row in results
            ),
            "skipped": sum(
                row["status"] == "skipped"
                for row in results
            ),
            "failed": sum(
                row["status"] == "failed"
                for row in results
            ),
            "partial": sum(
                row["status"] == "partial"
                for row in results
            ),
            "teams": results,
            "checkpoint": str(checkpoint_path),
        }

    def _collect_team(
        self,
        team_name,
        season,
        full,
        previous_season,
        incremental,
        player_limit,
        retries,
        delay,
        skip_injuries=False,
        history_repair=False,
        force_ratings=False,
        repair_days=7,
    ):
        started = perf_counter()
        collect_service = CollectService()
        runs = []

        if previous_season:
            if not season:
                raise ValueError(
                    "--previous-season richiede --season."
                )
            runs.append(collect_service.collect_team(
                team_name,
                collect_player_matches=True,
                collect_injuries=False,
                incremental=False,
                season=self._previous_season(season),
                official_only=True,
                competition_scope="club",
                player_limit=player_limit,
                retries=retries,
                delay=delay,
            ))

        injury_from_date, injury_to_date = (
            football_season_date_range(season)
            if season
            else (None, None)
        )
        if previous_season:
            injury_from_date, _ = football_season_date_range(
                self._previous_season(season)
            )

        current = collect_service.collect_team(
            team_name,
            collect_player_matches=full,
            collect_injuries=full and not skip_injuries,
            history_repair=history_repair,
            force_ratings=force_ratings,
            repair_days=repair_days,
            injury_from_date=injury_from_date,
            injury_to_date=injury_to_date,
            incremental=incremental,
            season=season,
            competition_scope="club",
            player_limit=player_limit,
            retries=retries,
            delay=delay,
        )
        runs.append(current)

        tactical_started = perf_counter()
        tactical = None
        tactical_error = None
        if full:
            try:
                tactical_service = TacticalRoleService()
                if (
                    incremental
                    and not current.get("inserted")
                    and not current.get("roster_activated")
                    and (
                        not current.get("new_completed_matches")
                        or tactical_service.is_fresh(team_name)
                    )
                ):
                    tactical = {
                        "matched": len(
                            tactical_service.find(team_name)
                        ),
                        "skipped_fresh": True,
                    }
                else:
                    tactical = tactical_service.collect(
                        team_name
                    )
            except Exception as exc:
                tactical_error = str(exc)

        tactical_seconds = perf_counter()-tactical_started
        audit_started = perf_counter()
        reconciliation = (
            PlayerReconciliationService().preview(
                team_name
            )
        )
        audit = DataQualityService().audit(
            team_name,
            season,
        )
        errors = [
            error
            for run in runs
            for error in run.get("player_errors", [])
        ]
        return {
            "elapsed_seconds": round(perf_counter()-started,3),
            "phase_seconds": {
                **{name:round(sum(run.get("phase_seconds",{}).get(name,0) for run in runs),3)
                   for name in ("roster","planning","profiles","persistence","lineups","checks","pauses")},
                "tactical":round(tactical_seconds,3),"audit":round(perf_counter()-audit_started,3),
            },
            **{name:sum(run.get(name,0) for run in runs) for name in (
                "match_rows_unchanged","fixture_rows_unchanged","rating_repairs_deferred_history",
                "rating_repairs_deferred_cooldown","rating_repairs_api_narrowed","profiles_skipped_not_participant")},
            "collection_runs": len(runs),
            "players_succeeded": sum(
                run.get("players_succeeded", 0)
                for run in runs
            ),
            "matches_collected": sum(
                run.get("matches_collected", 0)
                for run in runs
            ),
            "new_completed_matches": sum(
                run.get("new_completed_matches", 0)
                for run in runs
            ),
            "match_rows_inserted": sum(run.get("match_rows_inserted", 0) for run in runs),
            "match_rows_updated": sum(run.get("match_rows_updated", 0) for run in runs),
            "fixture_rows_inserted": sum(run.get("fixture_rows_inserted", 0) for run in runs),
            "fixture_rows_updated": sum(run.get("fixture_rows_updated", 0) for run in runs),
            "matches_missing_ratings": sum(run.get("matches_missing_ratings", 0) for run in runs),
            "profiles_skipped_no_new_match": sum(
                run.get("profiles_skipped_no_new_match", 0)
                for run in runs
            ),
            "injuries_collected": sum(
                run.get("injuries_collected", 0)
                for run in runs
            ),
            "player_errors": len(errors),
            "tactical_matched": (
                tactical.get("matched", 0)
                if tactical
                else 0
            ),
            "tactical_error": tactical_error,
            "tactical_skipped_fresh": bool(
                tactical
                and tactical.get("skipped_fresh")
            ),
            "reconciliation_candidates": len(
                reconciliation
            ),
            "active_players": audit["active_records"],
            "data_coverage": self._coverage(audit),
        }

    def _collect_team_with_retry(
        self,
        team_name,
        retries=2,
        delay=1.0,
        **options,
    ):
        last_error = None
        for attempt in range(1, retries + 2):
            try:
                return (
                    self._collect_team(
                        team_name,
                        retries=retries,
                        delay=delay,
                        **options,
                    ),
                    attempt,
                )
            except Exception as error:
                last_error = error
                if attempt <= retries and delay:
                    from time import sleep
                    sleep(delay * attempt)
        raise last_error

    @classmethod
    def _checkpoint_path(cls, league, season):
        slug = re.sub(
            r"[^a-z0-9]+",
            "-",
            league.casefold(),
        ).strip("-")
        return cls.CHECKPOINT_DIR / (
            f"{slug}-{season or 'all'}.json"
        )

    @staticmethod
    def _new_checkpoint(
        league,
        season,
        full=False,
        previous_season=False,
        incremental=False,
    ):
        now = LeagueCollectService._now()
        return {
            "league": league,
            "season": season,
            "status": "running",
            "created_at": now,
            "updated_at": now,
            "config": {
                "full": full,
                "previous_season": previous_season,
                "incremental": incremental,
            },
            "teams": {},
        }

    @staticmethod
    def _validate_resume_config(
        checkpoint,
        full,
        previous_season,
        incremental,
    ):
        saved = checkpoint.get("config")
        if not saved:
            return
        requested = {
            "full": full,
            "previous_season": previous_season,
            "incremental": incremental,
        }
        if saved != requested:
            raise ValueError(
                "Le opzioni non corrispondono al checkpoint. "
                "Per riprendere usa la stessa combinazione di "
                "--full, --previous-season e --incremental."
            )

    @staticmethod
    def _read_checkpoint(path):
        if not path.exists():
            raise ValueError(
                "Checkpoint non trovato. Avvia prima "
                "la raccolta senza --resume."
            )
        return json.loads(
            path.read_text(encoding="utf-8")
        )

    @staticmethod
    def _write_checkpoint(path, content):
        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )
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
    def _previous_season(season):
        match = re.fullmatch(
            r"(\d{4})-(\d{4})",
            season or "",
        )
        if not match:
            raise ValueError(
                "Stagione non valida: usa YYYY-YYYY."
            )
        return (
            f"{int(match.group(1)) - 1}-"
            f"{int(match.group(2)) - 1}"
        )

    @staticmethod
    def _coverage(audit):
        total = audit["source_roster"]
        if not total:
            return 0.0
        covered = (
            total
            - len(audit["missing_match_sample"])
        )
        return round(covered / total * 100, 1)

    @staticmethod
    def _now():
        return datetime.now().isoformat(
            timespec="seconds"
        )
