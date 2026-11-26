"""Prepare shared football snapshots from local data only; never download provider data."""
import argparse
import json
import time
from pathlib import Path
from app.services.derived_result_warmup_service import DerivedResultWarmupService


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--season', required=True)
    parser.add_argument('--no-analysis', action='store_true')
    parser.add_argument('--report')
    args = parser.parse_args()
    worker = DerivedResultWarmupService(season=args.season, include_analysis=not args.no_analysis)
    jobs = worker._jobs(args.season)
    outcomes = []
    with worker._advisory_lock() as acquired:
        if not acquired:
            raise SystemExit('Preparazione gia in corso in un altro processo.')
        for namespace, parameters in jobs:
            started = time.perf_counter()
            try:
                result = worker._warm_job(namespace, parameters)
                item = {'namespace':namespace, 'parameters':parameters, 'status':'ready',
                        'seconds':round(time.perf_counter()-started,3),
                        'result_type':'rows' if isinstance(result,list) else 'team_analysis' if namespace=='analysis' else 'dataset'}
                if isinstance(result, list):
                    item['rows'] = len(result)
            except Exception as error:
                item = {'namespace':namespace,'parameters':parameters,'status':'failed','error_type':type(error).__name__}
            outcomes.append(item)
            print(json.dumps(item,ensure_ascii=False),flush=True)
    if args.report:
        Path(args.report).write_text(json.dumps(outcomes,indent=2,ensure_ascii=False)+'\n')
    if any(row['status']=='failed' for row in outcomes):
        raise SystemExit(1)


if __name__=='__main__':
    main()
