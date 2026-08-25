from datetime import datetime, timedelta

from app.services.data_freshness_service import (
    DataFreshnessService,
)


now = datetime(2026, 7, 29, 12, 0)
assert DataFreshnessService._age_days(now, now) == 0
assert DataFreshnessService._age_days(
    now - timedelta(days=8),
    now,
) == 8
assert DataFreshnessService._age_days(None, now) is None

print("[OK] data freshness")
