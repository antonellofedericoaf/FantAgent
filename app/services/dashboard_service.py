from datetime import datetime
import json
from pathlib import Path

from sqlalchemy import func, text

from app.database.connection import SessionLocal
from app.database.models import (
    Appearance,
    AppearanceAdvancedStat,
    Match,
    Player,
    PlayerAvailabilityEvent,
    PlayerInjury,
    Team,
)
from app.services.data_freshness_service import DataFreshnessService
from app.services.team_analysis_service import TeamAnalysisService
from app.services.match_query_service import MatchQueryService
from app.services.player_summary_service import PlayerSummaryService
from app.services.player_injury_service import PlayerInjuryService
from app.services.api_football_stats_service import ApiFootballStatsService
from app.services.fixture_service import FixtureService
from app.services.fantacalcio_service import FantacalcioService
from app.services.team_match_service import TeamMatchService
from app.normalization.season import parse_diretta_date
from app.normalization.team_names import same_team
from app.collectors.api_football.team_resolver import (
    ApiFootballTeamResolver,
)


class DashboardService:

    def overview(self, season=None):
        from app.normalization.season import football_season_from_date
        season = season or football_season_from_date(datetime.now().date())
        team_names = [t.name for t in ApiFootballTeamResolver().league("Serie A",season=season)]
        with SessionLocal() as db:
            counts = dict(db.execute(text("""
                SELECT
                (SELECT COUNT(*) FROM teams WHERE name=ANY(:teams)) AS teams,
                (SELECT COUNT(DISTINCT a.player_id) FROM appearances a JOIN matches m ON m.id=a.match_id JOIN players p ON p.id=a.player_id WHERE m.football_season=:season AND m.competition ILIKE 'Serie A%' AND p.status IS DISTINCT FROM 'MERGED') AS active_players,
                (SELECT COUNT(*) FROM matches WHERE football_season=:season) AS matches,
                (SELECT COUNT(*) FROM appearance_advanced_stats s JOIN appearances a ON a.id=s.appearance_id
                 JOIN matches m ON m.id=a.match_id WHERE m.football_season=:season) AS advanced_stats,
                (SELECT COUNT(DISTINCT i.player_id) FROM player_injuries i JOIN players p ON p.id=i.player_id JOIN teams t ON t.id=p.team_id
                 WHERE t.name=ANY(:teams) AND p.status='ACTIVE' AND i.end_date IS NULL) AS active_injuries
            """), {"season":season,"teams":team_names}).mappings().one())
        checkpoints = [r for r in self._checkpoints() if r.get("season") == season]
        return {"generated_at":datetime.now().isoformat(timespec="seconds"),"season":season,
                "counts":counts,"imports":checkpoints,"workflow":[]}

    def teams(self, season=None):
        member_names={team.name for team in ApiFootballTeamResolver().league("Serie A",season=season)}
        db = SessionLocal()
        try:
            rows = []
            for team in db.query(Team).filter(Team.name.in_(member_names)).order_by(Team.name).all():
                players = (
                    db.query(Player)
                    .filter(
                        Player.team_id == team.id,
                        Player.status == "ACTIVE",
                    )
                    .count()
                )
                player_ids = [
                    row[0]
                    for row in (
                        db.query(Player.id)
                        .filter(
                            Player.team_id == team.id,
                            Player.status == "ACTIVE",
                        )
                        .all()
                    )
                ]
                injuries = 0
                if player_ids:
                    injuries = (
                        db.query(PlayerInjury)
                        .filter(
                            PlayerInjury.player_id.in_(player_ids),
                            PlayerInjury.end_date.is_(None),
                        )
                        .count()
                    )
                match_query = db.query(Match).filter(
                    (Match.home_team.ilike(team.name))
                    | (Match.away_team.ilike(team.name))
                )
                if season:
                    match_query = match_query.filter(
                        Match.football_season == season
                    )
                rows.append({
                    "id": team.id,
                    "name": team.name,
                    "league": "Serie A", "is_serie_a": True,
                    "country": team.country,
                    "players": players,
                    "active_injuries": injuries,
                    "matches": match_query.count(),
                })
            return rows
        finally:
            db.close()

    def team(self, team_name, season=None):
        db = SessionLocal()
        try:
            team = (
                db.query(Team)
                .filter(Team.name.ilike(team_name))
                .first()
            )
            if team is None:
                raise ValueError(
                    f"Squadra non trovata: {team_name}"
                )
            players = (
                db.query(Player)
                .filter(
                    Player.team_id == team.id,
                    Player.status == "ACTIVE",
                )
                .order_by(Player.position, Player.name)
                .all()
            )
            player_ids = [player.id for player in players]
            injured_ids = set()
            if player_ids:
                injured_ids = {
                    row[0]
                    for row in (
                        db.query(PlayerInjury.player_id)
                        .filter(
                            PlayerInjury.player_id.in_(player_ids),
                            PlayerInjury.end_date.is_(None),
                        )
                        .all()
                    )
                }
            unavailable_ids = set()
            if player_ids:
                unavailable_ids = {
                    row[0]
                    for row in (
                        db.query(
                            PlayerAvailabilityEvent.player_id
                        )
                        .filter(
                            PlayerAvailabilityEvent.player_id.in_(
                                player_ids
                            ),
                            PlayerAvailabilityEvent.end_date.is_(
                                None
                            ),
                        )
                        .all()
                    )
                }
            roster = [{
                "id": player.id,
                "name": player.name,
                "position": player.position,
                "role": player.role,
                "depth_order": player.depth_order,
                "injured": player.id in injured_ids,
                "unavailable": player.id in unavailable_ids,
            } for player in players]
        finally:
            db.close()

        if season:
            from app.services.roster_identity_service import RosterIdentityService
            reference=RosterIdentityService.team(RosterIdentityService().load(season),team.name)
            if reference is not None:
                roster=[{'id':pid,'name':p['name'],'position':p['position'],'role':None,'depth_order':None,
                    'injured':pid in injured_ids,'unavailable':pid in unavailable_ids}
                    for pid,p in reference['members'].items()]
        freshness = DataFreshnessService().check([team.name])
        return {
            "id": team.id,
            "name": team.name,
            "league": team.league,
            "country": team.country,
            "season": season,
            "roster": roster,
            "freshness": freshness["teams"][0],
        }

    @staticmethod
    def analysis(team_name, season=None, competition=None):
        return TeamAnalysisService().analyze(
            team_name=team_name,
            season=season,
            formation="auto",
            competition=competition,
        )

    @staticmethod
    def summary(
        team_name,
        season=None,
        player_name=None,
        friendlies_only=False,
        official_only=False,
        scope="club",
        from_date=None,
        to_date=None,
        sort_by="minutes",
        position=None,
        competition=None,
    ):
        if sort_by not in PlayerSummaryService.SORT_FIELDS:
            raise ValueError(
                "Ordinamento non valido: " + sort_by
            )
        return PlayerSummaryService().summarize(
            team_name=team_name,
            season=season,
            player_name=player_name,
            friendlies_only=friendlies_only,
            official_only=official_only,
            competition_scope=scope,
            competition=competition,
            from_date=from_date,
            to_date=to_date,
            sort_by=sort_by,
            position=position,
        )

    @staticmethod
    def league_summary(
        league="Serie A",
        season=None,
        player_name=None,
        friendlies_only=False,
        official_only=False,
        competition=None,
        scope="club",
        from_date=None,
        to_date=None,
        sort_by="minutes",
        position=None,
    ):
        service = PlayerSummaryService()
        rows = []
        for team in ApiFootballTeamResolver().league(league):
            team_rows = service.summarize(
                team_name=team.name,
                season=season,
                player_name=player_name,
                friendlies_only=friendlies_only,
                official_only=official_only,
                competition=competition,
                competition_scope=scope,
                from_date=from_date,
                to_date=to_date,
                sort_by=sort_by,
                position=position,
            )
            rows.extend({**row, "team": team.name} for row in team_rows)

        deduplicated = {}
        for row in rows:
            key = row.get("player_id") or (
                row.get("player", "").casefold(),
                row.get("position"),
            )
            current = deduplicated.get(key)
            score = (
                row.get("appearances") or 0,
                row.get("minutes") or 0,
                row.get("observed_matches") or 0,
            )
            current_score = (
                current.get("appearances") or 0,
                current.get("minutes") or 0,
                current.get("observed_matches") or 0,
            ) if current else (-1, -1, -1)
            if score > current_score:
                deduplicated[key] = row
        rows = list(deduplicated.values())
        if sort_by == "position":
            return sorted(
                rows,
                key=lambda row: (
                    service._position_rank(row.get("position")),
                    row["team"].casefold(),
                    row["player"].casefold(),
                ),
            )
        field = service.SORT_FIELDS.get(sort_by, "minutes")
        return sorted(
            rows,
            key=lambda row: (
                row.get(field) is not None,
                row.get(field) or 0,
                row.get("minutes") or 0,
                row["player"],
            ),
            reverse=True,
        )

    @staticmethod
    def matches(
        team_name,
        season=None,
        player_name=None,
        friendlies_only=False,
        official_only=False,
        scope="club",
        from_date=None,
        to_date=None,
        competition=None,
        sort_by="date",
        order="desc",
    ):
        rows = MatchQueryService().find(
            team_name=team_name,
            player_name=player_name,
            season=season,
            friendlies_only=friendlies_only,
            official_only=official_only,
            competition_scope=scope,
            competition=competition,
            from_date=from_date,
            to_date=to_date,
        )
        allowed = {
            "date", "player", "minutes", "rating", "vt90", "vt90_calibrated", "goals",
            "penalty_goals", "assists", "saves",
        }
        if sort_by not in allowed:
            raise ValueError("Ordinamento partite non valido: " + sort_by)
        if order not in {"asc", "desc"}:
            raise ValueError("--order deve essere asc o desc.")

        def value(row):
            current = row.get(sort_by)
            if sort_by == "date":
                parts = (current or "").split(".")
                current = (
                    tuple(reversed(tuple(map(int, parts))))
                    if len(parts) == 3 else ()
                )
            if isinstance(current, str):
                return current.casefold()
            return current

        if order == "desc":
            return sorted(
                rows,
                key=lambda row: (value(row) is not None, value(row)),
                reverse=True,
            )
        return sorted(
            rows,
            key=lambda row: (value(row) is None, value(row)),
        )

    @staticmethod
    def season_matches(
        team_name,
        season=None,
        scope="club",
        competition=None,
        friendlies_only=False,
        official_only=False,
    ):
        return TeamMatchService().list(
            team_name=team_name,
            season=season,
            scope=scope,
            competition=competition,
            friendlies_only=friendlies_only,
            official_only=official_only,
        )

    @staticmethod
    def match_detail(match_id):
        return TeamMatchService().detail(match_id)

    @staticmethod
    def fixtures(
        team_name,
        season=None,
        scope="club",
        competition=None,
        friendlies_only=False,
        official_only=False,
    ):
        return FixtureService().find(
            team_name=team_name,
            season=season,
            competition_scope=scope,
            competition=competition,
            friendlies_only=friendlies_only,
            official_only=official_only,
            limit=100,
        )
    def player(
        self,
        player_id,
        season=None,
        team_name=None,
        competition=None,
    ):
        db = SessionLocal()
        try:
            row = (
                db.query(Player, Team)
                .join(Team, Team.id == Player.team_id)
                .filter(Player.id == player_id)
                .first()
            )
            if row is not None and row[0].status == "MERGED":
                from app.services.player_identity_service import resolve_player_id
                player_id = resolve_player_id(db,player_id)
                row = db.query(Player,Team).join(Team,Team.id==Player.team_id).filter(Player.id==player_id).first()
            if row is None:
                raise ValueError(
                    f"Giocatore non trovato: {player_id}"
                )
            player, team = row
            seasons = [
                value[0]
                for value in (
                    db.query(Match.football_season)
                    .join(
                        Appearance,
                        Appearance.match_id == Match.id,
                    )
                    .filter(
                        Appearance.player_id == player.id,
                        Match.football_season.is_not(None),
                    )
                    .distinct()
                    .order_by(Match.football_season.desc())
                    .all()
                )
            ]
            identity = {
                "id": player.id,
                "name": player.name,
                "team": team_name or team.name,
                "position": player.position,
                "role": player.role,
                "status": player.status,
                "seasons": seasons,
            }
        finally:
            db.close()

        selected_season = season or (
            seasons[0] if seasons else None
        )
        selected_team = team_name or team.name
        team_summaries = self.summary(
            selected_team,
            season=selected_season,
            scope="all",
            competition=competition,
        )
        summaries = [
            item for item in team_summaries
            if PlayerSummaryService._same_person(
                item.get("player"), player.name
            )
        ]
        all_appearances = MatchQueryService().find(
            team_name=selected_team,
            season=selected_season,
            competition_scope="all",
            competition=competition,
            all_teams=True,
        )
        appearances = [
            item for item in all_appearances
            if (
                PlayerSummaryService._same_person(
                    item.get("player"), player.name
                )
                and (
                    same_team(item.get("home_team"), selected_team)
                    or same_team(item.get("away_team"), selected_team)
                )
            )
        ]
        appearances = PlayerSummaryService._include_lineup_only_starters(
            appearances,
            team_name=selected_team,
            season=selected_season,
            player_name=player.name,
            competition_scope="all",
            competition=competition,
        )
        appearances = PlayerSummaryService._dedupe_match_rows(appearances)
        appearances.sort(
            key=lambda item: parse_diretta_date(item.get("date")) or datetime.min.date(),
            reverse=True,
        )
        injuries = PlayerInjuryService().find(
            selected_team,
            player_name=player.name,
        )
        api_football = ApiFootballStatsService().list(
            team_name=selected_team,
            season=selected_season,
            player_id=player.id,
            competition=competition,
            sort_by="date",
            order="desc",
            limit=200,
        )
        fantacalcio = FantacalcioService().latest_player_quotation(
            player.id, selected_season,
        )
        missed_matches = self._player_missed_matches(
            selected_team, selected_season, player.name,
            appearances, injuries,
        )
        if summaries:
            summaries[0]["missed_matches"] = len(missed_matches)
            summaries[0]["missed_injured"] = sum(
                row["reason_code"] == "injury"
                for row in missed_matches
            )
        return {
            **identity,
            "season": selected_season,
            "summary": summaries[0] if summaries else None,
            "appearances": appearances,
            "injuries": injuries,
            "api_football": api_football,
            "fantacalcio": fantacalcio,
            "missed_matches": missed_matches,
        }

    @staticmethod
    def _player_missed_matches(team_name, season, player_name, appearances, injuries):
        if not season or not appearances:
            return []
        db = SessionLocal()
        try:
            roster_rows = db.execute(text("""
                SELECT p.name, pts.first_seen_on, pts.last_seen_on
                FROM player_team_seasons pts
                JOIN players p ON p.id = pts.player_id
                JOIN teams t ON t.id = pts.team_id
                WHERE lower(t.name) = lower(:team_name)
                  AND pts.season = :season
            """), {"team_name": team_name, "season": season}).all()
        finally:
            db.close()
        periods = [
            row for row in roster_rows
            if PlayerSummaryService._same_person(row[0], player_name)
        ]
        observed_dates = [
            parse_diretta_date(row.get("date"))
            for row in appearances
        ]
        observed_dates = [value for value in observed_dates if value]
        if not observed_dates:
            return []
        first_seen = min(
            [row[1] for row in periods if row[1]] or observed_dates
        )
        last_seen = max(
            [row[2] for row in periods if row[2]] or observed_dates
        )
        played_keys = {
            (
                row.get("date"),
                tuple(sorted((
                    (row.get("home_team") or "").casefold(),
                    (row.get("away_team") or "").casefold(),
                ))),
            )
            for row in appearances if row.get("played")
        }
        missed = []
        seen_missing = set()
        for match in TeamMatchService().list(team_name, season, scope="all"):
            day = parse_diretta_date(match.get("date"))
            if not day or day < first_seen or day > last_seen:
                continue
            key = (
                match.get("date"),
                tuple(sorted((
                    (match.get("home_team") or "").casefold(),
                    (match.get("away_team") or "").casefold(),
                ))),
            )
            if key in played_keys:
                continue
            fallback_key = (match.get("date"), match.get("score"))
            if fallback_key in seen_missing:
                continue
            seen_missing.add(fallback_key)
            reason = "Motivo non disponibile"
            reason_code = "unknown"
            for injury in injuries:
                try:
                    start = datetime.fromisoformat(injury["start_date"]).date()
                    end = (
                        datetime.fromisoformat(injury["end_date"]).date()
                        if injury.get("end_date") else day
                    )
                except (TypeError, ValueError):
                    continue
                if start <= day <= end:
                    reason = injury.get("injury_type") or "Infortunio"
                    reason_code = "injury"
                    break
            missed.append({
                "date": match.get("date"),
                "home_team": match.get("home_team"),
                "away_team": match.get("away_team"),
                "score": match.get("score"),
                "competition": match.get("competition"),
                "reason": reason,
                "reason_code": reason_code,
            })
        return missed

    @staticmethod
    def workflow(checkpoints=None):
        checkpoints = checkpoints or []
        imports_ready = any(
            row.get("status") == "completed"
            for row in checkpoints
        )
        return [
            {
                "id": "quality",
                "label": "Controlla qualità",
                "description": (
                    "Verifica copertura, freschezza e dati mancanti."
                ),
                "status": "ready" if imports_ready else "waiting",
            },
            {
                "id": "availability",
                "label": "Aggiorna indisponibilità",
                "description": (
                    "Sincronizza infortuni, squalifiche e disponibilità."
                ),
                "status": "planned",
            },
            {
                "id": "predictions",
                "label": "Genera previsioni",
                "description": (
                    "Calcola titolari, modulo e motivazioni."
                ),
                "status": "ready" if imports_ready else "waiting",
            },
            {
                "id": "evaluation",
                "label": "Valuta risultati",
                "description": (
                    "Confronta previsioni e formazioni reali."
                ),
                "status": "ready" if imports_ready else "waiting",
            },
        ]

    @staticmethod
    def _checkpoints():
        active_imports = DashboardService._active_imports()
        paths = [
            *Path("data/league_checkpoints").glob("*.json"),
            *Path("data/api_football_checkpoints").glob("*.json"),
        ]
        rows = []
        for path in paths:
            try:
                data = json.loads(
                    path.read_text(encoding="utf-8")
                )
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(data.get("teams"), dict) or not data.get("league"):
                continue
            teams = data["teams"]
            source = data.get("source", "diretta")
            league = data.get("league")
            season = data.get("season")
            active_processes = active_imports.get(
                (source, season),
                [],
            )
            completed = sum(
                row.get("status") == "completed"
                for row in teams.values()
            )
            partial = sum(
                row.get("status") == "partial"
                for row in teams.values()
            )
            failed = sum(
                row.get("status") == "failed"
                for row in teams.values()
            )
            processed = completed + partial + failed
            expected = DashboardService._expected_teams(
                league,
                teams,
                data.get("status"),
            )
            current_teams = [
                name
                for name, row in teams.items()
                if row.get("status") == "running"
            ]
            checkpoint_status = data.get("status")
            status = checkpoint_status
            if len(active_processes) > 1:
                status = "conflict"
            elif active_processes:
                status = "running"
            elif checkpoint_status == "running":
                status = "interrupted"
            rows.append({
                "source": source,
                "league": league,
                "season": season,
                "status": status,
                "checkpoint_status": checkpoint_status,
                "updated_at": data.get("updated_at"),
                "teams": len(teams),
                "expected_teams": expected,
                "processed": processed,
                "progress": round(
                    processed / expected * 100,
                    1,
                ) if expected else 0.0,
                "current_team": ", ".join(current_teams) or None,
                "active_processes": len(active_processes),
                "completed": completed,
                "partial": partial,
                "failed": failed,
            })
        return sorted(
            rows,
            key=lambda row: row.get("updated_at") or "",
            reverse=True,
        )

    @staticmethod
    def _expected_teams(league, teams, status):
        normalized = (league or "").lower().replace("-", " ")
        known_sizes = {
            "serie a": 20,
        }
        if normalized in known_sizes:
            return known_sizes[normalized]
        if status == "completed":
            return len(teams)
        return max(len(teams), 1)

    @staticmethod
    def _active_imports():
        """Return import processes keyed by source and season.

        Checkpoints survive an interrupted process, so their ``running``
        flag alone is not proof that an import is still active.
        """
        found = {}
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
                source = "diretta"
            elif "collect-api-football-league" in command:
                source = "api_football"
            else:
                continue
            parts = command.split()
            try:
                season = parts[parts.index("--season") + 1]
            except (ValueError, IndexError):
                season = None
            if season:
                found.setdefault((source, season), []).append(
                    int(entry.name)
                )
        return found
