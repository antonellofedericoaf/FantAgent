from app.normalization.team_names import same_team
from app.services.external_player_history_service_v3 import (
    FullNameExternalPlayerHistoryService,
)


class TeamAwareExternalPlayerHistoryService(
    FullNameExternalPlayerHistoryService
):
    """Disambigua gli omonimi usando anche la squadra Serie A corrente."""

    TEAM_CODES = {
        "ATA": "Atalanta",
        "BOL": "Bologna",
        "CAG": "Cagliari",
        "COM": "Como",
        "FIO": "Fiorentina",
        "FRO": "Frosinone",
        "GEN": "Genoa",
        "PAR": "Parma",
        "ROM": "Roma",
    }

    def _missing_targets(self, quotes, previous):
        targets = super()._missing_targets(quotes, previous)
        self._current_team_by_query = {}
        for row in targets:
            # Alcuni record interni hanno perso il cognome composto: in quel
            # caso il nome Fantacalcio è più informativo (es. Kevin Carlos).
            internal = str(row.get("player_name") or "").split()
            fantasy = str(row.get("fantacalcio_name") or "").split()
            if len(internal) < 2 and len(fantasy) > len(internal):
                row["player_name"] = row["fantacalcio_name"]
            expected_team = self.TEAM_CODES.get(row.get("current_team_code"))
            self._current_team_by_query[self._normal_name(row["player_name"])] = (
                expected_team
            )
        return targets

    def _resolve_identity(self, page, player_name):
        query = "%20".join(str(player_name).strip().split())
        payload = self._json(
            page, f"https://www.sofascore.com/api/v1/search/all?q={query}"
        )
        expected_tokens = self._normal_name(player_name).split()
        expected_team = self._current_team_by_query.get(
            self._normal_name(player_name)
        )
        candidates = []
        for item in payload.get("results", []):
            if item.get("type") != "player":
                continue
            entity = item.get("entity") or {}
            actual_tokens = self._normal_name(entity.get("name")).split()
            if not all(token in actual_tokens for token in expected_tokens):
                continue
            team_name = (entity.get("team") or {}).get("name")
            if expected_team and not same_team(team_name, expected_team):
                continue
            candidates.append(entity)
        unique = {candidate.get("id"): candidate for candidate in candidates}
        return next(iter(unique.values())) if len(unique) == 1 else None
