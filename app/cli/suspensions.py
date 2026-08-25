from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from app.services.disciplinary_service import (
    DisciplinaryService,
)


console = Console()


def suspensions(
    team: Optional[str] = typer.Option(
        None,
        "--team",
    ),
    season: Optional[str] = typer.Option(
        None,
        "--season",
    ),
    collect: bool = typer.Option(
        False,
        "--collect",
        help="Raccoglie l'ultimo comunicato ufficiale.",
    ),
    url: Optional[str] = typer.Option(
        None,
        "--url",
        help="URL di uno specifico articolo Lega Serie A.",
    ),
):
    """Raccoglie e mostra le squalifiche ufficiali."""

    if url and not collect:
        raise typer.BadParameter(
            "--url richiede --collect."
        )

    service = DisciplinaryService()
    if collect:
        try:
            result = service.collect(url)
        except (ValueError, RuntimeError) as exc:
            raise typer.BadParameter(str(exc)) from exc
        console.print(
            "[green]Comunicato elaborato:[/green] "
            f'{result["season"]} · '
            f'{result["matchday"]}ª giornata · '
            f'{result["inserted"]} inserite, '
            f'{result["updated"]} aggiornate · '
            f'{result["availability_events"]} '
            "eventi calendario."
        )
        if result["unmatched"]:
            console.print(
                "[yellow]Non associati:[/yellow] "
                + ", ".join(
                    f'{row["player"]} ({row["team"]})'
                    for row in result["unmatched"]
                )
            )
        if result["pending_fixtures"]:
            console.print(
                "[yellow]Calendario insufficiente:[/yellow] "
                + ", ".join(
                    result["pending_fixtures"]
                )
            )

    rows = service.find(
        team_name=team,
        season=season,
    )
    table = Table(title="Squalifiche ufficiali")
    for label in (
        "Giocatore",
        "Squadra",
        "Stagione",
        "Giornata",
        "Turni",
        "Decisione",
        "Fonte",
    ):
        table.add_column(label)
    for row in rows:
        table.add_row(
            row["player"],
            row["team"],
            row["season"] or "-",
            str(row["matchday"] or "-"),
            str(row["matches"]),
            row["decision_date"],
            row["source_url"],
        )
    console.print(table)
    console.print(
        f"[green]Squalifiche: {len(rows)}[/green]"
    )
