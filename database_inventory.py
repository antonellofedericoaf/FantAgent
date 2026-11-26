"""Export relational schema and football data inventory without account row values."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path
import re
from sqlalchemy import text
from app.database.connection import engine
from app.services.football_display_service import FootballDisplayService


def paths(value, prefix=''):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from paths(item, prefix + ('.' if prefix else '') + key)
    elif isinstance(value, list):
        for item in value:
            yield from paths(item, prefix + '[]')
    else:
        yield prefix, value is not None


def table(heads, rows):
    return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+escape(str(h))+'</th>' for h in heads)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+escape(str(v if v is not None else '—'))+'</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table></div>'


def generate():
    stamp=datetime.now(timezone.utc).date().isoformat()
    report={'generated_at':datetime.now(timezone.utc).isoformat(), 'tables':[], 'foreign_keys':[], 'datasets':[], 'fields':{}, 'seasons':{}, 'all_local_teams':[]}
    with engine.connect() as c:
        names=c.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY table_name")).scalars().all()
        for name in names:
            if not re.fullmatch('[a-z_]+',name):
                raise ValueError('Unexpected schema identifier')
            columns=[dict(r) for r in c.execute(text("SELECT column_name,data_type,is_nullable FROM information_schema.columns WHERE table_schema='public' AND table_name=:name ORDER BY ordinal_position"),{'name':name}).mappings()]
            count=c.exec_driver_sql('SELECT COUNT(*) FROM "'+name+'"').scalar()
            report['tables'].append({'name':name,'rows':count,'columns':columns})
        report['foreign_keys']=[dict(r) for r in c.execute(text('''SELECT tc.table_name,kcu.column_name,ccu.table_name AS referenced_table,ccu.column_name AS referenced_column
            FROM information_schema.table_constraints tc JOIN information_schema.key_column_usage kcu
              ON tc.constraint_name=kcu.constraint_name AND tc.constraint_schema=kcu.constraint_schema
            JOIN information_schema.constraint_column_usage ccu ON ccu.constraint_name=tc.constraint_name AND ccu.constraint_schema=tc.constraint_schema
            WHERE tc.constraint_type='FOREIGN KEY' AND tc.table_schema='public' ORDER BY tc.table_name,kcu.column_name''')).mappings()]
        report['views']=[{'name':name,'columns':[dict(r) for r in c.execute(text("SELECT column_name,data_type FROM information_schema.columns WHERE table_schema='public' AND table_name=:name ORDER BY ordinal_position"),{'name':name}).mappings()]} for name in c.execute(text("SELECT table_name FROM information_schema.views WHERE table_schema='public' ORDER BY table_name")).scalars().all()]
        report['constraints']=[dict(r) for r in c.execute(text("SELECT tc.table_name,tc.constraint_name,tc.constraint_type,kcu.column_name FROM information_schema.table_constraints tc LEFT JOIN information_schema.key_column_usage kcu ON tc.constraint_name=kcu.constraint_name AND tc.constraint_schema=kcu.constraint_schema WHERE tc.table_schema='public' AND tc.constraint_type IN ('PRIMARY KEY','UNIQUE') ORDER BY tc.table_name,tc.constraint_name,kcu.ordinal_position")).mappings()]
        report['datasets']=[dict(r) for r in c.execute(text('''SELECT season,kind,COUNT(*) AS records,COUNT(DISTINCT external_player_id) AS players,
            COUNT(DISTINCT external_team_id) AS teams,MIN(imported_at) AS first_stored,MAX(imported_at) AS last_stored
            FROM api_football_datasets GROUP BY season,kind ORDER BY season DESC,kind''')).mappings()]
        report['all_local_teams']=[dict(r) for r in c.execute(text('SELECT id,name,country,league FROM teams ORDER BY name')).mappings()]
        presence=defaultdict(Counter); nonnull=defaultdict(Counter); records=Counter()
        for row in c.execution_options(stream_results=True).execute(text('SELECT kind,payload FROM api_football_datasets')):
            records[row.kind]+=1
            found={}
            for key,known in paths(row.payload):
                found[key]=found.get(key,False) or known
            for key,known in found.items():
                presence[row.kind][key]+=1
                nonnull[row.kind][key]+=known
        for kind in records:
            report['fields'][kind]=[{'path':key,'records_with_field':n,'records_nonnull':nonnull[kind][key],'records_total':records[kind]} for key,n in sorted(presence[kind].items())]
    service=FootballDisplayService()
    for season in sorted({r['season'] for r in report['datasets']},reverse=True):
        catalog=service.catalog(season)
        for team in catalog['teams']:
            profile=service.team(season,team['api_team_id'])
            team['season_statistics']=profile['statistics']
        report['seasons'][season]=catalog
    report['display_notes']={
        'before':'Scheda calciatore: 10 indicatori partita; ulteriori dati in alberi JSON. Squadre: contatori e collegamento alle statistiche. Dati completi: archivio tecnico generico.',
        'now':'Squadre: riepilogo, tutti i campi team_season, rosa cliccabile, statistiche squadra per gara e tempi, assenze. Stagione: classifica e graduatorie. Calciatori: statistiche raggruppate, storie in righe, maglia simulata.',
        'unknown_pass_accuracy':'Convenzione richiesta: passes.accuracy API-Football è il numero di passaggi precisi. Errori = totali meno precisi; percentuale = precisi / totali. Valori fuori intervallo non diventano conteggi negativi.',
        'clearances':'tackles.blocks = tiri respinti, non spazzate. Le spazzate restano — se la fonte non le fornisce.',
        'remaining':'Previsioni provider, sequenze complete eventi, formazioni e statistiche degli avversari restano nel tab Dati completi. Possibili prossime viste: cronaca eventi, confronto squadre, confronto calciatori e statistiche per 90 minuti con copertura esplicita.',
        'scope':'team/squad/coach possono essere fotografie correnti archiviate sotto una stagione: la data di raccolta non dimostra una rosa storica. Carriera/trasferimenti/titoli non sono limitati alla stagione selezionata.',
        'quotations':'Nessuna colonna giornata nei dati quotazioni o nei relativi import: data rilevazione visibile, giornata non stimata.'}
    target=Path('reports');target.mkdir(exist_ok=True)
    (target/f'database-inventory-{stamp}.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str))
    nullable={(t['name'],c['column_name']):c['is_nullable']=='YES' for t in report['tables'] for c in t['columns']}
    mermaid=['erDiagram']+[f'    {r["referenced_table"]} '+('|o' if nullable[(r['table_name'],r['column_name'])] else '||')+f'--o{{ {r["table_name"]} : "{r["column_name"]}"' for r in report['foreign_keys']]
    (target/f'database-relations-{stamp}.mmd').write_text('\n'.join(mermaid)+'\n')
    labels={'team':'Società e stadi','team_season':'Statistiche squadra stagione','standing':'Classifica','squad':'Rose','fixture':'Calendario','fixture_detail':'Partite complete','fixture_event':'Eventi partita','fixture_team_statistics':'Statistiche squadra per gara','fixture_period_statistics':'Statistiche per tempo','player_profile':'Anagrafica calciatori','player_season':'Statistiche calciatore stagione','player_teams':'Carriera nelle squadre','player_seasons':'Stagioni disponibili','sidelined':'Indisponibilità','injury':'Assenze per gara','transfers':'Trasferimenti','trophies':'Titoli e piazzamenti','coach':'Allenatori','prediction':'Previsioni provider','topscorers':'Marcatori','topassists':'Assist','topyellowcards':'Ammonizioni','topredcards':'Espulsioni','league':'Campionato e copertura'}
    def display(kind,field):
        if any(part in field.split('.') for part in ['id','logo','photo','flag']):
            return 'Identità / immagine; ID tecnico disponibile in Dati completi'
        if kind=='fixture_event':return 'Bonus e cartellini nel profilo; sequenza completa in Dati completi'
        if kind=='fixture_detail':return 'Partita, bonus e statistiche nei dettagli; cronaca e formazioni complete in Dati completi'
        if kind in ['prediction','league']:return 'Dati completi; nessuna nuova vista dedicata'
        if kind=='trophies':return 'Palmarès solo Winner; piazzamenti consultabili in Dati completi'
        if kind=='player_seasons':return 'Selettore stagione; elenco separato nascosto'
        if field.endswith('passes.accuracy'):return 'Passaggi precisi secondo la convenzione del progetto; percentuale ed errori calcolati dai conteggi'
        if kind=='player_profile':return 'Intestazione e anagrafica scheda calciatore'
        if kind.startswith('top'):return 'Stagione in corso; graduatorie dalle statistiche stagionali complete locali'
        return 'Viste Squadre / Stagione / Calciatore; originale in Dati completi'
    body='<h1>FantAgent · scheda del database</h1><p>Rilevazione '+stamp+'. Conteggi reali del database locale. Nessun import e nessuna chiamata API-Football. Gli archivi personali sono descritti solo per struttura e conteggio.</p>'
    body+='<nav><a href="#relations">Relazioni</a> · <a href="#datasets">Dati importati</a> · <a href="#teams">Squadre</a> · <a href="#fields">Dizionario statistiche</a> · <a href="#schema">Tutte le tabelle</a></nav>'
    body+='<h2>Cosa mostriamo e cosa resta da valorizzare</h2>'+''.join('<p><strong>'+escape(k)+':</strong> '+escape(v)+'</p>' for k,v in report['display_notes'].items())
    body+='''<h2 id="relations">Schema relazionale · nucleo calcistico</h2><svg viewBox="0 0 900 340" role="img" aria-label="Squadre, giocatori, partite e statistiche collegate tramite presenze e archivio API-Football"><g stroke="#648caa" fill="none" stroke-width="2"><path d="M180 60H300M390 90V140M690 90V115H510V170H480M390 200V250M690 90V140M690 200V250"/></g><g fill="#123047" stroke="#648caa">'''
    boxes=[(0,30,'teams · squadre'),(300,30,'players · calciatori'),(600,30,'matches · partite'),(300,140,'appearances · presenze'),(600,140,'API datasets · JSONB'),(300,250,'advanced_stats'),(600,250,'API responses · cache')]
    for x,y,label in boxes:
        body+=f'<rect x="{x}" y="{y}" width="180" height="60" rx="10"/><text x="{x+90}" y="{y+35}" text-anchor="middle" fill="#eaf3ff" stroke="none" font-size="12">{label}</text>'
    body+='</g></svg><p>I dataset JSONB hanno chiavi esterne facoltative verso squadre, giocatori e partite, oltre agli ID del fornitore. Presenze e statistiche distinguono la fonte. Il file .mmd allegato contiene tutte le relazioni fisiche dichiarate.</p>'
    body+=table(['Tabella','Colonna','Collega a'],[(r['table_name'],r['column_name'],r['referenced_table']+'.'+r['referenced_column']) for r in report['foreign_keys']])
    body+='<h2 id="datasets">Dati API-Football importati</h2>'+table(['Stagione','Categoria','Righe','Calciatori distinti','Squadre distinte','Ultimo salvataggio'],[(r['season'],labels.get(r['kind'],r['kind']),r['records'],r['players'],r['teams'],r['last_stored']) for r in report['datasets']])
    body+='<h2 id="teams">Elenco completo delle squadre</h2>'
    for season,catalog in report['seasons'].items():
        body+='<h3>Serie A '+escape(season)+'</h3>'+table(['Squadra','Fondazione','Stadio','Città','Capienza','Rosa raccolta','Gare disputate importate','Assenze ultima gara'],[(t['name'],t.get('founded'),(t.get('venue') or {}).get('name'),(t.get('venue') or {}).get('city'),(t.get('venue') or {}).get('capacity'),t['players'],t['matches'],t['active_injuries']) for t in catalog['teams']])
        for team in catalog['teams']:
            body+='<details><summary>'+escape(team['name'])+' · tutte le statistiche '+escape(season)+'</summary><pre>'+escape(json.dumps(team['season_statistics'],indent=2,ensure_ascii=False))+'</pre></details>'
    body+='<details><summary>Tutte le squadre locali, comprese avversarie e archivio · '+str(len(report['all_local_teams']))+'</summary>'+table(['ID locale','Nome','Paese','Competizione dichiarata'],[(t['id'],t['name'],t['country'],t['league']) for t in report['all_local_teams']])+'</details>'
    body+='<h2 id="fields">Dizionario completo dei campi JSONB</h2><p>Scansione di tutti i dataset, senza campionamento. Ogni conteggio indica le righe di archivio con almeno un valore non nullo per quel percorso, anche dentro gli array. Un campo presente non garantisce copertura in ogni gara o calciatore. Non sommare dataset e presenze: sono rappresentazioni diverse degli stessi dati.</p>'
    for kind,fields in sorted(report['fields'].items()):
        body+='<details><summary>'+escape(labels.get(kind,kind))+' · '+str(len(fields))+' campi</summary>'+table(['Campo','Righe con dato non nullo','Righe totali categoria','Dove si vede / limite'],[(f['path'],f['records_nonnull'],f['records_total'],display(kind,f['path'])) for f in fields])+'</details>'
    body+='<h2 id="schema">Tutte le tabelle relazionali</h2>'
    for item in report['tables']:
        body+='<details><summary>'+escape(item['name'])+' · '+str(item['rows'])+' righe</summary>'+table(['Colonna','Tipo SQL','Può essere NULL'],[(c['column_name'],c['data_type'],c['is_nullable']) for c in item['columns']])+'</details>'
    body+='<h2>Chiavi primarie e unicità</h2>'+table(['Tabella','Vincolo','Tipo','Colonna'],[(r['table_name'],r['constraint_name'],r['constraint_type'],r['column_name']) for r in report['constraints']])
    body+='<h2>Viste SQL di consultazione</h2>'
    for item in report['views']:
        body+='<details><summary>'+escape(item['name'])+'</summary>'+table(['Colonna','Tipo'],[(r['column_name'],r['data_type']) for r in item['columns']])+'</details>'
    css='body{font:15px/1.6 system-ui;background:#071a2b;color:#eaf3ff;margin:40px auto;padding:0 24px;max-width:1250px}h1,h2{letter-spacing:-.03em}h2{margin-top:44px}a{color:#66e4ef}p{max-width:1000px;color:#bcd1e2}.scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-size:12px;margin:16px 0}td,th{text-align:left;padding:9px 12px;border-bottom:1px solid #31516b}th{color:#b9f34a}details{padding:14px 18px;border:1px solid #31516b;border-radius:12px;margin:10px 0;background:#0c2239}summary{cursor:pointer;font-weight:650}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}svg{max-width:100%;height:auto}'
    (target/f'database-inventory-{stamp}.html').write_text('<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FantAgent · scheda database</title><style>'+css+'</style><body>'+body+'</body></html>')
    print(json.dumps({'tables':len(report['tables']),'foreign_keys':len(report['foreign_keys']),'kinds':len(report['fields']),'local_teams':len(report['all_local_teams']),'report':str(target/f'database-inventory-{stamp}.html')}))


if __name__=='__main__':
    generate()
