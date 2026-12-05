"""READ-ONLY VT90 sensitivity study. Does not modify app modules or stored ratings."""
import inspect,json,math,statistics,hashlib
from collections import Counter
from pathlib import Path
from sqlalchemy import text
from openpyxl import Workbook,load_workbook
from openpyxl.styles import Font,PatternFill
from openpyxl.utils import get_column_letter
from app.services.vt90_service import Vt90Service
from app.analysis.voto_tattica90 import calcola_vt90,MODEL_VERSION
from app.analysis.vt90_advanced import replacements as original_replacements
from app.analysis.vt90_advanced import normalize
from types import SimpleNamespace
# Reuse only dataset loading and reference construction, before any report writes.
loader=Path('reports/vt90_pilot_20261203.py').read_text().split('# Isolated namespace:')[0]
exec(compile(loader,'<pilot-data-read-only>','exec'),globals())
OUT=Path('reports/vt90-simulazione-estesa-2026-12-03')
prior=json.loads(Path('reports/vt90-pilota-20-partite-2026-12-03.json').read_text())
prior_by_key={(r['match_id'],r['player_id']):r for r in prior['series']}

# Pass accuracy reference is frozen on G12 as well; never use external ratings.
accuracy_refs={}
for group in sorted({r['role'] for r in records}|{r['broad'] for r in records}):
 cohort=[r for r in train if r['role']==group or r['broad']==group]
 vals=[]
 for r in cohort:
  m=r['metrics'];keys=['totalOwnHalfPasses','accurateOwnHalfPasses','totalOppositionHalfPasses','accurateOppositionHalfPasses']
  if not all(k in m for k in keys):continue
  total=m[keys[0]]+m[keys[2]];accurate=m[keys[1]]+m[keys[3]]
  if total>=15 and 0<=accurate<=total:vals.append(100*accurate/total)
 if len(vals)>=12 and len(vals)>=.7*len(cohort):accuracy_refs[group]=trimmed(vals)

def precision_gate(row):
 m=row['metrics'];keys=['totalOwnHalfPasses','accurateOwnHalfPasses','totalOppositionHalfPasses','accurateOppositionHalfPasses']
 if not all(k in m for k in keys):return False,None,None,'precisione non disponibile'
 total=m[keys[0]]+m[keys[2]];accurate=m[keys[1]]+m[keys[3]]
 if total<15 or not 0<=accurate<=total:return False,None,None,'meno di15passaggi validi'
 acc=100*accurate/total
 for group in dict.fromkeys([row['role'],row['broad']]):
  if group in accuracy_refs:return acc>=accuracy_refs[group]-5,acc,accuracy_refs[group]-5,group
 return False,acc,None,'riferimento insufficiente'

# Temporary function accepts separate participation and additional negative terms.
src=inspect.getsource(calcola_vt90)
assert src.count('    field_raw = 0.0')==1
src=src.replace('    field_raw = 0.0',"""    weights['pilota_coinvolgimento']=1.0
    values['pilota_coinvolgimento']=PILOT_DELTA
    weights['pilota_malus_aggiuntivo']=1.0
    values['pilota_malus_aggiuntivo']=PILOT_MALUS
    field_raw = 0.0""")
ns=dict(calcola_vt90.__globals__);ns.update(PILOT_DELTA=0.,PILOT_MALUS=0.)
exec(compile(src,'<vt90-pilot-extended-in-memory>','exec'),ns)
def compute(row,delta=0.,malus=0.):
 ns.update(PILOT_DELTA=delta,PILOT_MALUS=malus)
 return ns['calcola_vt90'](row['input_data'])

# Additional-negative counterfactual: rewrite existing contributions, not add their entire penalty twice.
rep_src=inspect.getsource(original_replacements)
assert rep_src.count('zone=max(-.12,')==1
rep_src=rep_src.replace('zone=max(-.12,','zone=max(-.35,')
assert rep_src.count("controls=-min(.12,.025*")==1
rep_src=rep_src.replace("controls=-min(.12,.025*","controls=-min(.30,.05*")
# Preserve controls in the presence of other manual incidents; the total controls cap remains explicit.
rep_src=rep_src.replace("if codes & {'ERR_NON_GOL','ERR_MOVIMENTO_GOL','ERR_PORTIERE_GOL'}:","if False:")
assert rep_src.count("max(-limit,min(limit,value))")==1
rep_src=rep_src.replace("max(-limit,min(limit,value))","max(-(.50 if role=='ATTACCANTE' else .70),min(limit,value))")
# Wasted xG keeps all exclusions and its existing threshold; only slope/cap are a separate test.
assert rep_src.count("-min(.25,.25*max(0.,s['xg']-goals-.75))")==2
rep_src=rep_src.replace("-min(.25,.25*max(0.,s['xg']-goals-.75))","-min(.45,.35*max(0.,s['xg']-goals-.75))")
rns=dict(original_replacements.__globals__)
exec(compile(rep_src,'<vt90-negative-plans-in-memory>','exec'),rns)

