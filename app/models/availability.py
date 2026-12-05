ALLOWED_AVAILABILITY_STATUSES = (
    "suspended",
    "not_called",
    "international_duty",
    "personal",
    "doubtful",
)

UNAVAILABLE_STATUSES = {
    "injured",
    "suspended",
    "not_called",
    "international_duty",
    "personal",
}

STATUS_PRIORITY = {
    "injured": 45,
    "suspended": 50,
    "not_called": 40,
    "international_duty": 30,
    "personal": 20,
    "doubtful": 10,
    "active": 0,
}


def normalize_availability_status(value):
    normalized = (value or "").strip().casefold()
    if normalized not in ALLOWED_AVAILABILITY_STATUSES:
        allowed = ", ".join(ALLOWED_AVAILABILITY_STATUSES)
        raise ValueError(
            f"Stato disponibilità non valido: {value}. "
            f"Valori ammessi: {allowed}"
        )
    return normalized


def select_status(events):
    if not events:
        return {
            "status": "active",
            "reason": None,
            "source": None,
        }
    return max(
        events,
        key=lambda row: STATUS_PRIORITY.get(
            row["status"],
            0,
        ),
    )
