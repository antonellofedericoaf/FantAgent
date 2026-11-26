import json
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from app.services.api_football_league_import_service import (
    ApiFootballLeagueImportService,
)


console = Console()


def collect_api_football_league(
    league: str,
    season: str = typer.Option(..., "--season"),
    since: Optional[str] = typer.Option(
        None,
        "--since",
        help="Considera eventi dal giorno YYYY-MM-DD.",
    ),
    full: bool = typer.Option(
        False,
        "--full",
        help="Ricontrolla tutti gli eventi della stagione.",
    ),
    resume: bool = typer.Option(
        False,
        "--resume",
        help="Riprende il checkpoint saltando le squadre complete.",
    ),
    team_limit: Optional[int] = typer.Option(
        None,
        "--team-limit",
        min=1,
    ),
    event_limit: Optional[int] = typer.Option(
        None,
        "--event-limit",
        min=1,
        help="Numero massimo di nuovi eventi per squadra.",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Mostra il delta senza importare partite.",
    ),
    json_output: bool = typer.Option(False, "--json"),
):
    """Importa il delta API-Football di un campionato."""

    try:
        result = ApiFootballLeagueImportService().collect(
            league=league,
            season=season,
            since=since,
            full=full,
            resume=resume,
            team_limit=team_limit,
            event_limit=event_limit,
            dry_run=dry_run,
            progress=(
                None if json_output else _progress
            ),
        )
    except (ValueError, RuntimeError) as error:
        raise typer.BadParameter(str(error)) from error

    if json_output:
        console.print_json(json.dumps(
            result,
            ensure_ascii=False,
            default=str,
        ))
        if result.get("status") == "partial":
            raise typer.Exit(1)
        return

    table = Table(title="Import API-Football campionato")
    table.add_column("Modalita")
    table.add_column("Squadre", justify="right")
    table.add_column("Selezionate", justify="right")
    table.add_column("Importate", justify="right")
    table.add_column("Fallite", justify="right")
    table.add_row(
        result["mode"],
        str(result["teams"]),
        str(result["selected"]),
        str(result["imported"]),
        str(result["failed"]),
    )
    console.print(table)
    console.print(f'Checkpoint: {result["checkpoint"]}')
    if result.get("status") == "partial":
        raise typer.Exit(1)


def _progress(index, total, row):
    console.print(
        f'[{index}/{total}] {row["team"]}: '
        f'{row["status"]} - '
        f'{row.get("selected", 0)} selezionate, '
        f'{row.get("imported", 0)} importate'
    )
    if row.get("error"):
        console.print(f'  Errore: {row["error"]}')
        return
    selected = row.get("events") or []
    if not row.get("selected", 0) and not row.get("failed", 0):
        console.print(
            f'  Controllati {row.get("events_found", 0)} eventi: '
            "nessuna novita."
        )
        return
    for event in selected:
        if event.get("error"):
            console.print(
                f'  Errore evento {event.get("event_id")}: '
                f'{event["error"]}'
            )
        else:
            console.print(
                f'  Aggiornata {event.get("match")} '
                f'(evento {event.get("event_id")}).'
            )
