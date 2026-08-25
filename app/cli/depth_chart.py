from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from app.services.depth_chart_service import DepthChartService


console = Console()


def depth_chart(
    team: str,
    season: Optional[str] = typer.Option(None, "--season"),
    scope: str = typer.Option("club", "--scope"),
    official_only: bool = typer.Option(
        False,
        "--official-only",
    ),
    friendlies_only: bool = typer.Option(
        False,
        "--friendlies-only",
    ),
):
    """Mostra le gerarchie per reparto."""

    scope = scope.casefold()
    if scope not in {"club", "national", "all"}:
        raise typer.BadParameter(
            "Valori ammessi: club, national, all.",
            param_hint="--scope",
        )
    if official_only and friendlies_only:
        raise typer.BadParameter(
            "Scegli un solo filtro competizione."
        )

    rows = DepthChartService().build(
        team_name=team,
        season=season,
        competition_scope=scope,
        official_only=official_only,
        friendlies_only=friendlies_only,
    )
    table = Table(title=f"Gerarchie — {team}")

    for label in (
        "Reparto",
        "Ordine",
        "Ruolo tattico",
        "Ord. ruolo",
        "Giocatore",
        "Prob.",
        "Conf.",
        "Stato",
    ):
        table.add_column(label)

    for row in rows:
        table.add_row(
            _position(row["position"]),
            str(row["depth_order"]),
            row["tactical_position"] or "-",
            str(row["tactical_depth_order"]),
            row["player"],
            f'{row["starter_probability"]}%',
            f'{row["confidence_label"]} '
            f'({row["confidence"]}%)',
            _status(row["current_status"]),
        )

    console.print(table)


def _position(value):
    return {
        "goalkeeper": "Portieri",
        "defender": "Difensori",
        "midfielder": "Centrocampisti",
        "forward": "Attaccanti",
    }.get(value, "Altro")


def _status(value):
    return {
        "active": "Attivo",
        "injured": "Infortunato",
        "suspended": "Squalificato",
    }.get(value, value)
