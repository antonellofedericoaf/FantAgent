import argparse

from app.collectors.sofascore.team_resolver import (
    SofascoreTeamResolver,
)
from app.database.connection import SessionLocal
from app.database.models import MatchExternalIdentity
from app.services.collect_service import CollectService
from app.services.sofascore_import_service import (
    SofascoreImportService,
)


def _team(value):
    requested = value.casefold().strip()
    for candidate in SofascoreTeamResolver().league("Serie-A"):
        if candidate.name.casefold() == requested:
            return candidate
    raise ValueError(f"Squadra non configurata: {value}")


def _known_sofascore_ids():
    db = SessionLocal()
    try:
        return {
            str(value)
            for (value,) in (
                db.query(MatchExternalIdentity.external_id)
                .filter(
                    MatchExternalIdentity.source == "sofascore"
                )
                .all()
            )
        }
    finally:
        db.close()


def _diretta_log(result):
    print(
        "[Diretta] Controllo completato: "
        f'{result["fixtures_collected"]} fixture lette, '
        f'{result["players_processed"]} profili aggiornati.',
        flush=True,
    )
    new_matches = result.get("new_completed_matches", 0)
    changed = (
        result.get("match_rows_inserted", 0)
        + result.get("match_rows_updated", 0)
        + result.get("fixture_rows_updated", 0)
    )
    if new_matches:
        print(
            f"[Diretta] Trovate {new_matches} nuove partite "
            "concluse; aggiornamento dei tabellini completato.",
            flush=True,
        )
    elif changed:
        print(
            "[Diretta] Nessuna nuova partita conclusa; "
            f"{changed} record esistenti aggiornati.",
            flush=True,
        )
    else:
        print("[Diretta] Nessuna novita trovata.", flush=True)
    for error in result.get("player_errors") or []:
        print(
            f'[Diretta] Errore {error.get("player", "-")}: '
            f'{error.get("error")}',
            flush=True,
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--team", required=True)
    parser.add_argument("--season", required=True)
    args = parser.parse_args()
    team = _team(args.team)

    print(
        f"=== Aggiornamento {team.name} - {args.season} ===",
        flush=True,
    )
    print(
        "[Diretta] Controllo rosa, fixture e nuove partite...",
        flush=True,
    )
    diretta = CollectService().collect_team(
        team.name,
        collect_player_matches=True,
        season=args.season,
        incremental=True,
    )
    _diretta_log(diretta)

    known_ids = _known_sofascore_ids()
    print(
        "[SofaScore] Controllo eventi conclusi, formazioni "
        "e dettagli giocatori...",
        flush=True,
    )
    sofa = SofascoreImportService().collect_team(
        team_id=team.team_id,
        team_url=team.url,
        season=args.season,
        limit=10,
    )
    new_events = []
    refreshed_events = []
    for event in sofa["events"]:
        event_id = str(event.get("event_id"))
        known = event_id in known_ids
        (refreshed_events if known else new_events).append(event)
        if event.get("error"):
            print(
                f'[SofaScore] Errore evento {event_id}: '
                f'{event["error"]}',
                flush=True,
            )
        else:
            label = "Aggiornata" if known else "Trovata nuova"
            print(
                f'[SofaScore] {label}: {event["match"]}; '
                f'{event["players_saved"]} giocatori salvati.',
                flush=True,
            )
    if not new_events:
        print(
            "[SofaScore] Nessuna nuova partita; "
            f"{len(refreshed_events)} eventi recenti ricontrollati.",
            flush=True,
        )
    print(
        "=== Completato: "
        f"{len(new_events)} nuove, "
        f"{len(refreshed_events)} aggiornate, "
        f'{sofa["failed"]} errori SofaScore ===',
        flush=True,
    )
    return 1 if sofa["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
