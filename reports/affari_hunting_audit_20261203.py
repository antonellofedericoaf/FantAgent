"""Audit low-price opportunities on genuinely changed observed price lists; no algorithm changes."""
from collections import defaultdict,Counter
from pathlib import Path
import json,statistics,inspect,hashlib
from sqlalchemy import text
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill
from openpyxl.utils import get_column_letter
from app.database.connection import engine
from app.services.fantacalcio_service import FantacalcioService
from app.services.quotation_forecast_service import QuotationForecastService as Q

from datetime import datetime,timezone
from zoneinfo import ZoneInfo
def quote_time(value):
 if isinstance(value,datetime):parsed=value
 else:parsed=datetime.fromisoformat(str(value).replace('Z','+00:00'))
 if parsed.tzinfo is None:parsed=parsed.replace(tzinfo=ZoneInfo('Europe/Rome'))
 return parsed.astimezone(timezone.utc)

service=FantacalcioService()
runs,snaps=service._quotation_dataset('2026-2027')
byrun=defaultdict(dict)
for r in snaps:byrun[r['run_id']][r['external_player_id']]=r
# An unchanged imported price list is not a new market revision.
distinct=[];copies=[];observed={}
for run in runs:
 current=byrun[run['id']]
 common=set(observed)&set(current)
 changes=sum(observed[k]['classic_current']!=current[k]['classic_current'] for k in common)
 if not distinct or changes:
  distinct.append(run)
 else:
  copies.append({'id':run['id'],'captured_at':str(run['captured_at']),'compared_players':len(common)})
 observed.update(current)
with engine.connect() as c:
 c.execute(text('SET TRANSACTION READ ONLY'))
 archives=[dict(r) for r in c.execute(text("""SELECT cache_key,created_at,payload FROM derived_result_cache
 WHERE namespace='deals-v2' AND payload->>'season'='2026-2027' ORDER BY created_at""")).mappings()]
forecasts=defaultdict(list)
for archive in archives:
 for rank,r in enumerate(archive['payload'].get('rows',[]),1):
  forecasts[r['external_player_id']].append({'generated':Q.timestamp(archive['created_at']),
   'row':r,'cache_key':archive['cache_key'],'rank':rank})
cases=[]
for horizon in [1,2]:
 for index in range(len(distinct)-horizon):
  previous,current=distinct[index],distinct[index+horizon]
  a,b=byrun[previous['id']],byrun[current['id']]
  first=distinct[index+1]
  first_rows=byrun[first['id']]
  for external in set(a)&set(b)&set(first_rows):
   old,new=a[external],b[external]
   if not old.get('player_id') or old['player_id']!=new.get('player_id'):continue
   if any(byrun[distinct[j]['id']].get(external,{}).get('player_id')!=old['player_id'] for j in range(index+1,index+horizon+1)):continue
   start=max(quote_time(previous['captured_at']),quote_time(old['captured_at']))
   end=max(quote_time(current['captured_at']),quote_time(new['captured_at']))
   first_end=max(quote_time(first['captured_at']),quote_time(first_rows[external]['captured_at']))
   if end<=start:continue
   candidates=[f for f in forecasts[external] if start<=f['generated']<first_end
    and f['row'].get('player_id')==old['player_id']
    and f['row'].get('classic_current')==old['classic_current']]
   if not candidates:continue
   chosen=max(candidates,key=lambda f:f['generated'])
   r=chosen['row'];delta=new['classic_current']-old['classic_current']
   cases.append({'external_player_id':external,'player_id':old['player_id'],'name':r['player_name'],
    'team':r.get('team_code'),'role':r.get('classic_role'),'generated_at':chosen['generated'].isoformat(),
    'origin_at':start.isoformat(),'target_at':end.isoformat(),'target_date':end.date().isoformat(),
    'horizon_updates':horizon,'first_revision_at':first_end.isoformat(),
    'entry_qa':old['classic_current'],'exit_qa':new['classic_current'],'gain':delta,
    'score':r['deal_score'],'increase_indicator':r.get('increase_probability',0),'archive_rank':chosen['rank'],
    'forecast':r.get('forecast'),'recommendation':r.get('recommendation'),
    'coverage':r.get('confidence'),'archive_key':chosen['cache_key']})
