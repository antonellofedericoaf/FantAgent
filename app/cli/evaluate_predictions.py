import typer
from rich.console import Console
from rich.table import Table

from app.services.prediction_evaluation_service import (
    PredictionEvaluationService,
)


console = Console()


def evaluate_predictions(run_id: int):
    """Valuta un run contro la formazione reale."""

    try:
        result = PredictionEvaluationService().evaluate(
            run_id
        )
    except ValueError as error:
        raise typer.BadParameter(str(error)) from error

    table = Table(
        title=f"Valutazione prediction run {run_id}"
    )
    for label in (
        "Giocatore",
        "Prob.",
        "Previsto",
        "Reale",
        "Errore²",
    ):
        table.add_column(label)

    for row in result["details"]:
        table.add_row(
            row["player"],
            f'{row["probability"]}%',
            "Titolare" if row["predicted_starter"] else "No",
            "Titolare" if row["actual_starter"] else "No",
            f'{row["squared_error"]:.4f}',
        )

    console.print(table)
    console.print(
        f'Copertura: {result["coverage"]}% · '
        f'Accuratezza: {_metric(result["accuracy"], "%")} · '
        f'Brier score: {_metric(result["brier_score"])}'
    )


def _metric(value, suffix=""):
    return "-" if value is None else f"{value}{suffix}"
