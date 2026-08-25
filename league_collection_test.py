from app.collectors.diretta.league_collector import (
    DirettaLeagueCollector,
)
from app.services.league_collect_service import (
    LeagueCollectService,
)
from app.collectors.fotmob.team_resolver import (
    FotmobTeamResolver,
)


html = """
<html>
  <a href="/squadra/sinner/tennis-id/">Jannik Sinner</a>
  <div class="ui-table">
    <div class="ui-table__row">
      <a href="/squadra/napoli/69Dxbc61/">Napoli</a>
    </div>
    <div class="ui-table__row">
      <a href="/squadra/inter/Iw7eKK25/">Inter</a>
    </div>
  </div>
</html>
"""

teams = DirettaLeagueCollector.parse(
    html,
    "https://www.diretta.it/serie-a/classifiche/",
)
assert [team.name for team in teams] == [
    "Inter",
    "Napoli",
]
assert teams[1].url.endswith(
    "/squadra/napoli/69Dxbc61/"
)

assert (
    LeagueCollectService._previous_season(
        "2026-2027"
    )
    == "2025-2026"
)
assert LeagueCollectService._coverage({
    "source_roster": 20,
    "missing_match_sample": ["A", "B"],
}) == 90.0
assert FotmobTeamResolver._locations(
    "<urlset><url><loc>https://example.test/a</loc>"
    "</url></urlset>"
) == ["https://example.test/a"]
assert "/8636/" in FotmobTeamResolver.KNOWN_TEAMS["inter"]
assert "/7943/" in FotmobTeamResolver.KNOWN_TEAMS["sassuolo"]


class RetryService(LeagueCollectService):
    def __init__(self):
        self.calls = 0

    def _collect_team(self, team_name, **options):
        self.calls += 1
        if self.calls < 3:
            raise TimeoutError("temporary")
        return {"team": team_name}


retry_service = RetryService()
result, attempts = retry_service._collect_team_with_retry(
    "Como",
    retries=2,
    delay=0,
)
assert result == {"team": "Como"}
assert attempts == 3

print("[OK] league collection")
