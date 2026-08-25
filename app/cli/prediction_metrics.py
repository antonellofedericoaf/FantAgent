from typing import Optional
import json

import typer
from rich.console import Console
from rich.table import Table

from app.services.prediction_evaluation_service import (
    PredictionEvaluationService,
)


console = Console()


def prediction_metrics(
    team: Optional[str] = typer.Option(None, "--team"),
    season: Optional[str] = typer.Option(None, "--season"),
    model_version: Optional[str] = typer.Option(
        None,
        "--model-version",
    ),
    last: Optional[int] = typer.Option(
        None,
        "--last",
        min=1,
        help="Considera solo le ultime N valutazioni.",
    ),
    details: bool = typer.Option(False, "--details"),
    json_output: bool = typer.Option(False, "--json"),
):
    """Mostra le metriche storiche delle previsioni."""

    result = PredictionEvaluationService().dashboard(
        team_name=team,
        season=season,
        model_version=model_version,
        last=last,
    )
    if json_output:
        console.print_json(json.dumps(result, ensure_ascii=False))
        return

    summary = result["summary"]
    table = Table(title="Metriche previsioni")
    for label in (
        "Run",
        "Previsioni",
        "Valutate",
        "Copertura",
        "Accuratezza",
        "Brier",
    ):
        table.add_column(label)
    table.add_row(
        str(summary["runs"]),
        str(summary["predictions"]),
        str(summary["evaluated"]),
        f'{summary["coverage"]}%',
        _metric(summary["accuracy"], "%"),
        _metric(summary["brier_score"]),
    )
    console.print(table)

    if details:
        run_table = Table(title="Dettaglio run")
        for label in (
            "Run",
            "Squadra",
            "Stagione",
            "Modello",
            "Partita",
            "Acc.",
            "Brier",
        ):
            run_table.add_column(label)
        for row in result["runs"]:
            run_table.add_row(
                str(row["run_id"]),
                row["team"],
                row["season"] or "-",
                row["model_version"],
                row["match"],
                _metric(row["accuracy"], "%"),
                _metric(row["brier_score"]),
            )
        console.print(run_table)


def _metric(value, suffix=""):
    return "-" if value is None else f"{value}{suffix}"
