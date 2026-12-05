"""Descriptive lineups and transparent explanations; never change the deal score."""
from collections import defaultdict
from datetime import datetime,timezone
import math
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.services.quotation_forecast_service import QuotationForecastService

MIN_RATED=6
MIN_MINUTES=450
MIN_AVERAGE_MINUTES=60
FORMATIONS=((3,4,3),)
CEILINGS={'p':14,'d':18,'c':24,'a':34}


def explain_value(row):
    m=row.get('system_metrics') or {};fc=row.get('fantacalcio_stats') or {}
    clamp=lambda value:max(0.,min(1.,value))
    starts=clamp(m.get('recent_starter_rate') or 0)
    rating=fc.get('average_rating')
    source='Fantacalcio.it'
    if rating is None:
        rating=m.get('average_rating');source=m.get('rating_source') or 'non disponibile'
    appearances=max(m.get('appearances',0),fc.get('appearances',0) or 0)
    production=(m.get('goals',0)+m.get('assists',0))/max(m.get('appearances',0),1)
    definitions=[
        ('Titolarit\u00e0 recente',starts,.35,starts*100,'ultime cinque partite della squadra'),
        ('Voto medio',clamp(((rating or 5.5)-5.5)/1.8),.20,rating,source),
        ('Fantamedia',clamp(((fc.get('fantasy_average') or 5.5)-5.5)/2.7),.25,fc.get('fantasy_average'),'Fantacalcio.it'),
        ('Gol + assist per presenza',clamp(production/.65),.15,production,'partite ufficiali con il club attuale'),
        ('Ampiezza del campione',clamp(appearances/8),.05,appearances,'presenze osservate'),
    ]
    components=[{'label':label,'normalized':value,'weight':weight,'observed':observed,
                 'contribution':value*weight*100,'source':origin}
                for label,value,weight,observed,origin in definitions]
    performance=sum(c['contribution'] for c in components)/100
    qa=float(row.get('classic_current') or 1)
    factor=(10/(qa+5))**.62
    reference=max(1.,performance*CEILINGS.get(str(row.get('classic_role') or '').lower(),20))
    history=row.get('quotation_history') or []
    by_day={}
    for item in history:
        stamp=QuotationForecastService.timestamp(item.get('captured_at'))
        if stamp is not None and item.get('classic_current') is not None:
            by_day[stamp.date().isoformat()]={'date':stamp.date().isoformat(),'qa':item['classic_current']}
    return {'components':components,'price_factor':factor,'reconstructed_deal_score':round(performance*factor*100,1),
            'reference_qa':round(reference,2),'reference_qa_kind':'current_performance_comparison_not_future_price',
            'gap_to_reference':round(reference-qa,2),'initial_qa':row.get('classic_initial'),
            'season_qa_change':qa-row['classic_initial'] if row.get('classic_initial') is not None else None,
            'minutes':m.get('minutes'),'appearances':m.get('appearances'),
            'average_minutes':round(m.get('minutes',0)/m['appearances'],1) if m.get('appearances') else None,
            'vt90':m.get('vt90'),'vt90_sample_size':m.get('vt90_sample_size',0),
            'vt90_role_in_score':'comparison_only','evidence_as_of':row.get('evidence_as_of'),
            'statistics_as_of':(row.get('statistics_run') or {}).get('captured_at'),
            'quotation_history_by_day':list(by_day.values()),
            'future_numeric_qa':None,'forecast':row.get('forecast'),
            'horizon':'prossimo aggiornamento distinto delle quotazioni',
            'conditions':['Titolarit\u00e0 e rendimento osservati devono mantenersi.',
                          'Il riferimento di rendimento non \u00e8 una previsione della prossima QA.']}


def percentile(value,values):
    return (sum(v<value for v in values)+.5*sum(v==value for v in values))/len(values) if values else None


def select_eleven(candidates,key,descending=True):
    groups={role:sorted([r for r in candidates if r['role']==role and r.get(key) is not None
                         and (key=='vt90_mean' or (r[key]>0 if descending else r[key]<0))],
                         key=lambda r:((-r[key] if descending else r[key]),-r['minutes'],-r['rated_matches'],r['player_id']))
            for role in ['p','d','c','a']}
    best=None
    for defense,midfield,attack in FORMATIONS:
        sizes={'p':1,'d':defense,'c':midfield,'a':attack}
        if any(len(groups[role])<size for role,size in sizes.items()):
            continue
        selected=[r for role,size in sizes.items() for r in groups[role][:size]]
        total=sum(r[key] for r in selected)
        if best is None or (total>best[0] if descending else total<best[0]):
            best=(total,defense,midfield,attack,selected)
    if best is None:
        return {'formation':None,'players':[],'status':'insufficient_eligible_players',
                'available_by_role':{k:len(v) for k,v in groups.items()}}
    return {'formation':'-'.join(map(str,best[1:4])),'players':best[4],'status':'ready','criterion':key}


