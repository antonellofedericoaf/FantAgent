"""Offline pilot only: READ ONLY DB snapshot, no app code/weights/rating writes."""
import inspect,json,math,statistics
from collections import Counter,defaultdict
from pathlib import Path
from sqlalchemy import text
from app.database.connection import engine
from app.analysis.voto_tattica90 import calcola_vt90
from app.services.sofascore_advanced_service import GROUPS
from app.services.recent_tactical_role_service import RecentTacticalRoleService
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill
from openpyxl.utils import get_column_letter

OUT=Path('reports/vt90-pilota-20-partite-2026-12-03')
OUT.parent.mkdir(exist_ok=True)
PHYSICAL=['kilometersCovered','numberOfSprints','metersCoveredRunningKm','metersCoveredHighSpeedRunningKm','metersCoveredSprintingKm']
KEYS=[k for _,defs in GROUPS for k,*_ in defs]
LABELS={k:label for _,defs in GROUPS for k,label,*_ in defs}
FINE={
 'centre_back':'Centrali','left_back':'Terzini e quinti','right_back':'Terzini e quinti',
 'left_wing_back':'Terzini e quinti','right_wing_back':'Terzini e quinti',
 'central_midfield':'Centrocampisti centrali','defensive_midfield':'Mediani',
 'attacking_midfield':'Trequartisti','left_winger':'Ali','right_winger':'Ali',
 'left_midfield':'Ali','right_midfield':'Ali','centre_forward':'Punte'}
BROAD={'D':'Difensori','M':'Centrocampisti','F':'Attaccanti'}
with engine.connect().execution_options(isolation_level='REPEATABLE READ') as c:
 c.execute(text('SET TRANSACTION READ ONLY'))
 raw=[dict(r) for r in c.execute(text("""SELECT s.*,a.id appearance_id,a.minutes api_minutes,
   v.vt90,v.input_data,v.context,v.breakdown,m.home_team,m.away_team
   FROM sofascore_player_advanced s
   LEFT JOIN appearances a ON a.player_id=s.player_id AND a.match_id=s.match_id AND a.source='api_football'
   LEFT JOIN vt90_ratings v ON v.appearance_id=a.id JOIN matches m ON m.id=s.match_id
   WHERE s.season='2026-2027' ORDER BY s.source_date,s.source_event_id,s.source_player_id""")).mappings()]
 mids=sorted({r['match_id'] for r in raw})
 lineups=[dict(r) for r in c.execute(text("""SELECT * FROM match_team_lineups
   WHERE match_id=ANY(:ids) AND source='api_football' AND confirmed=TRUE"""),{'ids':mids}).mappings()]
 episode_drafts=[dict(r) for r in c.execute(text("""SELECT d.* FROM vt90_review_drafts d
   WHERE d.season='2026-2027' AND d.round_number=13 ORDER BY d.id""")).mappings()]
 versions=[dict(r) for r in c.execute(text('SELECT * FROM sofascore_advanced_policy')).mappings()]
 c.rollback()
# Exact grid/formation only. No season-long profile imposed on historical appearances.
role_candidates=defaultdict(set)
for line in lineups:
 formation=line['formation']
 roles=RecentTacticalRoleService.FORMATION_ROLES.get(formation)
 if not roles:continue
 players=[p for p in (line['raw_data'] or {}).get('players',[]) if not p.get('substitute')]
 try:
  grid=sorted([(tuple(map(int,p['player']['grid'].split(':'))),p['player']['id']) for p in players])
  expected=[(1,1)]+[(r+2,i+1) for r,n in enumerate(map(int,formation.split('-'))) for i in range(n)]
  if len(grid)!=11 or [g for g,p in grid]!=expected:continue
 except (KeyError,ValueError,TypeError):continue
 for (_,pid),role in zip(grid,roles):
  if role in FINE:role_candidates[(line['match_id'],pid)].add(FINE[role])
