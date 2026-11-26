import json

import typer
from rich.console import Console
from rich.panel import Panel

from app.services.api_football_import_service import (
    ApiFootballImportService,
)


console = Console()


def collect_api_football(
    event_url: str,
    json_output: bool = typer.Option(False, "--json"),
):
    """Importa lineup e statistiche di un evento API-Football."""

    result = ApiFootballImportService().collect_event(event_url)
    if json_output:
        console.print_json(json.dumps(
            result,
            ensure_ascii=False,
            default=str,
        ))
        return
    console.print(Panel(
        (
            f'{result["match"]}\n'
            f'Evento: {result["event_id"]} · '
            f'collegamento: {result["matched_by"]}\n'
            f'Lineup: {result["lineups_available"]} · '
            f'statistiche: {result["statistics_available"]}\n'
            f'Giocatori salvati: {result["players_saved"]}\n'
            f'Con statistiche individuali: '
            f'{result["players_with_statistics"]}\n'
            f'Moduli: {result["formations"]}'
        ),
        title="Import API-Football",
    ))


def collect_api_football_team(
    team_url: str,
    team_id: int = typer.Option(..., "--team-id"),
    season: str = typer.Option(..., "--season"),
    limit: int = typer.Option(10, "--limit", min=1),
    json_output: bool = typer.Option(False, "--json"),
):
    """Importa gli ultimi eventi conclusi di una squadra API-Football."""

    result = ApiFootballImportService().collect_team(
        team_id=team_id,
        team_url=team_url,
        season=season,
        limit=limit,
    )
    if json_output:
        console.print_json(json.dumps(
            result,
            ensure_ascii=False,
            default=str,
        ))
        return
    console.print(
        f'Eventi trovati: {result["events_found"]} · '
        f'selezionati: {result["events_selected"]} · '
        f'importati: {result["imported"]} · '
        f'falliti: {result["failed"]}'
    )
