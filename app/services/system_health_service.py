import os
from pathlib import Path

from sqlalchemy import text

from app.database.connection import engine


class SystemHealthService:

    REQUIRED_ENV = (
        "DB_USER",
        "DB_PASSWORD",
        "DB_HOST",
        "DB_PORT",
        "DB_NAME",
    )

    def check(self):
        checks = []
        missing_env = [
            name
            for name in self.REQUIRED_ENV
            if not os.getenv(name)
        ]
        checks.append({
            "name": "environment",
            "ok": not missing_env,
            "detail": (
                "Variabili database presenti"
                if not missing_env
                else "Mancano: " + ", ".join(missing_env)
            ),
        })

        applied = set()
        database_ok = False
        database_detail = ""
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
                database_ok = True
                database_detail = "Connessione PostgreSQL attiva"
                applied = {
                    row[0]
                    for row in connection.execute(text("""
                        SELECT name
                        FROM schema_migrations
                    """))
                }
        except Exception as error:
            database_detail = (
                f"{type(error).__name__}: {error}"
            )

        checks.append({
            "name": "database",
            "ok": database_ok,
            "detail": database_detail,
        })

        migrations_dir = (
            Path(__file__).parents[1]
            / "database"
            / "migrations"
        )
        available = {
            path.name
            for path in migrations_dir.glob("*.sql")
        }
        pending = sorted(available - applied)
        checks.append({
            "name": "migrations",
            "ok": database_ok and not pending,
            "detail": (
                f"{len(applied)} applicate, 0 pendenti"
                if database_ok and not pending
                else (
                    "Pendenti: " + ", ".join(pending)
                    if database_ok
                    else "Non verificabili senza database"
                )
            ),
        })

        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as playwright:
                executable = Path(
                    playwright.chromium.executable_path
                )
                playwright_ok = executable.exists()
                playwright_detail = (
                    f"Chromium disponibile: {executable}"
                    if playwright_ok
                    else "Chromium non installato"
                )
        except (ImportError, Exception) as error:
            playwright_ok = False
            playwright_detail = (
                f"{type(error).__name__}: {error}"
            )

        checks.append({
            "name": "playwright",
            "ok": playwright_ok,
            "detail": playwright_detail,
        })

        return {
            "healthy": all(
                check["ok"]
                for check in checks
            ),
            "checks": checks,
        }
