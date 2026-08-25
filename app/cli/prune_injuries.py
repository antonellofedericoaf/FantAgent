from typing import Optional
import json

import typer
from rich.console import Console
from rich.table import Table

from app.services.injury_retention_service import (
    InjuryRetentionService,
)


console = Console()


def prune_injuries(
    season: str = typer.Option(..., "--season"),
    include_previous: bool = typer.Option(
        False,
        "--include-previous",
    ),
    team: Optional[str] = typer.Option(None, "--team"),
    apply: bool = typer.Option(False, "--apply"),
    json_output: bool = typer.Option(False, "--json"),
):
    """Rimuove infortuni fuori dalle stagioni mantenute."""

    try:
        result = InjuryRetentionService().prune(
            season=season,
            include_previous=include_previous,
            team_name=team,
            apply=apply,
        )
    except ValueError as error:
        raise typer.BadParameter(str(error)) from error

    if json_output:
        console.print_json(
            json.dumps(result, ensure_ascii=False)
        )
        return

    table = Table(title="Retention storico infortuni")
    table.add_column("Squadra")
    table.add_column("Eventi fuori periodo")
    for row in result["teams"]:
        table.add_row(row["team"], str(row["events"]))
    console.print(table)
    count = (
        result["removed"]
        if apply
        else result["would_remove"]
    )
    console.print(
        f'Periodo mantenuto: {result["from_date"]} → '
        f'{result["to_date"]} · '
        f'{"Rimossi" if apply else "Da rimuovere"}: {count}'
    )