def control_restore(row):
 b=row['breakdown'];stat=b.get('statistiche',{});m=normalize(row['input_data'].get('statistiche_sofascore')) or {}
 count=m.get('controlli_sbagliati')
 if 'av_controlli' not in stat or count is None:return 0.
 current=stat['av_controlli'].get('contributo') or 0.
 return min(0.,-min(.12,.025*max(0.,count-1))-current)

def negative_diffs(row):
 data=SimpleNamespace(**row['input_data']);b=row['breakdown'];stats=b.get('statistiche',{})
 # These two existing keys are used by replacements as inputs.
 base={'scarto_precisione_passaggi':{'contributo':(
  (row['input_data'].get('passaggi_precisi')*100/row['input_data']['passaggi_totali']-
   {'PORTIERE':72,'DIFENSORE':86,'CENTROCAMPISTA':86,'ATTACCANTE':78}[data.ruolo])*.015)
  if row['input_data'].get('passaggi_totali') and row['input_data'].get('passaggi_precisi') is not None else
  ((row['input_data'].get('perc_precisione_passaggi')-{'PORTIERE':72,'DIFENSORE':86,'CENTROCAMPISTA':86,'ATTACCANTE':78}[data.ruolo])*.015
  if row['input_data'].get('perc_precisione_passaggi') is not None else None)}}
 new_plans,_=rns['replacements'](data,base,b.get('sterilita',{}))
 old_plans,_=original_replacements(data,base,b.get('sterilita',{}))
 new={key:val for p in new_plans for key,val in p['termini'].items()}
 old={key:val for p in old_plans for key,val in p['termini'].items()}
 result={}
 for label,key in [('duelli','av_duelli'),('precisione','av_precisione_meta'),('controlli','av_controlli'),('spreco_xg','av_spreco_xg')]:
  if key in old and key in new:
   # Verify exact original contribution before deriving a differential penalty.
   existing=(stats.get(key) or {}).get('contributo')
   if existing is not None:assert abs(existing-old[key])<1e-8,(row['source_player_name'],key,existing,old[key])
   result[label]=min(0.,new[key]-old[key])
  else:result[label]=0.
 failed=(stats.get('dribbling_falliti') or {}).get('valore')
 result['dribbling']= -min(.30,.04*failed) if failed is not None else 0.
 return result