records=[]
for r in raw:
 r['round']=int((r.get('context') or {}).get('round','0').split()[-1])
 r['broad']=BROAD.get(r['source_position'],'Portieri')
 candidate=role_candidates.get((r['match_id'],(r.get('context') or {}).get('api_player_id')),set())
 r['role']=next(iter(candidate)) if len(candidate)==1 else r['broad']
 r['role_source']='griglia della partita' if len(candidate)==1 else 'ruolo ampio della fonte'
 if r['source_position']!='G':records.append(r)

def val(row,key):
 m=row['metrics']
 # Structural zero only with an explicit zero progressive count. Never infer other missing stats.
 if key in ['totalProgressiveBallCarriesDistance','bestBallCarryProgression'] and key not in m and m.get('progressiveBallCarriesCount')==0:return 0.
 return m.get(key)
def per90(row,key):
 v=val(row,key)
 return (v if key in ['bestBallCarryProgression','topSpeed'] else v*90/row['minutes']) if v is not None else None
def trimmed(values):
 s=sorted(values);n=int(len(s)*.1)
 return statistics.mean(s[n:len(s)-n] if n else s)
def neutral_score(v,ref):
 if ref is None or ref<=0:return None
 z=v/ref-1
 return math.copysign(min(1.,max(0.,abs(z)-.20)/.80),z) if abs(z)>.2 else 0.

# Frozen first round as reference; second round is evaluated without fitting on itself.
train=[r for r in records if r['round']==12 and r['minutes']>=45]
evaluation=[r for r in records if r['round']==13]
ref_rows=[]
reference={}
for group in sorted({r['role'] for r in records}|{r['broad'] for r in records}):
 cohort=[r for r in train if r['role']==group or r['broad']==group]
 for key in KEYS:
  known=[r for r in cohort if val(r,key) is not None]
  values=[per90(r,key) for r in known]
  nplayers=len({r['source_player_id'] for r in known})
  sufficient=len(known)>=12 and nplayers>=8 and len(known)>=.7*len(cohort)
  center=trimmed(values) if values else None
  if sufficient:reference[(group,key)]=center
  ref_rows.append([group,LABELS[key],('valore massimo osservato, non per90' if key in ['bestBallCarryProgression','topSpeed'] else 'per90'),len(cohort),len(values),nplayers,statistics.mean(values) if values else None,
     statistics.median(values) if values else None,center,center*.8 if center is not None else None,
     center*1.2 if center is not None else None,'si' if sufficient else 'campione insufficiente'])
def score(row,key):
 v=per90(row,key)
 if v is None:return None,None
 for group in dict.fromkeys([row['role'],row['broad']]):
  ref=reference.get((group,key))
  result=neutral_score(v,ref)
  if result is not None:return result,group
 return None,None
# Isolated namespace: only inject an additive statistical term into a temporary function.
source=inspect.getsource(calcola_vt90)
assert source.count('    field_raw = 0.0')==1
modified=source.replace('    field_raw = 0.0',"""    weights['pilota_aggiuntivo']=1.0
    values['pilota_aggiuntivo']=PILOT_DELTA
    field_raw = 0.0""")
ns=dict(calcola_vt90.__globals__);ns['PILOT_DELTA']=0.
exec(compile(modified,'<vt90-pilot-in-memory>','exec'),ns)
sim=ns['calcola_vt90']
def compute(row,delta):
 ns['PILOT_DELTA']=delta
 return sim(row['input_data']).vt90
