import json
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from app.services.api_football_stats_service import (
    ApiFootballStatsService,
)


console = Console()


def api_football_stats(
    team: str,
    season: Optional[str] = typer.Option(None, "--season"),
    match_id: Optional[int] = typer.Option(
        None,
        "--match-id",
    ),
    player: Optional[str] = typer.Option(
        None,
        "--player",
        help="Filtra il nome del calciatore.",
    ),
    sort_by: str = typer.Option(
        "date",
        "--sort-by",
        help=(
            "date, player, minutes, goals, assists, rating, "
            "passes_attempted, passes_completed, passes_failed, "
            "key_passes, shots, shots_on_target, tackles, "
            "interceptions, duels_won o saves."
        ),
    ),
    order: str = typer.Option(
        "desc",
        "--order",
        help="Direzione: asc o desc.",
    ),
    limit: int = typer.Option(100, "--limit", min=1),
    json_output: bool = typer.Option(False, "--json"),
):
    """Mostra le statistiche individuali importate da API-Football."""

    try:
        rows = ApiFootballStatsService().list(
            team_name=team,
            season=season,
            match_id=match_id,
            player_name=player,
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
            "[yellow]Nessuna statistica API-Football trovata.[/yellow]"
        )
        return

    table = Table(title=f"Statistiche API-Football - {team}")
    for label, justify in (
        ("Data", "left"),
        ("Partita", "left"),
        ("Giocatore", "left"),
        ("T", "center"),
        ("Min", "right"),
        ("G", "right"),
        ("A", "right"),
        ("Voto", "right"),
        ("Pass", "right"),
        ("Err", "right"),
        ("Chiave", "right"),
        ("Tiri", "right"),
        ("Tiri P", "right"),
        ("Contr", "right"),
        ("Int", "right"),
        ("Duelli", "right"),
        ("Parate", "right"),
    ):
        table.add_column(label, justify=justify)

    for row in rows:
        table.add_row(
            _value(row["date"]),
            row["match"],
            row["player"],
            "Si" if row["starter"] else "No",
            _value(row["minutes"]),
            _value(row["goals"]),
            _value(row["assists"]),
            _value(row["rating"]),
            _fraction(
                row["passes_completed"],
                row["passes_attempted"],
            ),
            _value(row["passes_failed"]),
            _value(row["key_passes"]),
            _value(row["shots"]),
            _value(row["shots_on_target"]),
            _value(row["tackles"]),
            _value(row["interceptions"]),
            _value(row["duels_won"]),
            _value(row["saves"]),
        )
    console.print(table)


def _value(value):
    return "-" if value is None else str(value)


def _fraction(completed, attempted):
    if completed is None or attempted is None:
        return "-"
    return f"{completed}/{attempted}"
