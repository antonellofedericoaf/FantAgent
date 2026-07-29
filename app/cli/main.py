import typer
from rich.console import Console

from app.cli.collect import collect
from app.cli.matches import matches
from app.cli.summary import summary
from app.cli.ranking import ranking
from app.cli.injuries import injuries
from app.cli.predict_starters import predict_starters
from app.cli.depth_chart import depth_chart
from app.cli.lineup import lineup
from app.cli.analyze import analyze
from app.cli.audit import audit
from app.cli.prediction_history import prediction_history
from app.cli.doctor import doctor
from app.cli.evaluate_predictions import evaluate_predictions
from app.cli.fixtures import fixtures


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
        "[green]FantAgent v0.2.0[/green]"
    )


app.command()(collect)
app.command()(matches)
app.command()(summary)
app.command()(ranking)
app.command()(injuries)
app.command(name="predict-starters")(predict_starters)
app.command(name="depth-chart")(depth_chart)
app.command()(lineup)
app.command()(analyze)
app.command()(audit)
app.command(name="prediction-history")(prediction_history)
app.command()(doctor)
app.command(name="evaluate-predictions")(
    evaluate_predictions
)
app.command()(fixtures)


if __name__ == "__main__":
    app()
