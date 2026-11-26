"""Automatic source episodes and subsequent administrator corrections."""
from contextlib import contextmanager
from uuid import uuid5,NAMESPACE_URL
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.services.vt90_manual_event_service import Vt90ManualEventService,ManualEventConflict,lock_season,FIELDS
from app.normalization.team_names import same_team


class TransactionEngine:
    def __init__(self,connection):self.connection=connection
    @contextmanager
    def connect(self):yield self.connection
    @contextmanager
    def begin(self):
        with self.connection.begin_nested():yield self.connection


class Vt90DraftReviewService:
    def __init__(self,engine=None):self.engine=engine or default_engine

    def list(self,season,round_number=None,status='all'):
        if status not in {'pending','approved','dismissed','withdrawn','all'}:raise ValueError('Stato bozza non valido.')
        where="season=:season AND (:round IS NULL OR round_number=:round) AND (:status='all' OR status=:status)"
        params={'season':season,'round':round_number,'status':status}
        with self.engine.connect() as c:
            rows=[dict(r) for r in c.execute(text('SELECT d.*,e.revision AS manual_event_revision,e.deleted_at AS manual_deleted_at,e.gravita AS applied_gravita,e.codice_evento AS applied_code,p.name AS local_player_name FROM vt90_review_drafts d LEFT JOIN vt90_manual_events e ON e.id=d.manual_event_id LEFT JOIN players p ON p.id=d.id_giocatore WHERE '+where.replace(" OR status="," OR d.status=")+' ORDER BY round_number DESC,source_event_id,source_player_name,stat_key,occurrence LIMIT 500'),params).mappings()]
            from app.services.vt90_draft_store import Vt90DraftStore
            Vt90DraftStore().annotate_unresolved(c,season,rows)
            total=c.execute(text('SELECT count(*) FROM vt90_review_drafts WHERE '+where),params).scalar()
            last=c.execute(text('SELECT * FROM vt90_review_import_runs WHERE season=:season ORDER BY started_at DESC LIMIT 1'),{'season':season}).mappings().first()
        return {'rows':rows,'total':total,'last_import':dict(last) if last else None}

    def approve(self,draft_id,values,actor_id,expected_revision,*,invalidate=True,automatic=False):
        with self.engine.begin() as c:
            season=c.execute(text('SELECT season FROM vt90_review_drafts WHERE id=:id'),{'id':draft_id}).scalar()
            if season is None:raise ValueError('Bozza non trovata.')
            lock_season(c,season)
            draft=c.execute(text('SELECT * FROM vt90_review_drafts WHERE id=:id FOR UPDATE'),{'id':draft_id}).mappings().first()
            if draft is None:raise ValueError('Bozza non trovata.')
            if draft['status']!='pending' or draft['revision']!=expected_revision:raise ManualEventConflict('Bozza gia revisionata o aggiornata: ricarica l’elenco.')
            if automatic:
                from app.analysis.vt90_import_policy import normalize_fixture
                fact={**dict(draft),'code':draft['suggested_code'],'penalty':draft['raw_details'].get('penalty',{})}
                if not normalize_fixture({'facts':[fact]})['facts']:raise ValueError('Segnalazione esclusa dalla policy automatica.')
            match=c.execute(text('SELECT date,home_team,away_team FROM matches WHERE id=:id'),{'id':values['id_partita']}).mappings().first()
            expected_date=draft['source_date'].strftime('%d.%m.%y')
            if not match or match['date']!=expected_date or not same_team(match['home_team'],draft['source_home']) or not same_team(match['away_team'],draft['source_away']):raise ValueError('La partita scelta non corrisponde alla segnalazione SofaScore.')
            manual=Vt90ManualEventService(TransactionEngine(c))
            rows=manual._rating_rows(c,draft['season'],values['id_partita'],values['id_giocatore'])
            if not rows or not same_team(rows[0]['context'].get('team'),draft['source_team']):raise ValueError('Il giocatore deve appartenere alla squadra segnalata in questa partita.')
            for table,source_col,target_col,source_id,target_id in [('vt90_sofa_player_links','source_player_id','player_id',draft['source_player_id'],values['id_giocatore']),('vt90_sofa_fixture_links','source_event_id','match_id',draft['source_event_id'],values['id_partita'])]:
                existing=c.execute(text(f'SELECT {target_col} FROM {table} WHERE {source_col}=:source'),{'source':source_id}).scalar()
                if existing is not None and existing!=target_id:raise ManualEventConflict('Identita gia collegata a un altro elemento: verifica l’abbinamento.')
                if automatic:continue
                c.execute(text(f'INSERT INTO {table}({source_col},{target_col},confirmed_by) VALUES(:source,:target,:actor) ON CONFLICT({source_col}) DO NOTHING'),{'source':source_id,'target':target_id,'actor':actor_id})
                linked=c.execute(text(f'SELECT {target_col} FROM {table} WHERE {source_col}=:source'),{'source':source_id}).scalar()
                if linked!=target_id:raise ManualEventConflict('Identita confermata da un altro amministratore: ricarica.')
            request_id=str(uuid5(NAMESPACE_URL,draft['source_key']+':revision:'+str(draft['revision'])))
            result=manual.save(values,actor_id,request_id=request_id,invalidate=False,origin='sofascore' if automatic else 'admin')
            c.execute(text("UPDATE vt90_review_drafts SET status='approved',applied_automatically=:automatic,manual_event_id=:event,id_partita=:match,id_giocatore=:player,gravita=:gravity,reviewed_by=:actor,reviewed_at=CURRENT_TIMESTAMP,revision=revision+1,updated_at=CURRENT_TIMESTAMP WHERE id=:id"),
                {'id':draft_id,'automatic':automatic,'event':result['event']['id'],'match':values['id_partita'],'player':values['id_giocatore'],'gravity':values['gravita'],'actor':actor_id})
        if invalidate:
            if not automatic:
                related=self.apply_pending(draft['season'],source_player_id=draft['source_player_id'])
                result['related_applied']=related['approved_count']
                if related['approved_count']:
                    with self.engine.connect() as c:
                        current=Vt90ManualEventService._rating_rows(c,draft['season'],values['id_partita'],values['id_giocatore'])
                        if current:result['votes']={key:current[0][key] for key in ('vt90','vt90_calibrated','fvt90','fvt90_calibrated')}
            Vt90ManualEventService(self.engine)._invalidate(draft['season'])
        return result

    def approve_many(self,items,actor_id,*,automatic=False):
        """Commit each selected proposal once; keep conflicts visible to the admin."""
        if not 1<=len(items)<=500 or len({item['id'] for item in items})!=len(items):
            raise ValueError('Seleziona da 1 a 500 bozze diverse.')
        approved=[];errors=[];seasons=set()
        try:
            for item in items:
                try:
                    with self.engine.connect() as c:
                        draft=c.execute(text('SELECT * FROM vt90_review_drafts WHERE id=:id'),{'id':item['id']}).mappings().first()
                    if draft is None:raise ValueError('Bozza non trovata.')
                    if not draft['id_partita'] or not draft['id_giocatore'] or not draft['suggested_code']:
                        raise ValueError('Completa prima gli abbinamenti e il tipo di episodio con Rivedi.')
                    warnings=' '.join(draft['raw_details'].get('warnings',[]))
                    notes=(f"SofaScore: {draft['stat_key']}={draft['raw_count']} · episodio {draft['occurrence']}/{draft['raw_count']}. "
                           f"{warnings} https://www.sofascore.com/api/v1/event/{draft['source_event_id']}/lineups")
                    values={'id_partita':draft['id_partita'],'id_giocatore':draft['id_giocatore'],
                            'codice_evento':draft['suggested_code'],'gravita':'AUTO_OPTA' if automatic else ('GRAVE' if draft['gravita']=='AUTO_OPTA' else draft['gravita']),'note_opzionali':notes[:2000]}
                    result=self.approve(draft['id'],values,actor_id,item['revision'],invalidate=False,**({'automatic':True} if automatic else {}))
                    approved.append({'id':draft['id'],'manual_event_id':result['event']['id']})
                    seasons.add(draft['season'])
                except (ValueError,ManualEventConflict) as error:
                    errors.append({'id':item['id'],'message':str(error)})
        finally:
            for season in seasons:Vt90ManualEventService(self.engine)._invalidate(season)
        return {'approved':approved,'errors':errors,'approved_count':len(approved),'error_count':len(errors)}

    def apply_pending(self,season,source_player_id=None):
        from app.services.vt90_draft_store import Vt90DraftStore
        with self.engine.begin() as c:
            reconciled=Vt90DraftStore().reconcile_pending(c,season,source_player_id)
            c.execute(text("""UPDATE vt90_review_drafts d SET status='withdrawn',revision=revision+1,
                raw_details=raw_details||'{"policy_reason":"existing_special_event"}'::jsonb,updated_at=CURRENT_TIMESTAMP
                WHERE d.season=:season AND d.status='pending' AND EXISTS(
                    SELECT 1 FROM vt90_manual_events e WHERE e.id_partita=d.id_partita
                    AND e.id_giocatore=d.id_giocatore AND e.codice_evento=d.suggested_code AND e.deleted_at IS NULL)"""),{'season':season})
        with self.engine.connect() as c:
            items=[dict(r) for r in c.execute(text("SELECT id,revision FROM vt90_review_drafts WHERE season=:season AND status='pending' AND (:source_player IS NULL OR source_player_id=:source_player) AND id_partita IS NOT NULL AND id_giocatore IS NOT NULL AND suggested_code IS NOT NULL AND stat_key IN ('errorLeadToAGoal','penaltyConceded') AND occurrence=1 ORDER BY id"),{'season':season,'source_player':source_player_id}).mappings()]
        result={'approved':[],'errors':[],'approved_count':0,'error_count':0,'reconciled':reconciled}
        for start in range(0,len(items),500):
            batch=self.approve_many(items[start:start+500],None,automatic=True)
            for key in ('approved','errors'):result[key].extend(batch[key])
            for key in ('approved_count','error_count'):result[key]+=batch[key]
        with self.engine.connect() as c:
            result['unresolved']=c.execute(text("SELECT count(*) FROM vt90_review_drafts WHERE season=:season AND status='pending'"),{'season':season}).scalar()
        return result

    def revise_applied(self,draft_id,actor_id,expected_revision,*,severity=None,remove=False):
        if not remove and severity not in {'GRAVE','GRAVISSIMO'}:raise ValueError('Gravita non valida.')
        with self.engine.begin() as c:
            season=c.execute(text('SELECT season FROM vt90_review_drafts WHERE id=:id'),{'id':draft_id}).scalar()
            if season is None:raise ValueError('Episodio non trovato.')
            lock_season(c,season)
            draft=c.execute(text('SELECT * FROM vt90_review_drafts WHERE id=:id FOR UPDATE'),{'id':draft_id}).mappings().one()
            if draft['revision']!=expected_revision or draft['status']!='approved':raise ManualEventConflict('Episodio gia modificato: ricarica l’elenco.')
            event=c.execute(text('SELECT * FROM vt90_manual_events WHERE id=:id'),{'id':draft['manual_event_id']}).mappings().first()
            if event is None or event['deleted_at'] is not None:raise ManualEventConflict('Episodio gia rimosso: ricarica l’elenco.')
            values={key:event[key] for key in FIELDS}
            if severity is not None:values['gravita']=severity
            result=Vt90ManualEventService(TransactionEngine(c)).save(values,actor_id,event_id=event['id'],expected_revision=event['revision'],delete=remove,invalidate=False)
        Vt90ManualEventService(self.engine)._invalidate(season)
        return result

    def dismiss(self,draft_id,actor_id,expected_revision,reopen=False):
        with self.engine.begin() as c:
            row=c.execute(text('SELECT * FROM vt90_review_drafts WHERE id=:id FOR UPDATE'),{'id':draft_id}).mappings().first()
            if row is None:raise ValueError('Bozza non trovata.')
            allowed={'dismissed'} if reopen else {'pending'}
            if row['status'] not in allowed or row['revision']!=expected_revision:raise ManualEventConflict('Stato della bozza cambiato: ricarica l’elenco.')
            result=c.execute(text("UPDATE vt90_review_drafts SET status=:status,reviewed_by=:actor,reviewed_at=CURRENT_TIMESTAMP,revision=revision+1,updated_at=CURRENT_TIMESTAMP WHERE id=:id RETURNING *"),
                {'id':draft_id,'actor':actor_id,'status':'pending' if reopen else 'dismissed'}).mappings().one()
        return dict(result)
