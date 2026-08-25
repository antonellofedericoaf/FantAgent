from typing import Optional
import json

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from app.services.prediction_evaluation_service import (
    PredictionEvaluationService,
)


console = Console()


def compare_models(
    team: Optional[str] = typer.Option(None, "--team"),
    season: Optional[str] = typer.Option(None, "--season"),
    baseline: Optional[str] = typer.Option(
        None,
        "--baseline",
    ),
    candidate: Optional[str] = typer.Option(
        None,
        "--candidate",
    ),
    details: bool = typer.Option(False, "--details"),
    json_output: bool = typer.Option(False, "--json"),
):
    """Confronta modelli sulle stesse partite."""

    if bool(baseline) != bool(candidate):
        raise typer.BadParameter(
            "--baseline e --candidate vanno usati insieme."
        )
    result = PredictionEvaluationService().compare_models(
        team_name=team,
        season=season,
        baseline=baseline,
        candidate=candidate,
    )
    if json_output:
        console.print_json(json.dumps(result, ensure_ascii=False))
        return

    table = Table(title="Confronto modelli")
    for label in (
        "Modello",
        "Partite",
        "Valutate",
        "Copertura",
        "Accuratezza",
        "Brier",
    ):
        table.add_column(label)
    for row in result["models"]:
        table.add_row(
            row["model_version"],
            str(row["runs"]),
            str(row["evaluated"]),
            f'{row["coverage"]}%',
            _metric(row["accuracy"], "%"),
            _metric(row["brier_score"]),
        )
    console.print(table)

    if not result["comparable"]:
        console.print(Panel(
            "Servono almeno due versioni valutate sulle "
            "stesse partite.",
            title="Campione non confrontabile",
        ))
    else:
        console.print(
            f'Partite comuni: {result["common_matches"]} · '
            f'Miglior Brier: {result["winner_by_brier"]}'
        )

    if details and result["runs"]:
        detail = Table(title="Run confrontati")
        for label in (
            "Partita",
            "Data",
            "Modello",
            "Acc.",
            "Brier",
        ):
            detail.add_column(label)
        for row in result["runs"]:
            detail.add_row(
                row["match"],
                row["date"] or "-",
                row["model_version"],
                _metric(row["accuracy"], "%"),
                _metric(row["brier_score"]),
            )
        console.print(detail)


def _metric(value, suffix=""):
    return "-" if value is None else f"{value}{suffix}"
