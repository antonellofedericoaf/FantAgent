from typing import Optional
import json

import typer
from rich.console import Console
from rich.table import Table

from app.services.data_quality_service import (
    DataQualityService,
)


console = Console()


def audit(
    team: str,
    season: Optional[str] = typer.Option(None, "--season"),
    json_output: bool = typer.Option(
        False,
        "--json",
    ),
):
    """Controlla qualità e copertura dei dati."""

    result = DataQualityService().audit(team, season)
    if json_output:
        console.print_json(
            json.dumps(
                result,
                ensure_ascii=False,
                default=str,
            )
        )
        return
    table = Table(title=f"Data quality — {team}")
    table.add_column("Controllo")
    table.add_column("Valore")
    table.add_row(
        "Record totali",
        str(result["total_records"]),
    )
    table.add_row(
        "Rosa Diretta attiva",
        str(result["source_roster"]),
    )
    table.add_row(
        "Record legacy",
        str(len(result["legacy_records"])),
    )
    table.add_row(
        "Possibili gruppi duplicati",
        str(len(result["possible_duplicate_groups"])),
    )
    table.add_row(
        "Infortuni non sincronizzati",
        str(len(result["missing_injury_sync"])),
    )
    table.add_row(
        "Identità esterne mancanti",
        str(len(result["missing_external_identity"])),
    )
    table.add_row(
        "Senza campione partite",
        str(len(result["missing_match_sample"])),
    )
    console.print(table)

    _list("Record legacy", result["legacy_records"])
    _list(
        "Possibili duplicati",
        [
            " ↔ ".join(group)
            for group in result["possible_duplicate_groups"]
        ],
    )
    _list(
        "Senza campione nel periodo",
        result["missing_match_sample"],
    )


def _list(title, values):
    if not values:
        return
    console.print(f"[yellow]{title}:[/yellow]")
    for value in values:
        console.print(f"  • {value}")
