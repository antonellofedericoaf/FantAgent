from datetime import date
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from app.services.player_summary_service import (
    PlayerSummaryService,
)


console = Console()


def summary(
    team: str,
    player: Optional[str] = typer.Option(
        None,
        "--player",
        help="Filtra per nome o cognome del giocatore.",
    ),
    season: Optional[str] = typer.Option(
        None,
        "--season",
        help="Stagione calcistica, ad esempio 2026-2027.",
    ),
    friendlies_only: bool = typer.Option(
        False,
        "--friendlies-only",
        help="Considera soltanto le amichevoli.",
    ),
    official_only: bool = typer.Option(
        False,
        "--official-only",
        help="Considera soltanto le competizioni ufficiali.",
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
    sort_by: str = typer.Option(
        "minutes",
        "--sort",
        help=(
            "Ordinamento: minutes, appearances, starts, "
            "goals, rating o saves."
        ),
    ),
    limit: Optional[int] = typer.Option(
        None,
        "--limit",
        min=1,
        help="Mostra soltanto i primi N giocatori.",
    ),
):
    """Mostra il riepilogo dei giocatori salvati."""

    _validate_dates(from_date, to_date)
    _validate_competitions(
        friendlies_only,
        official_only,
    )
    scope = _validate_scope(scope)

    service = PlayerSummaryService()

    if sort_by not in service.SORT_FIELDS:
        raise typer.BadParameter(
            "Valori ammessi: "
            + ", ".join(service.SORT_FIELDS),
            param_hint="--sort",
        )

    rows = service.summarize(
        team_name=team,
        player_name=player,
        season=season,
        friendlies_only=friendlies_only,
        official_only=official_only,
        competition_scope=scope,
        from_date=from_date,
        to_date=to_date,
        sort_by=sort_by,
    )

    if limit:
        rows = rows[:limit]

    if not rows:
        console.print(
            "[yellow]Nessun dato trovato.[/yellow]"
        )
        return

    table = Table(
        title=f"Riepilogo giocatori — {team}"
    )

    columns = (
        ("Giocatore", None),
        ("Ruolo", None),
        ("PG", "right"),
        ("Tit.", "right"),
        ("Sub.", "right"),
        ("Min.", "right"),
        ("Media", "right"),
        ("% Tit.", "right"),
        ("G", "right"),
        ("A", "right"),
        ("Voto", "right"),
        ("Parate", "right"),
        ("NC", "right"),
        ("Inf.", "right"),
        ("Squal.", "right"),
        ("Stato", None),
        ("Fonte stato", None),
    )

    for label, justify in columns:
        table.add_column(
            label,
            justify=justify,
        )

    for row in rows:
        table.add_row(
            row["player"],
            _position(row["position"]),
            str(row["appearances"]),
            str(row["starts"]),
            str(row["substitute_appearances"]),
            str(row["minutes"]),
            _value(row["average_minutes"]),
            _percentage(row["starter_percentage"]),
            str(row["goals"]),
            str(row["assists"]),
            _value(row["average_rating"]),
            _value(row["saves"]),
            str(row["not_called"]),
            str(row["injured"]),
            str(row["suspended"]),
            _status_label(row["current_status"]),
            _status_source(row),
        )

    console.print(table)
    console.print(
        f"[green]Giocatori trovati: {len(rows)}[/green]"
    )


def _validate_dates(*values):
    for value in values:
        if not value:
            continue
        try:
            date.fromisoformat(value)
        except ValueError as error:
            raise typer.BadParameter(
                "Usa il formato YYYY-MM-DD."
            ) from error


def _value(value):
    return "-" if value is None else str(value)


def _percentage(value):
    return "-" if value is None else f"{value}%"


def _position(value):
    return {
        "goalkeeper": "POR",
        "defender": "DIF",
        "midfielder": "CEN",
        "forward": "ATT",
    }.get(value, "-")


def _status_label(value):
    return {
        "active": "Attivo",
        "injured": "Infortunato",
        "suspended": "Squalificato",
        "not_called": "Non convocato",
        "unused_bench": "Panchina",
        "unknown": "Sconosciuto",
    }.get(value, value)


def _status_source(row):
    if row["availability_source"] == "injury_history":
        checked = row["availability_checked_at"]
        return (
            "Infortuni "
            + checked.strftime("%Y-%m-%d")
        )
    return "Partite"


def _validate_competitions(
    friendlies_only,
    official_only,
):
    if friendlies_only and official_only:
        raise typer.BadParameter(
            "Scegli uno solo tra --friendlies-only "
            "e --official-only."
        )


def _validate_scope(value):
    normalized = value.casefold()
    if normalized not in {"club", "national", "all"}:
        raise typer.BadParameter(
            "Valori ammessi: club, national, all.",
            param_hint="--scope",
        )
    return normalized
