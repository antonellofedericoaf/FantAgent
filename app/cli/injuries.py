from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from app.services.player_injury_service import (
    PlayerInjuryService,
)


console = Console()


def injuries(
    team: str,
    player: Optional[str] = typer.Option(
        None,
        "--player",
    ),
    active_only: bool = typer.Option(
        False,
        "--active-only",
        help="Mostra soltanto gli infortuni in corso.",
    ),
):
    """Mostra lo storico infortuni salvato."""

    rows = PlayerInjuryService().find(
        team_name=team,
        player_name=player,
        active_only=active_only,
    )

    if not rows:
        console.print(
            "[yellow]Nessun infortunio trovato.[/yellow]"
        )
        return

    table = Table(
        title=f"Storico infortuni — {team}"
    )
    for label in (
        "Giocatore",
        "Dal",
        "Al",
        "Infortunio",
        "Giorni",
        "Stato",
        "Fonte",
    ):
        table.add_column(label)

    for row in rows:
        table.add_row(
            row["player"],
            row["start_date"],
            row["end_date"] or "-",
            row["injury_type"],
            str(row["days"]),
            "In corso" if row["active"] else "Concluso",
            row["source"],
        )

    console.print(table)
    console.print(
        f"[green]Infortuni trovati: {len(rows)}[/green]"
    )
