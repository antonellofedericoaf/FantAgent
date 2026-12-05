"""Read-only display names from the exact stored API identity, without merging players."""
from sqlalchemy import text
from app.normalization.player_names import is_abbreviated, compatible_full_name, clean_name, restore_verified_spelling

# Names confirmed by the user and stable local provider identities.
VERIFIED_DISPLAY_NAMES = {"22147":"Manu Koné","598615":"Emanuele Lulli"}


class PlayerNameService:
    VERSION = "full_names_v3_baltic_balkan"

    @staticmethod
    def choose(current, profile, external_id=None):
        current = clean_name(current)
        external = str(external_id or profile.get("id") or "")
        if str(profile.get("id") or external)!=external:
            return current
        if external in VERIFIED_DISPLAY_NAMES:
            return VERIFIED_DISPLAY_NAMES[external]
        first,last = (clean_name(profile.get(k)).strip() for k in ("firstname","lastname"))
        candidates = [(first+" "+last).strip()] if first and last else []
        candidates.append(clean_name(profile.get("name")).strip())
        if not is_abbreviated(current):
            return restore_verified_spelling(current,next((name for name in candidates if name),current))
        return next((full for full in candidates if compatible_full_name(current,full)),current)

    @staticmethod
    def load(connection, current_names):
        result = dict(current_names)
        if not result:
            return result
        if getattr(getattr(connection,"dialect",None),"name","postgresql")!="postgresql":
            return result
        rows = connection.execute(text("""SELECT DISTINCT ON(local_player_id)
            local_player_id,external_player_id,payload FROM api_football_datasets
            WHERE kind='player_profile' AND local_player_id=ANY(:ids)
            ORDER BY local_player_id,imported_at DESC,id DESC"""),{"ids":list(result)}).mappings()
        for row in rows:
            pid = row["local_player_id"]
            result[pid] = PlayerNameService.choose(result[pid],row["payload"],row["external_player_id"])
        return result
