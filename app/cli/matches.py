from datetime import date
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from app.services.match_query_service import MatchQueryService


console = Console()


def matches(
    team: str,
    player: Optional[str] = typer.Option(
        None,
        "--player",
        help="Filtra per nome o cognome del giocatore.",
    ),
    season: Optional[str] = typer.Option(
        None,
        "--season",
        help="Stagione calcistica, ad esempio 2026-2027.",
    ),
    friendlies_only: bool = typer.Option(
        False,
        "--friendlies-only",
        help="Mostra soltanto le amichevoli.",
    ),
    official_only: bool = typer.Option(
        False,
        "--official-only",
        help="Mostra soltanto le competizioni ufficiali.",
    ),
    scope: str = typer.Option(
        "club",
        "--scope",
        help="Ambito: club, national o all.",
    ),
    from_date: Optional[str] = typer.Option(
        None,
        "--from-date",
        help="Data iniziale inclusa (YYYY-MM-DD).",
    ),
    to_date: Optional[str] = typer.Option(
        None,
        "--to-date",
        help="Data finale inclusa (YYYY-MM-DD).",
    ),
):
    """Mostra le presenze salvate nel database."""

    for option_name, value in (
        ("--from-date", from_date),
        ("--to-date", to_date),
    ):
        if value:
            try:
                date.fromisoformat(value)
            except ValueError as error:
                raise typer.BadParameter(
                    "Usa il formato YYYY-MM-DD.",
                    param_hint=option_name,
                ) from error

    _validate_competition_filters(
        friendlies_only,
        official_only,
    )
    scope = _validate_scope(scope)

    rows = MatchQueryService().find(
        team_name=team,
        player_name=player,
        season=season,
        friendlies_only=friendlies_only,
        official_only=official_only,
        competition_scope=scope,
        from_date=from_date,
        to_date=to_date,
    )

    if not rows:
        console.print(
            "[yellow]Nessuna presenza trovata.[/yellow]"
        )
        return

    table = Table(
        title=f"Partite salvate — {team}"
    )

    for column in (
        "Data",
        "Giocatore",
        "Partita",
        "Ris.",
        "Stato",
        "Min.",
        "In",
        "Out",
        "Voto",
        "G",
        "A",
        "GA",
        "R",
        "Parate",
    ):
        table.add_column(column)

    for row in rows:
        table.add_row(
            row["date"],
            row["player"],
            f'{row["home_team"]}–{row["away_team"]}',
            row["score"],
            _status(row),
            _value(row["minutes"]),
            _value(row["substituted_in_minute"]),
            _value(row["substituted_out_minute"]),
            _value(row["rating"]),
            _value(row["goals"]),
            _value(row["assists"]),
            _value(row["yellow_cards"]),
            _value(row["red_cards"]),
            _value(row["saves"]),
        )

    console.print(table)
    console.print(f"[green]Presenze trovate: {len(rows)}[/green]")


def _status(row):
    if row["absence_status"]:
        return row["absence_status"].capitalize()
    if row["starter"] is True:
        return "Titolare"
    if row["on_bench"] or row["starter"] is False:
        return "Panchina"
    if row["played"]:
        return "Entrato"
    return "N/D"


def _value(value):
    return "-" if value is None else str(value)


def _validate_competition_filters(
    friendlies_only,
    official_only,
):
    if friendlies_only and official_only:
        raise typer.BadParameter(
            "Scegli uno solo tra --friendlies-only "
            "e --official-only."
        )


def _validate_scope(value):
    normalized = value.casefold()
    if normalized not in {"club", "national", "all"}:
        raise typer.BadParameter(
            "Valori ammessi: club, national, all.",
            param_hint="--scope",
        )
    return normalized
