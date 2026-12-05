"""Admin-only persistence and atomic recomputation of manually reviewed votes."""
from dataclasses import asdict,replace
import hashlib,json
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.analysis.vt90_manual_events import EventoManualeGiocatore,EVENTI_MANUALI,manual_breakdown
from app.analysis.voto_tattica90 import DatiPartita,calcola_vt90,MODEL_VERSION
from app.services.response_cache import ResponseCache

FIELDS=('id_partita','id_giocatore','codice_evento','gravita','note_opzionali')


class ManualEventConflict(ValueError):pass


def revision(connection):
    if getattr(getattr(connection,'dialect',None),'name',None)!='postgresql':return 0
    return connection.execute(text("SELECT revision FROM derived_data_revisions WHERE table_name='vt90_manual_events'")).scalar() or 0


def lock_season(connection,season):
    connection.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),{'key':'vt90:'+season})


def load_events(connection,season):
    records=connection.execute(text("SELECT e.* FROM vt90_manual_events e JOIN matches m ON m.id=e.id_partita WHERE m.football_season=:season AND e.deleted_at IS NULL ORDER BY e.id"),{'season':season}).mappings()
    result={}
    for row in records:result.setdefault((row['id_giocatore'],row['id_partita']),[]).append({k:row[k] for k in FIELDS})
    return result


def public_rating(row):
    """Never expose administrative notes/episodes through ordinary vote endpoints."""
    from app.services.vt90_policy import single_rating
    row=single_rating(row)
    row.pop('input_hash',None)
    for name in ['input_data','inputs']:
        if name in row:row[name]={k:v for k,v in row[name].items() if k!='eventi_manuali'}
    if 'breakdown' in row:
        row['breakdown']={k:v for k,v in row['breakdown'].items() if k not in {'eventi_manuali','delta_manuale','dettaglio_voto','voto_prima_manuale'}}
        if 'avanzate' in row['breakdown']:
            row['breakdown']['avanzate']={k:v for k,v in row['breakdown']['avanzate'].items() if k!='esclusioni'}
    return row


