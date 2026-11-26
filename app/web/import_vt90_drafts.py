"""CLI to import season episodes and apply GRAVE corrections automatically."""
import argparse
from app.services.vt90_draft_import_service import Vt90DraftImportService


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--season',required=True)
    parser.add_argument('--round',type=int)
    parser.add_argument('--force',action='store_true')
    args=parser.parse_args()
    result=Vt90DraftImportService().run(args.season,args.round,args.force)
    return 1 if result['status']=='failed' else 0


if __name__=='__main__':raise SystemExit(main())
