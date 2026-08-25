from sqlalchemy import text

from app.services.external_player_history_service_v2 import (
    SafeExternalPlayerHistoryService,
)


class FullNameExternalPlayerHistoryService(SafeExternalPlayerHistoryService):
    """Usa il nome interno completo per disambiguare la ricerca esterna."""

    def _missing_targets(self, quotes, previous):
        targets = super()._missing_targets(quotes, previous)
        if not targets:
            return targets
        db = self.session_factory()
        try:
            names = dict(db.execute(text("""
                SELECT id, name FROM players WHERE id = ANY(:ids)
            """), {"ids": [row["player_id"] for row in targets]}).all())
        finally:
            db.close()
        return [
            {
                **row,
                "fantacalcio_name": row["player_name"],
                "player_name": names.get(row["player_id"]) or row["player_name"],
            }
            for row in targets
        ]
