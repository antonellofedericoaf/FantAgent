import argparse

from app.collectors.api_football.team_resolver import (
    ApiFootballTeamResolver,
)
from app.database.connection import SessionLocal
from app.database.models import MatchExternalIdentity
from app.services.api_football_import_service import (
    ApiFootballImportService,
)


def _team(value, season):
    return ApiFootballTeamResolver().resolve(value, season)


def _known_api_football_ids():
    db = SessionLocal()
    try:
        return {
            str(value)
            for (value,) in (
                db.query(MatchExternalIdentity.external_id)
                .filter(
                    MatchExternalIdentity.source == "api_football"
                )
                .all()
            )
        }
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--team", required=True)
    parser.add_argument("--season", required=True)
    args = parser.parse_args()
    team = _team(args.team, args.season)

    print(
        f"=== Aggiornamento {team.name} - {args.season} ===",
        flush=True,
    )
    known_ids = _known_api_football_ids()
    print(
        "[API-Football] Controllo eventi conclusi, formazioni "
        "e dettagli giocatori...",
        flush=True,
    )
    sofa = ApiFootballImportService().collect_team(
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
                f'[API-Football] Errore evento {event_id}: '
                f'{event["error"]}',
                flush=True,
            )
        else:
            label = "Aggiornata" if known else "Trovata nuova"
            print(
                f'[API-Football] {label}: {event["match"]}; '
                f'{event["players_saved"]} giocatori salvati.',
                flush=True,
            )
    if not new_events and not sofa["failed"]:
        print(
            "[API-Football] Nessuna nuova partita; "
            f"{len(refreshed_events)} eventi recenti ricontrollati.",
            flush=True,
        )
    print(
        "=== Completato: "
        f"{len(new_events)} nuove, "
        f"{len(refreshed_events)} aggiornate, "
        f'{sofa["failed"]} errori API-Football ===',
        flush=True,
    )
    return 1 if sofa["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
