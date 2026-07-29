from pathlib import Path

from sqlalchemy import text

from app.database.connection import engine


MIGRATIONS_DIR = Path(__file__).with_name("migrations")


def migrate():
    with engine.begin() as connection:
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                name VARCHAR(255) PRIMARY KEY,
                applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """))

        applied = {
            row[0]
            for row in connection.execute(
                text("SELECT name FROM schema_migrations")
            )
        }

        for migration in sorted(
            MIGRATIONS_DIR.glob("*.sql")
        ):
            if migration.name in applied:
                continue

            connection.exec_driver_sql(
                migration.read_text(encoding="utf-8")
            )
            connection.execute(
                text("""
                    INSERT INTO schema_migrations (name)
                    VALUES (:name)
                """),
                {"name": migration.name},
            )
            print(f"Applicata: {migration.name}")


if __name__ == "__main__":
    migrate()
