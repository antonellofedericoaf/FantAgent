"""Evaluate preserved deal forecasts against strictly later observed quotations; no model fitting."""
from collections import defaultdict,Counter
from datetime import datetime,timezone
from pathlib import Path
import hashlib,inspect,json,math,statistics
from sqlalchemy import text
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill
from openpyxl.utils import get_column_letter
from app.database.connection import engine
from app.services.fantacalcio_service import FantacalcioService
from app.services.quotation_forecast_service import QuotationForecastService as Q
from app.services.fantacalcio_insights_service import explain_value,FantacalcioInsightsService

OUT=Path('reports/affari-analisi-2026-12-03')
service=FantacalcioService()
runs,snapshots=service._quotation_dataset('2026-2027')
transitions=Q.transitions(runs,snapshots)
with engine.connect() as c:
 c.execute(text('SET TRANSACTION READ ONLY'))
 archives=[dict(r) for r in c.execute(text("""SELECT cache_key,created_at,model_version,payload
 FROM derived_result_cache WHERE namespace='deals-v2' AND payload->>'season'='2026-2027'
 ORDER BY created_at""")).mappings()]
matches=defaultdict(list)
for archive in archives:
 generated=Q.timestamp(archive['created_at'])
 for row in archive['payload'].get('rows',[]):
  if not row.get('player_id'):continue
  matches[row['external_player_id']].append({'generated':generated,'row':row,'archive_key':archive['cache_key'],
                                            'view_model':archive['model_version'],'value_model':archive['payload'].get('model_version')})
eligible=[t for t in transitions if t['eligible_for_backtest']]
cases=[];excluded=Counter()
direction={'probabile_aumento':1,'rischio_diminuzione':-1,'stabile':0}
for t in eligible:
 origin=Q._observed_at(t,'from');target=Q._observed_at(t,'to')
 candidates=[p for p in matches[t['external_player_id']]
  if origin<=p['generated']<target and p['row'].get('player_id')==t['player_id']
  and p['row'].get('classic_current')==t['from_qa']
  and (Q.timestamp(p['row'].get('evidence_as_of')) or p['generated'])<=p['generated']]
 if not candidates:
  excluded['no_forecast_saved_in_the_observation_interval']+=1
  continue
 prediction=max(candidates,key=lambda p:p['generated'])
 row=prediction['row'];actual=(t['qa_change']>0)-(t['qa_change']<0)
 if row.get('forecast') not in direction:
  excluded['forecast_label_unknown']+=1;continue
 assert prediction['generated']<target
 cases.append({'external_player_id':t['external_player_id'],'player_id':t['player_id'],'name':row['player_name'],
  'team':row.get('team_code'),'role':row.get('classic_role'),'generated_at':prediction['generated'].isoformat(),
  'origin_at':origin.isoformat(),'target_at':target.isoformat(),'target_date':target.date().isoformat(),
  'from_qa':t['from_qa'],'to_qa':t['to_qa'],'change':t['qa_change'],'forecast':row['forecast'],
  'predicted_direction':direction[row['forecast']],'actual_direction':actual,
  'correct_direction':direction[row['forecast']]==actual,'score':row['deal_score'],
  'rise_indicator':row.get('increase_probability'),'data_coverage':row.get('confidence'),
  'performance_score':row.get('performance_score'),'value_model':prediction['value_model'],
  'view_model':prediction['view_model'],'archive_key':prediction['archive_key']})
# Each player/target is evaluated once even if multiple snapshots were saved.
assert len(cases)==len({(r['external_player_id'],r['target_at']) for r in cases})
def summarize(items):
 n=len(items)
 actual=Counter(r['actual_direction'] for r in items)
 accuracy=sum(r['correct_direction'] for r in items)/n if n else None
 up=[r for r in items if r['predicted_direction']==1]
 down=[r for r in items if r['predicted_direction']==-1]
 changed=[r for r in items if r['actual_direction']!=0]
 recall=[sum(r['predicted_direction']==label and r['actual_direction']==label for r in items)/count for label,count in actual.items()]
 return {'cases':n,'players':len({r['external_player_id'] for r in items}),'target_dates':sorted({r['target_date'] for r in items}),
  'actual_changes':dict(actual),'predicted_directions':dict(Counter(r['predicted_direction'] for r in items)),
  'direction_accuracy':accuracy,'always_stable_accuracy':actual[0]/n if n else None,
  'balanced_accuracy':statistics.mean(recall) if recall else None,
  'rise_precision':sum(r['actual_direction']==1 for r in up)/len(up) if up else None,
  'fall_precision':sum(r['actual_direction']==-1 for r in down)/len(down) if down else None,
  'rise_recall':sum(r['predicted_direction']==1 and r['actual_direction']==1 for r in items)/actual[1] if actual[1] else None,
  'changed_only_accuracy':sum(r['correct_direction'] for r in changed)/len(changed) if changed else None,
  'mean_qa_change':statistics.mean(r['change'] for r in items) if items else None}
by_date={}
basket=[]
for day in sorted({r['target_date'] for r in cases}):
 items=[r for r in cases if r['target_date']==day]
 top=sorted(items,key=lambda r:r['score'],reverse=True)[:20]
 other=[r for r in items if r not in top]
 row={'date':day,**summarize(items),'top20_average_change':statistics.mean(r['change'] for r in top),
      'others_average_change':statistics.mean(r['change'] for r in other) if other else None,
      'top20_total_qa_change':sum(r['change'] for r in top)}
 by_date[day]=row
 basket.extend([{**r,'bucket':'top20'} for r in top])
