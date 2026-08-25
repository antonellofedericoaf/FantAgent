from typing import Optional
import json

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from app.services.probable_lineup_service import (
    ProbableLineupService,
)
from app.services.team_analysis_service import (
    TeamAnalysisService,
)


console = Console()


def analyze(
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
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Restituisce un output strutturato JSON.",
    ),
    save_prediction: bool = typer.Option(
        False,
        "--save-prediction",
        help="Salva il run per la prossima partita.",
    ),
):
    """Mostra il quadro operativo completo della squadra."""

    if (
        formation != "auto"
        and formation not in ProbableLineupService.FORMATIONS
    ):
        raise typer.BadParameter(
            "Moduli disponibili: auto, "
            + ", ".join(ProbableLineupService.FORMATIONS),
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

    result = TeamAnalysisService().analyze(
        team_name=team,
        season=season,
        formation=formation,
        competition_scope=scope,
        official_only=official_only,
        friendlies_only=friendlies_only,
        save_prediction=save_prediction,
    )

    if json_output:
        console.print_json(
            json.dumps(
                result,
                ensure_ascii=False,
                default=str,
            )
        )
        return

    console.print(Panel(
        f'[bold]{team}[/bold] · '
        f'{season or "tutte le stagioni"} · '
        f'{result["lineup"]["formation"]} · {scope}',
        title="FantAgent Analysis",
    ))
    _lineup(result["lineup"])
    _next_match(result["next_match"])
    _schedule_load(result["schedule_load"])
    _injuries(result["active_injuries"])
    _availability(result["active_availability"])
    _alternatives(result["alternatives"])

    if result["alerts"]:
        console.print(Panel(
            "\n".join(
                f"• {alert}"
                for alert in result["alerts"]
            ),
            title="Avvisi",
            border_style="yellow",
        ))


def _lineup(lineup):
    table = Table(
        title=(
            "Probabile formazione "
            f'({lineup["formation"]})'
        )
    )
    for label in ("Ruolo", "Giocatore", "Prob.", "Conf."):
        table.add_column(label)
    for row in lineup["starters"]:
        table.add_row(
            _position(row["position"]),
            row["player"],
            f'{row["starter_probability"]}%',
            f'{row["confidence_label"]} '
            f'({row["confidence"]}%)',
        )
    console.print(table)


def _next_match(row):
    if not row:
        console.print(
            "[yellow]Prossima partita non disponibile.[/yellow]"
        )
        return

    console.print(Panel(
        (
            f'{row["kickoff_at"]}\n'
            f'{row["home_team"]} - {row["away_team"]}\n'
            f'{row["competition"]} · '
            f'ID {row["external_match_id"]}'
        ),
        title="Prossima partita",
        border_style="cyan",
    ))


def _injuries(rows):
    table = Table(title="Indisponibili per infortunio")
    for label in (
        "Giocatore",
        "Problema",
        "Rientro",
        "Giorni",
        "Prossima",
    ):
        table.add_column(label)
    for row in rows:
        table.add_row(
            row["player"],
            row["injury_type"],
            row["end_date"] or "Non indicato",
            str(row["days"]),
            (
                "Disponibile previsto"
                if row.get("available_for_next_match")
                else "Indisponibile"
            ),
        )
    if rows:
        console.print(table)
    else:
        console.print("[green]Nessun infortunio aperto.[/green]")


def _schedule_load(result):
    if not result:
        return

    console.print(Panel(
        (
            f'Riposo: {result["rest_days"]} giorni · '
            f'gare 7/14g: '
            f'{result["matches_last_7_days"]}/'
            f'{result["matches_last_14_days"]} · '
            f'rischio: {result["team_rotation_risk"]}'
        ),
        title="Calendario e rotazioni",
        border_style="magenta",
    ))


def _availability(rows):
    if not rows:
        return

    table = Table(title="Altre indisponibilità")
    for label in (
        "Giocatore",
        "Stato",
        "Motivo",
        "Fino al",
        "Fonte",
    ):
        table.add_column(label)
    for row in rows:
        table.add_row(
            row["player"],
            row["status"],
            row["reason"] or "-",
            row["end_date"] or "Non indicato",
            row["source"],
        )
    console.print(table)


def _alternatives(rows):
    table = Table(title="Prime alternative")
    for label in ("Ruolo", "Giocatore", "Prob."):
        table.add_column(label)
    for row in rows:
        table.add_row(
            _position(row["position"]),
            row["player"],
            f'{row["starter_probability"]}%',
        )
    console.print(table)


def _position(value):
    return {
        "goalkeeper": "POR",
        "defender": "DIF",
        "midfielder": "CEN",
        "forward": "ATT",
    }.get(value, "-")
