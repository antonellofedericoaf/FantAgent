"""Versioned local snapshots; public views can request preparation without computing."""
import hashlib
import json
import threading
from contextlib import nullcontext
from contextvars import ContextVar
from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi.encoders import jsonable_encoder
from sqlalchemy import text
from app.database.connection import engine


class SnapshotPending(Exception):
    pass


class DerivedResultService:
    MODEL_VERSION = 'algorithms_v6_3_vt90_involvement'
    FORM_MODEL_VERSION = 'form_v7_4_api_availability'
    ANALYSIS_MODEL_VERSION = 'api_lineup_v3_api_availability'
    STATIC_NAMESPACES = {'player-form-v2-sources', 'serie-a-form', 'deals-v2', 'vt90-ratings'}
    CORE_NAMESPACES = STATIC_NAMESPACES | {'analysis'}
    _locks = [threading.Lock() for _ in range(64)]
    _metadata = ContextVar('derived_snapshot_metadata', default=None)

    @classmethod
    def key(cls, namespace, parameters):
        version=[cls.MODEL_VERSION, namespace, parameters]
        if namespace in {'vt90-ratings','deals-v2','player-form-v2-sources','serie-a-form'}:
            from app.analysis.voto_tattica90 import MODEL_VERSION
            version.append(MODEL_VERSION)
        if namespace=='deals-v2':version.append('deals_view_v3_vt90_asof_insights')
        if namespace=='analysis':version.append(cls.ANALYSIS_MODEL_VERSION)
        if namespace in {'player-form-v2-sources','serie-a-form'}:version.append(cls.FORM_MODEL_VERSION)
        return hashlib.sha256(json.dumps(version, sort_keys=True).encode()).hexdigest()

    @staticmethod
    def _version(connection, namespace=None):
        # Price-only imports do not force recalculation of the recent-form model or lineups.
        excluded = ['fantacalcio_import_runs', 'fantacalcio_quotation_snapshots', 'fantacalcio_stat_snapshots'] if namespace in {'player-form-v2-sources', 'analysis', 'vt90-ratings'} else []
        if namespace in {'analysis','vt90-ratings'}:excluded.append('vt90_manual_events')
        return connection.execute(text('''SELECT md5(COALESCE(string_agg(table_name||':'||revision::text,
            ',' ORDER BY table_name),'')) FROM derived_data_revisions WHERE NOT(table_name=ANY(:excluded))'''), {'excluded': excluded}).scalar_one()

    @classmethod
    def metadata(cls):
        return dict(cls._metadata.get() or {})

    @classmethod
    def enqueue(cls, namespace, parameters, version):
        if namespace not in cls.CORE_NAMESPACES:
            raise ValueError('Tipo di snapshot non consentito.')
        with engine.begin() as c:
            c.execute(text('''INSERT INTO derived_snapshot_requests(cache_key,namespace,parameters,data_version)
                VALUES(:key,:namespace,CAST(:params AS JSONB),:version)
                ON CONFLICT(cache_key) DO UPDATE SET requested_at=CASE WHEN derived_snapshot_requests.data_version<>EXCLUDED.data_version THEN CURRENT_TIMESTAMP ELSE derived_snapshot_requests.requested_at END,
                  data_version=EXCLUDED.data_version, attempts=CASE WHEN derived_snapshot_requests.data_version<>EXCLUDED.data_version THEN 0 ELSE derived_snapshot_requests.attempts END'''),
                {'key': cls.key(namespace, parameters), 'namespace': namespace, 'params': json.dumps(parameters), 'version': version})

    @classmethod
    def get_or_compute(cls, namespace, parameters, compute, *, read_only=False):
        key = cls.key(namespace, parameters)
        today = datetime.now(ZoneInfo('Europe/Rome')).date()
        daily = namespace not in cls.STATIC_NAMESPACES
        cls._metadata.set(None)
        with (nullcontext() if read_only else cls._locks[int(key[:8], 16) % len(cls._locks)]):
            with engine.connect() as c:
                version = cls._version(c, namespace)
                row = c.execute(text('''SELECT payload,created_at,data_version,valid_on FROM derived_result_cache
                    WHERE cache_key=:key AND data_version=:version AND (NOT :daily OR valid_on=:today) AND (valid_until IS NULL OR valid_until>CURRENT_TIMESTAMP)'''),
                    {'key': key, 'version': version, 'today': today, 'daily': daily}).first()
                if row is not None:
                    cls._metadata.set({'status': 'ready', 'generated_at': str(row[1]) if len(row)>1 else None})
                    if not read_only and namespace in cls.CORE_NAMESPACES:
                        with engine.begin() as cleanup:
                            cleanup.execute(text("""DELETE FROM derived_snapshot_requests q USING derived_result_cache c
                                WHERE q.cache_key=:key AND c.cache_key=q.cache_key
                                AND (q.data_version=c.data_version OR q.requested_at<=c.created_at)"""), {"key": key})
                    return row[0]
                previous = c.execute(text('SELECT payload,created_at FROM derived_result_cache WHERE cache_key=:key'), {'key': key}).first() if read_only else None
            if read_only:
                cls.enqueue(namespace, parameters, version)
                if previous is not None:
                    cls._metadata.set({'status': 'updating', 'generated_at': str(previous[1]), 'message': 'Aggiornamento in corso; visualizzi l’ultima versione completa.'})
                    return previous[0]
                raise SnapshotPending('Preparazione dei risultati in corso. La vista si aggiornera automaticamente.')
            if namespace in cls.CORE_NAMESPACES:
                with engine.begin() as c:
                    c.execute(text("UPDATE derived_snapshot_requests SET attempts=CASE WHEN data_version=:version THEN attempts+1 ELSE 1 END,data_version=:version,last_attempt_at=NOW() WHERE cache_key=:key"), {"key": key, "version": version})
            try:
                result = jsonable_encoder(compute())
            except Exception:
                if namespace in cls.CORE_NAMESPACES:
                    with engine.begin() as c:
                        c.execute(text("UPDATE derived_snapshot_requests SET error_code='calculation_failed' WHERE cache_key=:key"), {"key": key})
                raise
            with engine.begin() as c:
                if cls._version(c, namespace) == version:
                    c.execute(text('''INSERT INTO derived_result_cache(cache_key,data_version,valid_on,payload,namespace,parameters,model_version,valid_until)
                        VALUES(:key,:version,:today,CAST(:payload AS JSONB),:namespace,CAST(:params AS JSONB),:model,:until)
                        ON CONFLICT(cache_key) DO UPDATE SET data_version=EXCLUDED.data_version,
                          valid_on=EXCLUDED.valid_on,payload=EXCLUDED.payload,namespace=EXCLUDED.namespace,
                          parameters=EXCLUDED.parameters,model_version=EXCLUDED.model_version,valid_until=EXCLUDED.valid_until,created_at=CURRENT_TIMESTAMP'''),
                        {'key': key,'version': version,'today': today,'payload': json.dumps(result),
                         'namespace': namespace,'params': json.dumps(parameters),'model': cls.MODEL_VERSION, 'until': min((r['availability_valid_until'] for r in result if isinstance(r, dict) and r.get('availability_valid_until')), default=None) if isinstance(result, list) else None})
                    c.execute(text('DELETE FROM derived_snapshot_requests WHERE cache_key=:key AND data_version=:version'), {'key':key,'version':version})
            return result
