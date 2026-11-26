"""Run the requested source import, then a non-fatal review-suggestion stage."""
import argparse,subprocess,sys


def run_after_import(season,log=print):
    try:
        from app.services.vt90_draft_import_service import Vt90DraftImportService
        result=Vt90DraftImportService(log=log).run(season)
        if result['status'] in {'failed','partial'}:log('SofaScore: bozze non complete; aggiornamento principale conservato.',flush=True)
        return result
    except Exception as error:
        log('SofaScore: bozze non aggiornate ('+type(error).__name__+'); aggiornamento principale conservato.',flush=True)
        return {'status':'failed','error':type(error).__name__}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--season',required=True)
    parser.add_argument('command',nargs=argparse.REMAINDER)
    args=parser.parse_args();command=args.command
    if command[:1]==['--']:command=command[1:]
    if not command:parser.error('Comando di import mancante')
    result=subprocess.run(command,check=False)
    if result.returncode==0:
        print('\n=== Revisione VT90: import e applicazione episodi SofaScore ===',flush=True)
        run_after_import(args.season)
    return result.returncode


if __name__=='__main__':raise SystemExit(main())
