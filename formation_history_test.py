from app.database.models import Match
from app.services.formation_history_service import (
    FormationHistoryService,
)


assert FormationHistoryService._date(
    Match(date="29.07.26")
).isoformat() == "2026-07-29"
assert FormationHistoryService._date(
    Match(date="non-valida")
) is None

print("[OK] formation history")
