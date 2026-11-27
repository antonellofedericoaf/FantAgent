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
        counts, picked = {}, []
        for row in recent:
            ids = {row["teams"][side]["id"] for side in ("home", "away")} & selected
            if ids and all(counts.get(team, 0) < self.event_limit for team in ids):
                picked.append(row["fixture"]["id"])
                for team in ids:
                    counts[team] = counts.get(team, 0) + 1
        self.player_ids, self.recent_fixture_ids = set(), set(picked)
        for index in range(0, len(picked), 20):
            ids = picked[index:index + 20]
            self.stage(season, "recent_matches", lambda ids=ids: self.fixture_details(
                season, ids, validate_fixture=lambda r: r["fixture"]["id"] in self.recent_fixture_ids
                and r["league"]["season"] == year))
        self.stage(season, "standings", lambda: self.standings(season, params))
        self.stage(season, "injuries", lambda: self.simple(season, "injury", "injuries", params, "league"))
        current_year = now.year - int(now.month < 7)
        for row in teams if year == current_year else []:
            team = row["team"]["id"]
            for kind, endpoint, temporal in (("squad", "players/squads", "current_snapshot"), ("transfers", "transfers", "career")):
                self.stage(season, kind + ":" + str(team), lambda kind=kind, endpoint=endpoint, temporal=temporal, team=team:
                           self.simple(season, kind, endpoint, {"team": team}, team, team=team, temporal=temporal))
        self.emit(season=season, section="recent_refresh", status="complete", matches=len(picked), days=self.days)
