"""Audited, recoverable football-only identity migration with stable alias IDs."""
import gzip
import hashlib
import json
import os
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
from uuid import uuid4
from sqlalchemy import text,inspect
from sqlalchemy.exc import IntegrityError
from app.database.connection import engine as default_engine
from app.services.player_identity_service import PlayerIdentityService


class CanonicalPlayerMergeService:
    ALLOWED={"players","appearances","appearance_advanced_stats","player_stats","events","lineups",
      "player_availability_events","player_external_identities","player_external_season_stats",
      "player_injuries","player_merges","player_scores","player_suspensions","player_tactical_profiles",
      "player_team_memberships","player_team_seasons","starter_predictions","fantacalcio_quotation_snapshots",
      "fantacalcio_stat_snapshots","api_football_datasets","api_football_roster_changes","player_serie_a_status"}
    ROOT=Path(__file__).resolve().parents[2]/"data"/"player_identity_backups"

    def __init__(self,engine=None):
        self.engine=engine or default_engine
        self.meta={};self.refs=defaultdict(list);self.counts=Counter();self.conflicts=[]

    def _schema(self,c):
        inspector=inspect(c)
        for table in self.ALLOWED:
            if not inspector.has_table(table):continue
            columns=inspector.get_columns(table)
            self.meta[table]={"columns":{col['name']:str(col['type']) for col in columns},"pk":inspector.get_pk_constraint(table)['constrained_columns']}
            if self.meta[table]['pk']!=['id']:raise ValueError("Tabella calcio con chiave non supportata: "+table)
            for fk in inspector.get_foreign_keys(table):
                if len(fk['constrained_columns'])==1 and fk['referred_columns']==['id']:
                    self.refs[fk['referred_table']].append((table,fk['constrained_columns'][0]))
        actual=c.execute(text("""SELECT tc.table_name,kcu.column_name FROM information_schema.table_constraints tc
          JOIN information_schema.key_column_usage kcu USING(constraint_name,table_schema)
          JOIN information_schema.constraint_column_usage ccu USING(constraint_name,table_schema)
          WHERE tc.constraint_type='FOREIGN KEY' AND ccu.table_name='players' AND tc.table_schema=current_schema()""")).all()
        if any(table not in self.ALLOWED for table,column in actual):raise ValueError("Nuovi riferimenti ai calciatori da gestire prima della migrazione.")
        self.indexes={r['indexname']:dict(r) for r in c.execute(text("""SELECT t.relname AS table_name,i.relname AS indexname,
          array_agg(a.attname ORDER BY u.ord) AS columns,pg_get_expr(x.indpred,x.indrelid) AS predicate
          FROM pg_index x JOIN pg_class i ON i.oid=x.indexrelid JOIN pg_class t ON t.oid=x.indrelid
          JOIN pg_namespace ns ON ns.oid=t.relnamespace CROSS JOIN LATERAL unnest(x.indkey) WITH ORDINALITY AS u(attnum,ord)
          JOIN pg_attribute a ON a.attrelid=t.oid AND a.attnum=u.attnum
          WHERE x.indisunique AND ns.nspname=current_schema() GROUP BY t.relname,i.relname,x.indpred,x.indrelid""")).mappings()}

    def _snapshot(self,c,plan):
        ids=sorted({pid for row in plan['clusters'] for pid in [row['canonical_id'],*row['source_ids']]})
        self.ROOT.mkdir(parents=True,exist_ok=True,mode=0o700)
        path=self.ROOT/("players-"+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid4().hex[:8]+'.jsonl.gz')
        descriptor=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);counts=Counter()
        appearances=[r[0] for r in c.execute(text('SELECT id FROM appearances WHERE player_id=ANY(:ids)'),{'ids':ids})]
        with os.fdopen(descriptor,'wb') as raw,gzip.open(raw,'wt',encoding='utf-8') as out:
            out.write(json.dumps({'format':1,'purpose':'canonical_player_merge','ids':ids,'plan':plan},default=str)+'\n')
            for table,meta in sorted(self.meta.items()):
                fields=[];params={'ids':ids,'appearances':appearances}
                if table=='players':fields.append('id=ANY(:ids)')
                fields.extend('"'+column+'"=ANY(:ids)' for ref,column in self.refs['players'] if ref==table)
                if table in {'appearance_advanced_stats','player_stats'}:fields.append('appearance_id=ANY(:appearances)')
                if not fields:continue
                rows=c.execute(text('SELECT to_jsonb(t) FROM "'+table+'" t WHERE '+ ' OR '.join(fields)+' ORDER BY id'),params)
                for (record,) in rows:
                    out.write(json.dumps({'table':table,'row':record},ensure_ascii=False)+'\n');counts[table]+=1
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        with gzip.open(path,'rt',encoding='utf-8') as check:
            next(check);verified=Counter(json.loads(line)['table'] for line in check)
        if verified!=counts:raise RuntimeError("Backup identita incompleto.")
        manifest={'file':path.name,'sha256':digest,'counts':dict(counts),'created_at':datetime.now(timezone.utc).isoformat()}
        target=path.with_suffix(path.suffix+'.manifest.json')
        descriptor=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(descriptor,'w') as output:json.dump(manifest,output,indent=2)
        return {'backup':str(path),'manifest':str(target),**manifest}

    def _update(self,c,table,record_id,values):
        assignments=[];params={'record_id':record_id}
        for key,value in values.items():
            if key=='id' or key not in self.meta[table]['columns']:continue
            parameter='v_'+key;kind=self.meta[table]['columns'][key].lower()
            if kind in {'json','jsonb'}:
                assignments.append('"'+key+'"=CAST(:'+parameter+' AS '+kind+')');params[parameter]=json.dumps(value,default=str) if value is not None else None
            else:assignments.append('"'+key+'"=:'+parameter);params[parameter]=value
        if assignments:c.execute(text('UPDATE "'+table+'" SET '+','.join(assignments)+' WHERE id=:record_id'),params)


    def _move_fk(self,c,table,column,source,target):
        if source==target:return
        try:
            with c.begin_nested():
                count=c.execute(text('UPDATE "'+table+'" SET "'+column+'"=:target WHERE "'+column+'"=:source'),{'source':source,'target':target}).rowcount
            self.counts['moved:'+table]+=count
            return
        except IntegrityError:
            pass
        rows=c.execute(text('SELECT * FROM "'+table+'" WHERE "'+column+'"=:source ORDER BY id'),{'source':source}).mappings().all()
        for row in rows:
            try:
                with c.begin_nested():self._update(c,table,row['id'],{column:target})
                self.counts['moved:'+table]+=1
                continue
            except IntegrityError as error:
                index=self.indexes.get(getattr(getattr(error.orig,'diag',None),'constraint_name',None))
            if not index or index['table_name']!=table or column not in index['columns']:
                raise ValueError('Vincolo non gestito nella fusione: '+table)
            params={};conditions=[]
            for key in index['columns']:
                params[key]=target if key==column else row[key]
                conditions.append('"'+key+'" IS NOT DISTINCT FROM :'+key)
            if index['predicate']:conditions.append('('+index['predicate']+')')
            other=c.execute(text('SELECT * FROM "'+table+'" WHERE '+' AND '.join(conditions)),params).mappings().one()
            if table=='player_external_identities' and row['external_id']!=other['external_id']:
                raise ValueError('Due identita della stessa fonte non possono essere fuse automaticamente.')
            if table=='player_team_memberships' and row['is_active']:
                self._update(c,table,row['id'],{'is_active':False,'last_seen_on':datetime.now(timezone.utc).date(),column:target})
                self.counts['historical_memberships_retained']+=1
                continue
            preferred=None
            if table=='appearances' and 'appearance_advanced_stats' in self.meta:
                stamps=dict(c.execute(text('SELECT appearance_id,MAX(collected_at) FROM appearance_advanced_stats WHERE appearance_id=ANY(:ids) GROUP BY appearance_id'),{'ids':[row['id'],other['id']]}).all())
                first,second=stamps.get(row['id']),stamps.get(other['id'])
                if first or second:preferred=str(first or '')>str(second or '')
            for child,child_column in self.refs.get(table,[]):self._move_fk(c,child,child_column,row['id'],other['id'])
            values=self._combine(row,other,preferred);values.pop('id',None);values[column]=target
            self._update(c,table,other['id'],values)
            c.execute(text('DELETE FROM "'+table+'" WHERE id=:id'),{'id':row['id']})
            self.counts['deduplicated:'+table]+=1
            self.conflicts.append({'table':table,'archived_row_id':row['id'],'retained_row_id':other['id']})

    @staticmethod
    def _combine(source,target,preferred_source=None):
        def quality(row):
            stamp=next((row.get(key) for key in ('collected_at','updated_at','last_seen_at','created_at') if row.get(key)),None)
            return (row.get('source')=='api_football',str(stamp or ''),sum(value is not None for value in row.values()))
        choose_source=quality(source)>quality(target) if preferred_source is None else preferred_source
        first,second=(source,target) if choose_source else (target,source)
        result={key:first[key] if first[key] is not None else second.get(key) for key in first}
        for key in first:
            if isinstance(first[key],dict) and isinstance(second.get(key),dict):result[key]={**second[key],**first[key]}
        for field,operation in [('first_seen_on',min),('last_seen_on',max)]:
            if field in result:
                dates=[row.get(field) for row in (source,target) if row.get(field)]
                result[field]=operation(dates) if dates else None
        return result


    def apply(self,plan=None):
        with self.engine.begin() as c:
            c.execute(text("SET LOCAL lock_timeout='5s'"))
            c.execute(text('SELECT pg_advisory_xact_lock(90417235)'))
            self._schema(c)
            for table in sorted(self.meta):c.execute(text('LOCK TABLE "'+table+'" IN SHARE ROW EXCLUSIVE MODE'))
            plan=plan or PlayerIdentityService(self.engine).preview()
            if not plan['clusters']:return {'merged':0,'moved':{},'unresolved':plan.get('unresolved',[])}
            targets={r['canonical_id'] for r in plan['clusters']};sources={s for r in plan['clusters'] for s in r['source_ids']}
            if targets&sources:raise ValueError('Gruppi di identita sovrapposti: necessaria una verifica.')
            backup=self._snapshot(c,plan)
            merged=0
            for cluster in plan['clusters']:
                target=cluster['canonical_id']
                current=c.execute(text('SELECT * FROM players WHERE id=:id'),{'id':target}).mappings().one()
                if current['status']=='MERGED':raise ValueError('Destinazione gia unita: rigenerare il piano.')
                for source in cluster['source_ids']:
                    original=c.execute(text('SELECT * FROM players WHERE id=:id'),{'id':source}).mappings().one()
                    existing=c.execute(text('SELECT target_player_id FROM player_merges WHERE source_player_id=:id'),{'id':source}).scalar()
                    if existing is not None:
                        if existing!=target:raise ValueError('Alias calciatore gia associato a un altro ID.')
                        continue
                    start=dict(self.counts);before_conflicts=len(self.conflicts)
                    for table,column in self.refs['players']:
                        if (table=='player_merges' and column=='source_player_id') or table=='api_football_roster_changes':continue
                        self._move_fk(c,table,column,source,target)
                    if original['external_source']=='api_football' and original['status']=='ACTIVE':
                        self._update(c,'players',target,{'team_id':original['team_id'],'status':'ACTIVE'})
                    if not current.get('position') and original.get('position'):
                        self._update(c,'players',target,{'position':original['position']})
                    self._update(c,'players',source,{'status':'MERGED'})
                    details={'backup_manifest':backup['manifest'],'api_id':cluster['api_id'],
                        'moved':{key:self.counts[key]-start.get(key,0) for key in self.counts if self.counts[key]!=start.get(key,0)},
                        'conflicts_retained_in_backup':self.conflicts[before_conflicts:]}
                    c.execute(text("""INSERT INTO player_merges(source_player_id,target_player_id,reason,details,merged_at)
                        VALUES(:source,:target,:reason,CAST(:details AS JSON),CURRENT_TIMESTAMP)"""),
                        {'source':source,'target':target,'reason':cluster['reason'],'details':json.dumps(details)})
                    merged+=1
            for table,column in self.refs['players']:
                if (table=='player_merges' and column=='source_player_id') or table=='api_football_roster_changes':continue
                count=c.execute(text('SELECT COUNT(*) FROM "'+table+'" WHERE "'+column+'"=ANY(:ids)'),{'ids':sorted(sources)}).scalar()
                if count:raise RuntimeError('Riferimenti operativi rimasti su identita duplicate: '+table)
            return {'merged':merged,'clusters':len(plan['clusters']),'moved':dict(self.counts),'backup':backup,
                    'unresolved':plan.get('unresolved',[]),'preserved_audit':'Gli audit di rosa conservano gli ID originari; gli alias rimandano al canonico.'}
