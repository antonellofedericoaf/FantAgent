from app.normalization.season import (
    football_season_date_range,
)


assert football_season_date_range("2025/2026") == (
    "2025-07-01",
    "2026-06-30",
)

try:
    football_season_date_range("2026-2028")
except ValueError:
    pass
else:
    raise AssertionError("Stagione non valida accettata")

print("[OK] injury retention")
