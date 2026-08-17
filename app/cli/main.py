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
from app.cli.roster_history import roster_history
from app.cli.reconcile_players import reconcile_players
from app.cli.tactical_roles import tactical_roles
from app.cli.schedule_load import schedule_load
from app.cli.availability import availability
from app.cli.collect_league import collect_league
from app.cli.league_status import league_status
from app.cli.evaluate_ready import evaluate_ready
from app.cli.suspensions import suspensions
from app.cli.validate_rotation import validate_rotation
from app.cli.prediction_metrics import prediction_metrics
from app.cli.compare_models import compare_models
from app.cli.snapshot_ready import snapshot_ready
from app.cli.prediction_cycle import prediction_cycle
from app.cli.prune_injuries import prune_injuries
from app.cli.prediction_cycle_history import (
    prediction_cycle_history,
)
from app.cli.data_freshness import data_freshness
from app.cli.collect_sofascore import (
    collect_sofascore,
    collect_sofascore_team,
)
from app.cli.collect_sofascore_league import (
    collect_sofascore_league,
)
from app.cli.sofascore_stats import sofascore_stats
from app.cli.sofascore_matches import sofascore_matches
from app.cli.web import web
from app.cli.other_sources_search import other_sources_search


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
        "[green]FantAgent v0.3.0[/green]"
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
app.command(name="roster-history")(roster_history)
app.command(name="reconcile-players")(reconcile_players)
app.command(name="tactical-roles")(tactical_roles)
app.command(name="schedule-load")(schedule_load)
app.command()(availability)
app.command(name="collect-league")(collect_league)
app.command(name="league-status")(league_status)
app.command(name="evaluate-ready")(evaluate_ready)
app.command()(suspensions)
app.command(name="validate-rotation")(validate_rotation)
app.command(name="prediction-metrics")(prediction_metrics)
app.command(name="compare-models")(compare_models)
app.command(name="snapshot-ready")(snapshot_ready)
app.command(name="prediction-cycle")(prediction_cycle)
app.command(name="prune-injuries")(prune_injuries)
app.command(name="prediction-cycle-history")(
    prediction_cycle_history
)
app.command(name="data-freshness")(data_freshness)
app.command(name="collect-sofascore")(collect_sofascore)
app.command(name="collect-sofascore-team")(
    collect_sofascore_team
)
app.command(name="collect-sofascore-league")(
    collect_sofascore_league
)
app.command(name="sofascore-stats")(sofascore_stats)
app.command(name="sofascore-matches")(sofascore_matches)
app.command()(web)
app.command(name="other-sources-search")(other_sources_search)


if __name__ == "__main__":
    app()
