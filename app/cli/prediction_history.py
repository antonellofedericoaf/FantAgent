from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from app.services.prediction_history_service import (
    PredictionHistoryService,
)


console = Console()


def prediction_history(
    team: str,
    player: Optional[str] = typer.Option(None, "--player"),
    season: Optional[str] = typer.Option(None, "--season"),
    limit: int = typer.Option(30, "--limit", min=1),
):
    """Mostra gli snapshot previsionali salvati."""

    rows = PredictionHistoryService().find(
        team_name=team,
        player_name=player,
        season=season,
        limit=limit,
    )
    table = Table(title=f"Storico previsioni — {team}")
    for label in (
        "Generata",
        "Run",
        "Giocatore",
        "Stagione",
        "Prob.",
        "Base",
        "Conf.",
        "Campione",
        "Stato",
        "Modello",
    ):
        table.add_column(label)

    for row in rows:
        table.add_row(
            row["generated_at"].strftime(
                "%Y-%m-%d %H:%M:%S"
            ),
            (
                str(row["run_id"])
                if row["run_id"]
                else "legacy"
            ),
            row["player"],
            row["season"] or "-",
            f'{row["probability"]}%',
            f'{row["base_probability"]}%',
            f'{row["confidence"]}%',
            str(row["sample_size"]),
            row["status"],
            row["model_version"],
        )

    console.print(table)
    console.print(
        f"[green]Snapshot trovati: {len(rows)}[/green]"
    )
