from app.models.availability import (
    normalize_availability_status,
    select_status,
)


assert normalize_availability_status(
    " Suspended "
) == "suspended"

try:
    normalize_availability_status("vacation")
except ValueError:
    pass
else:
    raise AssertionError("Stato non valido accettato")

selected = select_status([
    {
        "status": "doubtful",
        "reason": "test",
        "source": "manual",
    },
    {
        "status": "suspended",
        "reason": "cards",
        "source": "league",
    },
])
assert selected["status"] == "suspended"
assert selected["source"] == "league"

print("[OK] availability events")
