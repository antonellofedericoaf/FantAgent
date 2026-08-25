from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from app.services.roster_history_service import (
    RosterHistoryService,
)


console = Console()


def roster_history(
    name: str,
    player_name: Optional[str] = typer.Option(
        None,
        "--player",
        help="Filtra per nome del giocatore.",
    ),
    active_only: bool = typer.Option(
        False,
        "--active-only",
        help="Mostra soltanto le appartenenze attive.",
    ),
):
    """
    Mostra entrate e uscite osservate nella rosa.
    """
    rows = RosterHistoryService().find(
        team_name=name,
        player_name=player_name,
        active_only=active_only,
    )

    table = Table(title=f"Storico rosa — {name}")
    table.add_column("Giocatore")
    table.add_column("Dal")
    table.add_column("Al")
    table.add_column("Stato")
    table.add_column("Fonte")

    for row in rows:
        table.add_row(
            row["player"],
            row["first_seen_on"],
            row["last_seen_on"] or "-",
            "ATTIVO" if row["active"] else "CESSATO",
            row["source"],
        )

    console.print(table)
    console.print(f"[blue]Periodi trovati:[/blue] {len(rows)}")
