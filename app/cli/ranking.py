from datetime import date
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from app.services.player_ranking_service import (
    PlayerRankingService,
)


console = Console()
POSITIONS = {
    "por": "goalkeeper",
    "dif": "defender",
    "cen": "midfielder",
    "att": "forward",
}


def ranking(
    team: str,
    season: Optional[str] = typer.Option(
        None,
        "--season",
    ),
    player: Optional[str] = typer.Option(
        None,
        "--player",
    ),
    position: Optional[str] = typer.Option(
        None,
        "--position",
        help="Ruolo: POR, DIF, CEN o ATT.",
    ),
    friendlies_only: bool = typer.Option(
        False,
        "--friendlies-only",
    ),
    official_only: bool = typer.Option(
        False,
        "--official-only",
    ),
    scope: str = typer.Option(
        "club",
        "--scope",
        help="Ambito: club, national o all.",
    ),
    injury_status: str = typer.Option(
        "all",
        "--injury-status",
        "--status",
        help=(
            "Stato corrente: all, active, injured, "
            "suspended, not_called o unused_bench."
        ),
    ),
    from_date: Optional[str] = typer.Option(
        None,
        "--from-date",
    ),
    to_date: Optional[str] = typer.Option(
        None,
        "--to-date",
    ),
    min_appearances: int = typer.Option(
        1,
        "--min-appearances",
        min=0,
    ),
    limit: int = typer.Option(
        10,
        "--limit",
        min=1,
    ),
):
    """Calcola il ranking trasparente FantAgent."""

    _validate_dates(from_date, to_date)

    if friendlies_only and official_only:
        raise typer.BadParameter(
            "Scegli uno solo tra --friendlies-only "
            "e --official-only."
        )

    scope = _validate_scope(scope)
    injury_status = _validate_injury_status(
        injury_status
    )
    normalized_position = None

    if position:
        normalized_position = POSITIONS.get(
            position.casefold()
        )
        if normalized_position is None:
            raise typer.BadParameter(
                "Valori ammessi: POR, DIF, CEN, ATT.",
                param_hint="--position",
            )

    rows = PlayerRankingService().rank(
        team_name=team,
        season=season,
        player_name=player,
        position=normalized_position,
        friendlies_only=friendlies_only,
        official_only=official_only,
        competition_scope=scope,
        from_date=from_date,
        to_date=to_date,
        min_appearances=min_appearances,
        injury_status=injury_status,
        limit=limit,
    )

    if not rows:
        console.print(
            "[yellow]Nessun giocatore trovato.[/yellow]"
        )
        return

    table = Table(title=f"Ranking FantAgent — {team}")

    for label in (
        "#",
        "Giocatore",
        "Ruolo",
        "Score",
        "Conf.",
        "Disp.",
        "Tit.",
        "Min.",
        "Rend.",
        "Contrib.",
        "PG",
        "Stato",
        "Fonte stato",
    ):
        table.add_column(label)

    for index, row in enumerate(rows, start=1):
        table.add_row(
            str(index),
            row["player"],
            _position(row["position"]),
            str(row["ranking_score"]),
            (
                f'{row["confidence_label"]} '
                f'({row["confidence"]}%)'
            ),
            _value(row["availability_score"]),
            _value(row["starter_score"]),
            _value(row["minutes_score"]),
            _value(row["performance_score"]),
            _value(row["contribution_score"]),
            str(row["appearances"]),
            _status_label(row["current_status"]),
            _status_source(row),
        )

    console.print(table)
    console.print(
        "[dim]Score 0–100; la confidenza dipende "
        "dalla dimensione del campione.[/dim]"
    )


def _validate_dates(*values):
    for value in values:
        if not value:
            continue
        try:
            date.fromisoformat(value)
        except ValueError as error:
            raise typer.BadParameter(
                "Usa il formato YYYY-MM-DD."
            ) from error


def _value(value):
    return "-" if value is None else f"{value}%"


def _position(value):
    return {
        "goalkeeper": "POR",
        "defender": "DIF",
        "midfielder": "CEN",
        "forward": "ATT",
    }.get(value, "-")


def _validate_scope(value):
    normalized = value.casefold()
    if normalized not in {"club", "national", "all"}:
        raise typer.BadParameter(
            "Valori ammessi: club, national, all.",
            param_hint="--scope",
        )
    return normalized


def _validate_injury_status(value):
    normalized = value.casefold()
    allowed = {
        "all",
        "active",
        "injured",
        "suspended",
        "not_called",
        "unused_bench",
    }
    if normalized not in allowed:
        raise typer.BadParameter(
            "Valori ammessi: all, active, injured, "
            "suspended, not_called, unused_bench.",
            param_hint="--status",
        )
    return normalized


def _status_label(value):
    return {
        "active": "Attivo",
        "injured": "Infortunato",
        "suspended": "Squalificato",
        "not_called": "Non convocato",
        "unused_bench": "Panchina",
        "unknown": "Sconosciuto",
    }.get(value, value)


def _status_source(row):
    if row["availability_source"] == "injury_history":
        checked = row["availability_checked_at"]
        return (
            "Infortuni "
            + checked.strftime("%Y-%m-%d")
        )
    return "Partite"
