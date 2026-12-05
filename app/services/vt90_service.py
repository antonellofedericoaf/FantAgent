"""Versioned Tattica90 ratings from local per-match statistics only."""
from collections import defaultdict
from dataclasses import asdict, replace
from datetime import datetime, timezone
import hashlib
import json
import re
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.analysis.voto_tattica90 import DatiPartita, MODEL_VERSION, BASE, calcola_vt90, conteggio
from app.analysis.vt90_advanced import from_source
from app.analysis.vt90_involvement import make_input
from app.services.vt90_involvement_context_service import Vt90InvolvementContextService
from app.services.sofascore_advanced_service import SofascoreAdvancedService
from app.analysis.fantacalcio_form import BonusRules
from app.database.connection import engine as default_engine
from app.services.derived_result_service import DerivedResultService
from app.services.fantasy_fixture_service import FantasyFixtureService
from app.services.football_display_service import player_statistics
from app.services.rating_comparison_service import RatingComparisonService
from app.services.response_cache import ResponseCache
from app.services.vt90_policy import single_rating
from app.services.vt90_context_service import Vt90ContextService

ROLE_MAP={'g':'PORTIERE','p':'PORTIERE','goalkeeper':'PORTIERE','portiere':'PORTIERE',
    'd':'DIFENSORE','defender':'DIFENSORE','difensore':'DIFENSORE',
    'm':'CENTROCAMPISTA','c':'CENTROCAMPISTA','midfielder':'CENTROCAMPISTA','centrocampista':'CENTROCAMPISTA',
    'f':'ATTACCANTE','a':'ATTACCANTE','attacker':'ATTACCANTE','forward':'ATTACCANTE','attaccante':'ATTACCANTE'}
STAT_MAP={'tiri_totali':'shots','tiri_in_porta':'shots_on_target','fuorigioco':'offsides',
    'passaggi_totali':'passes_attempted','passaggi_precisi':'passes_completed','passaggi_errati':'passes_failed',
    'passaggi_chiave':'key_passes','perc_precisione_passaggi':'pass_accuracy_percentage',
    'dribbling_tentati':'dribbles_attempted','dribbling_riusciti':'dribbles_successful','dribbling_subiti':'dribbled_past',
    'duelli_totali':'duels_total','duelli_vinti':'duels_won','duelli_persi':'duels_lost','perc_duelli_vinti':'duels_won_percentage',
    'interventi_difensivi':'tackles','intercetti':'interceptions','tiri_respinti':'blocks','respinte_spazzate':'clearances',
    'parate':'saves','gol_subiti':'goals_conceded','falli_commessi':'fouls_committed','falli_subiti':'fouls_suffered'}


def fantasy_adjustment(dati):
    """A fixed fantasy rule cannot redistribute an unknown goal/card counter.

    The known sum stays in the audit, but FVT90 is unavailable until every
    required bonus counter is known. No official fantasy vote replaces VT90.
    """
    rules=BonusRules();keeper=dati.ruolo=='PORTIERE'
    goals=conteggio(dati.gol_totali);penalties=conteggio(dati.gol_su_rigore)
    if goals==0:penalties=0
    contributions={'gol_azione':((goals-penalties)*rules.goal if goals is not None and penalties is not None and penalties<=goals else None),
        'gol_rigore':penalties*rules.penalty_goal if penalties is not None else None}
    for key,value,weight in [('assist',dati.assist_totali,rules.assist),('rigori_sbagliati',dati.rigori_sbagliati,rules.penalty_missed),
        ('autogol',dati.autogol,rules.own_goal),('ammonizioni',dati.ammonizioni,rules.yellow_card),('espulsioni',dati.espulsioni_totali,rules.red_card)]:
        observed=conteggio(value);contributions[key]=observed*weight if observed is not None else None
    if keeper:
        for key,value,weight in [('rigori_parati',dati.rigori_parati,rules.penalty_saved),('gol_subiti',dati.gol_subiti,rules.goalkeeper_conceded)]:
            observed=conteggio(value);contributions[key]=observed*weight if observed is not None else None
    missing=[k for k,v in contributions.items() if v is None]
    total=sum(v for v in contributions.values() if v is not None)
    return {'delta':total if not missing else None,'delta_noto':total,'voci':contributions,'mancanti':missing,'regole':asdict(rules)}


