from datetime import datetime

from app.services.prediction_snapshot_service import (
    PredictionSnapshotService,
)


parse = PredictionSnapshotService._kickoff

assert parse("2026-08-02T18:30:00") == datetime(
    2026, 8, 2, 18, 30
)
assert parse("2026-08-02T18:30:00Z") == datetime(
    2026, 8, 2, 18, 30
)
assert parse("2026-08-02T20:30:00+02:00") == datetime(
    2026, 8, 2, 18, 30
)
assert parse("non-disponibile") is None
assert parse(None) is None


class Team:
    def __init__(self, name):
        self.name = name


teams = [Team("Napoli"), Team("Inter")]
resolve = PredictionSnapshotService._resolve_team
assert resolve("Napoli (Ita)", teams).name == "Napoli"
assert resolve("Inter", teams).name == "Inter"
assert resolve("Sconosciuta (Ita)", teams) is None

print("[OK] prediction snapshots")
