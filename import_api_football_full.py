"""Explicit CLI for all covered Serie A statistics and resumable provider snapshots."""
import argparse
import json
from pathlib import Path
from app.collectors.api_football.client import ApiFootballClient
from app.services.api_football_bulk_service import ApiFootballBulkService
from app.services.api_football_dataset_store import ApiFootballDatasetStore


def main():
    parser=argparse.ArgumentParser(description="Import completo API-Football, con cache e ripresa senza duplicati")
    parser.add_argument("--season", action="append", dest="seasons", help="YYYY-YYYY; ripetibile, nell'ordine desiderato")
    parser.add_argument("--max-requests", type=int, default=7500)
    parser.add_argument("--refresh", action="store_true", help="Rileggi anche risposte gia acquisite")
    parser.add_argument("--incremental", action="store_true", help="Aggiorna dati variabili con scadenze differenziate; conserva lo storico completo")
    parser.add_argument("--all-competitions", action="store_true", help="Importa anche coppe e amichevoli delle squadre Serie A")
    parser.add_argument("--profiles-only", action="store_true", help="Completa soltanto profili dei calciatori gia importati")
    parser.add_argument("--status", action="store_true", help="Mostra inventario locale senza richieste API")
    args=parser.parse_args()
    store=ApiFootballDatasetStore()
    if args.status:
        print(json.dumps(store.inventory(),ensure_ascii=False,indent=2,default=str));return
    if not args.seasons:
        parser.error("Indica almeno una --season")
    client=ApiFootballClient(max_requests=args.max_requests,minimum_interval=.24)
    if args.all_competitions and args.profiles_only:
        parser.error("--all-competitions e --profiles-only non sono combinabili")
    service_type=ApiFootballBulkService
    if args.all_competitions:
        from app.services.api_football_all_competitions_service import ApiFootballAllCompetitionsService
        service_type=ApiFootballAllCompetitionsService
    service=service_type(client=client,store=store,refresh=args.refresh,incremental=args.incremental)
    result=service.run(args.seasons,profiles_only=args.profiles_only)
    path=Path("data/api_football_checkpoints/"+("all-competitions-last-result.json" if args.all_competitions else "bulk-last-result.json"))
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="inventory"},ensure_ascii=False,default=str))
    if result["status"]!="completed":
        raise SystemExit(2 if result["status"]=="quota_paused" else 1)


if __name__=="__main__":
    main()
