from typing import Optional
import json

import typer
from rich.console import Console
from rich.table import Table

from app.services.prediction_evaluation_service import (
    PredictionEvaluationService,
)


console = Console()


def evaluate_ready(
    team: Optional[str] = typer.Option(
        None,
        "--team",
    ),
    season: Optional[str] = typer.Option(
        None,
        "--season",
    ),
    minimum_appearances: int = typer.Option(
        11,
        "--min-appearances",
        min=1,
    ),
    apply: bool = typer.Option(
        False,
        "--apply",
        help="Calcola e salva le valutazioni.",
    ),
    force: bool = typer.Option(
        False,
        "--force",
        help="Ricalcola anche i run già valutati.",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
    ),
):
    """Valuta automaticamente i prediction run pronti."""

    if force and not apply:
        raise typer.BadParameter(
            "--force richiede --apply."
        )

    service = PredictionEvaluationService()
    rows = (
        service.evaluate_ready(
            team_name=team,
            season=season,
            minimum_appearances=minimum_appearances,
            force=force,
        )
        if apply
        else service.ready(
            team_name=team,
            season=season,
            minimum_appearances=minimum_appearances,
        )
    )

    result = {
        "mode": "apply" if apply else "preview",
        "runs": rows,
        "count": len(rows),
    }
    if json_output:
        console.print_json(
            json.dumps(
                result,
                ensure_ascii=False,
                default=str,
            )
        )
        return

    table = Table(
        title=(
            "Valutazioni salvate"
            if apply
            else "Prediction run pronti"
        )
    )
    labels = [
        "Run",
        "Squadra",
        "Partita",
        "Data",
        "Presenze",
        "Titolari",
    ]
    if apply:
        labels.extend([
            "Copertura",
            "Accuratezza",
            "Brier",
        ])
    for label in labels:
        table.add_column(label)

    for row in rows:
        values = [
            str(row["run_id"]),
            row["team"],
            row["match"],
            row["date"] or "-",
            str(row["appearances"]),
            str(row["starters"]),
        ]
        if apply:
            values.extend([
                f'{row["coverage"]}%',
                (
                    f'{row["accuracy"]}%'
                    if row["accuracy"] is not None
                    else "-"
                ),
                (
                    str(row["brier_score"])
                    if row["brier_score"] is not None
                    else "-"
                ),
            ])
        table.add_row(*values)
    console.print(table)
    console.print(
        f"[green]Run trovati: {len(rows)}[/green]"
    )
