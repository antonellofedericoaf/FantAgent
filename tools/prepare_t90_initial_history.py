"""Explicit initial-price history preparation. Resumes cached players, shares the 7500/day quota."""
import argparse,json,sys
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from sqlalchemy import text
from app.database.connection import engine
from app.services.t90_initial_inputs import initial_targets
from app.services.t90_historical_fetcher import T90HistoricalFetcher
from app.services.t90_competition_import_service import LOCK_KEY
from app.collectors.api_football.client import ApiFootballClient,ApiFootballQuotaError,ApiFootballError


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--competition",choices=["serie-a","premier-league"],required=True)
    parser.add_argument("--season",default="2026-2027")
    parser.add_argument("--max-requests",type=int,default=1000)
    parser.add_argument("--history-year",type=int,help="Completed historical season starting year; default is previous season.")
    parser.add_argument("--complete-player-year",action="store_true",help="Fetch all prior-year spells even when a local league cache already exists.")
    args=parser.parse_args()
    history_year=args.history_year if args.history_year is not None else int(args.season[:4])-1
    if not 2000<=history_year<int(args.season[:4]):
        parser.error("--history-year must precede the target season.")
    client=ApiFootballClient(max_requests=args.max_requests,minimum_interval=.4)
    result={"competition":args.competition,"season":args.season,"history_year":history_year,"counts":{},"status":"running"}
    counts=Counter()
    with engine.connect() as lock:
        acquired=lock.execute(text("SELECT pg_try_advisory_lock(:key)"),{"key":LOCK_KEY}).scalar()
        lock.commit()
        if not acquired:raise RuntimeError("Importazione già in corso.")
        try:
            targets,cutoff=initial_targets(args.competition,args.season)
            fetcher=T90HistoricalFetcher(targets,history_year,client=client,complete_player_year=args.complete_player_year)
            fetcher.league(targets[0]["league_id"],with_standings=True)
            print(json.dumps({"targets":len(targets),"cutoff":cutoff,"competition":args.competition}),flush=True)
            for i,target in enumerate(targets):
                try:
                    state=fetcher.import_player(target)
                    counts[state]+=1
                except ApiFootballQuotaError as error:
                    result["status"]="quota_paused";result["reason"]=error.reason;break
                except ApiFootballError:
                    counts["provider_error"]+=1
                if (i+1)%25==0:
                    print(json.dumps({"processed":i+1,"counts":dict(counts),"requests":client.requests_made}),flush=True)
            else:result["status"]="completed"
        finally:
            lock.execute(text("SELECT pg_advisory_unlock(:key)"),{"key":LOCK_KEY})
            lock.commit()
    result.update(counts=dict(counts),requests=client.requests_made)
    dest=ROOT/"data/runtime"/("t90-initial-history-"+args.competition+("-"+str(history_year) if args.history_year is not None else "")+".json")
    dest.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result),flush=True)


if __name__=="__main__":main()
