from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from app.services.league_collect_service import (
    LeagueCollectService,
)


console = Console()


def collect_league(
    league: str,
    season: Optional[str] = typer.Option(
        None,
        "--season",
        help="Stagione YYYY-YYYY.",
    ),
    full: bool = typer.Option(
        False,
        "--full",
        help=(
            "Raccoglie partite, infortuni, calendario, "
            "ruoli tattici e audit."
        ),
    ),
    skip_injuries: bool = typer.Option(
        False, "--skip-injuries", help="Usa gli infortuni API-Football senza visitarne lo storico Diretta.",
    ),
    previous_season: bool = typer.Option(
        False,
        "--previous-season",
        help="Include la stagione precedente ufficiale.",
    ),
    incremental: bool = typer.Option(
        False,
        "--incremental",
        help=(
            "Aggiorna ogni giocatore dall'ultima "
            "partita già salvata."
        ),
    ),
    resume: bool = typer.Option(
        False,
        "--resume",
        help="Salta le squadre completate nel checkpoint.",
    ),
    discover_only: bool = typer.Option(
        False,
        "--discover-only",
        help="Mostra le squadre senza raccogliere dati.",
    ),
    team_limit: Optional[int] = typer.Option(
        None,
        "--team-limit",
        min=1,
    ),
    player_limit: Optional[int] = typer.Option(
        None,
        "--player-limit",
        min=1,
        help="Limita i giocatori per squadra.",
    ),
    retries: int = typer.Option(
        2,
        "--retries",
        min=0,
        max=5,
    ),
    delay: float = typer.Option(
        1.0,
        "--delay",
        min=0,
        max=30,
        help="Pausa tra giocatori.",
    ),
    team_delay: float = typer.Option(
        2.0,
        "--team-delay",
        min=0,
        max=60,
        help="Pausa tra squadre.",
    ),
):
    """Raccoglie tutte le squadre di un campionato."""

    if previous_season and not season:
        raise typer.BadParameter(
            "--previous-season richiede --season."
        )
    if previous_season and incremental:
        raise typer.BadParameter(
            "--incremental non è compatibile con "
            "--previous-season."
        )

    service = LeagueCollectService()
    try:
        if discover_only:
            teams = service.discover(league)
            if team_limit:
                teams = teams[:team_limit]
            _print_discovery(league, teams)
            return

        result = service.collect(
            league_name=league,
            season=season,
            full=full,
            skip_injuries=skip_injuries,
            previous_season=previous_season,
            incremental=incremental,
            resume=resume,
            team_limit=team_limit,
            player_limit=player_limit,
            retries=retries,
            delay=delay,
            team_delay=team_delay,
            progress=_progress,
        )
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc

    _print_report(result)


def _progress(index, total, row):
    color = {
        "completed": "green",
        "failed": "red",
        "partial": "yellow",
        "skipped": "yellow",
    }.get(row["status"], "white")
    console.print(
        f"[{color}][{index}/{total}] "
        f'{row["team"]}: {row["status"]}'
        f"[/{color}]"
    )
    if row.get("error"):
        console.print(f'  [red]{row["error"]}[/red]')
    if row["status"] == "skipped":
        console.print(
            "  Checkpoint gia completato: nessun controllo eseguito."
        )
        return
    if row["status"] not in {"completed", "partial"}:
        return
    new_matches = row.get("new_completed_matches", 0)
    inserted = row.get("match_rows_inserted", 0)
    updated = row.get("match_rows_updated", 0)
    fixtures = row.get("fixture_rows_updated", 0)
    missing_ratings = row.get("matches_missing_ratings", 0)
    if missing_ratings:
        console.print(f"  Recupero voti Diretta: {missing_ratings} risultati già nel calendario ma privi di voti della squadra.")
    if new_matches:
        console.print(
            f"  Trovate {new_matches} nuove partite concluse; "
            f"{inserted} righe inserite e {updated} aggiornate."
        )
    elif inserted or updated or fixtures:
        console.print(
            "  Nessuna nuova partita conclusa; aggiornati "
            f"{inserted} righe inserite, {updated} aggiornate e {fixtures} fixture ricontrollate."
        )
    elif not missing_ratings:
        console.print(
            "  Controllo completato: nessuna novita trovata."
        )


def _print_discovery(league, teams):
    table = Table(title=f"Squadre — {league}")
    table.add_column("#", justify="right")
    table.add_column("Squadra")
    table.add_column("URL")
    for index, team in enumerate(teams, start=1):
        table.add_row(
            str(index),
            team.name,
            team.url,
        )
    console.print(table)
    console.print(
        f"[green]Squadre trovate: {len(teams)}[/green]"
    )


def _print_report(result):
    table = Table(title="Raccolta campionato")
    table.add_column("Voce")
    table.add_column("Valore", justify="right")
    for label, key in (
        ("Campionato", "league"),
        ("Stagione", "season"),
        ("Squadre", "teams_discovered"),
        ("Completate", "completed"),
        ("Saltate", "skipped"),
        ("Parziali", "partial"),
        ("Fallite", "failed"),
        ("Checkpoint", "checkpoint"),
    ):
        value = result.get(key)
        table.add_row(
            label,
            str(
                "-"
                if value is None or value == ""
                else value
            ),
        )
    console.print(table)
