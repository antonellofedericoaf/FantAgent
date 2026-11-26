"""Compatibility name for the active API-Football history implementation."""
from app.services.external_player_history_service import ExternalPlayerHistoryService

SafeExternalPlayerHistoryService = ExternalPlayerHistoryService

__all__ = ["ExternalPlayerHistoryService", "SafeExternalPlayerHistoryService"]
