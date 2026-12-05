"""Serve only locally generated player illustrations, with an explicit neutral fallback."""
import json
from pathlib import Path
import threading

ROOT=Path(__file__).resolve().parents[2]
ASSET_DIR=ROOT/"app/web/static/player_avatars"
CATALOGUE=ROOT/"data/runtime/player_avatars/catalogue.json"


class PlayerAvatarService:
    VERSION="illustrated-v1"
    _lock=threading.Lock()
    _stamp=None
    _references={}

    @classmethod
    def references(cls):
        try:
            stamp=CATALOGUE.stat().st_mtime_ns
        except OSError:
            return {}
        with cls._lock:
            if stamp!=cls._stamp:
                try:
                    document=json.loads(CATALOGUE.read_text())
                    cls._references={str(p["api_id"]):p.get("reference_status") for p in document.get("players",[])}
                except (OSError,ValueError,KeyError):
                    return {}
                cls._stamp=stamp
            return cls._references

    @classmethod
    def for_player(cls,api_player_id):
        key=str(api_player_id or "")
        if key.isascii() and key.isdigit() and len(key)<=12:
            if (ASSET_DIR/"cartoon-v2"/(key+".png")).is_file():
                return {"url":"/static/player_avatars/cartoon-v2/"+key+".png?v=cartoon-v2",
                        "kind":"original_illustration","style":"cartoon-v2","status":"ready"}
            if (ASSET_DIR/(key+".png")).is_file():
                return {"url":"/static/player_avatars/"+key+".png?v="+cls.VERSION,
                        "kind":"original_illustration","style":"illustrated-v1","status":"ready"}
        reference=cls.references().get(key)
        status="reference_unavailable" if reference in {"placeholder","missing","identity_conflict","failed"} else "pending"
        return {"url":"/static/player_avatars/neutral.png?v="+cls.VERSION,
                "kind":"neutral_illustration","status":status}
