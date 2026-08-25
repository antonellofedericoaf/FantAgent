from datetime import datetime, timedelta
from pathlib import Path
import shutil


class LocalRetentionService:

    DEFAULT_DAYS = 4
    FILE_TARGETS = (
        ("data/web_jobs", "*.log"),
        (".", "profile_*.json"),
        (".", "graphql_*.json"),
        (".", "graphql_capture_*.json"),
        (".", "debug_*.html"),
        (".", "network.log"),
    )
    DIRECTORY_TARGETS = ("network_captures",)

    def cleanup(self, days=DEFAULT_DAYS, now=None):
        if days < 1:
            raise ValueError("La retention minima è di un giorno.")
        root = Path.cwd().resolve()
        cutoff = (now or datetime.now()) - timedelta(days=days)
        removed = []
        reclaimed = 0

        for relative, pattern in self.FILE_TARGETS:
            directory = self._safe(root, root / relative)
            if not directory.exists():
                continue
            for path in directory.glob(pattern):
                if not path.is_file() or not self._expired(path, cutoff):
                    continue
                size = path.stat().st_size
                path.unlink()
                removed.append(str(path.relative_to(root)))
                reclaimed += size

        for relative in self.DIRECTORY_TARGETS:
            directory = self._safe(root, root / relative)
            if not directory.exists():
                continue
            for path in directory.iterdir():
                if not path.is_dir() or not self._expired(path, cutoff):
                    continue
                size = sum(
                    item.stat().st_size
                    for item in path.rglob("*")
                    if item.is_file()
                )
                shutil.rmtree(path)
                removed.append(str(path.relative_to(root)))
                reclaimed += size

        return {
            "retention_days": days,
            "cutoff": cutoff.isoformat(timespec="seconds"),
            "removed": removed,
            "removed_count": len(removed),
            "reclaimed_bytes": reclaimed,
        }

    @staticmethod
    def _expired(path, cutoff):
        return datetime.fromtimestamp(
            path.stat().st_mtime
        ) < cutoff

    @staticmethod
    def _safe(root, target):
        resolved = target.resolve()
        if resolved != root and root not in resolved.parents:
            raise ValueError(
                f"Percorso retention non sicuro: {target}"
            )
        return resolved
