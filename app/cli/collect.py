from datetime import date
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table
from app.services.collect_service import CollectService


console = Console()


def collect(
    name: str,
    season: Optional[str] = typer.Option(
        None,
        "--season",
        help="Stagione calcistica, ad esempio 2026-2027.",
    ),
    friendlies_only: bool = typer.Option(
        False,
        "--friendlies-only",
        help="Mantiene soltanto le partite amichevoli.",
    ),
    official_only: bool = typer.Option(
        False,
        "--official-only",
        help="Mantiene soltanto le competizioni ufficiali.",
    ),
    scope: str = typer.Option(
        "club",
        "--scope",
        help="Ambito: club, national o all.",
    ),
    from_date: Optional[str] = typer.Option(
        None,
        "--from-date",
        help="Data iniziale inclusa (YYYY-MM-DD).",
    ),
    to_date: Optional[str] = typer.Option(
        None,
        "--to-date",
        help="Data finale inclusa (YYYY-MM-DD).",
    ),
    player_matches: bool = typer.Option(
        False,
        "--player-matches",
        help="Raccoglie anche lo storico partite dei giocatori.",
    ),
    player_limit: Optional[int] = typer.Option(
        None,
        "--player-limit",
        min=1,
        help="Limita i profili giocatore da elaborare.",
    ),
    player_name: Optional[str] = typer.Option(
        None,
        "--player",
        help="Elabora soltanto il giocatore indicato.",
    ),
    injuries: bool = typer.Option(
        False,
        "--injuries",
        help="Raccoglie anche lo storico infortuni.",
    ),
    incremental: bool = typer.Option(
        False,
        "--incremental",
        help=(
            "Modalità rapida: aggiorna rosa e parte da "
            "3 giorni prima dell'ultima partita salvata; "
            "salta gli infortuni controllati di recente."
        ),
    ),
    retries: int = typer.Option(
        2,
        "--retries",
        min=0,
        max=5,
        help="Numero di nuovi tentativi per ogni profilo fallito.",
    ),
    delay: float = typer.Option(
        1.0,
        "--delay",
        min=0,
        max=30,
        help="Pausa in secondi tra due profili giocatore.",
    ),
):
    """
    Raccoglie dati per una squadra
    """

    for option_name, value in (
        ("--from-date", from_date),
        ("--to-date", to_date),
    ):
        if value:
            try:
                date.fromisoformat(value)
            except ValueError as error:
                raise typer.BadParameter(
                    "Usa il formato YYYY-MM-DD.",
                    param_hint=option_name,
                ) from error

    if friendlies_only and official_only:
        raise typer.BadParameter(
            "Scegli uno solo tra --friendlies-only "
            "e --official-only."
        )

    scope = _validate_scope(scope)

    console.print(
        f"[green]Avvio raccolta dati per:[/green] {name}"
    )

    service = CollectService()

    collect_player_matches = (
        player_matches
        or season is not None
        or friendlies_only
        or official_only
        or from_date is not None
        or to_date is not None
        or (
            player_name is not None
            and not injuries
        )
    )

    if collect_player_matches:
        console.print(
            "[cyan]Raccolta delle partite dei giocatori attiva.[/cyan]"
        )

    result = service.collect_team(
        name,
        collect_player_matches=collect_player_matches,
        season=season,
        friendlies_only=friendlies_only,
        official_only=official_only,
        competition_scope=scope,
        from_date=from_date,
        to_date=to_date,
        player_limit=player_limit,
        player_name=player_name,
        collect_injuries=injuries,
        incremental=incremental,
        retries=retries,
        delay=delay,
    )

    _print_collection_report(result)


def _validate_scope(value):
    normalized = value.casefold()

    if normalized not in {
        "club",
        "national",
        "all",
    }:
        raise typer.BadParameter(
            "Valori ammessi: club, national, all.",
            param_hint="--scope",
        )

    return normalized


def _print_collection_report(result):
    table = Table(title="Riepilogo raccolta")
    table.add_column("Voce")
    table.add_column("Valore", justify="right")

    rows = (
        ("Squadra", result.get("team", "-")),
        ("Giocatori selezionati", result.get("players_selected", 0)),
        ("Profili completati", result.get("players_succeeded", 0)),
        ("Profili falliti", len(result.get("player_errors", []))),
        ("Partite lette", result.get("matches_collected", 0)),
        ("Partite inserite", result.get("match_rows_inserted", 0)),
        ("Partite aggiornate", result.get("match_rows_updated", 0)),
        ("Infortuni letti", result.get("injuries_collected", 0)),
    )

    for label, value in rows:
        table.add_row(label, str(value))

    console.print(table)

    errors = result.get("player_errors", [])
    if not errors:
        console.print(
            "[green]Raccolta completata senza errori.[/green]"
        )
        return

    error_table = Table(title="Profili da riprovare")
    error_table.add_column("Giocatore")
    error_table.add_column("Fase")
    error_table.add_column("Tentativi", justify="right")
    error_table.add_column("Errore")

    for error in errors:
        error_table.add_row(
            error.get("player", "-"),
            error.get("stage", "-"),
            str(error.get("attempts", "-")),
            error.get("error", "-"),
        )

    console.print(error_table)
    console.print(
        "[yellow]Puoi rilanciare lo stesso comando: "
        "i dati già salvati non saranno duplicati.[/yellow]"
    )