class FantacalcioInsightsService:
    def __init__(self,engine=None):
        self.engine=engine or default_engine

    def build(self,season,quotes,visible_ids=None):
        from app.services.vt90_service import Vt90Service
        from app.analysis.voto_tattica90 import MODEL_VERSION
        with self.engine.connect() as c:
            version=Vt90Service.version(c)
            rows=[dict(r) for r in c.execute(text("""SELECT a.id,a.match_id,a.minutes,a.played,
                COALESCE((v.context->>'player_id')::int,a.player_id) player_id,
                v.vt90,v.coverage,v.context,v.input_data->>'ruolo' AS vt_role,p.name,m.kickoff_at,m.date
                FROM vt90_ratings v JOIN appearances a ON a.id=v.appearance_id JOIN matches m ON m.id=a.match_id
                JOIN players p ON p.id=COALESCE((v.context->>'player_id')::int,a.player_id)
                WHERE m.football_season=:season AND m.status IN ('completed','finished')
                AND v.context->>'league_id'='135' AND a.source='api_football'
                AND v.model_version=:model AND v.data_version=:version
                ORDER BY v.coverage DESC,a.id"""),{'season':season,'model':MODEL_VERSION,'version':version}).mappings()]
        unique={}
        for r in rows:
            key=(r['player_id'],r['match_id'])
            unique.setdefault(key,r)
        observations=defaultdict(list)
        for r in unique.values():
            if not r.get('played') or r['minutes'] is None or r['minutes']<=0:
                continue
            stamp=QuotationForecastService.timestamp(r.get('kickoff_at'))
            if stamp is None:
                try:stamp=datetime.strptime(r['date'],'%d.%m.%y').replace(tzinfo=timezone.utc)
                except (TypeError,ValueError):continue
            r['_time']=stamp
            observations[r['player_id']].append(r)
        candidates=[]
        quoted_ids={q.get('player_id') for q in quotes}
        combined=list(quotes)
        role_map={'PORTIERE':'p','DIFENSORE':'d','CENTROCAMPISTA':'c','ATTACCANTE':'a'}
        for pid,played in observations.items():
            if pid in quoted_ids:continue
            last=max(played,key=lambda r:r['_time'])
            combined.append({'player_id':pid,'external_player_id':None,'player_name':last['name'],
                             'team_code':last['context'].get('team'),'classic_role':role_map.get(last['vt_role'])})
        seen_players=set()
        for q in combined:
            if q.get('player_id') in seen_players:continue
            seen_players.add(q.get('player_id'))
            played=sorted(observations.get(q.get('player_id'),[]),key=lambda r:r['_time'])
            rated=[r for r in played if r['vt90'] is not None]
            minutes=sum(r['minutes'] for r in played)
            avg_minutes=minutes/len(played) if played else 0
            if len(rated)<MIN_RATED or minutes<MIN_MINUTES or avg_minutes<MIN_AVERAGE_MINUTES:
                continue
            role=str(q.get('classic_role') or '').lower()
            if role not in CEILINGS:continue
            recent=rated[-3:];previous=rated[:-3]
            trend=None;recent_mean=None;previous_mean=None
            if len(previous)>=3 and sum(r['minutes'] for r in recent)>=180 and sum(r['minutes'] for r in previous)>=180:
                recent_mean=sum(r['vt90'] for r in recent)/len(recent)
                previous_mean=sum(r['vt90'] for r in previous)/len(previous)
                trend=recent_mean-previous_mean
            mean=sum(r['vt90'] for r in rated)/len(rated)
            candidates.append({'player_id':q['player_id'],'external_player_id':q['external_player_id'],
                'name':q['player_name'],'team':q.get('team_code'),'role':role,
                'vt90_mean':round(mean,3),'rated_matches':len(rated),'appearances':len(played),
                'minutes':minutes,'average_minutes':round(avg_minutes,1),
                'initial_qa':q.get('classic_initial'),'current_qa':q.get('classic_current'),
                'recent_vt90':round(recent_mean,3) if recent_mean is not None else None,
                'previous_vt90':round(previous_mean,3) if previous_mean is not None else None,
                'trend':round(trend,3) if trend is not None else None,
                'recent_sample':len(recent),'previous_sample':len(previous),'price_gap':None})
        # Descriptive peer comparison: actual rating rank minus INITIAL price rank within the same role.
        for role in CEILINGS:
            cohort=[r for r in candidates if r['role']==role and r['initial_qa'] is not None and r['initial_qa']>0]
            if len(cohort)<8:continue
            for r in cohort:
                performance=percentile(r['vt90_mean'],[x['vt90_mean'] for x in cohort])
                cost=percentile(r['initial_qa'],[x['initial_qa'] for x in cohort])
                r.update(price_gap=round((performance-cost)*100,2),performance_percentile=round(performance*100,1),
                         initial_price_percentile=round(cost*100,1),price_peer_sample=len(cohort))
        if visible_ids is not None:
            candidates=[r for r in candidates if r['external_player_id'] in visible_ids]
        return {'season':season,'model_version':MODEL_VERSION,'eligible_count':len(candidates),
            'criteria':{'minimum_vt90_matches':MIN_RATED,'minimum_minutes':MIN_MINUTES,'minimum_average_minutes':MIN_AVERAGE_MINUTES,
                        'trend_recent_matches':3,'trend_previous_minimum':3,'minimum_minutes_each_window':180,
                        'minimum_price_peers':8},
            'definitions':{'price':'Posizione nel ruolo per VT90 meno posizione per quotazione iniziale: confronto descrittivo, non una previsione.',
                           'trend':'Media VT90 delle ultime tre presenze con voto meno la media delle precedenti, almeno tre.',
                           'absolute':'Medie VT90 stagionali più alte e più basse, indipendenti dalle quotazioni.'},
            'price':{'best':select_eleven(candidates,'price_gap'),'worst':select_eleven(candidates,'price_gap',False)},
            'trend':{'best':select_eleven(candidates,'trend'),'worst':select_eleven(candidates,'trend',False)},
            'absolute':{'best':select_eleven(candidates,'vt90_mean'),'worst':select_eleven(candidates,'vt90_mean',False)}}
