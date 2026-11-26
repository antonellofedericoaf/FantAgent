import json
from datetime import datetime
from pathlib import Path
import time

from app.services.diretta_lineup_service import DirettaLineupService


SEASON = "2026-2027"
CHECK_INTERVAL_SECONDS = 15 * 60
FROM_DATE = datetime.fromisoformat("2026-08-08T00:00:00+02:00")
ROOT = Path(__file__).resolve().parents[2]
CHECKPOINT = (
    ROOT / "data" / "api_football_checkpoints"
    / "serie-a-2026-2027.json"
)
REPORT = ROOT / "data" / "reconciliation-2026-2027.json"
TEAMS = (
    "Atalanta", "Bologna", "Cagliari", "Como", "Fiorentina",
    "Frosinone", "Genoa", "Inter", "Juventus", "Lazio",
    "Lecce", "Milan", "Monza", "Napoli", "Parma", "Roma",
    "Sassuolo", "Torino", "Udinese", "Venezia",
)


def import_is_running():
    marker = f"app.web.update_all --season {SEASON}"
    for cmdline in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            command = cmdline.read_bytes().replace(b"\0", b" ").decode()
        except (OSError, UnicodeDecodeError):
            continue
        if marker in command:
            return True
    return False


def checkpoint_status():
    try:
        return json.loads(CHECKPOINT.read_text(encoding="utf-8")).get(
            "status"
        )
    except (OSError, ValueError):
        return None


def save_report(payload):
    REPORT.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )


def main():
    started_at = datetime.now().astimezone().isoformat()
    while import_is_running():
        time.sleep(CHECK_INTERVAL_SECONDS)

    status = checkpoint_status()
    if status != "completed":
        save_report({
            "status": "not_started",
            "reason": f"Checkpoint API-Football: {status or 'non disponibile'}",
            "monitor_started_at": started_at,
            "checked_at": datetime.now().astimezone().isoformat(),
        })
        return 1

    service = DirettaLineupService()
    results = {}
    for team in TEAMS:
        results[team] = service.reconcile_season(
            SEASON,
            from_date=FROM_DATE,
            team_name=team,
        )
    save_report({
        "status": "completed",
        "season": SEASON,
        "from_date": FROM_DATE.isoformat(),
        "monitor_started_at": started_at,
        "completed_at": datetime.now().astimezone().isoformat(),
        "teams": results,
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
