from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from app.services.fixture_service import FixtureService


console = Console()


def fixtures(
    team: str,
    season: Optional[str] = typer.Option(None, "--season"),
    scope: str = typer.Option("club", "--scope"),
    limit: int = typer.Option(20, "--limit", min=1),
):
    """Mostra le prossime partite salvate."""

    scope = scope.casefold()
    if scope not in {"club", "national", "all"}:
        raise typer.BadParameter(
            "Valori ammessi: club, national, all.",
            param_hint="--scope",
        )

    rows = FixtureService().find(
        team_name=team,
        season=season,
        competition_scope=scope,
        limit=limit,
    )
    table = Table(title=f"Prossime partite — {team}")
    for label in (
        "Data",
        "Competizione",
        "Casa",
        "Trasferta",
        "Tipo",
        "ID",
    ):
        table.add_column(label)

    for row in rows:
        table.add_row(
            row["kickoff_at"] or row["date"],
            row["competition"],
            row["home_team"],
            row["away_team"],
            "Amichevole" if row["is_friendly"] else "Ufficiale",
            row["external_match_id"],
        )

    console.print(table)
    console.print(
        f"[green]Partite trovate: {len(rows)}[/green]"
    )
