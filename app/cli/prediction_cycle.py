from typing import Optional
import json

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from app.services.prediction_cycle_runtime_service import (
    PredictionCycleRuntimeService,
)


console = Console()


def prediction_cycle(
    team: Optional[str] = typer.Option(None, "--team"),
    season: Optional[str] = typer.Option(None, "--season"),
    within_hours: int = typer.Option(
        72,
        "--within-hours",
        min=1,
    ),
    minimum_appearances: int = typer.Option(
        11,
        "--min-appearances",
        min=1,
    ),
    apply: bool = typer.Option(
        False,
        "--apply",
        help="Genera snapshot e salva valutazioni.",
    ),
    require_fresh: bool = typer.Option(
        True,
        "--require-fresh/--allow-stale",
        help="Blocca l'applicazione se rosa o infortuni sono vecchi.",
    ),
    max_age_days: int = typer.Option(
        7,
        "--max-age-days",
        min=1,
    ),
    json_output: bool = typer.Option(False, "--json"),
):
    """Esegue il ciclo operativo delle previsioni."""

    try:
        result = PredictionCycleRuntimeService().execute(
            team_name=team,
            season=season,
            within_hours=within_hours,
            minimum_appearances=minimum_appearances,
            apply=apply,
            require_fresh=require_fresh,
            max_age_days=max_age_days,
        )
    except RuntimeError as error:
        raise typer.BadParameter(str(error)) from error
    if json_output:
        console.print_json(
            json.dumps(
                result,
                ensure_ascii=False,
                default=str,
            )
        )
        return

    summary = result["summary"]
    console.print(Panel(
        (
            f'Modalità: {result["mode"]}\n'
            f'Snapshot pronti: '
            f'{summary["snapshots_ready"]} · '
            f'creati: {summary["snapshots_created"]} · '
            f'esistenti: {summary["snapshots_existing"]} · '
            f'falliti: {summary["snapshot_failures"]}\n'
            f'Valutazioni '
            f'{"salvate" if apply else "pronte"}: '
            f'{summary[_evaluation_key(apply)]}'
        ),
        title="Ciclo previsioni",
    ))
    _metrics(result["metrics"])
    _freshness(result["freshness"])


def _metrics(row):
    table = Table(title="Metriche aggiornate")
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
        str(row["runs"]),
        str(row["predictions"]),
        str(row["evaluated"]),
        f'{row["coverage"]}%',
        _metric(row["accuracy"], "%"),
        _metric(row["brier_score"]),
    )
    console.print(table)


def _freshness(result):
    table = Table(title="Freschezza dati previsioni")
    table.add_column("Squadra")
    table.add_column("Stato")
    table.add_column("Età rosa")
    table.add_column("Copertura infortuni")
    table.add_column("Problemi")
    for row in result["teams"]:
        table.add_row(
            row["team"],
            row["status"],
            _days(row["roster_age_days"]),
            f'{row["injury_coverage"]}%',
            "; ".join(
                row["blocking_reasons"] + row["warnings"]
            ) or "-",
        )
    console.print(table)


def _days(value):
    return "-" if value is None else f"{value}g"


def _evaluation_key(apply):
    return (
        "evaluations_saved"
        if apply
        else "evaluations_ready"
    )


def _metric(value, suffix=""):
    return "-" if value is None else f"{value}{suffix}"
