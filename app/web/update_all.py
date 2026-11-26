import argparse
from pathlib import Path
import subprocess
import sys

from app.services.local_retention_service import (
    LocalRetentionService,
)


SOURCE_TIMEOUT_SECONDS = 4 * 60 * 60


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--season", required=True)
    args = parser.parse_args()
    from app.collectors.api_football.client import ApiFootballClient
    ApiFootballClient().require_configured()
    retention = LocalRetentionService().cleanup()
    print(
        "Retention locale: "
        f"{retention['removed_count']} elementi rimossi, "
        f"{retention['reclaimed_bytes']} byte liberati.",
        flush=True,
    )
    commands = (
        (
            "API-Football",
            [
                sys.executable,
                "import_api_football_full.py",
                "--incremental",
                "--season",
                args.season,
            ],
        ),
        (
            "API-Football: coppe e amichevoli",
            [sys.executable,"import_api_football_full.py","--incremental","--all-competitions","--season",args.season],
        ),
    )
    for label, command in commands:
        print(f"\n=== Aggiornamento {label} ===", flush=True)
        try:
            result = subprocess.run(
                command, cwd=Path.cwd(), check=False, timeout=SOURCE_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            print(f"{label} interrotto: superato il limite di 4 ore.", flush=True)
            return 124
        if result.returncode != 0:
            print(
                f"{label} terminato con errore "
                f"({result.returncode}).",
                flush=True,
            )
            return result.returncode
    print("\n=== Aggiornamento completo terminato ===", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