series=[];failures=[];audit_rows=[]
for row in evaluation:
 if not row['input_data']:continue
 base=calcola_vt90(row['input_data'])
 assert base.vt90==row['vt90']
 assert compute(row).vt90==base.vt90
 matched=prior_by_key.get((row['match_id'],row['player_id']))
 assert matched and matched['before']==base.vt90
 s,g=score(row,'totalProgression');carry=.25*s if s is not None else 0.
 pass_parts=[]
 for key,cap in [('totalOwnHalfPasses',.05),('totalOppositionHalfPasses',.15)]:
  s,_=score(row,key)
  if s is not None:pass_parts.append(cap*s)
 gate,acc,gate_threshold,gate_group=precision_gate(row)
 passing=sum(p if p<=0 or gate else 0. for p in pass_parts)
 phys_scores=[score(row,k)[0] for k in PHYSICAL];known=[v for v in phys_scores if v is not None]
 physical=.05*max(0.,statistics.mean(known)) if len(known)>=3 else 0.
 disabled=row['minutes']<30 or (row.get('api_minutes') or 0)<30 or abs(row['minutes']-row['api_minutes'])>5
 if disabled:carry=passing=physical=0.
 restored=control_restore(row)
 participation=max(-.4,min(.4,carry+passing+physical))
 b=compute(row,participation,restored)
 differentials=negative_diffs(row) if row['source_position']!='G' else {}
 # Existing controls restoration is already in B; C contributes only its additional difference.
 extra_parts={**differentials,'controlli':min(0.,differentials.get('controlli',0.)-restored)}
 raw_extra=sum(extra_parts.values());extra=max(-.60,raw_extra)
 c=compute(row,participation,restored+extra)
 o={'name':row['source_player_name'],'team':row['source_team'],'match':row['home_team']+' - '+row['away_team'],
  'match_id':row['match_id'],'player_id':row['player_id'],'role':row['role'],'minutes_sofa':row['minutes'],'minutes_api':row['api_minutes'],
  'current':base.vt90,'prudent':matched['after'],'participation':b.vt90,'negative':c.vt90,
  'delta_participation':round(b.vt90-base.vt90,3) if base.vt90 is not None else None,
  'delta_negative':round(c.vt90-base.vt90,3) if base.vt90 is not None else None,
  'delta_negative_vs_participation':round(c.vt90-b.vt90,3) if base.vt90 is not None else None,
  'carry_raw':carry,'passing_raw':passing,'physical_raw':physical,'participation_raw':participation,
  'controls_restored_raw':restored,'additional_negatives_raw':extra,'additional_negative_parts':extra_parts,
  'passing_accuracy':acc,'passing_threshold':gate_threshold,'passing_bonus_allowed':gate,
  'references_group':gate_group,'short_or_inconsistent_minutes':disabled,
  'statistics_before':base.breakdown.get('livello_3_ridistribuito'),
  'statistics_participation':b.breakdown.get('livello_3_ridistribuito'),
  'statistics_negative':c.breakdown.get('livello_3_ridistribuito'),
  'negative_floor_binding':(c.breakdown.get('livello_3_ridistribuito') or 0)<-1.5,
  'positive_before':base.breakdown.get('sterilita',{}).get('positivi_prima'),
  'negative_before':base.breakdown.get('sterilita',{}).get('negativi')}
 if base.vt90 is None:assert b.vt90 is None and c.vt90 is None
 else:
  assert 3<=b.vt90<=10 and 3<=c.vt90<=10
  assert c.voto_algoritmo<=b.voto_algoritmo+1e-8
 assert -.40000001<=participation<=.40000001 and -.60000001<=extra<=0
 series.append(o)

# Whole current season: diagnosis of the observed tail only, no new ratings on these rows.
with engine.connect().execution_options(isolation_level='REPEATABLE READ') as con:
 con.execute(text('SET TRANSACTION READ ONLY'));version=Vt90Service.version(con)
 all_rows=[dict(r) for r in con.execute(text("""SELECT v.vt90,v.input_data,v.context,v.breakdown,v.coverage,v.appearance_id,
 a.match_id,a.minutes,p.name,m.home_team,m.away_team FROM vt90_ratings v
 JOIN appearances a ON a.id=v.appearance_id JOIN matches m ON m.id=a.match_id
 JOIN players p ON p.id=COALESCE((v.context->>'player_id')::int,a.player_id)
 WHERE m.football_season='2026-2027' AND v.context->>'league_id'='135' AND m.status='completed'
 AND v.data_version=:ver AND v.model_version=:model ORDER BY v.coverage DESC,v.appearance_id"""),
 {'ver':version,'model':MODEL_VERSION}).mappings()]
 con.rollback()
seen=set();season=[]
for row in all_rows:
 key=(row['match_id'],row['context'].get('player_id'))
 if key in seen:continue
 seen.add(key)
 if row['vt90'] is not None:season.append(row)
def season_summary(rows):
 return {'rated':len(rows),'lt5':sum(r['vt90']<5 for r in rows),'lt55':sum(r['vt90']<5.5 for r in rows),
 'min':min(r['vt90'] for r in rows),'mean':statistics.mean(r['vt90'] for r in rows),
 'statistical_floor':sum((r['breakdown'].get('livello_3_ridistribuito') or 0)<-1.5 for r in rows)}
whole={'all':season_summary(season),'outfield':season_summary([r for r in season if r['input_data']['ruolo']!='PORTIERE'])}
low_proxy=[r for r in season if (r['minutes'] or 0)>=60 and r['input_data']['ruolo']!='PORTIERE'
 and r['input_data'].get('voto_api_football') is not None and r['input_data']['voto_api_football']<=5.5]
