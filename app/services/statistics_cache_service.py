"""Versioned shared snapshots plus bounded process cache for statistics views."""
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib,json,threading
from app.database.connection import engine
from app.services.response_cache import ResponseCache
from app.services.derived_result_service import DerivedResultService


class StatisticsCacheService:
    _locks=[threading.Lock() for _ in range(32)]

    @classmethod
    def get(cls,name,parameters,compute):
        from app.analysis.voto_tattica90 import MODEL_VERSION
        from app.services.player_name_service import PlayerNameService
        parameters={**parameters,'_vt90_model':MODEL_VERSION,'_player_names':PlayerNameService.VERSION}
        namespace='statistics-v3-'+name
        with engine.connect() as c:version=DerivedResultService._version(c)
        day=datetime.now(ZoneInfo('Europe/Rome')).date().isoformat()
        fingerprint=hashlib.sha256(json.dumps(parameters,sort_keys=True).encode()).hexdigest()
        key=f'stats-view:{namespace}:{version}:{day}:{fingerprint}'
        cached=ResponseCache.get(key)
        if cached is not None:return cached
        with cls._locks[int(fingerprint[:8],16)%len(cls._locks)]:
            cached=ResponseCache.get(key)
            if cached is not None:return cached
            result=DerivedResultService.get_or_compute(namespace,parameters,compute)
            return ResponseCache.set(key,result,300)
