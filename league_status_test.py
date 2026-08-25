import json
from pathlib import Path
from tempfile import TemporaryDirectory

from app.services.league_collect_service import (
    LeagueCollectService,
)
from app.services.league_status_service import (
    LeagueStatusService,
)


with TemporaryDirectory() as temporary:
    original = LeagueCollectService.CHECKPOINT_DIR
    LeagueCollectService.CHECKPOINT_DIR = Path(temporary)
    try:
        path = LeagueCollectService._checkpoint_path(
            "Serie A",
            "2026-2027",
        )
        path.write_text(json.dumps({
            "league": "Serie A",
            "season": "2026-2027",
            "status": "running",
            "updated_at": "2026-07-29T12:00:00",
            "teams": {
                "Atalanta": {
                    "status": "completed",
                    "active_players": 35,
                    "players_succeeded": 35,
                    "matches_collected": 400,
                    "data_coverage": 100.0,
                },
                "Bologna": {
                    "status": "partial",
                    "player_errors": 2,
                },
            },
        }), encoding="utf-8")

        result = LeagueStatusService().find(
            "Serie A",
            "2026-2027",
            league_teams=[
                "Atalanta",
                "Bologna",
                "Napoli",
                "Juventus",
            ],
            database_rows={
                "Napoli": {
                    "active_players": 34,
                    "players_succeeded": 34,
                    "matches_collected": 68,
                    "injuries_collected": 20,
                    "tactical_matched": 30,
                    "data_coverage": 100.0,
                },
            },
        )
        assert len(result["teams"]) == 4
        assert result["counts"]["completed"] == 1
        assert result["counts"]["partial"] == 1
        assert (
            result["counts"][
                "imported_before_checkpoint"
            ]
            == 1
        )
        assert result["counts"]["not_imported"] == 1
        napoli = next(
            row
            for row in result["teams"]
            if row["team"] == "Napoli"
        )
        assert (
            napoli["status"]
            == "imported_before_checkpoint"
        )
        assert napoli["source"] == "database"
        assert napoli["season_profiles"] == 34
        atalanta = next(
            row
            for row in result["teams"]
            if row["team"] == "Atalanta"
        )
        assert atalanta["players_succeeded"] == 35
        assert atalanta["matches_collected"] == 400

        incomplete = LeagueStatusService().find(
            "Serie A",
            "2026-2027",
            incomplete_only=True,
            league_teams=[
                "Atalanta",
                "Bologna",
                "Napoli",
                "Juventus",
            ],
            database_rows={
                "Napoli": {
                    "active_players": 34,
                },
            },
        )
        assert [
            row["team"]
            for row in incomplete["teams"]
        ] == ["Bologna", "Juventus"]
    finally:
        LeagueCollectService.CHECKPOINT_DIR = original

print("[OK] league status")