whole['outfield_input_coverage']={key:{
 'known':sum(r['input_data'].get(key) is not None for r in season if r['input_data']['ruolo']!='PORTIERE'),
 'missing':sum(r['input_data'].get(key) is None for r in season if r['input_data']['ruolo']!='PORTIERE')}
 for key in ['dribbling_subiti','duelli_persi','passaggi_errati','rigori_causati','grandi_occasioni_mancate']}
whole['api_le55_min60_proxy_only']={'n':len(low_proxy),'vt90_mean':statistics.mean(r['vt90'] for r in low_proxy) if low_proxy else None,
 'vt90_ge6':sum(r['vt90']>=6 for r in low_proxy)}
for r in sorted(season,key=lambda r:r['vt90']):
 b=r['breakdown'];st=b.get('statistiche',{})
 audit_rows.append([r['name'],r['home_team']+' - '+r['away_team'],r['input_data']['ruolo'],r['minutes'],r['vt90'],
  r['input_data'].get('voto_api_football'),b.get('livello_2'),b.get('delta_manuale'),
  b.get('sterilita',{}).get('positivi_prima'),b.get('sterilita',{}).get('negativi'),b.get('livello_3_ridistribuito'),
  json.dumps({k:v.get('contributo') for k,v in st.items() if (v.get('contributo') or 0)<0},ensure_ascii=False)])
def summarize(key):
 rated=[o for o in series if o['current'] is not None]
 pairs=[(o['current'],o[key]) for o in rated]
 return {'rated':len(pairs),'increases':sum(b>a for a,b in pairs),'decreases':sum(b<a for a,b in pairs),
 'unchanged':sum(b==a for a,b in pairs),'lt5':sum(b<5 for a,b in pairs),'lt55':sum(b<5.5 for a,b in pairs),
 'mean':statistics.mean(b for a,b in pairs),'min_vote':min(b for a,b in pairs),
 'min_delta':round(min(b-a for a,b in pairs),3),'max_delta':round(max(b-a for a,b in pairs),3)}
summary={'version':'sensitivity-v2-read-only-no-activation','fixtures':len(mids),'source_player_rows':len(raw),
 'training_round':12,'training_45min_outfield':len(train),'evaluation_round':13,'evaluation_outfield':len(series),
 'sv_unchanged':sum(o['current'] is None for o in series),
 'current':summarize('current'),'prudent':summarize('prudent'),'participation':summarize('participation'),'negative':summarize('negative'),
 'whole_season_diagnosis':whole,
 'negative_floor_binding_in_C':sum(o['negative_floor_binding'] for o in series),
 'negative_components_triggered':{k:sum(o['additional_negative_parts'].get(k,0)<0 for o in series) for k in ['duelli','precisione','controlli','spreco_xg','dribbling']},
 'restored_controls_in_B':sum(o['controls_restored_raw']<0 for o in series),
 'notes':['Only reports written. DB queries run in READ ONLY transactions. No application edits, no imports, no persisted ratings or episodes.',
 'References frozen on G12, evaluation only G13. Previous cautious scenario imported from the original saved report.',
 'B: carrying +/-0.25, passes +/-0.20 (own0.05,opposition0.15), physical0..+0.05, total +/-0.40.',
 'Pass volume bonus requires >=15 known passes and accuracy >= G12 role trimmed mean minus5percentage points; never an external rating.',
 'No new involvement below30minutes or if source minutes differ>5. Missing data neutral. Fine roles fall back to broad roles.',
 'B restores the existing controls term even with manual errors. That existing-term restoration is outside the involvement cap and remains bounded-0.12.',
 'C: additional negative differences only, total bounded-0.60, statistics floor-1.50 and K_min unchanged. No team-loss penalty.',
 'C duel caps become-0.70 for D/M and-0.50 for F, positive caps unchanged; only advanced duels previously capped can change.',
 'C opposition precision negative floor-0.35 instead of-0.12, same slope and blending. C controls-0.05 afterfirst,max-0.30.',
 'C xG waste slope0.35/max-0.45 instead of0.25/max-0.25, same threshold0.75 and same penalty/manual exclusions.',
 'C failed dribbles additional-0.04 per failure (total coefficient-0.08), additional cap-0.30.',
 'These are sensitivity scenarios, not validated weights. Extra negative components deliberately reweight already penalized actions, not independent new events.',
 'The historical API comparison is a diagnostic proxy, not ground truth and never enters the simulated votes.',
 'Additional errorLeadToAShot penalty not simulated: current advanced archive has no usable counter for this field. Manual error episodes unchanged.',
 'Goalkeeper rules and eligibility/recovery-minute policy unchanged. No added penalties from the final team score.']}
