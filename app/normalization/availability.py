import unicodedata


STATUS_ACTIVE = "active"
STATUS_INJURED = "injured"
STATUS_SUSPENDED = "suspended"
STATUS_NOT_CALLED = "not_called"
STATUS_UNUSED_BENCH = "unused_bench"
STATUS_UNKNOWN = "unknown"


def normalize_absence_status(value):
    """Normalize Diretta labels without leaking source wording upstream."""

    if not value:
        return None

    normalized = _normalize_text(value)

    if any(
        token in normalized
        for token in ("infortun", "injur", "malatt")
    ):
        return STATUS_INJURED
    if any(
        token in normalized
        for token in ("squalificat", "sospes", "suspend")
    ):
        return STATUS_SUSPENDED
    if any(
        token in normalized
        for token in ("non convocat", "not called")
    ):
        return STATUS_NOT_CALLED
    if any(
        token in normalized
        for token in ("panchina", "bench")
    ):
        return STATUS_UNUSED_BENCH

    return STATUS_UNKNOWN


def availability_status(row):
    if row["played"]:
        return STATUS_ACTIVE

    normalized = normalize_absence_status(
        row.get("absence_status")
    )
    if normalized:
        return normalized
    if row.get("on_bench"):
        return STATUS_UNUSED_BENCH
    return STATUS_ACTIVE


def _normalize_text(value):
    value = unicodedata.normalize(
        "NFKD",
        str(value).casefold().strip(),
    )
    return "".join(
        character
        for character in value
        if not unicodedata.combining(character)
    )
