import typer
from rich.console import Console
from rich.table import Table

from app.services.tactical_role_service import (
    TacticalRoleService,
)


console = Console()


def tactical_roles(
    team: str,
    season: str = typer.Option(
        None, "--season", help="Stagione della rosa da aggiornare."
    ),
    collect: bool = typer.Option(
        False,
        "--collect",
        help="Aggiorna prima i ruoli dalla fonte FotMob.",
    ),
    missing_only: bool = typer.Option(
        False,
        "--missing-only",
        help=(
            "Salva soltanto i giocatori che non hanno "
            "ancora un ruolo tattico."
        ),
    ),
):
    """
    Raccoglie e mostra i ruoli tattici dettagliati.
    """
    service = TacticalRoleService()

    if collect or missing_only:
        result = service.collect(
            team,
            missing_only=missing_only,
            season=season,
        )
        console.print(
            "[green]FotMob:[/green] "
            f'{result["matched"]}/{result["requested"]} '
            "giocatori richiesti associati; "
            f'{result["inserted"]} inseriti, '
            f'{result["updated"]} aggiornati; '
            f'{result["skipped_existing"]} già presenti '
            "lasciati invariati."
        )
        if result["unmatched_roster"]:
            console.print(
                "[yellow]Rosa senza corrispondenza:[/yellow] "
                + ", ".join(
                    result["unmatched_roster"]
                )
            )

    rows = service.find(team)
    table = Table(title=f"Ruoli tattici — {team}")
    table.add_column("Giocatore")
    table.add_column("Principale")
    table.add_column("Alternative")
    table.add_column("Fonte")

    for row in rows:
        table.add_row(
            row["player"],
            row["primary_position"] or "-",
            ", ".join(row["positions"][1:]) or "-",
            row["source"],
        )

    console.print(table)
    console.print(f"[blue]Profili:[/blue] {len(rows)}")
