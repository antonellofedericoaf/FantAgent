"""Offline administration: inventory, backup, guarded purge or recovery."""
import argparse
import json
from app.database.connection import engine
from app.services.statistics_provider_migration import StatisticsProviderMigration as Migration


def main():
    parser = argparse.ArgumentParser(description="Migrazione statistiche verso API-Football")
    parser.add_argument("action", choices=["inventory", "backup", "coverage", "purge", "restore"])
    parser.add_argument("--season", default="2026-2027")
    parser.add_argument("--manifest")
    args = parser.parse_args()
    try:
        if args.action == "backup":
            result = Migration.backup()
        elif args.action in {"purge", "restore"}:
            if not args.manifest:
                parser.error("Indica --manifest con il backup verificato.")
            result = Migration.purge(args.manifest, args.season) if args.action == "purge" else Migration.restore(args.manifest)
        else:
            with engine.connect() as connection:
                result = Migration.inventory(connection) if args.action == "inventory" else Migration.coverage(connection, args.season)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except (ValueError, RuntimeError) as error:
        parser.exit(1, str(error) + "\n")


if __name__ == "__main__":
    main()
