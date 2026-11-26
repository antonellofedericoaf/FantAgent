"""Compatibility name for the active API-Football history implementation."""
from app.services.external_player_history_service import ExternalPlayerHistoryService

TeamAwareExternalPlayerHistoryService = ExternalPlayerHistoryService

__all__ = ["ExternalPlayerHistoryService", "TeamAwareExternalPlayerHistoryService"]
