from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from app.services.starter_prediction_service import (
    StarterPredictionService,
)
from app.services.fixture_service import FixtureService


console = Console()
POSITIONS = {
    "por": "goalkeeper",
    "dif": "defender",
    "cen": "midfielder",
    "att": "forward",
}


def predict_starters(
    team: str,
    season: Optional[str] = typer.Option(None, "--season"),
    position: Optional[str] = typer.Option(
        None,
        "--position",
        help="Ruolo: POR, DIF, CEN o ATT.",
    ),
    friendlies_only: bool = typer.Option(
        False,
        "--friendlies-only",
    ),
    official_only: bool = typer.Option(
        False,
        "--official-only",
    ),
    scope: str = typer.Option("club", "--scope"),
    include_no_data: bool = typer.Option(
        False,
        "--include-no-data",
        help="Include anche i giocatori senza campione.",
    ),
    save: bool = typer.Option(
        False,
        "--save",
        help="Salva uno snapshot delle previsioni.",
    ),
    target_match: Optional[str] = typer.Option(
        None,
        "--target-match",
        help="ID esterno della partita bersaglio.",
    ),
    next_match: bool = typer.Option(
        False,
        "--next-match",
        help="Associa automaticamente la prossima partita.",
    ),
    limit: int = typer.Option(20, "--limit", min=1),
):
    """Stima la probabilità iniziale di titolarità."""

    if friendlies_only and official_only:
        raise typer.BadParameter(
            "Scegli un solo filtro competizione."
        )
    scope = scope.casefold()
    if scope not in {"club", "national", "all"}:
        raise typer.BadParameter(
            "Valori ammessi: club, national, all.",
            param_hint="--scope",
        )

    normalized_position = None
    if target_match and next_match:
        raise typer.BadParameter(
            "Scegli --target-match oppure --next-match."
        )
    if save and position:
        raise typer.BadParameter(
            "Uno snapshot deve includere tutta la rosa; "
            "rimuovi --position.",
            param_hint="--position",
        )
    if (target_match or next_match) and not save:
        raise typer.BadParameter(
            "L'associazione partita richiede --save."
        )
    if next_match:
        fixtures = FixtureService().find(
            team_name=team,
            season=season,
            competition_scope=scope,
            limit=1,
        )
        if not fixtures:
            raise typer.BadParameter(
                "Nessuna prossima partita salvata."
            )
        target_match = fixtures[0][
            "external_match_id"
        ]
    if position:
        normalized_position = POSITIONS.get(
            position.casefold()
        )
        if normalized_position is None:
            raise typer.BadParameter(
                "Valori ammessi: POR, DIF, CEN, ATT.",
                param_hint="--position",
            )

    try:
        rows = StarterPredictionService().predict(
            team_name=team,
            season=season,
            position=normalized_position,
            friendlies_only=friendlies_only,
            official_only=official_only,
            competition_scope=scope,
            include_no_data=include_no_data,
            save_snapshot=save,
            target_external_match_id=target_match,
            limit=limit,
        )
    except ValueError as error:
        raise typer.BadParameter(str(error)) from error

    table = Table(
        title=f"Probabilità titolarità — {team}"
    )
    for label in (
        "#",
        "Giocatore",
        "Ruolo",
        "Prob.",
        "Base",
        "Tit. ultime 5",
        "Tit. ultime 10",
        "Pres. ultime 10",
        "Conf.",
        "Campione",
        "Stato",
    ):
        table.add_column(label)

    for index, row in enumerate(rows, start=1):
        table.add_row(
            str(index),
            row["player"],
            _position(row["position"]),
            f'{row["starter_probability"]}%',
            f'{row["base_probability"]}%',
            f'{row["recent_starts"]}%',
            f'{row["starts_10"]}%',
            f'{row["appearances_10"]}%',
            (
                f'{row["confidence_label"]} '
                f'({row["confidence"]}%)'
            ),
            (
                f'CLUB {row["current_team_sample_size"]} '
                f'+ PREC {row["previous_team_sample_size"]}'
            ),
            _status(row["current_status"]),
        )

    console.print(table)
    console.print(
        "[dim]Modello euristico v1.3; privilegia le ultime quattro "
        "partite e la stagione corrente. Lo storico della squadra "
        "precedente ha un peso ridotto. Gli infortuni azzerano la "
        "probabilità senza "
        "modificare la base sportiva.[/dim]"
    )


def _position(value):
    return {
        "goalkeeper": "POR",
        "defender": "DIF",
        "midfielder": "CEN",
        "forward": "ATT",
    }.get(value, "-")


def _status(value):
    return {
        "active": "Attivo",
        "injured": "Infortunato",
        "suspended": "Squalificato",
        "not_called": "Non convocato",
        "unused_bench": "Panchina",
        "unknown": "Sconosciuto",
    }.get(value, value)
