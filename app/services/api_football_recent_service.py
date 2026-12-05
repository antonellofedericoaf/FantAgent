"""Bounded refresh of recent games, calendars, squads and injuries."""
from datetime import datetime, timedelta, timezone
from app.collectors.api_football.collector import ApiFootballCollector
from app.collectors.api_football.team_resolver import ApiFootballTeamResolver
from app.services.api_football_bulk_service import ApiFootballBulkService, BulkSectionError


class ApiFootballRecentService(ApiFootballBulkService):
    def __init__(self, *, days=7, event_limit=3, team_limit=None, include_cups=True, **kwargs):
        super().__init__(incremental=True, **kwargs)
        self.days, self.event_limit = days, event_limit
        self.team_limit, self.include_cups = team_limit, include_cups
        self.importer.enrich_new_profiles = False

    def cache_expired(self, endpoint, parameters, cached):
        # An explicit refresh updates all mutable summaries together.
        mutable = {"teams","standings","players","teams/statistics","injuries",
                   "players/squads","transfers","coachs","predictions"}
        if endpoint in mutable or endpoint.startswith("players/top"):
            return True
        if endpoint=="fixtures" and not ("id" in parameters or "ids" in parameters):
            return True
        if endpoint=="fixtures" and ("id" in parameters or "ids" in parameters):
            ids = str(parameters.get("ids") or parameters.get("id") or "").split("-")
            if any(value.isdigit() and int(value) in self.recent_fixture_ids for value in ids):
                return True
        if endpoint=="fixtures/statistics" and int(parameters.get("fixture",0)) in self.recent_fixture_ids:
            return True
        return super().cache_expired(endpoint,parameters,cached)

    def season(self, season):
        year = ApiFootballTeamResolver.season_year(season)
        params = {"league": 135, "season": year}
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(days=self.days)
        teams, key = self.fetch("teams", params)
        if not teams:
            raise BulkSectionError("Squadre della stagione non disponibili.")
        self.store.put([self.store.record(season, "team", r["team"]["id"], r, key, team=r["team"]["id"]) for r in teams])
        teams = teams[:self.team_limit] if self.team_limit else teams
        selected = {r["team"]["id"] for r in teams}
        fixtures, key = self.fetch("fixtures", params)
        if not fixtures:
            raise BulkSectionError("Calendario della stagione non disponibile.")
        catalog = {r["fixture"]["id"]: r for r in fixtures}
        keys = {r["fixture"]["id"]: key for r in fixtures}
        if self.include_cups:
            for team in teams:
                rows, team_key = self.fetch("fixtures", {"team": team["team"]["id"], "season": year})
                for row in rows:
                    day = datetime.fromisoformat(row["fixture"]["date"].replace("Z", "+00:00"))
                    if cutoff <= day <= now + timedelta(days=10):
                        catalog[row["fixture"]["id"]] = row
                        keys[row["fixture"]["id"]] = team_key
        catalog = [r for r in catalog.values() if any(r["teams"][side]["id"] in selected for side in ("home", "away"))]
        self.store.put([self.store.record(season, "fixture", r["fixture"]["id"], r, keys[r["fixture"]["id"]],
                                        fixture=r["fixture"]["id"], league=r["league"]["id"]) for r in catalog])
        for row in catalog:
            self.importer.store_fixture(ApiFootballCollector.event(row))
        recent = [r for r in catalog if r["fixture"]["status"]["short"] in {"FT", "AET", "PEN"}
                  and cutoff <= datetime.fromisoformat(r["fixture"]["date"].replace("Z", "+00:00")) <= now]
        recent.sort(key=lambda r: r["fixture"]["timestamp"], reverse=True)
        self.player_ids = set()
        self.stage(season,"players",lambda:self.players(season,params))
        self.stage(season,"standings",lambda:self.standings(season,params))
        for kind in ("topscorers","topassists","topyellowcards","topredcards"):
            self.stage(season,kind,lambda kind=kind:self.simple(season,kind,"players/"+kind,params,"league"))
        counts, picked = {}, []
        for row in recent:
            ids = {row["teams"][side]["id"] for side in ("home", "away")} & selected
            if ids and all(counts.get(team, 0) < self.event_limit for team in ids):
                picked.append(row["fixture"]["id"])
                for team in ids:
                    counts[team] = counts.get(team, 0) + 1
        self.recent_fixture_ids = set(picked)
        for index in range(0, len(picked), 20):
            ids = picked[index:index + 20]
            self.stage(season, "recent_matches", lambda ids=ids: self.fixture_details(
                season, ids, validate_fixture=lambda r: r["fixture"]["id"] in self.recent_fixture_ids
                and r["league"]["season"] == year))
        self.stage(season, "injuries", lambda: self.simple(season, "injury", "injuries", params, "league"))
        for fixture in picked:
            self.stage(season,"half_statistics:"+str(fixture),lambda fixture=fixture:
                       self.simple(season,"fixture_period_statistics","fixtures/statistics",
                                   {"fixture":fixture,"half":"true"},fixture,fixture=fixture))
        for row in teams:
            team = row["team"]["id"]
            self.stage(season,"team_statistics:"+str(team),lambda team=team:
                       self.simple(season,"team_season","teams/statistics",
                                   {**params,"team":team},team,team=team,object_response=True))
        current_year = now.year - int(now.month < 7)
        for row in teams if year == current_year else []:
            team = row["team"]["id"]
            for kind, endpoint, temporal in (("squad", "players/squads", "current_snapshot"), ("transfers", "transfers", "career"), ("coach", "coachs", "current_snapshot")):
                self.stage(season, kind + ":" + str(team), lambda kind=kind, endpoint=endpoint, temporal=temporal, team=team:
                           self.simple(season, kind, endpoint, {"team": team}, team, team=team, temporal=temporal))
        if year==current_year and len(teams)==20:
            from app.services.serie_a_eligibility_service import SerieAEligibilityService
            self.stage(season,"serie_a_eligibility_rosters",lambda:SerieAEligibilityService.reconcile(season))
        for row in catalog:
            day = datetime.fromisoformat(row["fixture"]["date"].replace("Z","+00:00"))
            if row["fixture"]["status"]["short"] in {"NS","TBD"} and now<=day<=now+timedelta(days=10):
                fixture = row["fixture"]["id"]
                self.stage(season,"prediction:"+str(fixture),lambda fixture=fixture:
                           self.simple(season,"prediction","predictions",{"fixture":fixture},fixture,
                                       fixture=fixture,temporal="current_snapshot"))
        self.emit(season=season, section="recent_refresh", status="partial" if getattr(self,"errors",[]) else "complete", matches=len(picked), days=self.days)