wb=Workbook();wb.remove(wb.active)
def sheet(title,headers,rows):
 ws=wb.create_sheet(title);ws.append(headers)
 for row in rows:ws.append(row)
 ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
 for cell in ws[1]:cell.font=Font(color='FFFFFF',bold=True);cell.fill=PatternFill('solid',fgColor='24506A')
 for j,col in enumerate(ws.columns,1):
  ws.column_dimensions[get_column_letter(j)].width=min(52,max(12,max(len(str(c.value or '')) for c in col)+2))
  for cell in list(col)[1:]:
   if isinstance(cell.value,float):cell.number_format='0.000'
 return ws
sheet('Leggimi',['Voce','Valore'],[[k,json.dumps(v,ensure_ascii=False,default=str) if isinstance(v,(dict,list)) else v] for k,v in summary.items()])
sheet('Sintesi',['Scenario','Voti','Salgono','Scendono','Uguali','Sotto5','Sotto5,5','Media','Minimo','Delta minimo','Delta massimo'],
 [[label]+[summary[key][k] for k in ['rated','increases','decreases','unchanged','lt5','lt55','mean','min_vote','min_delta','max_delta']]
 for label,key in [('Attuale','current'),('A prudente','prudent'),('B coinvolgimento0,40','participation'),('C B+malus selettivi','negative')]])
cols=['name','team','match','role','minutes_sofa','minutes_api','current','prudent','participation','negative',
 'delta_participation','delta_negative','delta_negative_vs_participation','carry_raw','passing_raw','physical_raw','participation_raw',
 'controls_restored_raw','additional_negatives_raw','passing_accuracy','passing_threshold','passing_bonus_allowed',
 'statistics_before','statistics_participation','statistics_negative','negative_floor_binding']
headers=['Calciatore','Squadra','Partita','Ruolo','Minuti Sofa','Minuti API','VT90 attuale','A prudente','B coinvolgimento','C B+malus',
 'Delta B','Delta C','Delta C rispetto B','Progressione grezza','Passaggi grezzi','Fisico grezzo','Blocco coinvolgimento',
 'Controlli ripristinati B','Extra malus C','Precisione passaggi%','Soglia bonus passaggi%','Bonus passaggi consentito',
 'Statistiche attuali','Statistiche B','Statistiche C','Tetto negativo statistico raggiunto']
sheet('Confronto G13',headers,[[o.get(k) for k in cols] for o in series])
sheet('Dettaglio malus',['Calciatore','Partita','Attuale','B','C','Duelli extra','Precisione extra','Controlli extra oltre B','Spreco xG extra','Dribbling extra','Extra totale limitato'],
 [[o['name'],o['match'],o['current'],o['participation'],o['negative']]+[o['additional_negative_parts'].get(k) for k in ['duelli','precisione','controlli','spreco_xg','dribbling']]+[o['additional_negatives_raw']] for o in series])
sheet('Casi da valutare',headers,[[o.get(k) for k in cols] for o in sorted([o for o in series if o['current'] is not None],
 key=lambda o:(o['delta_negative'],o['current']))])
sheet('Diagnosi stagione',['Calciatore','Partita','Ruolo','Minuti','VT90 attuale','API solo confronto','Eventi base','Episodi speciali',
 'Statistiche positive','Statistiche negative','Saldo statistiche','Dettaglio malus attuali'],audit_rows)
