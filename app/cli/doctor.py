import json

import typer
from rich.console import Console
from rich.table import Table

from app.services.system_health_service import (
    SystemHealthService,
)


console = Console()


def doctor(
    json_output: bool = typer.Option(
        False,
        "--json",
    ),
):
    """Verifica ambiente, database e migrazioni."""

    result = SystemHealthService().check()
    if json_output:
        console.print_json(json.dumps(result))
        return

    table = Table(title="FantAgent Doctor")
    table.add_column("Controllo")
    table.add_column("Esito")
    table.add_column("Dettaglio")

    for check in result["checks"]:
        table.add_row(
            check["name"],
            (
                "[green]OK[/green]"
                if check["ok"]
                else "[red]ERRORE[/red]"
            ),
            check["detail"],
        )

    console.print(table)
    if result["healthy"]:
        console.print(
            "[green]FantAgent è pronto.[/green]"
        )
    else:
        console.print(
            "[red]Configurazione incompleta.[/red]"
        )
        raise typer.Exit(code=1)