rating_rows=[];baseline_mismatch=[];zero_mismatch=[];series=[]
for r in evaluation:
 if not r['input_data']:continue
 original=calcola_vt90(r['input_data']).vt90
 if original!=r['vt90']:baseline_mismatch.append([r['source_player_name'],r['vt90'],original])
 if compute(r,0)!=original:zero_mismatch.append(r['source_player_name'])
 parts={};used={}
 s,g=score(r,'totalProgression')
 parts['progressione']=.12*s if s is not None else 0.
 used['progressione']=g
 ps=[score(r,k) for k in PHYSICAL]
 valid=[s for s,g in ps if s is not None]
 parts['fisico']=.08*statistics.mean(valid) if len(valid)>=3 else 0.
 used['fisico']=','.join(sorted({g for s,g in ps if g})) if len(valid)>=3 else None
 parts['passaggi']=0.;p_groups=[]
 for key,cap in [('totalOwnHalfPasses',.02),('totalOppositionHalfPasses',.06)]:
  s,g=score(r,key)
  if s is not None:parts['passaggi']+=cap*s;p_groups.append(g)
 used['passaggi']=','.join(sorted(set(p_groups))) if p_groups else None
 # No new module on a small-minute sample; current SV and decisive exceptions remain unchanged.
 if r['minutes']<30:parts={k:0. for k in parts};used={k:None for k in used}
 delta=max(-.25,min(.25,sum(parts.values())))
 cautious=max(-.25,min(.25,parts['progressione']+parts['passaggi']))
 after=compute(r,delta);after_cautious=compute(r,cautious)
 out={'name':r['source_player_name'],'team':r['source_team'],'match':r['home_team']+' - '+r['away_team'],
  'player_id':r['player_id'],'match_id':r['match_id'],'role':r['role'],'role_source':r['role_source'],
  'minutes':r['minutes'],'api_minutes':r['api_minutes'],'before':original,'after':after,'after_no_physical':after_cautious,
  'delta':round(after-original,3) if after is not None and original is not None else None,
  'delta_no_physical':round(after_cautious-original,3) if after_cautious is not None and original is not None else None,
  'parts':parts,'references':used,'possession_lost':val(r,'possessionLostCtrl'),'dispossessed':val(r,'dispossessed'),
  'recoveries':val(r,'ballRecovery'),'miscontrols':val(r,'unsuccessfulTouch')}
 series.append(out)
 rating_rows.append([out[k] for k in ['name','team','match','role','role_source','minutes','api_minutes','before','after','delta','after_no_physical','delta_no_physical']]+
  [parts[k] for k in ['progressione','fisico','passaggi']]+[used[k] for k in ['progressione','fisico','passaggi']]+
  [out[k] for k in ['recoveries','possession_lost','dispossessed','miscontrols']])
assert not baseline_mismatch,baseline_mismatch
assert not zero_mismatch,zero_mismatch
for o in series:
 if o['before'] is None:assert o['after'] is None and o['after_no_physical'] is None
 elif o['after'] is not None:assert 3<=o['after']<=10
 assert abs(sum(o['parts'].values()))<=.2800001
def summarize(field):
 pairs=[(o['before'],o[field]) for o in series if o['before'] is not None]
 return {'rated':len(pairs),'increases':sum(b>a for a,b in pairs),'decreases':sum(b<a for a,b in pairs),
   'unchanged':sum(b==a for a,b in pairs),'mean_before':statistics.mean(a for a,b in pairs),
   'mean_after':statistics.mean(b for a,b in pairs),'min_delta':min(b-a for a,b in pairs),'max_delta':max(b-a for a,b in pairs)}
summary={'version':'pilot-descriptive-v1-no-activation','season':'2026-2027',
 'source_rows':len(raw),'fixtures':len(mids),'outfield_rows':len(records),'training_round':12,'evaluation_round':13,
 'training_rows_45min':len(train),'evaluation_outfield':len(evaluation),'evaluated':len(series),
 'source_date_min':min(r['source_date'] for r in raw),'source_date_max':max(r['source_date'] for r in raw),
 'role_counts':dict(Counter(r['role'] for r in train)),'exact_match_role_rows':sum(r['role_source']=='griglia della partita' for r in records),
 'all_three':summarize('after'),'without_physical':summarize('after_no_physical'),
 'baseline_mismatches':baseline_mismatch,'zero_delta_mismatches':zero_mismatch,
 'sv_unchanged':sum(o['before'] is None for o in series),'review_drafts_round13':len(episode_drafts),
 'advanced_policy':[str(x) for x in versions],
 'notes':['Read-only database transaction; no app/model/rating/episode changes.',
 'G12 fits provisional references; G13 is held out. Only two matchdays: no full-season validation.',
 'Reference: >=45min, >=12 observations, >=8 players, >=70% availability. 10% trimmed mean per90.',
 'Neutral band +/-20%; linear to full cap at 0% or 200% of reference. Fine-role fallback to broad role, otherwise neutral.',
 'Physical is one averaged index, >=3/5 available metrics; never five summed bonuses.',
 'New combined statistical term capped +/-0.25, subject to existing statistical caps, minutes, role safeguards and manual events.',
 'No added bonus for recovery/progressive count/accuracy already included. No new loss/dispossessed or event penalty in this pilot.',
 'No new additions below30min, no eligibility changes. Structural zero only for missing progressive distance/best carry with explicit count0.']}