sheet('Riferimenti G12',['Gruppo','Statistica','Unita confronto','Campione >=45min','Dati noti','Giocatori distinti','Media','Mediana','Media troncata10%','Limite basso20%','Limite alto20%','Usabile'],ref_rows)
sheet('Soglie passaggi',['Ruolo','Precisione media troncata G12%','Soglia bonus volume%'],[[k,v,v-5] for k,v in accuracy_refs.items()])
sheet('Regole e proposte',['Componente','Attuale','Scenario','Come applicato','Limite / riserva'],[
 ['Coinvolgimento','Assente come blocco di volumi','B +/-0,40','Progressione +/-0,25; passaggi +/-0,20; fisico 0..+0,05','K_min/tetti attuali invariati'],
 ['Controlli con errori speciali','Esclusione globale','B ripristina malus esistente','-0,025 dopo il primo, max-0,12','Interazione con errore manuale visibile, da valutare per evento'],
 ['Duelli avanzati D/M','Minimo-0,40','C minimo-0,70','Solo differenza rispetto al vecchio contributo','Non modifica BASE senza avanzate; tetto positivo invariato'],
 ['Duelli avanzati F','Minimo-0,30','C minimo-0,50','Solo differenza rispetto al vecchio contributo','Da valutare per ruolo'],
 ['Precisione meta avversaria','Minimo zona-0,12','C minimo zona-0,35','Stessa pendenza e miscela; solo differenza','Non e un nuovo evento indipendente'],
 ['Controlli sbagliati','-0,025 dopo il primo,max-0,12','C -0,05 dopo il primo,max-0,30','Solo extra oltre controllo attuale/ripristinato','Interazione con errori manuali da esaminare'],
 ['Spreco xG','-min(0,25;0,25*max(0;xG-gol-0,75))','C -min(0,45;0,35*max(0;xG-gol-0,75))','Stesse esclusioni per episodio manuale,rigore,sterilita','Mai sommare occasioni mancate se xG disponibile'],
 ['Dribbling falliti','-0,04 per fallito','C extra -0,04 per fallito,max extra-0,30','Nuovo totale -0,08 finche extra non saturo','Puo sovrapporsi ai duelli: variazione di peso, non nuovo fatto'],
 ['Totale extra malus','Assente','C max extra-0,60','Termine statistico negativo separato','Resta soggetto al minimo statistico-1,50'],
 ['Errore che causa tiro senza gol','Nessun piccolo automatismo attivo','Proposta: -0,10 cadauno, max-0,20','Non simulato: contatore non disponibile in archivio attivo','Sostituire/assorbire se errore speciale gia valutato'],
 ['Possessi persi/dispossessed','Gia parzialmente riflessi in altri dati','Nessun nuovo malus nel test','Necessaria deduplicazione delle cause','Non penalizzare lo stesso errore come tre eventi distinti'],
 ['Sconfitta di squadra','Nessun malus nuovo','Nessuno','Solo prestazione individuale','Portieri/regole esistenti invariati']])
sheet('Dati negativi mancanti',['Statistica','Prestazioni movimento con voto','Dato noto','Dato assente'],[
 [k,whole['outfield']['rated'],v['known'],v['missing']] for k,v in whole['outfield_input_coverage'].items()])
# Verify source code was never changed by the temporary function transformations.
assert inspect.getsource(calcola_vt90).count("weights['pilota_")==0
assert inspect.getsource(original_replacements)==rep_src.replace('zone=max(-.35,','zone=max(-.12,').replace(
 "controls=-min(.30,.05*","controls=-min(.12,.025*").replace(
 "if False:","if codes & {'ERR_NON_GOL','ERR_MOVIMENTO_GOL','ERR_PORTIERE_GOL'}:").replace(
 "max(-(.50 if role=='ATTACCANTE' else .70),min(limit,value))","max(-limit,min(limit,value))").replace(
 "-min(.45,.35*max(0.,s['xg']-goals-.75))","-min(.25,.25*max(0.,s['xg']-goals-.75))")
wb.save(str(OUT)+'.xlsx')
payload={'summary':summary,'series':series,'accuracy_references':accuracy_refs}
Path(str(OUT)+'.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2,default=str))
check=load_workbook(str(OUT)+'.xlsx',read_only=True,data_only=True)
assert check['Confronto G13'].max_row-1==len(series)
assert check['Diagnosi stagione'].max_row-1==len(season)
check.close()
print(json.dumps(summary,ensure_ascii=True,default=str))
print('EXAMPLES',json.dumps([{k:o[k] for k in ['name','current','prudent','participation','negative']} for o in series if o['name'] in ['Jo\u00ebl Monteiro','Alieu Njie','Dany Mota','Teun Koopmeiners','Andy Diouf','Petar Su\u010di\u0107']],ensure_ascii=True))
print('FILES',json.dumps([{'file':str(OUT)+ext,'bytes':Path(str(OUT)+ext).stat().st_size} for ext in ['.xlsx','.json']]))
