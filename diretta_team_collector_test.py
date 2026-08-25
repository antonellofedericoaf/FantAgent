from app.collectors.diretta.collector import (
    DirettaCollector,
)


HTML = """
<div class="lineupTable">
  <div class="lineupTable__title">Portieri</div>
  <a class="lineupTable__cell--name"
     href="/giocatore/test-portiere/abc123/">
    Portiere Test
  </a>
</div>
"""


class Response:
    text = HTML

    def raise_for_status(self):
        pass


class Session:
    def __init__(self):
        self.headers = {}
        self.calls = 0

    def get(self, url, timeout):
        self.calls += 1
        assert timeout == (10, 30)
        return Response()


class Browser:
    def start(self):
        raise AssertionError(
            "Browser avviato nonostante risposta HTTP valida"
        )


session = Session()
collector = DirettaCollector(
    session=session,
    browser=Browser(),
)
collector.team_resolver.register_team(
    "diretta",
    "Como",
    "https://example.test/squadra/como/id/",
)
result = collector.collect("Como")

assert session.calls == 1
assert result["transport"] == "http"
assert result["players_count"] == 1
assert result["players"][0].name == "Portiere Test"

print("[OK] Diretta team HTTP collector")
