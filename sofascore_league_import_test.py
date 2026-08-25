from datetime import datetime

from app.collectors.sofascore.team_resolver import (
    SofascoreTeamResolver,
)
from app.services.sofascore_league_import_service import (
    SofascoreLeagueImportService,
)


def event(event_id, kickoff, status="finished"):
    return {
        "id": event_id,
        "customId": f"custom-{event_id}",
        "startTimestamp": int(kickoff.timestamp()),
        "status": {"type": status},
        "homeTeam": {"slug": "home"},
        "awayTeam": {"slug": "away"},
    }


resolver = SofascoreTeamResolver()
teams = resolver.league("Serie A")
assert len(teams) == 20
assert next(team for team in teams if team.name == "Milan").team_id == 2692
assert next(team for team in teams if team.name == "Venezia").team_id == 2688

events = [
    event(1, datetime(2026, 7, 10)),
    event(2, datetime(2026, 7, 20)),
    event(3, datetime(2026, 7, 25), "scheduled"),
]
selected = SofascoreLeagueImportService._select_events(
    events=events,
    season="2026-2027",
    since_date=datetime(2026, 7, 15).date(),
    known_ids={"2"},
    full=False,
)
assert selected == []

selected_full = SofascoreLeagueImportService._select_events(
    events=events,
    season="2026-2027",
    since_date=datetime(2026, 7, 15).date(),
    known_ids={"2"},
    full=True,
)
assert [row["id"] for row in selected_full] == [2]
assert (
    SofascoreLeagueImportService._parse_since("2026-07-20")
    == datetime(2026, 7, 20).date()
)
assert SofascoreLeagueImportService._event_url(events[0]).endswith(
    '/home-away/custom-1#id:1'
)

print("[OK] SofaScore league delta")
