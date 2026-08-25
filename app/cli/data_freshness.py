import json

import typer
from rich.console import Console
from rich.table import Table

from app.services.data_freshness_service import (
    DataFreshnessService,
)


console = Console()


def data_freshness(
    team: str,
    max_age_days: int = typer.Option(
        7,
        "--max-age-days",
        min=1,
    ),
    json_output: bool = typer.Option(False, "--json"),
):
    """Verifica se rosa e infortuni sono aggiornati."""

    result = DataFreshnessService().check(
        [team],
        max_age_days=max_age_days,
    )
    if json_output:
        console.print_json(json.dumps(
            result,
            ensure_ascii=False,
            default=str,
        ))
        return

    table = Table(title="Freschezza dati")
    for column in (
        "Squadra",
        "Stato",
        "Rosa",
        "Età rosa",
        "Infortuni",
        "Età infortuni",
        "Problemi",
    ):
        table.add_column(column)
    for row in result["teams"]:
        table.add_row(
            row["team"],
            row["status"],
            str(row["roster_players"]),
            _days(row["roster_age_days"]),
            f'{row["injuries_checked"]}/'
            f'{row["roster_players"]} '
            f'({row["injury_coverage"]}%)',
            _days(row["injury_age_days"]),
            "; ".join(
                row["blocking_reasons"] + row["warnings"]
            ) or "-",
        )
    console.print(table)


def _days(value):
    return "-" if value is None else f"{value}g"