def match_input(row, bonus, context, canonical_pid, api_player_id, diretta_rating, sofa_metrics=None):
    raw=(row.get('raw_stats') or {}).get('api_football') or {}
    metrics=player_statistics(raw,row)
    values={target:metrics.get(source) for target,source in STAT_MAP.items()}
    for key in values:
        if not key.startswith('perc_'):values[key]=conteggio(values[key])
    role=ROLE_MAP.get(str((raw.get('games') or {}).get('position') or row.get('position') or '').casefold(),'')
    event=(context.get('players') or {}).get(api_player_id,{})
    red_total=bonus.get('red_cards',metrics.get('red_cards'))
    direct=0 if red_total==0 else None
    if event and event.get('direct_red',0)+event.get('second_yellow',0)==red_total:
        direct=event.get('direct_red',0)
    if role=='PORTIERE' and row.get('starter') is True and row.get('minutes')==context.get('duration') and red_total==0 and context.get('clutch_complete'):
        side=(context.get('player_teams') or {}).get(api_player_id)
        if side is not None:values['gol_subiti_ravvicinati_o_rigore']=min(values.get('gol_subiti') or 0,(context.get('penalties_against') or {}).get(side,0))
    lists={'lista_gol':event.get('goals',[]) if context.get('clutch_complete') else None,
           'lista_assist':event.get('assists',[]) if context.get('clutch_complete') else None}
    values.update(ruolo=role,minuti_giocati=conteggio(row.get('minutes')),
        rigori_causati=conteggio(metrics.get('penalties_committed')),
        gol_subiti_in_campo=(context.get('on_pitch') or {}).get(api_player_id,{}).get('goals_conceded'),
        ruolo_tattico=(context.get('tactical_roles') or {}).get(api_player_id),
        gol_totali=bonus.get('goals',conteggio(row.get('goals'))),gol_su_rigore=bonus.get('penalty_goals',metrics.get('penalties_scored')),
        assist_totali=bonus.get('assists',conteggio(row.get('assists'))),rigori_procurati=conteggio(metrics.get('penalties_won')),
        rigori_sbagliati=bonus.get('penalties_missed',metrics.get('penalties_missed')),
        rigori_parati=bonus.get('penalties_saved',metrics.get('penalties_saved')),
        autogol=bonus.get('own_goals'),ammonizioni=bonus.get('yellow_cards',metrics.get('yellow_cards')),
        espulsioni_dirette=direct,espulsioni_totali=red_total,
        voto_api_football=metrics.get('rating'),voto_diretta=diretta_rating,**lists)
    side=(context.get('player_teams') or {}).get(api_player_id)
    no_awards=context.get('no_penalties_awarded_teams') or []
    if values['rigori_procurati'] is None and side is not None and side in no_awards:
        values['rigori_procurati']=0
    opponents={team for team in (context.get('player_teams') or {}).values() if team is not None and team!=side}
    # An explicit keeper statistic is evidence of a save; a missed penalty alone is not.
    if role=='PORTIERE' and values['rigori_parati'] is None:
        saved=conteggio((sofa_metrics or {}).get('penaltySave'))
        faced=conteggio((sofa_metrics or {}).get('penaltyFaced'))
        if saved is not None and (faced is None or saved<=faced):
            values['rigori_parati']=saved
    if role=='PORTIERE' and values['rigori_parati'] is None and side is not None and len(opponents)==1 and next(iter(opponents)) in no_awards:
        values['rigori_parati']=0
    on_pitch=values['gol_subiti_in_campo']
    if role=='PORTIERE' and values['gol_subiti'] is None and on_pitch is not None:
        values['gol_subiti']=on_pitch
    return DatiPartita(**values)


def metrics_penalty_won_missing(row):
    raw=(row.get('raw_stats') or {}).get('api_football') or {}
    return conteggio((raw.get('penalty') or {}).get('won')) is None


