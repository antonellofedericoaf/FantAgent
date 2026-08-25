from types import SimpleNamespace

from app.services.collect_service import CollectService


class FlakyCollector:
    def __init__(self, failures):
        self.failures = failures
        self.calls = 0
        self.starts = 0
        self.closes = 0

    def collect(self, player, **options):
        self.calls += 1
        if self.calls <= self.failures:
            raise RuntimeError("errore temporaneo")
        player.collected_with = options

    def start(self):
        self.starts += 1

    def close(self):
        self.closes += 1


player = SimpleNamespace()
collector = FlakyCollector(failures=2)

attempts = CollectService._collect_player_with_retry(
    collector,
    player,
    retries=2,
    season="2025-2026",
)

assert attempts == 3
assert collector.calls == 3
assert collector.closes == 2
assert collector.starts == 2
assert player.collected_with["season"] == "2025-2026"

collector = FlakyCollector(failures=3)

try:
    CollectService._collect_player_with_retry(
        collector,
        player,
        retries=1,
    )
except RuntimeError as error:
    assert str(error) == "errore temporaneo"
else:
    raise AssertionError("Il fallimento finale deve essere propagato")

assert collector.calls == 2
