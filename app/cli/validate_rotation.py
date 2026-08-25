from typing import Optional
import json

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from app.services.rotation_validation_service import (
    RotationValidationService,
)


console = Console()


def validate_rotation(
    team: str,
    season: Optional[str] = typer.Option(
        None,
        "--season",
    ),
    minimum_samples: int = typer.Option(
        10,
        "--min-samples",
        min=1,
    ),
    details: bool = typer.Option(
        False,
        "--details",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
    ),
):
    """Valida storicamente il rischio di rotazione."""

    try:
        result = RotationValidationService().validate(
            team_name=team,
            season=season,
            minimum_samples=minimum_samples,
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

    table = Table(title=f"Backtest rotazioni — {team}")
    for label in (
        "Rischio",
        "Osservazioni",
        "Rotazioni",
        "Tasso",
    ):
        table.add_column(label)
    for level, row in result["levels"].items():
        table.add_row(
            level,
            str(row["observations"]),
            str(row["rotations"]),
            (
                f'{row["rotation_rate"]}%'
                if row["rotation_rate"] is not None
                else "-"
            ),
        )
    console.print(table)
    console.print(Panel(
        (
            f'Conclusione: {result["conclusion"]}\n'
            f'Osservazioni totali: '
            f'{result["observations"]}'
        ),
        title="Esito validazione",
    ))

    if details:
        detail_table = Table(title="Osservazioni")
        for label in (
            "Data",
            "Giocatore",
            "Riposo",
            "Minuti 7g",
            "Rischio",
            "Ruotato",
        ):
            detail_table.add_column(label)
        for row in result["details"]:
            detail_table.add_row(
                row["date"],
                row["player"],
                str(row["rest_days"]),
                str(row["minutes_7"]),
                row["player_risk"],
                "Sì" if row["rotated"] else "No",
            )
        console.print(detail_table)