class Vt90Service:
    MODEL_VERSION=MODEL_VERSION
    def __init__(self,engine=None):self.engine=engine or default_engine

    @staticmethod
    def version(c):return DerivedResultService._version(c,'vt90-ratings')

    def recompute(self,season):
        with self.engine.connect() as c:
            from app.services.vt90_manual_event_service import load_events,revision
            manual_revision=revision(c);manuals=load_events(c,season)
            from app.services.vt90_local_counter_service import local_missed_chances
            missed_chances=local_missed_chances(c,season)
            version=self.version(c)
            aliases=dict(c.execute(text('SELECT source_player_id,target_player_id FROM player_merges')).all())
            identities={pid:int(ext) for pid,ext in c.execute(text("SELECT player_id,external_id FROM player_external_identities WHERE source='api_football' AND external_id ~ '^[0-9]+$'"))}
            rows=[dict(r) for r in c.execute(text("""SELECT a.id AS appearance_id,a.player_id,a.match_id,a.played,a.starter,a.minutes,a.goals,a.assists,
                p.position,p.name AS player,m.date,m.kickoff_at,m.competition,m.home_team,m.away_team,
                s.rating,s.raw_stats,COALESCE(x.external_id,m.external_id) AS api_fixture_id
                FROM appearances a JOIN matches m ON m.id=a.match_id JOIN players p ON p.id=a.player_id
                LEFT JOIN appearance_advanced_stats s ON s.appearance_id=a.id AND s.source=a.source
                LEFT JOIN match_external_identities x ON x.match_id=m.id AND x.source='api_football'
                WHERE a.source='api_football' AND m.football_season=:season"""),{'season':season}).mappings()]
        def canonical(pid):
            seen=set()
            while pid in aliases and pid not in seen:seen.add(pid);pid=aliases[pid]
            return pid
        try:
            advanced={(r['player_id'],r['match_id']):r for r in
                SofascoreAdvancedService(self.engine).records(season,{canonical(r['player_id']) for r in rows})}
        except SQLAlchemyError:
            # An unavailable optional archive cannot block the API-Football engine.
            advanced={}
        try:
            involvement_roles=Vt90InvolvementContextService(self.engine).load({r['match_id'] for r in advanced.values()})
        except SQLAlchemyError:
            involvement_roles={}
        fantasy=FantasyFixtureService(self.engine).load(season)
        contexts=Vt90ContextService(self.engine).load(season)
        ratings={}  # VT90 computation does not need external editorial ratings.
        output=[];scored=0
        for row in rows:
            pid=canonical(row['player_id']);external=identities.get(pid) or identities.get(row['player_id'])
            context=contexts.get(str(row['api_fixture_id']),{})
            bonus=fantasy.get((pid,row['match_id']),{})
            direct=ratings.get(RatingComparisonService.key(pid,row['date'],row['home_team'],row['away_team']))
            source=advanced.get((pid,row['match_id']))
            data=match_input(row,bonus,context,pid,external,direct,source['metrics'] if source else None)
            data=replace(data,eventi_manuali=manuals.get((pid,row['match_id']),[]),
                statistiche_sofascore=from_source(source['metrics']) if source else None,
                coinvolgimento=make_input(source,involvement_roles.get((row['match_id'],external))),
                grandi_occasioni_mancate=missed_chances.get((pid,row['match_id'])))
            result=calcola_vt90(data)
            result.breakdown['presenza_in_campo']=(context.get('on_pitch') or {}).get(external,{})
            if metrics_penalty_won_missing(row) and data.rigori_procurati==0:
                result.breakdown['rigori_procurati_fonte']='nessun_rigore_assegnato_alla_squadra_nel_tabellino_completo'
            if data.ruolo=='PORTIERE' and data.rigori_parati==0 and conteggio((((row.get('raw_stats') or {}).get('api_football') or {}).get('penalty') or {}).get('saved')) is None:
                result.breakdown['rigori_parati_fonte']='conteggio_eventi_o_nessun_rigore_avversario_nel_tabellino'
            if data.ruolo=='PORTIERE' and source and data.rigori_parati is not None and bonus.get('penalties_saved') is None and conteggio((((row.get('raw_stats') or {}).get('api_football') or {}).get('penalty') or {}).get('saved')) is None and conteggio(source['metrics'].get('penaltySave'))==data.rigori_parati:
                result.breakdown['rigori_parati_fonte']='sofascore:penaltySave'
            adjustment=fantasy_adjustment(data);delta=adjustment['delta']
            pure=result.vt90
            calibrated=pure  # Compatibility storage; a single statistical vote is published.
            team_id=(context.get('player_teams') or {}).get(external)
            meta={'player_id':pid,'api_player_id':external,'api_fixture_id':row['api_fixture_id'],
                'team_id':team_id,'team':(context.get('team_names') or {}).get(external),
                'league_id':context.get('league_id'),'round':context.get('round'),
                'clutch_complete':context.get('clutch_complete',False)}
            input_data=asdict(data)
            fingerprint=hashlib.sha256(json.dumps([MODEL_VERSION,input_data,meta],sort_keys=True).encode()).hexdigest()
            encoded=lambda obj:json.dumps(obj,ensure_ascii=False,allow_nan=False)
            output.append({'appearance':row['appearance_id'],'model':MODEL_VERSION,'version':version,'hash':fingerprint,
                'pure':pure,'calibrated':calibrated,'fantasy':round(pure+delta,1) if pure is not None and delta is not None else None,
                'fantasy_calibrated':round(calibrated+delta,1) if calibrated is not None and delta is not None else None,
                'coverage':result.breakdown.get('copertura_metriche',0),'input':encoded(input_data),
                'breakdown':encoded(result.breakdown),'fantasy_breakdown':encoded(adjustment),'context':encoded(meta)})
            scored+=pure is not None
        statement=text("""INSERT INTO vt90_ratings(appearance_id,model_version,data_version,input_hash,vt90,vt90_calibrated,fvt90,fvt90_calibrated,
            coverage,input_data,breakdown,fantasy_breakdown,context) VALUES(:appearance,:model,:version,:hash,:pure,:calibrated,:fantasy,:fantasy_calibrated,
            :coverage,CAST(:input AS JSONB),CAST(:breakdown AS JSONB),CAST(:fantasy_breakdown AS JSONB),CAST(:context AS JSONB))
            ON CONFLICT(appearance_id) DO UPDATE SET model_version=EXCLUDED.model_version,data_version=EXCLUDED.data_version,input_hash=EXCLUDED.input_hash,
            vt90=EXCLUDED.vt90,vt90_calibrated=EXCLUDED.vt90_calibrated,fvt90=EXCLUDED.fvt90,fvt90_calibrated=EXCLUDED.fvt90_calibrated,
            coverage=EXCLUDED.coverage,input_data=EXCLUDED.input_data,breakdown=EXCLUDED.breakdown,fantasy_breakdown=EXCLUDED.fantasy_breakdown,
            context=EXCLUDED.context,updated_at=CURRENT_TIMESTAMP
            WHERE vt90_ratings.input_hash<>EXCLUDED.input_hash OR vt90_ratings.model_version<>EXCLUDED.model_version OR vt90_ratings.data_version<>EXCLUDED.data_version""")
        with self.engine.begin() as c:
            from app.services.vt90_manual_event_service import lock_season
            lock_season(c,season)
            if self.version(c)!=version or revision(c)!=manual_revision:
                raise RuntimeError('I dati sorgente sono cambiati: ripreparare VT90 dopo la raccolta.')
            if output:c.execute(statement,output)
        ResponseCache.clear_prefix('vt90:')
        return {'season':season,'model_version':MODEL_VERSION,'appearances':len(output),'rated':scored,
            'sv':len(output)-scored,'data_version':version,'generated_at':datetime.now(timezone.utc).isoformat()}

    def load(self,season,*,allow_stale=False):
        if getattr(getattr(self.engine,'dialect',None),'name',None)!='postgresql':return {}
        with self.engine.connect() as c:
            version=self.version(c)
            from app.services.vt90_manual_event_service import revision
            key=f'vt90:lookup:single:{season}:{MODEL_VERSION}:{version}:{revision(c)}:{allow_stale}'
            cached=ResponseCache.get(key)
            if cached is not None:return cached
            records=c.execute(text("""SELECT a.player_id,a.match_id,m.date,m.home_team,m.away_team,
                v.context->>'player_id' AS canonical_id,v.context->>'league_id' AS league_id,
                v.context->>'team_id' AS team_api_id,v.context->>'round' AS round,v.vt90,v.vt90_calibrated,v.coverage AS vt90_coverage,
                v.data_version AS rating_data_version,v.updated_at AS vt90_calculated_at,
                v.breakdown->>'motivo_sv' AS vt90_reason
                FROM vt90_ratings v JOIN appearances a ON a.id=v.appearance_id JOIN matches m ON m.id=a.match_id
                WHERE m.football_season=:season AND v.model_version=:model AND (v.data_version=:version OR :allow_stale)"""),
                {'season':season,'model':MODEL_VERSION,'version':version,'allow_stale':allow_stale}).mappings().all()
        result={}
        for record in records:
            row=single_rating(record);pid=int(row['canonical_id']) if row['canonical_id'] else row['player_id']
            row['vt90_model_version']=MODEL_VERSION
            row['vt90_is_stale']=row.pop('rating_data_version')!=version
            row['vt90_calculated_at']=row['vt90_calculated_at'].isoformat() if row['vt90_calculated_at'] else None
            row['vt90_status']='rated' if row['vt90'] is not None else 'sv' if row['vt90_reason']=='meno_di_15_minuti_senza_eventi_decisivi' else 'not_available'
            for local in {pid,row['player_id']}:
                for lookup_key in [(local,row['match_id']),RatingComparisonService.key(local,row['date'],row['home_team'],row['away_team'])]:
                    previous=result.get(lookup_key)
                    if previous is None or (row['vt90'] is not None,row['vt90_coverage'])>(previous['vt90'] is not None,previous['vt90_coverage']):result[lookup_key]=row
        return ResponseCache.set(key,result,45)

    def enrich(self,rows,season,player_id=None,lookup=None):
        lookup=self.load(season) if lookup is None else lookup
        for row in rows:
            pid=player_id or row.get('player_id')
            value=lookup.get((pid,row.get('match_id'))) or lookup.get(RatingComparisonService.key(pid,row.get('date'),row.get('home_team'),row.get('away_team')),{})
            row.update({key:value.get(key) for key in ['vt90','vt90_calibrated','vt90_coverage','vt90_model_version','vt90_status','vt90_is_stale','vt90_calculated_at']})
            row['vt90_calibrated']=row.get('vt90')
            if value.get('round') is not None:row['round']=value['round']
        return rows

    @staticmethod
    def averages(rows):
        result={"vt90_is_stale":any(r.get("vt90_is_stale",False) for r in rows),
                "vt90_calculated_at":max((r["vt90_calculated_at"] for r in rows if r.get("vt90_calculated_at")),default=None)}
        for field in ['vt90','vt90_calibrated']:
            values=[r['vt90'] for r in rows if r.get('vt90') is not None]
            result[field]=round(sum(values)/len(values),2) if values else None
            result[field+'_sample_size']=len(values)
        return result

    def has_source_data(self,season):
        with self.engine.connect() as c:
            return bool(c.execute(text("""SELECT EXISTS(SELECT 1 FROM appearances a JOIN matches m ON m.id=a.match_id
                WHERE a.source='api_football' AND m.football_season=:season) AND EXISTS(SELECT 1 FROM api_football_datasets
                WHERE season=:season AND kind='fixture_detail' AND league_id=135)"""),{'season':season}).scalar())

    def records(self,season,league_id=135,*,allow_stale=False):
        with self.engine.connect() as c:
            version=self.version(c)
            from app.services.vt90_manual_event_service import revision
            cache_key=f'vt90:records:single:{season}:{league_id}:{MODEL_VERSION}:{version}:{revision(c)}:{allow_stale}'
            cached=ResponseCache.get(cache_key)
            if cached is not None:return cached
            rows=c.execute(text("""SELECT a.player_id,a.match_id,a.minutes,a.played,m.date,m.kickoff_at,m.home_team,m.away_team,m.competition,
                p.name AS player,v.vt90,v.vt90_calibrated,v.fvt90,v.fvt90_calibrated,v.coverage,
                v.context,v.data_version AS rating_data_version,v.updated_at AS calculated_at,
                v.input_data AS inputs,v.fantasy_breakdown->'mancanti' AS fantasy_missing,
                v.breakdown->>'motivo_sv' AS sv_reason,
                q.external_player_id AS listone_id,q.player_name AS listone_name,q.classic_role,q.team_code
                FROM vt90_ratings v JOIN appearances a ON a.id=v.appearance_id JOIN matches m ON m.id=a.match_id JOIN players p ON p.id=a.player_id
                LEFT JOIN LATERAL (SELECT q.external_player_id,q.player_name,q.classic_role,q.team_code FROM fantacalcio_quotation_snapshots q
                    JOIN fantacalcio_import_runs r ON r.id=q.run_id WHERE q.player_id=COALESCE((v.context->>'player_id')::int,a.player_id)
                    AND r.season=m.football_season ORDER BY q.captured_at DESC,q.id DESC LIMIT 1) q ON TRUE
                WHERE m.football_season=:season AND v.model_version=:model AND (v.data_version=:version OR :allow_stale)
                AND (:league IS NULL OR (v.context->>'league_id')::int=:league)
                ORDER BY m.kickoff_at DESC NULLS LAST,a.id"""),{'season':season,'model':MODEL_VERSION,'version':version,'league':league_id,'allow_stale':allow_stale}).mappings().all()
            from app.services.player_name_service import PlayerNameService
            display_names=PlayerNameService.load(c,{r['context'].get('player_id',r['player_id']):r['player'] for r in rows})
        unique={}
        for raw in rows:
            from app.services.vt90_manual_event_service import public_rating
            row=public_rating(raw)
            row['is_stale']=row.pop('rating_data_version')!=version
            row['calculated_at']=row['calculated_at'].isoformat() if row['calculated_at'] else None
            context=row.pop('context');row['player_id']=context.get('player_id',row['player_id'])
            row['player']=display_names.get(row['player_id'],row['player'])
            row['team']=context.get('team');row['api_player_id']=context.get('api_player_id');row['api_team_id']=context.get('team_id');row['league_id']=context.get('league_id')
            match=re.search(r'(\d+)$',context.get('round') or '')
            row['round']=int(match.group(1)) if match else None
            row['role']=row['inputs']['ruolo'];row['position']={'PORTIERE':'goalkeeper','DIFENSORE':'defender','CENTROCAMPISTA':'midfielder','ATTACCANTE':'forward'}.get(row['role'])
            row['classic_role']=row['classic_role'] or {'PORTIERE':'P','DIFENSORE':'D','CENTROCAMPISTA':'C','ATTACCANTE':'A'}.get(row['role'])
            key=(row['player_id'],row['match_id'])
            if key not in unique or row['coverage']>unique[key]['coverage']:unique[key]=row
        return ResponseCache.set(cache_key,list(unique.values()),45)

    def detail(self,season,player_id,match_id,*,allow_stale=False):
        with self.engine.connect() as c:
            version=self.version(c)
            row=c.execute(text("""SELECT v.*,a.match_id,a.player_id,m.date,m.home_team,m.away_team,p.name AS player
                FROM vt90_ratings v JOIN appearances a ON a.id=v.appearance_id JOIN matches m ON m.id=a.match_id JOIN players p ON p.id=a.player_id
                WHERE m.football_season=:season AND a.match_id=:match AND COALESCE((v.context->>'player_id')::int,a.player_id)=:player
                AND v.model_version=:model AND (v.data_version=:version OR :allow_stale) ORDER BY v.coverage DESC LIMIT 1"""),
                {'season':season,'match':match_id,'player':player_id,'model':MODEL_VERSION,'version':version,'allow_stale':allow_stale}).mappings().first()
        if row is None:raise ValueError('Voto Tattica90 non disponibile per questa partita.')
        result=single_rating(row)
        result["is_stale"]=result["data_version"]!=version
        result["calculated_at"]=result["updated_at"].isoformat() if result.get("updated_at") else None
        return result

    def archive_status(self,season,records):
        stale=any(r.get("is_stale",False) for r in records)
        generated=max((r["calculated_at"] for r in records if r.get("calculated_at")),default=None)
        result={"status":"updating" if stale else "ready","is_stale":stale,"calculated_at":generated}
        if not stale:
            return result
        with self.engine.connect() as c:
            importing=bool(c.execute(text("""SELECT EXISTS(SELECT 1 FROM import_workflow_runs
                WHERE status IN ('queued','running'))""")).scalar())
            version=self.version(c)
        # Imports change the global source revision repeatedly: prepare once they finish.
        if not importing and self.has_source_data(season):
            DerivedResultService.enqueue('vt90-ratings',{'season':season},version)
        result["message"]=("Importazione in corso. Visualizzi i voti già salvati; il nuovo calcolo sarà disponibile dopo l’aggiornamento."
            if importing else "Visualizzi i voti già salvati. L’aggiornamento dei voti è in preparazione.")
        return result

    @staticmethod
    def aggregate(rows):
        groups=defaultdict(list)
        for row in rows:
            if row.get('played') or (row.get('minutes') or 0)>0:groups[row['player_id']].append(single_rating(row))
        result=[]
        for pid,games in groups.items():
            first=games[0]
            row={k:first.get(k) for k in ['player_id','player','team','classic_role','role','position','listone_id','listone_name','team_code']}
            row.update(is_stale=any(g.get("is_stale",False) for g in games),
                calculated_at=max((g["calculated_at"] for g in games if g.get("calculated_at")),default=None),
                matches=len(games),minutes=sum(g['minutes'] or 0 for g in games),
                teams=list(dict.fromkeys(g['team'] for g in games if g.get('team'))),
                coverage=round(sum(g['coverage'] for g in games)/len(games),4))
            for field in ['vt90','vt90_calibrated','fvt90','fvt90_calibrated']:
                values=[g[field] for g in games if g.get(field) is not None]
                row[field]=round(sum(values)/len(values),2) if values else None
                row[field+'_sample_size']=len(values)
            for field in ['gol_totali','gol_su_rigore','assist_totali','rigori_sbagliati','rigori_parati','autogol','gol_subiti','ammonizioni','espulsioni_totali']:
                values=[g['inputs'].get(field) for g in games]
                row[field]=sum(values) if all(v is not None for v in values) else None
                row[field+'_sample_size']=sum(v is not None for v in values)
            result.append(row)
        return result

    @staticmethod
    def metadata():
        from app.analysis.voto_tattica90 import PESI_RUOLO,TARGET_PASSAGGI
        return {'version':MODEL_VERSION,'base':BASE,'pure_name':'VT90','canonical_vote':'vt90','external_rating_required':False,
            'automatic_import':{'state':'AUTO_OPTA','one_event_per_type':True,
                'fields':['errorLeadToAGoal','penaltyConceded'],'missed_chance_fallback_floor':-.30},
            'advanced':{'modes':['ADVANCED','BASE_FALLBACK'],'fallback':'per_block',
                'goalkeeper':'base_unchanged','physical_metrics':'display_only',
                'creativity_cap':.65,'progression_cap':.15,'control_floor':-.12,
                'defense_caps':{'DIFENSORE':.85,'CENTROCAMPISTA':.65,'ATTACCANTE':.40}},
            'missing_metric_policy':'observed_only_no_uplift',
            'safeguards':{'goalkeeper':[6.5,6.0],'penalty_save_ceiling_extra':.5,
                'defender_thresholds':[7.6,7.1,6.6,6.0],'midfielder_thresholds':[7.6,6.8],
                'soft_excess_multiplier':.25,'soft_max_extra':.5,'sterile_attacker':[7.3,7.5]},
            'minimum_minutes':15,'field_bounds':[-1.50,2.50],'algorithm_bounds':[3.0,10.0],
            'statistical_weights':PESI_RUOLO,'passing_targets':TARGET_PASSAGGI,
            'fantasy_rules':asdict(BonusRules()),'empirically_calibrated':False,
            'export_schema':'fc-votes-13-columns','automatic_leghe_import_verified':False}

    @classmethod
    def season_averages(cls,lookup,player_id,league_id=None,team_api_id=None):
        rows=[v for key,v in lookup.items() if len(key)==2 and key[0]==player_id
            and (league_id is None or str(v.get('league_id'))==str(league_id))
            and (team_api_id is None or str(v.get('team_api_id'))==str(team_api_id))]
        return cls.averages(rows)

    @classmethod
    def summary_index(cls,lookup,league_id=135):
        groups=defaultdict(list)
        for key,row in lookup.items():
            if len(key)==2 and (league_id is None or str(row.get('league_id'))==str(league_id)):
                groups[key[0]].append(row)
        return {pid:cls.averages(rows) for pid,rows in groups.items()}
