import typer
from rich.console import Console

from app.collectors.manager import CollectorManager


console = Console()


def collect(
    name: str
):
    """
    Raccoglie dati per una squadra
    """

    console.print(
        f"[green]Avvio raccolta dati per:[/green] {name}"
    )

    manager = CollectorManager()

    result = manager.collect_team(name)

    console.print(
        f"[blue]Risultato:[/blue] {result}"
    )