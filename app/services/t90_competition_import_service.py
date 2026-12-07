"""Explicit, resumable first import for foreign T90 competitions, with shared API quota."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from sqlalchemy import text
from app.collectors.api_football.client import ApiFootballClient, ApiFootballError, ApiFootballQuotaError
from app.collectors.api_football.team_resolver import ApiFootballTeamResolver
from app.services.t90_competition_store import T90CompetitionStore

COMPETITIONS = {
    "premier-league": {"id": 39, "name": "Premier League", "country": "England"},
    "la-liga": {"id": 140, "name": "La Liga", "country": "Spain"},
}
FINISHED = {"FT", "AET", "PEN"}
# Coordinate with the existing Serie A bulk importer.
LOCK_KEY = 90417233


class T90CompetitionImportService:
    def __init__(self, competition, season, *, client=None, store=None, refresh=False, progress=None):
        if competition not in COMPETITIONS:
            raise ValueError("Campionato estero non configurato.")
        self.spec = COMPETITIONS[competition]
        self.year = ApiFootballTeamResolver.season_year(season)
        self.competition, self.season = competition, season
        self.client = client or ApiFootballClient(max_requests=1000, minimum_interval=.6)
        self.store = store or T90CompetitionStore(self.spec["id"], season)
        if self.store.league_id != self.spec["id"] or self.store.season != season:
            raise ValueError("Archivio e campionato richiesti non corrispondono.")
        self.refresh = refresh
        self.progress = progress or (lambda event: None)
        self.run_id = uuid4().hex
        self.cache_hits = 0
        self.errors, self.sections = [], {}
        self.fixture_ids = set()

    def emit(self, **event):
        self.progress({"id": self.run_id, "competition": self.competition, "season": self.season,
                       "requests_made": self.client.requests_made, "cache_hits": self.cache_hits, **event})

    def fetch(self, endpoint, params, *, object_response=False):
        key = self.store.request_key(endpoint, params)
        cached = None if self.refresh else self.store.cached(key)
        if cached and self.fresh(endpoint, params, cached):
            self.cache_hits += 1
            return cached["response"], key
        data = (self.client.get_object if object_response else self.client.get)(endpoint, **params)
        self.store.save_response(key, endpoint, params, data)
        return data, key

    def fresh(self, endpoint, params, cached):
        now = datetime.now(timezone.utc)
        age = now - cached["fetched_at"].astimezone(timezone.utc)
        if endpoint == "fixtures" and ("id" in params or "ids" in params):
            rows = cached["response"]
            if rows and all(
                r["fixture"]["status"]["short"] in FINISHED
                and datetime.fromisoformat(r["fixture"]["date"].replace("Z", "+00:00")) < now-timedelta(days=7)
                for r in rows
            ):
                return True
            return age < timedelta(hours=6)
        if endpoint in {"fixtures", "standings", "injuries"}:
            return age < timedelta(hours=1)
        if endpoint == "players" or endpoint == "teams/statistics" or endpoint.startswith("players/top"):
            return age < timedelta(hours=6)
        if endpoint == "players/squads":
            return age < timedelta(days=1)
        return age < timedelta(days=7)

    def checkpoint(self, status="running"):
        summary = {"competition": self.competition, "name": self.spec["name"],
                   "sections": self.sections, "errors": self.errors, "official_votes": False,
                   "storage": "isolated_staging", "stop_reason": getattr(self, "stop_reason", None)}
        self.store.update_run(self.run_id, status, self.client.requests_made, self.cache_hits, summary)

    def stage(self, name, action):
        self.emit(section=name, status="running")
        try:
            count = action()
        except ApiFootballQuotaError:
            raise
        except (ApiFootballError, ValueError) as error:
            self.errors.append({"section": name, "message": str(error)})
            self.sections[name] = {"status": "unavailable"}
            self.checkpoint()
            self.emit(section=name, status="unavailable", message=str(error))
            return
        self.sections[name] = {"status": "completed", "records": count}
        self.checkpoint()
        self.emit(section=name, status="completed", records=count)

    def run(self):
        self.client.require_configured()
        with self.store.engine.connect() as lock:
            acquired = lock.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK_KEY}).scalar()
            lock.commit()
            if not acquired:
                raise RuntimeError("Un import API-Football è già in corso; riprova al suo termine.")
            status = "running"
            try:
                with self.store.engine.begin() as c:
                    c.execute(text("""UPDATE t90_competition_import_runs SET status='interrupted',
                        updated_at=now(),finished_at=now() WHERE league_id=:league AND season=:season
                        AND status='running'"""), self.store.scope)
                self.checkpoint()
                self.import_season()
                status = "partial" if self.errors else "completed"
            except ApiFootballQuotaError as error:
                self.stop_reason = error.reason
                status = "quota_paused"
                self.emit(status=status, message=str(error), stop_reason=error.reason)
            except Exception:
                status = "failed"
                raise
            finally:
                try:
                    self.checkpoint(status)
                finally:
                    lock.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK_KEY})
                    lock.commit()
        result = {"id": self.run_id, "competition": self.competition, "league_id": self.spec["id"],
                  "season": self.season, "status": status, "requests_made": self.client.requests_made,
                  "requests_remaining": self.client.remaining, "cache_hits": self.cache_hits,
                  "errors": self.errors, "sections": self.sections, "inventory": self.store.inventory(),
                  "official_votes": False, "stop_reason": getattr(self, "stop_reason", None)}
        self.emit(status=status)
        return result

    def validate_fixture(self, row):
        league = row.get("league") or {}
        if league.get("id") != self.spec["id"] or league.get("season") != self.year:
            raise ValueError("Partita di campionato o stagione diversi: importazione rifiutata.")

    def import_season(self):
        params = {"league": self.spec["id"], "season": self.year}
        catalog, key = self.fetch("leagues", {"id": self.spec["id"], "season": self.year})
        valid = [r for r in catalog if r.get("league", {}).get("id") == self.spec["id"]
                 and r.get("country", {}).get("name") == self.spec["country"]]
        metadata = next((s for r in valid for s in r.get("seasons", []) if s.get("year") == self.year), None)
        if metadata is None or len(valid) != len(catalog):
            self.store.incomplete(key)
            raise ValueError("Campionato/stagione non disponibile o identità non coerente.")
        coverage = metadata.get("coverage") or {}
        self.store.replace(key, [self.store.record("league", self.spec["id"], r) for r in valid])
        self.checkpoint()
        teams, key = self.fetch("teams", params)
        team_ids = {r["team"]["id"] for r in teams}
        if not team_ids or len(team_ids) != len(teams):
            raise ValueError("Elenco squadre vuoto o non univoco.")
        self.store.replace(key, [self.store.record("team", r["team"]["id"], r, team=r["team"]["id"]) for r in teams])
        self.sections["teams"] = {"status": "completed", "records": len(teams)}
        fixtures, key = self.fetch("fixtures", params)
        if not fixtures:
            raise ValueError("Calendario non disponibile.")
        for row in fixtures:
            try:
                self.validate_fixture(row)
            except ValueError:
                self.store.incomplete(key)
                raise
            if any(row["teams"][side]["id"] not in team_ids for side in ("home", "away")):
                raise ValueError("Squadra del calendario non presente nel campionato selezionato.")
        self.fixture_ids = {r["fixture"]["id"] for r in fixtures}
        if len(self.fixture_ids) != len(fixtures):
            raise ValueError("Calendario con identità duplicate.")
        self.store.replace(key, [self.store.record("fixture", r["fixture"]["id"], r, fixture=r["fixture"]["id"]) for r in fixtures])
        finished = sorted((r for r in fixtures if r["fixture"]["status"]["short"] in FINISHED), key=lambda r: r["fixture"]["id"])
        self.sections["calendar"] = {"status": "completed", "records": len(fixtures), "finished": len(finished)}
        self.checkpoint()
        self.emit(section="calendar", status="completed", teams=len(teams), fixtures=len(fixtures), finished=len(finished))
        for index in range(0, len(finished), 20):
            ids = [r["fixture"]["id"] for r in finished[index:index+20]]
            self.stage("fixture_details:"+str(index//20+1), lambda ids=ids: self.details(ids, coverage))
        if coverage.get("players"):
            self.stage("players", lambda: self.players(params))
        else:
            self.errors.append({"section": "players", "message": "Copertura statistiche giocatori non disponibile."})
        if coverage.get("standings"):
            self.stage("standings", lambda: self.standings(params))
        for row in teams:
            team = row["team"]["id"]
            self.stage("squad:"+str(team), lambda team=team: self.squad(team))
            self.stage("team_statistics:"+str(team), lambda team=team: self.team_statistics(params, team))
        self.enrich_profiles()
        if coverage.get("injuries"):
            self.stage("injuries", lambda: self.injuries(params))
        for available, names in [
            ("top_scorers", ["topscorers"]), ("top_assists", ["topassists"]),
            ("top_cards", ["topyellowcards", "topredcards"])
        ]:
            if coverage.get(available):
                for name in names:
                    self.stage(name, lambda name=name: self.leaders(params, name))

    def details(self, ids, coverage):
        params = {"id": ids[0]} if len(ids) == 1 else {"ids": "-".join(map(str, ids))}
        data, key = self.fetch("fixtures", params)
        if {r["fixture"]["id"] for r in data} != set(ids) or len(data) != len(ids):
            self.store.incomplete(key)
            raise ValueError("Dettagli partite incompleti: riprendere l’import.")
        records, incomplete = [], []
        for row in data:
            try:
                self.validate_fixture(row)
            except ValueError:
                self.store.incomplete(key)
                raise
            fid = row["fixture"]["id"]
            if row["fixture"]["status"]["short"] not in FINISHED:
                self.store.incomplete(key)
                raise ValueError("Dettaglio partita non conclusa: nessun voto calcolato.")
            records.append(self.store.record("fixture_detail", fid, row, fixture=fid))
            for index, event in enumerate(row.get("events") or []):
                records.append(self.store.record("fixture_event", str(fid)+":"+str(index), event, fixture=fid,
                    player=(event.get("player") or {}).get("id"), team=(event.get("team") or {}).get("id")))
            for item in row.get("statistics") or []:
                tid = item["team"]["id"]
                records.append(self.store.record("fixture_team_statistics", str(fid)+":"+str(tid), item, fixture=fid, team=tid))
            for item in row.get("lineups") or []:
                tid = item["team"]["id"]
                records.append(self.store.record("lineup", str(fid)+":"+str(tid), item, fixture=fid, team=tid))
            for item in row.get("players") or []:
                tid = item["team"]["id"]
                for player in item.get("players") or []:
                    pid = player["player"]["id"]
                    records.append(self.store.record("fixture_player", str(fid)+":"+str(tid)+":"+str(pid),
                        player, fixture=fid, team=tid, player=pid))
            cov = coverage.get("fixtures") or {}
            expected = {row["teams"][side]["id"] for side in ("home", "away")}
            def valid_blocks(name):
                blocks = row.get(name) or []
                return len(blocks) == 2 and {item["team"]["id"] for item in blocks} == expected
            missing = (
                cov.get("lineups") and (not valid_blocks("lineups") or
                    any(len(item.get("startXI") or []) != 11 for item in row.get("lineups") or []))
            ) or (
                cov.get("statistics_players") and (not valid_blocks("players") or
                    sum(len(item.get("players") or []) for item in row.get("players") or []) < 22)
            ) or (cov.get("statistics_fixtures") and not valid_blocks("statistics"))
            if missing:
                incomplete.append(fid)
        count = self.store.replace(key, records)
        if incomplete:
            self.store.incomplete(key)
            raise ValueError("Statistiche o formazioni parziali per le partite: "+", ".join(map(str, incomplete)))
        return count

    def players(self, params):
        data, key = self.fetch("players", params)
        records, profiles = [], {}
        for row in data:
            profile = row["player"]
            pid = profile["id"]
            for stats in row.get("statistics") or []:
                league = stats.get("league") or {}
                if league.get("id") == self.spec["id"] and league.get("season") == self.year:
                    tid = stats["team"]["id"]
                    records.append(self.store.record("player_season", str(pid)+":"+str(tid),
                        {"player": profile, "statistics": stats}, player=pid, team=tid))
                    profiles[pid] = profile
        if not records:
            raise ValueError("Statistiche stagionali dei giocatori assenti; dati precedenti conservati.")
        records.extend(self.store.record("player_profile", pid, profile, player=pid, temporal="current_snapshot")
                       for pid, profile in profiles.items())
        return self.store.replace(key, records)

    def squad(self, team):
        data, key = self.fetch("players/squads", {"team": team})
        if not data or any(r["team"]["id"] != team for r in data):
            raise ValueError("Rosa non disponibile o squadra non coerente.")
        records = [self.store.record("squad", team, row, team=team, temporal="current_snapshot") for row in data]
        for row in data:
            records.extend(self.store.record("squad_player", str(team)+":"+str(p["id"]), p,
                           team=team, player=p["id"], temporal="current_snapshot") for p in row.get("players") or [])
        return self.store.replace(key, records)

    def enrich_profiles(self):
        # Unused squad members may not appear in season statistics.
        with self.store.engine.connect() as c:
            missing = c.execute(text("""SELECT DISTINCT s.external_player_id
                FROM t90_competition_datasets s WHERE s.league_id=:league AND s.season=:season
                AND s.kind='squad_player' AND NOT EXISTS(
                  SELECT 1 FROM t90_competition_datasets p WHERE p.league_id=s.league_id
                  AND p.season=s.season AND p.kind='player_profile'
                  AND p.external_player_id=s.external_player_id)
                ORDER BY s.external_player_id"""), self.store.scope).scalars().all()
        for pid in missing:
            self.stage("profile:"+str(pid), lambda pid=pid: self.profile(pid))

    def profile(self, pid):
        data, key = self.fetch("players/profiles", {"player": pid})
        if len(data) != 1 or data[0].get("player", {}).get("id") != pid:
            self.store.incomplete(key)
            raise ValueError("Profilo calciatore assente o identità non coerente.")
        return self.store.replace(key, [self.store.record("player_profile", pid,
            data[0]["player"], player=pid, temporal="current_snapshot")])

    def team_statistics(self, params, team):
        data, key = self.fetch("teams/statistics", {**params, "team": team}, object_response=True)
        if not data or data.get("team", {}).get("id") != team or data.get("league", {}).get("id") != self.spec["id"] or data.get("league", {}).get("season") != self.year:
            raise ValueError("Statistiche squadra non disponibili o non coerenti.")
        return self.store.replace(key, [self.store.record("team_season", team, data, team=team)])

    def standings(self, params):
        data, key = self.fetch("standings", params)
        records = []
        for item in data:
            if item.get("league", {}).get("id") != self.spec["id"]:
                raise ValueError("Classifica di un altro campionato.")
            for index, group in enumerate(item["league"].get("standings") or []):
                for row in group:
                    tid = row["team"]["id"]
                    records.append(self.store.record("standing", str(index)+":"+str(tid), row, team=tid))
        if not records:
            raise ValueError("Classifica non disponibile; dati precedenti conservati.")
        return self.store.replace(key, records)

    def injuries(self, params):
        data, key = self.fetch("injuries", params)
        records = []
        for row in data:
            self.validate_fixture(row)
            pid, tid = row["player"]["id"], row["team"]["id"]
            fid = (row.get("fixture") or {}).get("id")
            identity = self.store.request_key("injuries", row)
            records.append(self.store.record("injury", identity, row, player=pid, team=tid, fixture=fid))
        return self.store.replace(key, records)

    def leaders(self, params, name):
        data, key = self.fetch("players/"+name, params)
        records = []
        for row in data:
            pid = row["player"]["id"]
            for stats in row.get("statistics") or []:
                league = stats.get("league") or {}
                if league.get("id") == self.spec["id"] and league.get("season") == self.year:
                    tid = stats["team"]["id"]
                    records.append(self.store.record(name, str(pid)+":"+str(tid),
                        {"player": row["player"], "statistics": stats}, player=pid, team=tid))
        return self.store.replace(key, records)
