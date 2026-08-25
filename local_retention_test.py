from datetime import datetime, timedelta
from pathlib import Path
import os
import tempfile

from app.services.local_retention_service import (
    LocalRetentionService,
)


with tempfile.TemporaryDirectory(
    dir="data",
) as temporary:
    root = Path(temporary)
    old = root / "old.log"
    recent = root / "recent.log"
    old.write_text("old", encoding="utf-8")
    recent.write_text("recent", encoding="utf-8")
    timestamp = (
        datetime.now() - timedelta(days=5)
    ).timestamp()
    os.utime(old, (timestamp, timestamp))

    service = LocalRetentionService()
    original = service.FILE_TARGETS
    service.FILE_TARGETS = (
        (str(root.relative_to(Path.cwd())), "*.log"),
    )
    service.DIRECTORY_TARGETS = ()
    result = service.cleanup(days=4)
    service.FILE_TARGETS = original

    assert not old.exists()
    assert recent.exists()
    assert result["removed_count"] == 1

print("[OK] local retention")
