"""Season-wide source import with bounded AUTO_OPTA episodes and later admin review."""
import json,os
from uuid import uuid4
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.collectors.sofascore_review import SofaReviewClient,SofaReviewUnavailable
from app.services.vt90_draft_store import Vt90DraftStore
from app.services.vt90_draft_review_service import Vt90DraftReviewService
from app.normalization.season import football_season_date_range


class Vt90DraftImportService:
    def __init__(self,engine=None,client=None,log=print):
        self.engine=engine or default_engine;self.client=client;self.log=log;self.store=Vt90DraftStore()

    def completed_rounds(self,season):
        with self.engine.connect() as c:
            return list(c.execute(text("""SELECT DISTINCT substring(payload#>>'{league,round}' from '[0-9]+$')::int AS number
                FROM api_football_datasets WHERE season=:season AND kind='fixture_detail' AND league_id=135
                AND payload#>>'{fixture,status,short}' IN ('FT','AET','PEN') ORDER BY number"""),{'season':season}).scalars())

    def latest_round(self,season):
        rounds=[n for n in self.completed_rounds(season) if n is not None]
        return max(rounds) if rounds else None

    def _round_events(self,client,sid,season,number,force,ttl):
        params={'season':season,'round':number,'ttl':ttl}
        with self.engine.connect() as c:
            cached=c.execute(text("SELECT events FROM vt90_review_round_cache WHERE season=:season AND round_number=:round AND fetched_at>NOW()-make_interval(secs=>:ttl)"),params).scalar() if not force else None
        if cached is not None:return cached
        events=client.round(sid,number)
        if len(events)>10:raise SofaReviewUnavailable('Risposta turno non coerente con la Serie A')
        minimal=[{k:e[k] for k in ('id','startTimestamp','homeTeam','awayTeam','status') if k in e} for e in events]
        with self.engine.begin() as c:
            c.execute(text("""INSERT INTO vt90_review_round_cache(season,round_number,events) VALUES(:season,:round,CAST(:events AS JSONB))
                ON CONFLICT(season,round_number) DO UPDATE SET events=EXCLUDED.events,fetched_at=CURRENT_TIMESTAMP"""),{**params,'events':json.dumps(minimal)})
        return minimal

    def run(self,season,round_number=None,force=False,since=None,max_matches=None):
        football_season_date_range(season)
        if os.getenv('VT90_SOFASCORE_DRAFTS_ENABLED','true').lower() in {'false','0','off'}:return {'status':'disabled','new':0}
        available=[n for n in self.completed_rounds(season) if n is not None and 1<=n<=38]
        if round_number is not None and not 1<=round_number<=38:raise ValueError('Giornata non valida.')
        rounds=[round_number] if round_number is not None else available
        if not rounds:return {'status':'skipped','reason':'Nessuna giornata conclusa disponibile','new':0}
        if since is not None:
            with self.engine.connect() as c:
                recent=set(c.execute(text("""SELECT DISTINCT substring(payload#>>'{league,round}' from '[0-9]+$')::int
                    FROM api_football_datasets WHERE season=:season AND league_id=135 AND kind IN ('fixture','fixture_detail')
                    AND (payload#>>'{fixture,date}')::timestamptz >= CAST(:since AS DATE)"""),{'season':season,'since':since}).scalars())
            rounds=sorted(set(rounds) & recent,reverse=True)
        if not rounds:return {"status":"skipped","reason":"Nessuna partita nel periodo selezionato","new":0}
        latest=max(available or rounds or [0])
        run_id=str(uuid4());summary={'id':run_id,'season':season,'round':round_number,'rounds':rounds,'new':0,'signals':0,'matches':0,'cached':0,'errors':[],'applied':0,'unresolved':0}
        with self.engine.connect() as lock:
            acquired=lock.execute(text("SELECT pg_try_advisory_lock(hashtextextended(:key,0))"),{'key':'vt90-sofa-import:'+season}).scalar();lock.commit()
            if not acquired:return {'status':'busy','new':0,'reason':'Import episodi gia in corso per questa stagione'}
            try:
                with self.engine.begin() as c:
                    c.execute(text("UPDATE vt90_review_import_runs SET status='failed',error_code='interrupted',finished_at=CURRENT_TIMESTAMP WHERE season=:season AND status='running'"),{'season':season})
                    c.execute(text("INSERT INTO vt90_review_import_runs(id,season,round_number,status) VALUES(:id,:season,:round,'running')"),{'id':run_id,'season':season,'round':round_number})
                client=self.client or SofaReviewClient();sid=client.season_id(season)
                for number in rounds:
                    self.log(f'SofaScore: giornata {number} · stagione {season}',flush=True)
                    # Older rounds are stable; only recent ones need frequent rereads.
                    ttl=1800 if number>=latest-1 else 7*24*3600
                    events=self._round_events(client,sid,season,number,force,ttl)
                    for event in events:
                        if (event.get('status') or {}).get('type')!='finished':continue
                        if since is not None:
                            from datetime import datetime,timezone
                            if datetime.fromtimestamp(event['startTimestamp'],timezone.utc).date()<since:continue
                        if max_matches is not None and summary['matches']>=max_matches:
                            summary['limited']=True
                            break
                        fid=int(event['id']);self.log(f'SofaScore: partita {fid}',flush=True)
                        with self.engine.connect() as c:
                            cached=c.execute(text("SELECT facts FROM vt90_review_fixture_cache WHERE source_event_id=:id AND season=:season AND fetched_at>NOW()-make_interval(secs=>:ttl)"),{'id':fid,'season':season,'ttl':ttl}).scalar() if not force else None
                        from app.analysis.vt90_import_policy import normalize_fixture
                        fixture=normalize_fixture(cached if cached is not None else client.fixture(event))
                        with self.engine.begin() as c:
                            counts=self.store.persist_fixture(c,season,number,fixture)
                            if cached is None:c.execute(text("""INSERT INTO vt90_review_fixture_cache(source_event_id,season,facts) VALUES(:id,:season,CAST(:facts AS JSONB))
                                ON CONFLICT(source_event_id) DO UPDATE SET season=EXCLUDED.season,facts=EXCLUDED.facts,fetched_at=CURRENT_TIMESTAMP"""),{'id':fid,'season':season,'facts':json.dumps({k:v for k,v in fixture.items() if k!='advanced_players'},ensure_ascii=False)})
                        summary['matches']+=1;summary['cached']+=cached is not None;summary['new']+=counts['new'];summary['signals']+=counts['signals']
                    self._apply(summary)
            except Exception as error:
                summary['errors'].append({'error':str(error)[:200] if isinstance(error,SofaReviewUnavailable) else type(error).__name__})
            finally:
                try:
                    # Also apply facts saved before a provider failure; unknown identities stay visible.
                    self._apply(summary)
                except Exception as error:
                    summary['errors'].append({'error':'Applicazione episodi: '+type(error).__name__})
                summary['status']='partial' if summary['errors'] and (summary['matches'] or summary['applied']) else 'failed' if summary['errors'] else 'completed'
                try:
                    with self.engine.begin() as c:c.execute(text("UPDATE vt90_review_import_runs SET status=:status,summary=CAST(:summary AS JSONB),error_code=:error,finished_at=CURRENT_TIMESTAMP WHERE id=:id"),
                        {'id':run_id,'status':summary['status'],'summary':json.dumps(summary),'error':summary['errors'][0]['error'] if summary['errors'] else None})
                finally:
                    lock.rollback();lock.execute(text("SELECT pg_advisory_unlock(hashtextextended(:key,0))"),{'key':'vt90-sofa-import:'+season});lock.commit()
        self.log('SofaScore episodi: '+json.dumps(summary,ensure_ascii=False),flush=True)
        return summary

    def _apply(self,summary):
        # Cached facts are versioned inputs too. Prepare locally before validating
        # source episodes against ratings after a newly committed import.
        self._prepare_votes(summary['season'])
        result=Vt90DraftReviewService(self.engine).apply_pending(summary['season'])
        summary['applied']+=result['approved_count'];summary['unresolved']=result['unresolved']
        if result['errors']:
            seen={error.get('draft') for error in summary['errors']}
            summary['errors'].extend({'draft':error['id'],'error':error['message']} for error in result['errors'] if error['id'] not in seen)
        if result['approved_count']:self.log(f"VT90: applicati {result['approved_count']} episodi AUTO_OPTA; {result['unresolved']} da abbinare/verificare.",flush=True)

    def _prepare_votes(self,season):
        from app.services.vt90_service import Vt90Service
        with self.engine.connect() as c:
            pending=c.execute(text("""SELECT EXISTS(SELECT 1 FROM vt90_review_drafts
                WHERE season=:season AND status='pending' AND stat_key IN ('errorLeadToAGoal','penaltyConceded')
                AND occurrence=1 AND suggested_code IS NOT NULL
                AND id_partita IS NOT NULL AND id_giocatore IS NOT NULL)"""),{'season':season}).scalar()
            if not pending:return
            version=Vt90Service.version(c)
            ready=c.execute(text("""SELECT NOT EXISTS(SELECT 1 FROM appearances a JOIN matches m ON m.id=a.match_id
                LEFT JOIN vt90_ratings v ON v.appearance_id=a.id
                WHERE a.source='api_football' AND m.football_season=:season AND
                (v.model_version IS DISTINCT FROM :model OR v.data_version IS DISTINCT FROM :version))"""),
                {'season':season,'model':Vt90Service.MODEL_VERSION,'version':version}).scalar()
        if not ready:Vt90Service(self.engine).recompute(season)