latest=service.latest('quotations','2026-2027')
market=[]
for row in latest['rows']:
 qi=row.get('classic_initial');qa=row.get('classic_current')
 if qi is None or qa is None or qi<=0:continue
 market.append({'name':row['player_name'],'team':row['team_code'],'role':row['classic_role'],
  'initial':qi,'current':qa,'delta':qa-qi,'pct_change':100*(qa-qi)/qi,'player_id':row.get('player_id')})
assessment_hash=hashlib.sha256(inspect.getsource(FantacalcioService._assessment).encode()).hexdigest()
expected_hash=Path('data/runtime/affari_assessment_before_20261203.sha256').read_text()
assert assessment_hash==expected_hash
current=service.deals('2026-2027',limit=10000)
for row in current['rows']:
 assert explain_value(row)['reconstructed_deal_score']==row['deal_score']
lineups=FantacalcioInsightsService().build('2026-2027',current['rows'])
summary={'season':'2026-2027','assessment_model':service.MODEL_VERSION,'assessment_unchanged':True,
 'assessment_source_sha256':assessment_hash,'quotation_imports':len(runs),'quotation_rows':len(snapshots),
 'quotation_first_import':str(runs[0]['captured_at']),'quotation_last_import':str(runs[-1]['captured_at']),
 'coverage':Q.coverage(transitions),'real_saved_forecast_evaluation':summarize(cases),'by_target_date':by_date,
 'saved_archives':len(archives),'exclusions':dict(excluded),
 'separate_momentum_benchmark':Q.backtest(transitions),
 'market_initial_to_current':{'players':len(market),'increased':sum(r['delta']>0 for r in market),
  'decreased':sum(r['delta']<0 for r in market),'unchanged':sum(r['delta']==0 for r in market)},
 'current_deals':len(current['rows']),'deals_with_vt90':sum(r['system_metrics'].get('vt90') is not None for r in current['rows']),
 'eligible_lineup_players':lineups['eligible_count'],
 'limitations':['Only forecasts actually preserved before target acquisition enter the production evaluation.',
 'One saved forecast per player and target. Multiple players on the same target date are not independent matchday trials.',
 'The evaluated saved snapshots use the same value_v1.1 formula, with different historical data/view versions.',
 'Quotation acquisition dates are not labelled football rounds; 13 dates do not prove 13 consecutive matchday forecasts.',
 'A correct stable forecast dominates raw accuracy when most quotations do not change; compare always-stable and changed-only results.',
 'No numeric production QA forecast exists. Its score and directional percentages are heuristic, not fitted probabilities.',
 'The momentum benchmark is a different algorithm and is never presented as the production deal score.',
 'No model weights, thresholds, training data or calibrated probabilities were changed by this analysis.']}
payload={'summary':summary,'cases':cases,'market':market,'lineups':lineups,'basket':basket}
OUT.with_suffix('.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2,default=str))
wb=Workbook();wb.remove(wb.active)
def sheet(title,headers,rows):
 ws=wb.create_sheet(title);ws.append(headers)
 for row in rows:ws.append(row)
 ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
 for cell in ws[1]:cell.font=Font(color='FFFFFF',bold=True);cell.fill=PatternFill('solid',fgColor='24506A')
 for j,col in enumerate(ws.columns,1):
  ws.column_dimensions[get_column_letter(j)].width=min(60,max(12,max(len(str(c.value or '')) for c in col)+2))
  for cell in list(col)[1:]:
   if isinstance(cell.value,float):cell.number_format='0.000'
sheet('Esito',['Voce','Valore'],[[k,json.dumps(v,ensure_ascii=False,default=str) if isinstance(v,(dict,list)) else v] for k,v in summary.items()])
sheet('Previsioni realmente salvate',['Calciatore','Squadra','Ruolo','Previsione salvata il','QA origine','QA successiva','Variazione','Scenario','Direzione corretta','Score','Indicatore rialzo','Copertura dati','Aggiornamento successivo'],
 [[r[k] for k in ['name','team','role','generated_at','from_qa','to_qa','change','forecast','correct_direction','score','rise_indicator','data_coverage','target_at']] for r in cases])
sheet('Variazioni stagione',['Calciatore','Squadra','Ruolo','QI','QA','Variazione','Variazione%'],
 [[r[k] for k in ['name','team','role','initial','current','delta','pct_change']] for r in sorted(market,key=lambda r:r['delta'],reverse=True)])
sheet('Paniere primi20',['Data successiva','Calciatore','Ruolo','QA origine','QA successiva','Variazione','Score'],
 [[r[k] for k in ['target_date','name','role','from_qa','to_qa','change','score']] for r in basket])
for name,kind,side in [('Resa prezzo migliori','price','best'),('Resa prezzo peggiori','price','worst'),
                       ('Trend migliori','trend','best'),('Trend peggiori','trend','worst'),('Undici assoluto','absolute','best')]:
 players=lineups[kind][side]['players']
 sheet(name,['Calciatore','Squadra','Ruolo','VT90','Presenze','Voti','Minuti','Minuti medi','QI','QA','Scarto percentile prezzo','Delta VT90 recente'],
 [[r.get(k) for k in ['name','team','role','vt90_mean','appearances','rated_matches','minutes','average_minutes','initial_qa','current_qa','price_gap','trend']] for r in players])
wb.save(OUT.with_suffix('.xlsx'))
print(json.dumps(summary,ensure_ascii=True,default=str),flush=True)
