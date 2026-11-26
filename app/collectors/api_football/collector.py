"""Translate official API-Football responses into FantAgent's stored lineup shape."""
from datetime import datetime

from app.collectors.api_football.client import ApiFootballClient, ApiFootballError
from app.collectors.api_football.team_resolver import ApiFootballTeamResolver


class ApiFootballCollector:
    def __init__(self, client=None):
        self.client = client or ApiFootballClient()

    def discover_team_events(self, team_id, team_url=None, season=None):
        year = ApiFootballTeamResolver.season_year(season)
        return [self.event(row) for row in self.client.get("fixtures", team=int(team_id), season=year)]

    def collect_event(self, fixture_id):
        fixture_id = self.fixture_id(fixture_id)
        fixtures = self.client.get("fixtures", id=fixture_id)
        if len(fixtures) != 1:
            raise ApiFootballError("Partita API-Football non trovata.")
        return self.fixture_payload(fixtures[0])

    @classmethod
    def fixture_payload(cls, fixture):
        event = cls.event(fixture)
        # Both id and ids responses embed full fixture details.
        fixture_id = event["id"]
        lineups = cls.lineups(fixture.get("lineups") or [], fixture.get("players") or [], event)
        if event["status"]["type"] == "finished" and not lineups:
            raise ApiFootballError("Formazioni API-Football non ancora disponibili per questa partita.")
        return {"event": event, "lineups": lineups,
                "statistics": fixture.get("statistics") or [],
                "incidents": {"incidents": []}, "source_url": cls.fixture_url(fixture_id)}

    @staticmethod
    def fixture_id(value):
        value = str(value)
        if value.isdigit() and int(value) > 0:
            return int(value)
        from urllib.parse import urlparse, parse_qs
        url = urlparse(value)
        ids = parse_qs(url.query).get("id", [])
        if url.scheme == "https" and url.netloc == "v3.football.api-sports.io" and url.path == "/fixtures" and len(ids) == 1 and ids[0].isdigit():
            return int(ids[0])
        raise ValueError("Usa l'ID numerico della partita API-Football.")

    @staticmethod
    def fixture_url(fixture_id):
        return f"https://v3.football.api-sports.io/fixtures?id={int(fixture_id)}"

    @staticmethod
    def event(row):
        fixture = row["fixture"]
        status = fixture.get("status", {}).get("short")
        timestamp = fixture.get("timestamp")
        if timestamp is None:
            timestamp = int(datetime.fromisoformat(fixture["date"].replace("Z", "+00:00")).timestamp())
        return {"id": fixture["id"], "startTimestamp": timestamp,
                "status": {"type": "finished" if status in {"FT", "AET", "PEN"} else "scheduled"},
                "homeTeam": row["teams"]["home"], "awayTeam": row["teams"]["away"],
                "homeScore": {"current": (row.get("goals") or {}).get("home")},
                "awayScore": {"current": (row.get("goals") or {}).get("away")},
                "tournament": {"name": row["league"]["name"], "type": row["league"].get("type")},
                "raw_fixture": row}

    @classmethod
    def lineups(cls, rows, player_rows, event):
        statistics = {}
        for team in player_rows:
            for row in team.get("players") or []:
                stats = row.get("statistics") or []
                statistics[(team["team"]["id"], row["player"]["id"])] = stats[0] if stats else {}
        result = {}
        for row in rows:
            team_id = (row.get("team") or {}).get("id")
            side = next((s for s in ("home", "away") if event[f"{s}Team"].get("id") == team_id), None)
            if side is None:
                continue
            players = []
            starters = sorted(row.get("startXI") or [], key=lambda x: tuple(int(v) for v in (x.get("player", {}).get("grid") or "99:99").split(":")))
            for substitute, items in ((False, starters), (True, row.get("substitutes") or [])):
                for item in items:
                    player = item.get("player") or {}
                    raw = statistics.get((team_id, player.get("id")), {})
                    players.append({"player": player, "position": player.get("pos"),
                                    "substitute": substitute, "statistics": cls.player_stats(raw),
                                    "raw_api_football_statistics": raw})
            if players:
                result[side] = {"formation": row.get("formation"), "confirmed": True, "players": players}
        return result

    @staticmethod
    def player_stats(raw):
        def value(group, key):
            return (raw.get(group) or {}).get(key)
        def number(value):
            try:
                return float(value) if "." in str(value) else int(value)
            except (ValueError, TypeError):
                return None
        fields = {
            "minutesPlayed": value("games", "minutes"), "rating": number(value("games", "rating")),
            "goals": value("goals", "total"), "goalAssist": value("goals", "assists"),
            "saves": value("goals", "saves"), "totalPass": value("passes", "total"),
            "accuratePass": number(value("passes", "accuracy")), # Project convention: completed passes.
            "keyPass": value("passes", "key"), "totalShots": value("shots", "total"),
            "onTargetScoringAttempt": value("shots", "on"),
            "totalTackle": value("tackles", "total"), "interceptionWon": value("tackles", "interceptions"),
            "duelWon": value("duels", "won"), "duelsTotal": value("duels", "total"), "totalContest": value("dribbles", "attempts"),
            "wonContest": value("dribbles", "success"), "dribbledPast": value("dribbles", "past"),
            "fouls": value("fouls", "committed"), "wasFouled": value("fouls", "drawn"),
            "penaltyGoals": value("penalty", "scored"),
        }
        fields["api_football"] = raw
        return {key: v for key, v in fields.items() if v is not None} if raw else {}
