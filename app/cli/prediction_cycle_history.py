import json

import typer
from rich.console import Console
from rich.table import Table

from app.services.prediction_cycle_runtime_service import (
    PredictionCycleRuntimeService,
)


console = Console()


def prediction_cycle_history(
    limit: int = typer.Option(20, "--limit", min=1),
    json_output: bool = typer.Option(False, "--json"),
):
    """Mostra lo storico dei cicli automatici."""

    rows = PredictionCycleRuntimeService().history(limit)
    if json_output:
        console.print_json(json.dumps(rows, ensure_ascii=False))
        return

    table = Table(title="Storico ciclo previsioni")
    for label in (
        "ID",
        "Stato",
        "Inizio",
        "Durata",
        "Squadra",
        "Stagione",
        "Errore",
    ):
        table.add_column(label)
    for row in rows:
        options = row.get("options") or {}
        table.add_row(
            row["execution_id"][:8],
            row["status"],
            row["started_at"],
            f'{row["duration_seconds"]}s',
            options.get("team_name") or "tutte",
            options.get("season") or "-",
            row.get("error") or "-",
        )
    console.print(table)
