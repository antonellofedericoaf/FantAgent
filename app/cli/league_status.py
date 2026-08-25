from typing import Optional
import json

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from app.services.league_status_service import (
    LeagueStatusService,
)


console = Console()


def league_status(
    league: str,
    season: Optional[str] = typer.Option(
        None,
        "--season",
    ),
    team: Optional[str] = typer.Option(
        None,
        "--team",
    ),
    errors_only: bool = typer.Option(
        False,
        "--errors-only",
    ),
    incomplete_only: bool = typer.Option(
        False,
        "--incomplete-only",
    ),
    checkpoint_only: bool = typer.Option(
        False,
        "--checkpoint-only",
        help="Mostra soltanto il run collect-league.",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
    ),
):
    """Mostra lo stato dell'importazione di un campionato."""

    try:
        result = LeagueStatusService().find(
            league_name=league,
            season=season,
            team_name=team,
            errors_only=errors_only,
            incomplete_only=incomplete_only,
            checkpoint_only=checkpoint_only,
        )
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc

    if json_output:
        console.print_json(
            json.dumps(
                result,
                ensure_ascii=False,
                default=str,
            )
        )
        return

    console.print(Panel(
        (
            f'{result["league"]} · '
            f'{result["season"] or "tutte le stagioni"}\n'
            f'Stato: {result["run_status"] or "running"} · '
            f'Aggiornato: {result["updated_at"] or "-"}'
        ),
        title="Importazione campionato",
    ))

    table = Table()
    for label in (
        "Squadra",
        "Stato",
        "Rosa",
        "Run P/M",
        "Stagione P/M/C",
        "Prec. P/M/C",
        "Infortuni",
        "Tattici",
        "Errori",
    ):
        table.add_column(
            label,
            justify=(
                "left"
                if label in {
                    "Squadra",
                    "Stato",
                }
                else "right"
            ),
        )

    for row in result["teams"]:
        errors = (
            row["player_errors"]
            + int(bool(row["tactical_error"]))
            + int(bool(row["error"]))
        )
        table.add_row(
            row["team"],
            row["status"],
            _value(row["active_players"]),
            _pair(
                row["players_succeeded"],
                row["matches_collected"],
            ),
            _coverage_pair(
                row["season_profiles"],
                row["season_matches"],
                row["season_coverage"],
            ),
            _coverage_pair(
                row["previous_season_profiles"],
                row["previous_season_matches"],
                row["previous_season_coverage"],
            ),
            _value(row["injuries_collected"]),
            _value(row["tactical_matched"]),
            str(errors),
        )
    console.print(table)

    counts = result["counts"]
    console.print(
        "[green]Completate: "
        f'{counts["completed"]}[/green] · '
        "[yellow]Parziali: "
        f'{counts["partial"]}[/yellow] · '
        "[red]Fallite: "
        f'{counts["failed"]}[/red] · '
        "[cyan]In corso: "
        f'{counts["running"]}[/cyan] · '
        "Preesistenti: "
        f'{counts["imported_before_checkpoint"]} · '
        "Non importate: "
        f'{counts["not_imported"]}'
    )

    error_rows = [
        row
        for row in result["teams"]
        if LeagueStatusService._has_errors(row)
    ]
    for row in error_rows:
        details = []
        if row["player_errors"]:
            details.append(
                f'{row["player_errors"]} profili falliti'
            )
        if row["tactical_error"]:
            details.append(
                "FotMob: " + row["tactical_error"]
            )
        if row["error"]:
            details.append(row["error"])
        console.print(
            f'[red]{row["team"]}:[/red] '
            + "; ".join(details)
        )


def _value(value):
    return "-" if value is None else str(value)


def _pair(profiles, matches):
    return f"{_value(profiles)}/{_value(matches)}"


def _coverage_pair(profiles, matches, coverage):
    if profiles is None and matches is None:
        return "-"
    percentage = (
        "-" if coverage is None else f"{coverage}%"
    )
    return (
        f"{_value(profiles)}/{_value(matches)}/"
        f"{percentage}"
    )
