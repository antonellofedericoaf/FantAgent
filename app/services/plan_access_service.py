"""Stable plan previews; callers supply the unfiltered authoritative ranking."""
from collections.abc import Mapping
from copy import deepcopy

from app.services.entitlement_service import EntitlementService


class PlanAccessService:
    @staticmethod
    def _identity(row, id_key):
        if not isinstance(row, Mapping):
            return None
        value = row.get(id_key)
        if isinstance(value, bool) or not isinstance(value, (str, int)):
            return None
        identity = str(value).strip()
        return identity or None

    @classmethod
    def restrict_rows(cls, user, rows, canonical_rows, feature, id_key):
        """Return (copied rows, entitlement metadata), before pagination.

        Basic access belongs to the first LIMIT distinct canonical identities,
        never to the first LIMIT rows of a new filter or ordering. Preserve the
        incoming order and retain rows for allowed identities across all views.
        Missing identities cannot consume a slot or grant Basic access.

        visible/total count distinct identities. total describes the complete
        canonical ranking, while visible describes this filtered response.
        Premium/admin retain every input row, including unidentified rows.
        """
        EntitlementService.require_user(user)
        limit = EntitlementService.limits()[feature]
        canonical_ids = list(dict.fromkeys(
            identity for row in canonical_rows
            if (identity := cls._identity(row, id_key)) is not None
        ))
        premium = EntitlementService.is_premium(user)
        selected = set(canonical_ids[:limit])
        if premium:
            visible_rows = deepcopy(rows)
        else:
            visible_rows = deepcopy([
                row for row in rows if cls._identity(row, id_key) in selected
            ])
        visible_ids = {
            identity for row in visible_rows
            if (identity := cls._identity(row, id_key)) is not None
        }
        rejected = any(
            cls._identity(row, id_key) not in selected for row in rows
        ) if not premium else False
        return visible_rows, {
            "locked": not premium and (len(canonical_ids) > limit or rejected),
            "visible": len(visible_ids),
            "total": len(canonical_ids),
            "limit": None if premium else limit,
            "feature": feature,
            "upgrade_url": "/premium",
        }

    @classmethod
    def restrict_form(cls, user, rows, canonical_rows):
        return cls.restrict_rows(
            user, rows, canonical_rows, feature="player_form", id_key="player_id",
        )


def restrict_form(user, rows, canonical_rows):
    """Functional entry point, with the same tuple contract as the service."""
    return PlanAccessService.restrict_form(user, rows, canonical_rows)
