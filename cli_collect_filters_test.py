from unittest.mock import patch

from typer.testing import CliRunner

from app.cli.main import app


runner = CliRunner()


with patch("app.cli.collect.CollectService") as service_class:
    service_class.return_value.collect_team.return_value = {
        "team": "Napoli",
        "inserted": 0,
        "updated": 0,
        "players_processed": 1,
        "matches_collected": 2,
        "player_errors": [],
    }

    result = runner.invoke(
        app,
        [
            "collect",
            "Napoli",
            "--season",
            "2026-2027",
            "--friendlies-only",
            "--from-date",
            "2026-07-01",
            "--to-date",
            "2026-08-31",
            "--player",
            "Politano",
            "--retries",
            "3",
            "--delay",
            "0",
        ],
    )

    assert result.exit_code == 0, result.output
    service_class.return_value.collect_team.assert_called_once_with(
        "Napoli",
        collect_player_matches=True,
        season="2026-2027",
        friendlies_only=True,
        official_only=False,
        competition_scope="club",
        from_date="2026-07-01",
        to_date="2026-08-31",
        player_limit=None,
        player_name="Politano",
        collect_injuries=False,
        incremental=False,
        retries=3,
        delay=0.0,
    )


invalid_date = runner.invoke(
    app,
    [
        "collect",
        "Napoli",
        "--from-date",
        "01-07-2026",
    ],
)

assert invalid_date.exit_code != 0
assert "YYYY-MM-DD" in invalid_date.output
