from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from app.services.schedule_load_service import (
    ScheduleLoadService,
)


console = Console()


def schedule_load(
    team: str,
    season: Optional[str] = typer.Option(None, "--season"),
    target_match: Optional[str] = typer.Option(
        None,
        "--target-match",
        help="ID esterno; per default usa la prossima partita.",
    ),
    limit: int = typer.Option(20, "--limit", min=1),
):
    """
    Analizza recupero, carico e rischio rotazione.
    """
    try:
        result = ScheduleLoadService().analyze(
            team_name=team,
            target_external_match_id=target_match,
            season=season,
        )
    except ValueError as error:
        raise typer.BadParameter(str(error)) from error

    console.print(Panel(
        (
            f'Target: {result["target_date"]}\n'
            f'Ultima partita: '
            f'{result["last_match_date"] or "-"}\n'
            f'Riposo: {result["rest_days"]} giorni\n'
            f'Gare 7/14 giorni: '
            f'{result["matches_last_7_days"]}/'
            f'{result["matches_last_14_days"]}\n'
            f'Rischio squadra: '
            f'{result["team_rotation_risk"]}'
        ),
        title=f"Carico calendario — {team}",
    ))

    table = Table(title="Carico individuale")
    for label in (
        "Giocatore",
        "Min. 7g",
        "Min. 14g",
        "Tit. 7g",
        "Tit. 14g",
        "Rischio",
    ):
        table.add_column(label)

    for row in result["players"][:limit]:
        table.add_row(
            row["player"],
            str(row["minutes_last_7_days"]),
            str(row["minutes_last_14_days"]),
            str(row["starts_last_7_days"]),
            str(row["starts_last_14_days"]),
            row["rotation_risk"],
        )

    console.print(table)
