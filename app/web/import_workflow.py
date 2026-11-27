"""Run the configurable manual or scheduled import workflow."""
import argparse
from app.services.import_automation_service import ImportAutomationService


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    return ImportAutomationService().execute(args.run_id)


if __name__ == "__main__":
    raise SystemExit(main())
