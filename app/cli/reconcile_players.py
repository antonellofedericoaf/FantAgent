import typer
from rich.console import Console
from rich.table import Table

from app.services.player_reconciliation_service import (
    PlayerReconciliationService,
)


console = Console()


def reconcile_players(
    team: str,
    apply: bool = typer.Option(
        False,
        "--apply",
        help="Applica le unioni mostrate nell'anteprima.",
    ),
):
    """
    Riconcilia record legacy con identità canoniche.
    """
    service = PlayerReconciliationService()

    if apply:
        rows = service.apply(team)
        title = f"Riconciliazione applicata — {team}"
    else:
        rows = service.preview(team)
        title = f"Anteprima riconciliazione — {team}"

    table = Table(title=title)
    table.add_column("Origine legacy")
    table.add_column("Destinazione")
    table.add_column("Azione")
    table.add_column("Record", justify="right")

    for row in rows:
        table.add_row(
            row["source"],
            row["target"],
            (
                "DISATTIVA"
                if row.get("action") == "deactivate"
                else "UNISCI"
            ),
            str(
                row.get("total_records")
                if not apply
                else sum(row["moved"].values())
            ),
        )

    console.print(table)
    console.print(f"[blue]Coppie trovate:[/blue] {len(rows)}")

    if rows and not apply:
        console.print(
            "[yellow]Nessuna modifica applicata. "
            "Usa --apply dopo aver verificato l'anteprima.[/yellow]"
        )
