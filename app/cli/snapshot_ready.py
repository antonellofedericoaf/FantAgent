from typing import Optional
import json

import typer
from rich.console import Console
from rich.table import Table

from app.services.prediction_snapshot_service import (
    PredictionSnapshotService,
)


console = Console()


def snapshot_ready(
    team: Optional[str] = typer.Option(None, "--team"),
    season: Optional[str] = typer.Option(None, "--season"),
    within_hours: int = typer.Option(
        72,
        "--within-hours",
        min=1,
        help="Orizzonte delle partite da preparare.",
    ),
    apply: bool = typer.Option(
        False,
        "--apply",
        help="Genera e salva gli snapshot mancanti.",
    ),
    json_output: bool = typer.Option(False, "--json"),
):
    """Genera snapshot per le prossime partite."""

    service = PredictionSnapshotService()
    rows = (
        service.generate_ready(
            team_name=team,
            season=season,
            within_hours=within_hours,
        )
        if apply
        else service.ready(
            team_name=team,
            season=season,
            within_hours=within_hours,
        )
    )
    result = {
        "mode": "apply" if apply else "preview",
        "rows": rows,
        "ready": sum(
            row["status"] == "ready" for row in rows
        ),
        "created": sum(
            row["status"] == "created" for row in rows
        ),
        "existing": sum(
            row["status"] == "already_exists"
            for row in rows
        ),
        "failed": sum(
            row["status"] == "failed" for row in rows
        ),
    }
    if json_output:
        console.print_json(
            json.dumps(result, ensure_ascii=False)
        )
        return

    table = Table(
        title=(
            "Snapshot generati"
            if apply
            else "Snapshot pre-partita pronti"
        )
    )
    for label in (
        "Squadra",
        "Partita",
        "Calcio d'inizio",
        "Modello",
        "Stato",
    ):
        table.add_column(label)
    for row in rows:
        table.add_row(
            row["team"],
            row["match"],
            row["kickoff_at"],
            row["model_version"],
            row["status"],
        )
    console.print(table)
    console.print(
        f'Pronti: {result["ready"]} · '
        f'Creati: {result["created"]} · '
        f'Esistenti: {result["existing"]} · '
        f'Falliti: {result["failed"]}'
    )
