import json
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from app.services.api_football_match_catalog_service import (
    ApiFootballMatchCatalogService,
)


console = Console()


def api_football_matches(
    team: Optional[str] = typer.Argument(None),
    season: Optional[str] = typer.Option(None, "--season"),
    from_date: Optional[str] = typer.Option(None, "--from-date"),
    to_date: Optional[str] = typer.Option(None, "--to-date"),
    friendlies_only: bool = typer.Option(
        False,
        "--friendlies-only",
    ),
    with_stats_only: bool = typer.Option(
        False,
        "--with-stats-only",
        help="Mostra soltanto partite con statistiche individuali.",
    ),
    sort_by: str = typer.Option(
        "date",
        "--sort-by",
        help=(
            "date, match_id, competition, players, "
            "players_with_stats o lineups."
        ),
    ),
    order: str = typer.Option("desc", "--order"),
    limit: int = typer.Option(100, "--limit", min=1),
    json_output: bool = typer.Option(False, "--json"),
):
    """Elenca partite e match ID collegati a API-Football."""

    try:
        rows = ApiFootballMatchCatalogService().list(
            team_name=team,
            season=season,
            from_date=from_date,
            to_date=to_date,
            friendlies_only=friendlies_only,
            with_stats_only=with_stats_only,
            sort_by=sort_by,
            order=order,
            limit=limit,
        )
    except ValueError as error:
        raise typer.BadParameter(str(error)) from error

    if json_output:
        console.print_json(json.dumps(
            rows,
            ensure_ascii=False,
            default=str,
        ))
        return
    if not rows:
        console.print(
            "[yellow]Nessuna partita API-Football trovata.[/yellow]"
        )
        return

    table = Table(title="Indice partite API-Football")
    for label, justify in (
        ("Match ID", "right"),
        ("Evento", "right"),
        ("Data", "left"),
        ("Partita", "left"),
        ("Ris.", "center"),
        ("Competizione", "left"),
        ("Lineup", "right"),
        ("Giocatori", "right"),
        ("Con stats", "right"),
    ):
        table.add_column(label, justify=justify)
    for row in rows:
        table.add_row(
            str(row["match_id"]),
            str(row["api_football_event_id"]),
            _value(row["date"]),
            row["match"],
            row["score"],
            _value(row["competition"]),
            str(row["lineups"]),
            str(row["players"]),
            str(row["players_with_stats"]),
        )
    console.print(table)
    console.print(f"Partite trovate: {len(rows)}")


def _value(value):
    return "-" if value is None else str(value)
