from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from app.services.probable_lineup_service import (
    ProbableLineupService,
)


console = Console()


def lineup(
    team: str,
    season: Optional[str] = typer.Option(None, "--season"),
    formation: str = typer.Option("auto", "--formation"),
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
    """Genera una prima probabile formazione."""

    service = ProbableLineupService()
    if formation != "auto" and formation not in service.FORMATIONS:
        raise typer.BadParameter(
            "Moduli disponibili: "
            + "auto, "
            + ", ".join(service.FORMATIONS),
            param_hint="--formation",
        )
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

    result = service.select(
        team_name=team,
        season=season,
        formation=formation,
        competition_scope=scope,
        official_only=official_only,
        friendlies_only=friendlies_only,
    )
    table = Table(
        title=(
            f"Probabile formazione — {team} "
            f'({result["formation"]})'
        )
    )
    for label in (
        "Reparto",
        "Slot",
        "Ruolo tattico",
        "Giocatore",
        "Prob.",
        "Conf.",
    ):
        table.add_column(label)

    for row in result["starters"]:
        table.add_row(
            _position(row["position"]),
            row.get("lineup_slot", "-"),
            row.get("tactical_position") or "-",
            row["player"],
            f'{row["starter_probability"]}%',
            f'{row["confidence_label"]} '
            f'({row["confidence"]}%)',
        )

    console.print(table)
    console.print(
        f'[green]Probabilità media: '
        f'{result["average_probability"]}%[/green]'
    )
    analysis = result.get("formation_analysis")
    if analysis:
        console.print(
            "[cyan]Modulo stimato:[/cyan] "
            f'{result["formation"]} · '
            f'{analysis["confidence"]}% · '
            f'{analysis["sample_size"]} partite'
        )

    if result["shortages"]:
        console.print(
            "[yellow]Rosa incompleta per il modulo: "
            f'{result["shortages"]}[/yellow]'
        )


def _position(value):
    return {
        "goalkeeper": "POR",
        "defender": "DIF",
        "midfielder": "CEN",
        "forward": "ATT",
    }.get(value, "-")