assert len(cases)==len({(r['external_player_id'],r['target_at'],r['horizon_updates']) for r in cases})
assert all(Q.timestamp(r['generated_at'])<Q.timestamp(r['first_revision_at']) for r in cases)
portfolios=[];selections=[]
for cap in [5,8,10]:
 for horizon,day in sorted({(r['horizon_updates'],r['target_date']) for r in cases}):
  pool=[r for r in cases if r['target_date']==day and r['horizon_updates']==horizon and 0<r['entry_qa']<=cap]
  for k in [2,5,10,20]:
   selected=sorted(pool,key=lambda r:(-r['score'],-r['increase_indicator'],r['archive_rank'],r['external_player_id']))[:k]
   cost=sum(r['entry_qa'] for r in selected);gain=sum(r['gain'] for r in selected)
   n=len(selected);pool_mean=statistics.mean(r['gain'] for r in pool) if pool else None
   portfolios.append({'entry_qa_max':cap,'horizon_updates':horizon,'target_date':day,'top_k':k,'selected':n,
    'eligible_pool':len(pool),'initial_qa_total':cost,'qa_gain':gain,
    'relative_gain':gain/cost if cost else None,'risers':sum(r['gain']>0 for r in selected),
    'fallers':sum(r['gain']<0 for r in selected),'unchanged':sum(r['gain']==0 for r in selected),
    'pool_average_gain':pool_mean,'unranked_expected_total_gain':n*pool_mean if pool_mean is not None else None})
   selections.extend([{**r,'entry_qa_max':cap,'top_k':k} for r in selected])
current=service.deals('2026-2027',10000)
current_by_external={r['external_player_id']:r for r in current['rows']}
focus=[]
for external in [7523,6821,2741,7525]:
 history=sorted([r for r in snaps if r['external_player_id']==external],key=lambda r:Q.timestamp(r['captured_at']))
 if not history:continue
 row=current_by_external.get(external)
 first=history[0];last=history[-1]
 available=[f for f in forecasts[external] if f['row'].get('classic_current',999)<=5]
 focus.append({'external_player_id':external,'name':last['player_name'],'initial_qa':last['classic_initial'],
   'current_qa':last['classic_current'],'season_gain':last['classic_current']-last['classic_initial'],
   'first_saved_forecast':min((f['generated'] for f in forecasts[external]),default=None),
   'saved_forecasts_when_qa_le5':len(available),
   'early_explosion_verification':'no_cheap_saved_forecast' if not available else 'cheap_saved_forecasts_available',
   'current_rank':next((i+1 for i,r in enumerate(current['rows']) if r['external_player_id']==external),None),
   'current_score':row['deal_score'] if row else None,
   'appearances':(row or {}).get('system_metrics',{}).get('appearances'),
   'minutes':(row or {}).get('system_metrics',{}).get('minutes'),
   'recent_starter_rate':(row or {}).get('system_metrics',{}).get('recent_starter_rate'),
   'history':[{'date':str(r['captured_at']),'qa':r['classic_current']} for r in history]})
hash_now=hashlib.sha256(inspect.getsource(FantacalcioService._assessment).encode()).hexdigest()
assert hash_now==Path('data/runtime/affari_assessment_before_20261203.sha256').read_text()
summary={'objective':'Find still-affordable emerging players before the next observed price growth, not classify every expensive or unchanged player.',
 'algorithm':service.MODEL_VERSION,'algorithm_unchanged':True,'assessment_hash':hash_now,
 'quotation_timestamp_storage':'naive database-local Europe/Rome, explicitly normalized to UTC for evaluation',
 'imports':len(runs),'distinct_price_states':len(distinct),'unchanged_price_imports':copies,
 'verified_forecast_cases':len(cases),'cases_by_horizon':dict(Counter(r['horizon_updates'] for r in cases)),'verified_target_dates':sorted({r['target_date'] for r in cases}),
 'portfolio_tests':portfolios,'focus_examples':[{k:v for k,v in r.items() if k!='history'} for r in focus],
 'limitations':['Only saved forecasts generated strictly before the first future price revision are credited, also when holding for two updates.',
 'Copies of the same price list are excluded even when imported on a different day.',
 'Same-day price changes count as a new price list when observed prices actually differ.',
 'The model was not present at the start of the season. Absence of an early saved forecast is not recorded as a model failure.',
 'The low-price caps5/8/10 and portfolios2/5/10/20 are evaluation scenarios only; no new filter changes the live ranking.',
 'QA points are illustrative quotation gains, not actual auction costs or guaranteed tradable credits.',
 'Only two verified future price revisions are available; portfolio results are descriptive, not a validated profit estimate.',
 'Player age/sample minimums apply only to the separate season-elevens view, never to the live deal ranking.']}
