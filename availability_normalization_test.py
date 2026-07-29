from app.normalization.availability import (
    STATUS_ACTIVE,
    STATUS_INJURED,
    STATUS_NOT_CALLED,
    STATUS_SUSPENDED,
    STATUS_UNUSED_BENCH,
    availability_status,
    normalize_absence_status,
)


assert normalize_absence_status("infortunato") == STATUS_INJURED
assert normalize_absence_status("Injury") == STATUS_INJURED
assert normalize_absence_status("squalificato") == STATUS_SUSPENDED
assert normalize_absence_status("Non convocato") == STATUS_NOT_CALLED
assert normalize_absence_status("in panchina") == STATUS_UNUSED_BENCH

assert availability_status({
    "played": True,
    "absence_status": None,
    "on_bench": False,
}) == STATUS_ACTIVE
assert availability_status({
    "played": False,
    "absence_status": "Squalificato",
    "on_bench": False,
}) == STATUS_SUSPENDED
