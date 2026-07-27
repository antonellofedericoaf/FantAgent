import typer
from rich.console import Console

from app.cli.collect import collect


app = typer.Typer(
    name="fantagent",
    help="FantAgent - AI Fantasy Football Assistant"
)

console = Console()


@app.command()
def team(
    name: str
):
    """
    Analizza una squadra
    """

    console.print(
        f"[green]Analisi squadra:[/green] {name}"
    )


@app.command()
def version():
    """
    Mostra versione FantAgent
    """

    console.print(
        "[green]FantAgent v0.1.0[/green]"
    )


app.command()(collect)


if __name__ == "__main__":
    app()