coverage=[]
for k in KEYS:
 n=sum(k in r['metrics'] for r in records);derived=sum(k not in r['metrics'] and val(r,k) is not None for r in records)
 coverage.append([LABELS[k],k,n,len(records),derived,sum(val(r,k) is None for r in records)])
source_rows=[]
for r in records:
 source_rows.append([r['source_player_name'],r['source_team'],r['round'],r['role'],r['minutes']]+[r['metrics'].get(k) for k in KEYS])
wb=Workbook();wb.remove(wb.active)
def sheet(title,headers,rows):
 ws=wb.create_sheet(title);ws.append(headers)
 for row in rows:ws.append(row)
 ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
 for cell in ws[1]:cell.font=Font(color='FFFFFF',bold=True);cell.fill=PatternFill('solid',fgColor='24506A')
 for j,col in enumerate(ws.columns,1):
  width=min(48,max(12,max(len(str(c.value or '')) for c in col)+2))
  ws.column_dimensions[get_column_letter(j)].width=width
  for cell in list(col)[1:]:
   if isinstance(cell.value,float):cell.number_format='0.000'
 return ws
sheet('Leggimi',['Voce','Valore'],[[k,json.dumps(v,ensure_ascii=False,default=str) if isinstance(v,(dict,list)) else v] for k,v in summary.items()])
sheet('Confronto G13',['Calciatore','Squadra','Partita','Ruolo','Provenienza ruolo','Minuti Sofa','Minuti API','VT90 attuale','Con tre gruppi','Delta tre gruppi','Senza fisico','Delta senza fisico','Termine progressione','Termine fisico','Termine passaggi','Riferimento progressione','Riferimento fisico','Riferimento passaggi','Recuperi gia valutati','Possessi persi solo analisi','Dispossessed solo analisi','Controlli gia valutati'],rating_rows)
sheet('Riferimenti G12',['Gruppo','Statistica','Unita confronto','Cohort >=45min','Dati presenti o zero strutturale','Giocatori distinti','Media per90','Mediana per90','Media troncata10% per90','Soglia bassa20%','Soglia alta20%','Usabile nel pilota'],ref_rows)
sheet('Copertura',['Statistica','Campo','Presenti espliciti','Presenze movimento','Zeri strutturali deducibili','Assenti'],coverage)
sheet('Dati grezzi',['Calciatore','Squadra','Giornata','Ruolo','Minuti']+[LABELS[k] for k in KEYS],source_rows)
sheet('Regole pilota',['Blocco','Proposta sperimentale','Tetto grezzo','Giudizio'],[
 ['Progressione','Progressione totale palla al piede/90; non sommare altre 4 distanze correlate','+/-0,12','Da valutare sui casi'],
 ['Fisico','Media di 5 scarti normalizzati per ruolo; almeno3campi noti','+/-0,08','Solo scenario sperimentale; consiglio prima tenerlo informativo'],
 ['Passaggi','Volume propria meta +/-0,02 e meta avversaria +/-0,06 per90; precisione gia nel VT90','+/-0,08','La quantita non sostituisce la qualita'],
 ['Totale','Somma con limite; tutti i tetti del modello e K_min restano attivi','+/-0,25','Nessuna applicazione live'],
 ['Recuperi','Gia +0,01 cadauno, max+0,08 nel blocco difensivo','Nessun extra','Evitare doppioni'],
 ['Possessi persi / dispossessed','Analisi soltanto: impossibile deduplicare episodi dai soli aggregati','Nessun extra','Non sommare ciecamente a controlli, passaggi e duelli'],
 ['Controlli','Attuali -0,025 dopo il primo, max-0,12. Esclusi oggi con alcuni errori manuali','Invariati qui','Rivedere esclusione globale separatamente'],
 ['Errori senza gol','Nessun piccolo malus automatico attuale; solo manuale -0,50/-0,85','Invariati qui','Eventuale -0,10 cap-0,20 da decidere; non incluso']])