payload={'summary':summary,'cases':cases,'selections':selections,'focus':focus}
out=Path('reports/affari-caccia-plusvalenze-2026-12-03')
out.with_suffix('.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2,default=str))
wb=Workbook();wb.remove(wb.active)
def sheet(title,headers,rows):
 ws=wb.create_sheet(title);ws.append(headers)
 for row in rows:ws.append([v.isoformat() if hasattr(v,'isoformat') else v for v in row])
 ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
 for cell in ws[1]:cell.font=Font(color='FFFFFF',bold=True);cell.fill=PatternFill('solid',fgColor='24506A')
 for j,col in enumerate(ws.columns,1):
  ws.column_dimensions[get_column_letter(j)].width=min(60,max(12,max(len(str(c.value or '')) for c in col)+2))
  for cell in list(col)[1:]:
   if isinstance(cell.value,float):cell.number_format='0.000'
sheet('Obiettivo e copertura',['Voce','Valore'],[[k,json.dumps(v,ensure_ascii=False,default=str) if isinstance(v,(dict,list)) else v] for k,v in summary.items()])
sheet('Portafogli economici',['QA massima ingresso','Aggiornamenti mantenuti','Data uscita','Primi K','Giocatori','Bacino','QA iniziale totale','Guadagno QA','Guadagno relativo','In aumento','In calo','Invariati','Variazione media bacino','Guadagno atteso selezione casuale'],
 [[r[k] for k in ['entry_qa_max','horizon_updates','target_date','top_k','selected','eligible_pool','initial_qa_total','qa_gain','relative_gain','risers','fallers','unchanged','pool_average_gain','unranked_expected_total_gain']] for r in portfolios])
sheet('Previsioni salvate',['Calciatore','Squadra','Aggiornamenti mantenuti','QA ingresso','QA successiva','Variazione','Score','Previsione salvata il','Listino successivo','Indicazione'],
 [[r[k] for k in ['name','team','horizon_updates','entry_qa','exit_qa','gain','score','generated_at','target_at','recommendation']] for r in cases])
sheet('Esempi utente',['Calciatore','QI','QA attuale','Variazione','Posizione attuale','Score','Presenze','Minuti','Titolarita recente','Prima previsione salvata','Previsioni salvate con QA<=5'],
 [[r[k] for k in ['name','initial_qa','current_qa','season_gain','current_rank','current_score','appearances','minutes','recent_starter_rate','first_saved_forecast','saved_forecasts_when_qa_le5']] for r in focus])
sheet('Storico esempi',['Calciatore','Data','QA'],[[r['name'],h['date'],h['qa']] for r in focus for h in r['history']])
sheet('Selezioni',['QA massima ingresso','Aggiornamenti mantenuti','Primi K','Data uscita','Calciatore','QA ingresso','QA uscita','Guadagno','Score'],
 [[r[k] for k in ['entry_qa_max','horizon_updates','top_k','target_date','name','entry_qa','exit_qa','gain','score']] for r in selections])
wb.save(out.with_suffix('.xlsx'))
print(json.dumps({'cases':len(cases),'dates':summary['verified_target_dates'],'price_states':len(distinct),'copy_imports':len(copies),
 'top20_cap8':[r for r in portfolios if r['entry_qa_max']==8 and r['top_k']==20],
 'focus':summary['focus_examples']},ensure_ascii=True,default=str))