class Vt90ManualEventService:
    def __init__(self,engine=None):self.engine=engine or default_engine

    @staticmethod
    def catalogue():
        return {'events':[{"code":k,**v} for k,v in EVENTI_MANUALI.items()], 'severities':['GRAVE','GRAVISSIMO'],'default_severity':'GRAVE'}

    @staticmethod
    def _season(c,match_id,player_id):
        row=c.execute(text("SELECT m.football_season,m.status FROM matches m WHERE m.id=:match"),{'match':match_id}).mappings().first()
        if row is None:raise ValueError('Partita non trovata.')
        if row['status']!='completed':raise ValueError('La revisione e disponibile soltanto dopo la partita.')
        exists=c.execute(text("SELECT EXISTS(SELECT 1 FROM appearances a LEFT JOIN vt90_ratings v ON v.appearance_id=a.id WHERE a.match_id=:match AND COALESCE((v.context->>'player_id')::int,a.player_id)=:player AND a.source='api_football' AND a.minutes>0)"),{'match':match_id,'player':player_id}).scalar()
        if not exists:raise ValueError('Il giocatore non risulta sceso in campo per questa partita.')
        return row['football_season']

    @staticmethod
    def _rating_rows(c,season,match_id,player_id):
        from app.services.vt90_service import Vt90Service
        return list(c.execute(text("""SELECT v.* FROM vt90_ratings v JOIN appearances a ON a.id=v.appearance_id
            WHERE a.match_id=:match AND COALESCE((v.context->>'player_id')::int,a.player_id)=:player
            AND v.model_version=:model AND v.data_version=:version ORDER BY v.coverage DESC"""),
            {'match':match_id,'player':player_id,'model':MODEL_VERSION,'version':Vt90Service.version(c)}).mappings())

    @staticmethod
    def _calculate(row,events):
        from app.services.vt90_service import fantasy_adjustment
        data=DatiPartita(**{**row['input_data'],'eventi_manuali':events})
        result=calcola_vt90(data);f=fantasy_adjustment(data);delta=f['delta']
        return data,result,f,{'vt90':result.vt90,'vt90_calibrated':result.vt90,
            'fvt90':round(result.vt90+delta,1) if result.vt90 is not None and delta is not None else None,
            'fvt90_calibrated':round(result.vt90+delta,1) if result.vt90 is not None and delta is not None else None}

    @classmethod
    def _refresh(cls,c,season,match_id,player_id):
        rows=cls._rating_rows(c,season,match_id,player_id)
        if not rows:raise ManualEventConflict('Voti in aggiornamento: riprova dopo la preparazione dei dati.')
        events=load_events(c,season).get((player_id,match_id),[]);output=None
        for row in rows:
            data,result,f,output=cls._calculate(row,events);inputs=asdict(data)
            for key in ['presenza_in_campo','rigori_procurati_fonte','rigori_parati_fonte']:
                if key in row['breakdown']:result.breakdown[key]=row['breakdown'][key]
            fingerprint=hashlib.sha256(json.dumps([MODEL_VERSION,inputs,row['context']],sort_keys=True).encode()).hexdigest()
            c.execute(text("""UPDATE vt90_ratings SET vt90=:vt90,vt90_calibrated=:vt90_calibrated,fvt90=:fvt90,fvt90_calibrated=:fvt90_calibrated,
                input_data=CAST(:inputs AS JSONB),breakdown=CAST(:breakdown AS JSONB),fantasy_breakdown=CAST(:fantasy AS JSONB),
                input_hash=:hash,updated_at=CURRENT_TIMESTAMP WHERE appearance_id=:appearance"""),
                {**output,'inputs':json.dumps(inputs),'breakdown':json.dumps(result.breakdown),'fantasy':json.dumps(f),'hash':fingerprint,'appearance':row['appearance_id']})
        return output

    @staticmethod
    def _audit(c,event_id,actor,action,before,after):
        encode=lambda value:json.dumps(dict(value),default=str,ensure_ascii=False) if value is not None else None
        c.execute(text("INSERT INTO vt90_manual_event_audit(event_id,actor_id,action,before_data,after_data) VALUES(:event,:actor,:action,CAST(:before AS JSONB),CAST(:after AS JSONB))"),
            {'event':event_id,'actor':actor,'action':action,'before':encode(before),'after':encode(after)})

    def _invalidate(self,season):
        ResponseCache.clear_prefix('vt90:')
        from app.services.derived_result_service import DerivedResultService
        from app.services.derived_result_warmup_service import DerivedResultWarmupService
        with self.engine.connect() as c:version=DerivedResultService._version(c,'player-form-v2-sources')
        for namespace,params in DerivedResultWarmupService(include_analysis=False)._jobs(season):
            if namespace in {'player-form-v2-sources','serie-a-form','deals-v2'}:DerivedResultService.enqueue(namespace,params,version)

    def save(self,values,actor_id,request_id=None,event_id=None,expected_revision=None,delete=False,invalidate=True,origin='admin'):
        if origin not in {'admin','sofascore'} or (actor_id is None and origin!='sofascore'):raise ValueError('Autore della revisione non valido.')
        event=EventoManualeGiocatore(**{k:values[k] for k in FIELDS});params=asdict(event)
        if origin=='sofascore' and event.gravita!='AUTO_OPTA':raise ValueError('Gli eventi automatici richiedono AUTO_OPTA.')
        if origin=='admin' and event.gravita=='AUTO_OPTA' and not delete:raise ValueError('La revisione manuale richiede GRAVE o GRAVISSIMO.')
        params['note_opzionali']=(params['note_opzionali'] or '').strip() or None
        with self.engine.begin() as c:
            season=self._season(c,event.id_partita,event.id_giocatore);lock_season(c,season)
            from app.services.vt90_service import Vt90Service
            source_before=Vt90Service.version(c)
            rows=self._rating_rows(c,season,event.id_partita,event.id_giocatore)
            if not rows:raise ManualEventConflict('Voti in aggiornamento: riprova tra poco.')
            if event.codice_evento=='ERR_PORTIERE_GOL' and rows[0]['input_data']['ruolo']!='PORTIERE':raise ValueError('Questo episodio richiede un portiere.')
            before=None
            if event_id is not None:
                before=c.execute(text('SELECT * FROM vt90_manual_events WHERE id=:id FOR UPDATE'),{'id':event_id}).mappings().first()
                if before is None or before['deleted_at'] is not None:raise ValueError('Episodio non trovato o gia rimosso.')
                if before['id_partita']!=event.id_partita or before['id_giocatore']!=event.id_giocatore:raise ValueError('Partita e giocatore di un episodio non sono modificabili.')
                if before['revision']!=expected_revision:raise ManualEventConflict('Episodio modificato da un altro amministratore. Ricarica il dettaglio.')
                row=c.execute(text("""UPDATE vt90_manual_events SET codice_evento=:codice_evento,gravita=:gravita,note_opzionali=:note_opzionali,
                    aggiornato_da_id=:actor,revision=revision+1,updated_at=CURRENT_TIMESTAMP,
                    deleted_at=CASE WHEN :removed THEN CURRENT_TIMESTAMP ELSE NULL END WHERE id=:id RETURNING *"""),
                    {**params,'actor':actor_id,'removed':delete,'id':event_id}).mappings().one()
                action='delete' if delete else 'update'
            else:
                existing=c.execute(text('SELECT * FROM vt90_manual_events WHERE request_id=:request'),{'request':request_id}).mappings().first()
                if existing:
                    if any(existing[k]!=params[k] for k in FIELDS) or existing['deleted_at'] is not None:raise ManualEventConflict('Identificativo di invio gia utilizzato per un altro episodio.')
                    return {'event':dict(existing),'replayed':True}
                row=c.execute(text("""INSERT INTO vt90_manual_events(id_partita,id_giocatore,codice_evento,gravita,note_opzionali,request_id,creato_da_id,aggiornato_da_id,origine)
                    VALUES(:id_partita,:id_giocatore,:codice_evento,:gravita,:note_opzionali,:request,:actor,:actor,:origin) ON CONFLICT(request_id) DO NOTHING RETURNING *"""),
                    {**params,'request':request_id,'actor':actor_id,'origin':origin}).mappings().first()
                if row is None:raise ManualEventConflict('Identificativo di invio gia utilizzato. Ricarica il dettaglio.')
                action='create'
            # Source rows follow admin edits/removals, so future imports never undo them.
            if event_id is not None:
                c.execute(text("""UPDATE vt90_review_drafts SET gravita=:gravity,status=:status,reviewed_by=:actor,
                    reviewed_at=CURRENT_TIMESTAMP,revision=revision+1,updated_at=CURRENT_TIMESTAMP
                    WHERE manual_event_id=:id"""),{'gravity':event.gravita,'status':'dismissed' if delete else 'approved','actor':actor_id,'id':event_id})
            self._audit(c,row['id'],actor_id,action,before,row)
            votes=self._refresh(c,season,event.id_partita,event.id_giocatore)
            if Vt90Service.version(c)!=source_before:raise ManualEventConflict('Le statistiche della partita sono cambiate. Ricarica e riprova.')
            output={'event':dict(row),'votes':votes,'replayed':False}
        if invalidate:self._invalidate(season)
        return output

    def remove(self,event_id,actor_id,expected_revision):
        with self.engine.connect() as c:
            row=c.execute(text('SELECT * FROM vt90_manual_events WHERE id=:id'),{'id':event_id}).mappings().first()
        if row is None:raise ValueError('Episodio non trovato.')
        return self.save({k:row[k] for k in FIELDS},actor_id,event_id=event_id,expected_revision=expected_revision,delete=True)

    def matches(self,season,round_number=None):
        with self.engine.connect() as c:
            rows=c.execute(text("""SELECT DISTINCT m.id,m.date,m.home_team,m.away_team,m.kickoff_at,v.context->>'round' AS round
                FROM vt90_ratings v JOIN appearances a ON a.id=v.appearance_id JOIN matches m ON m.id=a.match_id
                WHERE m.football_season=:season AND m.status='completed' AND v.context->>'league_id'='135'
                AND (:round IS NULL OR substring(v.context->>'round' from '[0-9]+$')::int=:round)
                ORDER BY m.kickoff_at DESC NULLS LAST,m.id DESC"""),{'season':season,'round':round_number}).mappings()
            return [dict(row) for row in rows]

    def dossier(self,match_id):
        from app.services.vt90_service import Vt90Service
        with self.engine.connect() as c:
            match=c.execute(text('SELECT id,date,home_team,away_team,football_season FROM matches WHERE id=:match'),{'match':match_id}).mappings().first()
            if match is None:raise ValueError('Partita non trovata.')
            season=match['football_season']
            rows=c.execute(text("""SELECT v.*,p.name AS player,a.minutes,a.match_id FROM vt90_ratings v JOIN appearances a ON a.id=v.appearance_id
                JOIN players p ON p.id=COALESCE((v.context->>'player_id')::int,a.player_id)
                WHERE a.match_id=:match AND a.minutes>0 AND v.model_version=:model AND v.data_version=:version
                ORDER BY p.name,v.coverage DESC"""),{'match':match_id,'model':MODEL_VERSION,'version':Vt90Service.version(c)}).mappings()
            players={}
            for row in rows:
                pid=row['context'].get('player_id');baseline=self._calculate(row,[])[3]
                if pid not in players:players[pid]={'id':pid,'name':row['player'],'team':row['context'].get('team'),'minutes':row['minutes'],'role':row['input_data']['ruolo'],
                    'before':baseline,'current':{k:row[k] for k in ['vt90','vt90_calibrated','fvt90','fvt90_calibrated']},'breakdown':row['breakdown']}
            events=[dict(r) for r in c.execute(text('SELECT * FROM vt90_manual_events WHERE id_partita=:match AND deleted_at IS NULL ORDER BY id'),{'match':match_id}).mappings()]
            history=[dict(r) for r in c.execute(text("SELECT h.id,h.event_id,h.actor_id,h.action,h.before_data,h.after_data,h.created_at FROM vt90_manual_event_audit h JOIN vt90_manual_events e ON e.id=h.event_id WHERE e.id_partita=:match ORDER BY h.id DESC LIMIT 100"),{'match':match_id}).mappings()]
        return {'match':dict(match),'players':list(players.values()),'events':events,'history':history}

    def preview(self,values,event_id=None):
        event=EventoManualeGiocatore(**values)
        with self.engine.connect() as c:
            season=self._season(c,event.id_partita,event.id_giocatore)
            rows=self._rating_rows(c,season,event.id_partita,event.id_giocatore)
            if not rows:raise ManualEventConflict('Voti in aggiornamento: riprova tra poco.')
            if event.codice_evento=='ERR_PORTIERE_GOL' and rows[0]['input_data']['ruolo']!='PORTIERE':raise ValueError('Questo episodio richiede un portiere.')
            records=list(c.execute(text('SELECT * FROM vt90_manual_events WHERE id_partita=:match AND id_giocatore=:player AND deleted_at IS NULL ORDER BY id'),{'match':event.id_partita,'player':event.id_giocatore}).mappings())
            if event_id is not None and not any(r['id']==event_id for r in records):raise ValueError('Episodio da modificare non trovato.')
            events=[{k:r[k] for k in FIELDS} for r in records if r['id']!=event_id]
            before=self._calculate(rows[0],[{k:r[k] for k in FIELDS} for r in records])[3]
            data,result,f,after=self._calculate(rows[0],events+[asdict(event)])
        return {'before':before,'after':after,'delta_manual':result.breakdown['delta_manuale'],
            'dettaglio_voto':result.breakdown['dettaglio_voto'],'breakdown':result.breakdown,
            'existing_automatic_penalty':(rows[0]['breakdown'].get('eventi') or {}).get('rigori_causati',{}).get('contributo')}
