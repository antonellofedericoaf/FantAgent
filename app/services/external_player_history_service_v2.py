from app.services.external_player_history_service import ExternalPlayerHistoryService


class SafeExternalPlayerHistoryService(ExternalPlayerHistoryService):
    """Risoluzione compatibile con i cognomi abbreviati di Fantacalcio.it."""

    def _resolve_identity(self, page, player_name):
        query = "%20".join(str(player_name).strip().split())
        payload = self._json(
            page, f"https://www.sofascore.com/api/v1/search/all?q={query}"
        )
        expected = self._normal_name(player_name).split()
        initial = expected[-1] if expected and len(expected[-1]) == 1 else None
        surname_tokens = expected[:-1] if initial else expected
        candidates = []
        for item in payload.get("results", []):
            if item.get("type") != "player":
                continue
            entity = item.get("entity") or {}
            actual = self._normal_name(entity.get("name")).split()
            if not actual or not surname_tokens:
                continue
            surname_ok = all(token in actual for token in surname_tokens)
            initial_ok = not initial or actual[0].startswith(initial)
            if surname_ok and initial_ok:
                candidates.append(entity)
        unique = {candidate.get("id"): candidate for candidate in candidates}
        return next(iter(unique.values())) if len(unique) == 1 else None
