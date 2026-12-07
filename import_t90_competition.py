"""Explicit import of foreign competition data. No live votes or Serie A domain writes."""
import argparse
import json
from pathlib import Path
from app.collectors.api_football.client import ApiFootballClient
from app.collectors.api_football.team_resolver import ApiFootballTeamResolver
from app.services.t90_competition_import_service import T90CompetitionImportService, COMPETITIONS
from app.services.t90_competition_store import T90CompetitionStore


def sync_game_catalogue(competition, season):
    if competition!="premier-league":
        return None
    from app.services.t90_league_scope import LeagueScope,current_scope
    from app.services.t90_premier_game_service import sync_premier_storage
    token=current_scope.set(LeagueScope())
    try:
        return sync_premier_storage(season)
    finally:
        current_scope.reset(token)


def main():
    parser = argparse.ArgumentParser(description="Import isolato Premier/Liga per T90 Leagues")
    parser.add_argument("--competition", choices=COMPETITIONS, required=True)
    parser.add_argument("--season", required=True)
    parser.add_argument("--max-requests", type=int, default=1000)
    parser.add_argument("--refresh", action="store_true", help="Rileggi anche le risposte ancora valide nella cache")
    parser.add_argument("--ratings-only", action="store_true", help="Ricalcola VT90 provvisori e quotazioni di prova dai dati locali, senza richieste API")
    parser.add_argument("--status", action="store_true", help="Solo inventario locale, senza richieste al provider")
    args = parser.parse_args()
    ApiFootballTeamResolver.season_year(args.season)
    store = T90CompetitionStore(COMPETITIONS[args.competition]["id"], args.season)
    if args.ratings_only:
        from app.services.t90_competition_rating_service import T90CompetitionRatingService
        from app.services.t90_quotation_service import T90QuotationService
        print(json.dumps({"ratings": T90CompetitionRatingService(args.competition,args.season).recompute(),
                          "quotations": T90QuotationService(args.competition,args.season).recompute(),
                          "game_catalogue":sync_game_catalogue(args.competition,args.season)},default=str))
        return
    if args.status:
        print(json.dumps(store.inventory(), default=str, ensure_ascii=False, indent=2))
        return
    if not 1 <= args.max_requests <= 7500:
        parser.error("--max-requests deve essere tra 1 e 7500; resta valida la quota giornaliera condivisa.")
    service = T90CompetitionImportService(args.competition, args.season, store=store,
        client=ApiFootballClient(max_requests=args.max_requests, minimum_interval=.6), refresh=args.refresh,
        progress=lambda event: print(json.dumps(event, default=str, ensure_ascii=False), flush=True))
    try:
        result = service.run()
    except Exception as error:
        # Never put connection strings or provider envelopes in operational logs.
        print(json.dumps({"status": "failed", "error_type": type(error).__name__,
                          "message": str(error) if isinstance(error, (ValueError, RuntimeError)) else "Errore interno: verificare lo stato dell’import."}, ensure_ascii=False), flush=True)
        raise SystemExit(1) from None
    if result["status"] == "completed":
        from app.services.t90_competition_rating_service import T90CompetitionRatingService
        from app.services.t90_quotation_service import T90QuotationService
        result["ratings"] = T90CompetitionRatingService(args.competition,args.season).recompute()
        result["quotations"] = T90QuotationService(args.competition,args.season).recompute()
        result["game_catalogue"] = sync_game_catalogue(args.competition,args.season)
    path = Path("data/api_football_checkpoints") / (args.competition+"-"+args.season+"-last-result.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, default=str, ensure_ascii=False, indent=2)+"\n")
    print(json.dumps(result, default=str, ensure_ascii=False), flush=True)
    if result["status"] != "completed":
        raise SystemExit(2 if result["status"] == "quota_paused" else 1)


if __name__ == "__main__":
    main()
