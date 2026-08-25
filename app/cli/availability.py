from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from app.models.availability import (
    ALLOWED_AVAILABILITY_STATUSES,
)
from app.services.player_availability_service import (
    PlayerAvailabilityService,
)


console = Console()


def availability(
    team: str,
    player: Optional[str] = typer.Option(
        None,
        "--player",
    ),
    active_only: bool = typer.Option(
        False,
        "--active-only",
    ),
    on_date: Optional[str] = typer.Option(
        None,
        "--on-date",
        help="Data di riferimento YYYY-MM-DD.",
    ),
    add_status: Optional[str] = typer.Option(
        None,
        "--add-status",
        help=(
            "Aggiunge uno stato: "
            + ", ".join(ALLOWED_AVAILABILITY_STATUSES)
        ),
    ),
    from_date: Optional[str] = typer.Option(
        None,
        "--from-date",
    ),
    to_date: Optional[str] = typer.Option(
        None,
        "--to-date",
    ),
    reason: Optional[str] = typer.Option(
        None,
        "--reason",
    ),
    source: str = typer.Option(
        "manual",
        "--source",
    ),
):
    """Gestisce squalifiche e indisponibilità non mediche."""

    service = PlayerAvailabilityService()
    try:
        if add_status:
            if not player or not from_date:
                raise ValueError(
                    "--add-status richiede --player e "
                    "--from-date."
                )
            result = service.add(
                team_name=team,
                player_name=player,
                status=add_status,
                start_date=from_date,
                end_date=to_date,
                reason=reason,
                source=source,
            )
            action = (
                "inserito"
                if result["inserted"]
                else "aggiornato"
            )
            console.print(
                f"[green]Evento {action}:[/green] "
                f'{result["player"]} — '
                f'{result["status"]}'
            )
            return

        rows = service.find(
            team_name=team,
            player_name=player,
            active_only=active_only,
            on_date=on_date,
        )
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc

    if not rows:
        console.print(
            "[yellow]Nessun evento di disponibilità."
            "[/yellow]"
        )
        return

    table = Table(
        title=f"Disponibilità non mediche — {team}"
    )
    for label in (
        "Giocatore",
        "Stato",
        "Dal",
        "Al",
        "Motivo",
        "Attivo",
        "Fonte",
    ):
        table.add_column(label)

    for row in rows:
        table.add_row(
            row["player"],
            row["status"],
            row["start_date"],
            row["end_date"] or "-",
            row["reason"] or "-",
            "Sì" if row["active"] else "No",
            row["source"],
        )
    console.print(table)