sheet('Stato statistiche',['Statistica','Raccolta oggi','Contributo attuale al VT90','Trattamento nel pilota'],[
 ['Palloni recuperati','Si','+0,01 ciascuno, max+0,08 nel blocco difensivo','Nessun extra'],
 ['Possessi persi','Si','Nessun termine diretto; altre componenti possono gia valutare la stessa perdita','Solo analisi'],
 ['Palloni sottratti dagli avversari (dispossessed)','Si','Non trasferiti al modello; la perdita puo gia entrare nei duelli','Solo analisi'],
 ['Distanza palla al piede','Si','Nessun termine diretto','Riferimento descrittivo; non sommare altre distanze'],
 ['Conduzioni progressive','Si','+0,02 ciascuna, max+0,15','Bonus attuale preservato, nessun altro per il conteggio'],
 ['Distanza conduzioni progressive','Si, spesso omessa quando il conteggio e zero','Nessun termine diretto','Riferimento descrittivo'],
 ['Progressione totale palla al piede','Si','Nessun termine diretto','Nuovo termine sperimentale +/-0,12'],
 ['Migliore conduzione progressiva','Si, spesso omessa quando il conteggio e zero','Nessun termine diretto','Riferimento descrittivo NON per90: e un massimo'],
 ['Distanza percorsa','Si, non per tutti','Nessun termine diretto','Indice fisico, scenario a parte'],
 ['Sprint','Si, non per tutti','Nessun termine diretto','Indice fisico, scenario a parte'],
 ['Distanza in corsa','Si, non per tutti','Nessun termine diretto','Indice fisico, scenario a parte'],
 ['Distanza ad alta intensita','Si, non per tutti','Nessun termine diretto','Indice fisico, scenario a parte'],
 ['Distanza in sprint','Si, non per tutti','Nessun termine diretto','Indice fisico, scenario a parte'],
 ['Passaggi propria meta','Si','Nessun termine geografico diretto; contano nella precisione complessiva','Volume/90 +/-0,02'],
 ['Precisi propria meta','Si','Nessun termine geografico diretto; contano nella precisione complessiva','Solo riferimento'],
 ['Passaggi meta avversaria','Si','Usati per il blocco di precisione avanzato','Volume/90 +/-0,06; non ripremiare la precisione'],
 ['Precisi meta avversaria','Si','Usati per il blocco di precisione avanzato','Bonus attuale preservato'],
 ['Precisione lanci lunghi','Derivabile da precisi/tentati quando tentati>0','Non il rapporto; precisi +0,01 ciascuno max+0,05, entro tetto distribuzione','Nessun extra; nessuna percentuale se tentati=0'],
 ['Controlli sbagliati','Si','-0,025 dopo il primo, max-0,12; esclusione globale con alcuni errori speciali','Attuali invariati; esclusione globale da rivedere'],
 ['Occasioni mancate','Si','Senza xG -0,10 cadauna max-0,30 prima di K_min; escluso se rigore sbagliato/gol clamoroso manuale','Invariato'],
 ['Errore che causa tiro senza gol','Contatore storico non piu importato in coda attiva','Nessun piccolo malus automatico attuale; manuale -0,50/-0,85','Proposta futura separata, non applicata']
])
wb.save(str(OUT)+'.xlsx')
payload={'summary':summary,'series':series,'references':ref_rows,'coverage':coverage}
Path(str(OUT)+'.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2,default=str))
print(json.dumps(summary,ensure_ascii=True,default=str))
print("TOP_PLUS",json.dumps(sorted([o for o in series if o['delta'] is not None],key=lambda o:o['delta'],reverse=True)[:6],ensure_ascii=True,default=str))
print("TOP_MINUS",json.dumps(sorted([o for o in series if o['delta'] is not None],key=lambda o:o['delta'])[:6],ensure_ascii=True,default=str))
