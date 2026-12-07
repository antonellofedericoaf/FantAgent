/* Real Premier data, pure VT90 previews and isolated draft quotations. */
(() => {
 'use strict';
 const e=esc;
 const words={
  it:{real:'Dati reali',intro:'Calendario, calciatori e voti della Premier importati nel tuo archivio.',players:'Calciatori',ratings:'Tabellini e VT90',quotes:'Quotazioni',admin:'Gestione quotazioni',overview:'Il mio fantacalcio',standings:'Classifica',team:'Squadra',all:'Tutte',role:'Ruolo',name:'Calciatore',minutes:'Minuti',goals:'Gol',assists:'Assist',samples:'Voti',search:'Cerca calciatore',open:'Apri tabellino',next:'Successivi',previous:'Precedenti',refresh:'Aggiorna',provisional:'VT90 provvisori: calcolati a partita conclusa con le statistiche API-Football disponibili. Dati avanzati e revisione non sono ancora completi; i voti possono cambiare.',draft:'Listino sperimentale in verifica, utilizzato nelle leghe Premier di test. Il confronto Serie A non modifica le quotazioni importate.',game:'Crea una lega Classic con asta esterna o a listone. Il listino è ancora sperimentale e i voti Premier restano provvisori.',demo:'Apri la demo del gioco',round:'Giornata',price:'Prezzo di prova',generated:'Modello',manual:'Correzione admin',edit:'Modifica',history:'Storico',reason:'Motivazione',save:'Salva correzione',restore:'Ripristina prezzo del modello',close:'Chiudi',rebuild:'Ricalcola prezzi di prova',noData:'Nessun dato disponibile per questi filtri.',time:'Orario Italia',pending:'In programma',sv:'S.V.',unavailable:'Dati insufficienti',bench:'Panchina',starters:'Titolari',model:'Modello sperimentale 0.2',formula:'Movimento: stessa scala proporzionale del modello iniziale, con fascia di riferimento 40–44 e tetto strutturale 60. Portieri: VT90 puro, continuità e una componente contenuta per le porte inviolate; i gol subiti non vengono sottratti una seconda volta. Il rendimento pesa 70% stagione e 30% recente, con prudenza iniziale di 270 minuti. Per la Serie A il listino importato è solo un confronto e non entra nel calcolo',sampleFV:'Indice',explain:'Dettaglio VT90',official:'Voto provvisorio · non pubblicato come ufficiale',noHistory:'Nessuna correzione amministrativa.',noLeague:'Le tue leghe Premier',matches:'Partite',finished:'Concluse',updated:'Dati acquisiti',adminOnly:'Pagina riservata all’amministratore del sito.',current:'Prezzo attuale',confirm:'Le correzioni restano nel listino di prova T90 Leagues e vengono conservate anche dopo il ricalcolo.',vote:'Voto',coverage:'Copertura statistiche','league-calendar':'Calendario lega','league-standings':'Classifica lega',reference:'Listino importato',gap:'Scostamento',unresolved:'Dati da associare'},
  en:{real:'Real data',intro:'Imported Premier League fixtures, players and ratings.',players:'Players',ratings:'Scorecards and VT90',quotes:'Quotations',admin:'Manage quotations',overview:'My fantasy football',standings:'Standings',team:'Team',all:'All',role:'Role',name:'Player',minutes:'Minutes',goals:'Goals',assists:'Assists',samples:'Ratings',search:'Find player',open:'Open scorecard',next:'Next',previous:'Previous',refresh:'Refresh',provisional:'Provisional VT90: calculated after the match from available API-Football statistics. Advanced data and review are not complete; ratings may change.',draft:'Experimental prices used in Premier test leagues. Serie A comparison does not change imported prices.',game:'The Premier player list and game rules are being prepared. Review real data and trial prices here.',demo:'Open game demo',round:'Matchday',price:'Trial price',generated:'Model',manual:'Admin override',edit:'Edit',history:'History',reason:'Reason',save:'Save override',restore:'Restore model price',close:'Close',rebuild:'Recalculate trial prices',noData:'No data for these filters.',time:'Italy time',pending:'Scheduled',sv:'N/R',unavailable:'Insufficient data',bench:'Bench',starters:'Starters',model:'Experimental model 0.2',formula:'Outfield prices are proportionally rescaled around a 40–44 reference band, with a structural ceiling of 60. Goalkeepers use pure VT90, playing time and a small clean-sheet component, without a second conceded-goal deduction. Season/recent weights are 70/30 with a 270-minute prior. Imported Serie A prices are comparison targets, never model inputs',sampleFV:'Standard FV',explain:'VT90 breakdown',official:'Provisional rating · not officially published',noHistory:'No admin corrections.',noLeague:'Premier game in preparation',matches:'Fixtures',finished:'Finished',updated:'Data acquired',adminOnly:'Site administrator only.',current:'Current price',confirm:'Overrides remain in the T90 Leagues trial list and survive recalculation.',vote:'Rating',coverage:'Statistics coverage','league-calendar':'League fixtures','league-standings':'League standings',reference:'Imported price',gap:'Difference',unresolved:'Unresolved data'},
  es:{real:'Datos reales',intro:'Calendario, jugadores y notas importados de la Premier.',players:'Jugadores',ratings:'Actas y VT90',quotes:'Cotizaciones',admin:'Gestionar cotizaciones',overview:'Mi fantasy',standings:'Clasificación',team:'Equipo',all:'Todos',role:'Posición',name:'Jugador',minutes:'Minutos',goals:'Goles',assists:'Asistencias',samples:'Notas',search:'Buscar jugador',open:'Abrir acta',next:'Siguientes',previous:'Anteriores',refresh:'Actualizar',provisional:'VT90 provisionales: calculados al finalizar el partido con estadísticas API-Football. Faltan datos avanzados y revisión; pueden cambiar.',draft:'Precios experimentales usados en ligas Premier de prueba. La comparación Serie A no modifica el listado importado.',game:'Estamos preparando la lista y las reglas de la Premier. Aquí puedes revisar datos reales y precios de prueba.',demo:'Abrir demo del juego',round:'Jornada',price:'Precio de prueba',generated:'Modelo',manual:'Corrección admin',edit:'Editar',history:'Historial',reason:'Motivo',save:'Guardar corrección',restore:'Restaurar precio del modelo',close:'Cerrar',rebuild:'Recalcular precios',noData:'Sin datos para estos filtros.',time:'Hora Italia',pending:'Programado',sv:'S/C',unavailable:'Datos insuficientes',bench:'Suplentes',starters:'Titulares',model:'Modelo experimental 0.2',formula:'Precios de campo reescalados proporcionalmente a una banda de referencia 40–44, con límite estructural 60. Porteros: VT90 puro, minutos y porterías a cero, sin duplicar el malus por goles. Pesos 70/30 y prudencia de 270 minutos. Los precios Serie A importados se usan solo como comparación',sampleFV:'FV estándar',explain:'Detalle VT90',official:'Nota provisional · sin publicación oficial',noHistory:'Sin correcciones.',noLeague:'Juego Premier en preparación',matches:'Partidos',finished:'Finalizados',updated:'Datos adquiridos',adminOnly:'Solo administrador del sitio.',current:'Precio actual',confirm:'Las correcciones se conservan en T90 Leagues tras el recálculo.',vote:'Nota',coverage:'Cobertura estadística','league-calendar':'Calendario de liga','league-standings':'Clasificación de liga',reference:'Precio importado',gap:'Diferencia',unresolved:'Datos sin asociar'}
 };
 Object.assign(words.it,{price:'Qt. attuale',generated:'Modello attuale',initial:'Qt.I simulata',initialReference:'Iniziale importata',initialGap:'Scostamento iniziale',compare:'Confronto',compareCurrent:'Attuale',compareInitial:'Iniziali A / B',rebuildInitial:'Ricalcola Qt.I',editInitial:'Modifica Qt.I',initialInfo:'Quotazione iniziale sperimentale',confidence:'Copertura storico',locked:'Bloccata dall’amministratore',initialNotice:'Qt.I è una simulazione separata: usa lo storico precedente, stime di impiego e valori economici datati. I prezzi attuali delle leghe restano invariati.'});
 Object.assign(words.en,{price:'Current quote',generated:'Current model',initial:'Trial initial quote',initialReference:'Imported initial',initialGap:'Initial difference',compare:'Compare',compareCurrent:'Current',compareInitial:'Initial',rebuildInitial:'Recalculate initial',editInitial:'Edit initial',initialInfo:'Experimental initial quotation',confidence:'Confidence',locked:'Locked by administrator',initialNotice:'Initial quotes are a separate simulation using prior history, estimated usage and dated market values. Current game prices are unchanged.'});
 Object.assign(words.es,{price:'Cotización actual',generated:'Modelo actual',initial:'Inicial simulada',initialReference:'Inicial importada',initialGap:'Diferencia inicial',compare:'Comparación',compareCurrent:'Actual',compareInitial:'Inicial',rebuildInitial:'Recalcular inicial',editInitial:'Editar inicial',initialInfo:'Cotización inicial experimental',confidence:'Confianza',locked:'Bloqueada por administrador',initialNotice:'La inicial es una simulación con histórico previo, minutos estimados y valores económicos fechados. Los precios actuales no cambian.'});
 Object.assign(words.it,{initialModels:'Modelli iniziali a confronto',initialFormula:'Studio A usa ruolo e rendimento precedente. Studio B aggiunge segnali offensivi, contesto, impiego stimato e un effetto contenuto del valore economico storico. I risultati A/B sono stime di validazione congelate sugli stessi 519 nomi; Qt.I proposta è il prototipo modificabile e può differire dopo una correzione.'});
 Object.assign(words.en,{initialModels:'Initial models compared',initialFormula:'A uses role and prior performance. B adds expanded signals and a limited dated market-value adjustment. A/B are frozen held-out estimates for the same 519 players; editable trial quotes are separate.'});
 Object.assign(words.es,{initialModels:'Comparación de modelos iniciales',initialFormula:'A usa posición y rendimiento previo. B añade señales ampliadas y un efecto limitado del valor económico fechado. A/B son estimaciones congeladas de los mismos 519 jugadores; la propuesta editable es independiente.'});
 const t=k=>words[T90I18n.locale]?.[k]||words.it[k]||k;
 const n=v=>v==null?'—':Number(v).toLocaleString(T90I18n.locale,{maximumFractionDigits:2});
 const date=v=>v?new Intl.DateTimeFormat(T90I18n.locale,{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',timeZone:'Europe/Rome'}).format(new Date(v)):'—';
 const button=(label,action,id='')=>'<button type="button" data-connected-action="'+action+'" data-id="'+e(id)+'">'+e(label)+'</button>';
 const option=(id,label,value)=>'<option value="'+e(id)+'"'+(String(id)===String(value)?' selected':'')+'>'+e(label)+'</option>';
 let quoteSort={key:'price',ascending:false},comparisonMode='current';
 let sequence=0,filters={q:'',role:'',team:'',round:'',offset:0},host=null,meta=null,loaded=[];
 const admin=()=>state.user?.is_superuser===true;
 const base=()=>'/api/leagues/competitions/'+T90Game.active;
 const path=(suffix,extra={})=>base()+suffix+'?'+new URLSearchParams({season:state.season,...Object.fromEntries(Object.entries(extra).filter(([,v])=>v!==undefined))});
 const adminPath=suffix=>'/api/admin/t90-leagues/'+T90Game.active+suffix+'?season='+encodeURIComponent(state.season);
 const notice=()=>T90Game.active==='serie-a'?'':'<p class="game-notice">'+e(t('provisional'))+'</p>';
 const quoteHeader=(label,key)=>({label,key});
 function sortQuotations(items){
  const value=row=>row[quoteSort.key]==null?null:Number(row[quoteSort.key]);
  return [...items].sort((a,b)=>{
   const av=value(a),bv=value(b);
   if(av==null||bv==null)return av==null?(bv==null?0:1):-1;
   return (av-bv)*(quoteSort.ascending?1:-1);
  });
 }
 function table(head,body){return '<div class="game-scroll"><table><thead><tr>'+head.map(h=>typeof h==='string'?'<th>'+e(h)+'</th>':'<th aria-sort="'+(quoteSort.key===h.key?(quoteSort.ascending?'ascending':'descending'):'none')+'"><button type="button" class="connected-sort" data-quote-sort="'+e(h.key)+'">'+e(h.label)+' <span aria-hidden="true">'+(quoteSort.key===h.key?(quoteSort.ascending?'↑':'↓'):'↕')+'</span></button></th>').join('')+'</tr></thead><tbody>'+body+'</tbody></table></div>'}
 function initialBenchmarkTable(rows,view){
  const cell=p=>p.initial_revision!=null?button(n(p.initial_price),'initial-info',p.player_id)+(p.initial_locked?'<span title="'+e(t('locked'))+'"> &#128274;</span>':''):'—';
  return table([t('name'),t('role'),quoteHeader('Qt.I A · 2,55','initial_study_a'),quoteHeader('Qt.I B · 2,70','initial_study_b'),quoteHeader(t('initialReference'),'reference_initial_price'),quoteHeader('Δ A','initial_study_a_difference'),quoteHeader('Δ B','initial_study_b_difference'),quoteHeader('Qt.I proposta','initial_price'),t('confidence'),''],
   rows.map(p=>'<tr data-quote-player="'+p.player_id+'"><td>'+e(p.name)+'</td><td>'+e(p.role)+'</td><td>'+n(p.initial_study_a)+'</td><td>'+n(p.initial_study_b)+'</td><td>'+n(p.reference_initial_price)+'</td><td>'+n(p.initial_study_a_difference)+'</td><td>'+n(p.initial_study_b_difference)+'</td><td>'+cell(p)+'</td><td>'+e(({high:'Alta',medium:'Media',low:'Bassa'})[p.initial_features?.confidence]||'—')+'</td><td>'+(view==='admin-quotes'&&p.initial_revision!=null?button(t('editInitial'),'edit-initial',p.player_id):'')+'</td></tr>').join(''));
 }
 function controls(round=false){
  return '<form id="connected-filters" class="game-fields"><label>'+e(t('team'))+'<select name="team">'+option('',t('all'),filters.team)+(meta.teams_list||[]).map(x=>option(x.id,x.name,filters.team)).join('')+'</select></label>'+
   (round?'<label>'+e(t('round'))+'<select name="round">'+option('',t('all'),filters.round)+meta.rounds.map(x=>option(x,x,filters.round)).join('')+'</select></label>':
    '<label>'+e(t('role'))+'<select name="role">'+option('',t('all'),filters.role)+['P','D','C','A'].map(x=>option(x,x,filters.role)).join('')+'</select></label><label>'+e(t('search'))+'<input name="q" maxlength="100" value="'+e(filters.q)+'"></label>')+'<button type="submit">'+e(t('refresh'))+'</button></form>';
 }
 function vote(row){return row.vt90!=null?'<button type="button" class="connected-vote" data-connected-action="vote" data-id="'+row.id+'">'+n(row.vt90)+'</button>':e(row.appearance==='sv'?t('sv'):t('unavailable'))}
 async function render(view,target){
  const token=++sequence,version=T90Context.version,user=state.user?.id,season=state.season;
  host=target;
  const current=()=>token===sequence&&target.isConnected&&version===T90Context.version&&user===state.user?.id&&season===state.season;
  target.innerHTML='<p class="game-card" role="status">'+e(T90I18n.t('loading'))+'</p>';
  if(!user){target.innerHTML='<div class="game-card"><p>'+e(T90I18n.t('authRequired'))+'</p><button data-game-signin>'+e(T90I18n.t('login'))+'</button></div>';return}
  try{
   meta=await api(path('/summary'));if(!current())return;
   const title=t(view==='admin-quotes'?'admin':view==='quotations'?'quotes':view==='calendar'?'ratings':view);
   let content='';
   if(view==='overview'){
    content='<div class="game-grid connected-summary">'+[
     [t('team'),meta.teams],[t('players'),meta.players],[t('matches'),meta.fixtures],[t('finished'),meta.finished]
    ].map(([label,value])=>'<section class="game-card"><p>'+e(label)+'</p><strong class="game-score">'+value+'</strong></section>').join('')+'</div>'+
     '<section class="game-card"><h3>'+e(t('noLeague'))+'</h3><p>'+e(t('game'))+'</p><div class="game-actions">'+button(T90I18n.t('leagues'),'leagues')+button(t('quotes'),'quotations')+button(t('ratings'),'calendar')+
     '<a class="button" href="/T90Leagues?competition=premier-league&mode=demo" target="_blank" rel="noopener">'+e(t('demo'))+'</a></div></section>';
   }else if(view==='players'){
    const out=await api(path('/players',{q:filters.q,role:filters.role||undefined,team:filters.team||undefined,offset:filters.offset,limit:50}));if(!current())return;
    loaded=out.items;
    content=controls()+table([t('name'),t('team'),t('role'),t('minutes'),t('goals'),t('assists'),'VT90',t('samples')],
     loaded.map(p=>'<tr><td>'+e(p.name)+'</td><td>'+e(p.team)+'</td><td>'+e(p.role||'—')+'</td><td>'+n(p.minutes)+'</td><td>'+n(p.goals)+'</td><td>'+n(p.assists)+'</td><td>'+n(p.vt90)+'</td><td>'+p.vt90_samples+'</td></tr>').join(''))+
     '<div class="game-actions">'+(filters.offset?button(t('previous'),'previous'):'')+'<span>'+Math.min(filters.offset+1,out.total)+'–'+Math.min(filters.offset+50,out.total)+' / '+out.total+'</span>'+(filters.offset+50<out.total?button(t('next'),'next'):'')+'</div>';
   }else if(view==='calendar'){
    const params={};if(filters.team)params.team=filters.team;if(filters.round)params.round=filters.round;
    const out=await api(path('/fixtures',params));if(!current())return;
    content=controls(true)+table([t('round'),t('time'),t('team'),t('goals'),''],out.items.map(p=>'<tr><td>'+e(p.round)+'</td><td>'+e(date(p.kickoff))+'</td><td>'+e(p.home.name)+' – '+e(p.away.name)+'</td><td>'+e(p.score?.home!=null?p.score.home+' – '+p.score.away:t('pending'))+'</td><td>'+button(t('open'),'fixture',p.id)+'</td></tr>').join(''));
   }else if(view==='standings'){
    const out=await api(path('/standings'));if(!current())return;
    content=table(['#',t('team'),'PT','G','V','N','P','GF','GS','DR'],out.items.map(p=>'<tr><td>'+p.rank+'</td><td>'+e(p.team.name)+'</td><td>'+n(p.points)+'</td>'+['played','win','draw','lose'].map(k=>'<td>'+n(p.all?.[k])+'</td>').join('')+'<td>'+n(p.all?.goals?.for)+'</td><td>'+n(p.all?.goals?.against)+'</td><td>'+n(p.goalsDiff)+'</td></tr>').join(''));
   }else if(view==='quotations'||view==='admin-quotes'){
    if(view==='admin-quotes'&&!admin())throw Error(t('adminOnly'));
    const params={q:filters.q};if(filters.team)params.team=filters.team;if(filters.role)params.role=filters.role;
    const out=await api(path('/quotations',params));if(!current())return;
    loaded=sortQuotations(out.items);
    const initialValidation=loaded.find(p=>p.initial_features?.validation)?.initial_features.validation;
    const studies=out.initial_experiments;
    const comparison=out.reference_available?'<p class="game-notice">'+(comparisonMode==='initial'?(studies?'Stessi '+studies.players+' calciatori · Studio A: MAE '+n(studies.a.mae)+' (prezzi ≥15: '+n(studies.a.expensive_mae)+') · Studio B: MAE '+n(studies.b.mae)+' (prezzi ≥15: '+n(studies.b.expensive_mae)+'). Risultati congelati dei due test: le correzioni manuali restano separate.':initialValidation?'Validazione Qt.I · campione completo '+initialValidation.players+' · MAE '+n(initialValidation.mae):'Qt.I ancora da calcolare'):'Confronto quotazioni attuali · '+out.comparison.players+' confronti · MAE modello '+n(out.comparison.mae)+' · '+out.comparison.unresolved+' '+e(t('unresolved')))+'</p>':'';
    const teams=new Map(meta.teams_list.map(x=>[x.id,x.name]));
    const refKey=comparisonMode==='initial'?'reference_initial_price':'reference_price',gapKey=comparisonMode==='initial'?'initial_difference':'difference';
    const compare=out.reference_available?'<label class="connected-compare">'+e(t('compare'))+' <select id="connected-quote-compare">'+option('current',t('compareCurrent'),comparisonMode)+option('initial',t('compareInitial'),comparisonMode)+'</select></label>':'';
    const hasInitial=loaded.some(p=>p.initial_revision!=null);

    content=comparison+(hasInitial?'<p class="connected-initial-note">'+e(t('initialNotice'))+'</p>':'')+(comparisonMode==='initial'?'':'<p class="game-notice">'+e(t('draft'))+'</p>')+'<details class="game-card"><summary>'+e(t(comparisonMode==='initial'?'initialModels':'model'))+'</summary><p>'+e(t(comparisonMode==='initial'?'initialFormula':'formula'))+'</p></details>'+
     (view==='admin-quotes'?'<p>'+e(t('confirm'))+'</p><div class="game-actions">'+button(t('rebuild'),'rebuild')+button(t('rebuildInitial'),'rebuild-initial')+'</div>':'')+controls()+compare+
     (comparisonMode==='initial'&&studies?initialBenchmarkTable(loaded,view):table([t('name'),t('team'),t('role'),quoteHeader(t('initial'),'initial_price'),quoteHeader(t('price'),'price'),quoteHeader(t('generated'),'generated_price'),...(out.reference_available?[quoteHeader(t(comparisonMode==='initial'?'initialReference':'reference'),refKey),quoteHeader(t(comparisonMode==='initial'?'initialGap':'gap'),gapKey)]:[]),quoteHeader(t('minutes'),'minutes'),t('sampleFV'),t('samples'),view==='admin-quotes'?'':t('manual')],loaded.map(p=>'<tr data-quote-player="'+p.player_id+'"><td>'+e(p.name)+(p.data_status==='unresolved'?'<small> '+e(t('unresolved'))+'</small>':p.data_status==='stale'?'<small> VT90 da aggiornare</small>':'')+'</td><td>'+e(teams.get(p.team_id)||p.team_name||'')+'</td><td>'+e(p.role)+'</td><td>'+(p.initial_revision!=null?button(n(p.initial_price),'initial-info',p.player_id):'—')+(p.initial_locked?'<span title="'+e(t('locked'))+'"> &#128274;</span>':'')+'</td><td><strong>'+n(p.price)+'</strong></td><td>'+n(p.generated_price)+'</td>'+(out.reference_available?'<td>'+n(p[refKey])+'</td><td>'+n(p[gapKey])+'</td>':'')+'<td>'+n(p.minutes)+'</td><td>'+n(p.season_fv)+'<small> '+e(p.performance_basis||'FV')+'</small></td><td>'+p.samples+'</td><td>'+(view==='admin-quotes'?'<div class="connected-row-actions">'+button(t('edit'),'edit',p.player_id)+(p.initial_revision!=null?button(t('editInitial'),'edit-initial',p.player_id):'')+'</div>':p.manual?'✓':'—')+'</td></tr>').join('')));
   }
   if(!current())return;
   target.innerHTML='<div class="game-page-head"><div><p class="eyebrow">'+e(meta.name||'Premier League')+' · '+e(t('real'))+'</p><h2>'+e(title)+'</h2><p>'+e(season)+' · '+e(t('updated'))+': '+e(date(meta.updated_at))+'</p></div></div>'+notice()+'<section class="game-card">'+content+'</section>';
   target.querySelector('#connected-filters')?.addEventListener('submit',event=>{
    event.preventDefault();const f=new FormData(event.target);
    Object.assign(filters,{q:String(f.get('q')||''),role:String(f.get('role')||''),team:String(f.get('team')||''),round:String(f.get('round')||''),offset:0});
    T90Game.run(()=>render(view,target));
   });
   target.querySelector('#connected-quote-compare')?.addEventListener('change',event=>{
    comparisonMode=event.target.value;
    const keys=comparisonMode==='initial'?{reference_price:'reference_initial_price',difference:'initial_difference'}:{reference_initial_price:'reference_price',initial_difference:'difference'};
    quoteSort.key=keys[quoteSort.key]||quoteSort.key;
    T90Game.run(()=>render(view,target));
   });
   target.querySelectorAll('[data-quote-sort]').forEach(b=>b.onclick=()=>{
    const key=b.dataset.quoteSort;
    quoteSort={key,ascending:quoteSort.key===key?!quoteSort.ascending:true};
    loaded=sortQuotations(loaded);
    const table=b.closest('table'),body=table.tBodies[0];
    const rows=new Map([...body.rows].map(row=>[Number(row.dataset.quotePlayer),row]));
    loaded.forEach(row=>body.append(rows.get(row.player_id)));
    table.querySelectorAll('[data-quote-sort]').forEach(header=>{
     const active=header.dataset.quoteSort===key;
     header.closest('th').setAttribute('aria-sort',active?(quoteSort.ascending?'ascending':'descending'):'none');
     header.querySelector('span').textContent=active?(quoteSort.ascending?'↑':'↓'):'↕';
    });
   });
   target.querySelectorAll('[data-connected-action]').forEach(b=>b.onclick=()=>T90Game.run(async()=>{
    const action=b.dataset.connectedAction,id=Number(b.dataset.id);
    if(action==='initial-info'){initialInfo(loaded.find(p=>p.player_id===id));return}
    if(action==='edit-initial'){await editInitial(loaded.find(p=>p.player_id===id));return}
    if(action==='rebuild-initial'){await api(adminPath('/initial-quotations/recompute'),{method:'POST'});await render(view,target);return}
    if(action==='edit'){await edit(loaded.find(p=>p.player_id===id));return}
    if(action==='fixture'){await fixture(id);return}
    if(action==='next'||action==='previous'){filters.offset+=action==='next'?50:-50;await render(view,target);return}
    if(action==='rebuild'){await api(adminPath('/quotations/recompute'),{method:'POST'});await render(view,target);return}
    await T90Game.navigate(action);
   }));
  }catch(error){if(current())target.innerHTML='<div class="game-card" role="alert">'+e(error.message)+'</div>'}
 }
 function dialog(title,content){
  const d=document.getElementById('game-dialog');
  d.innerHTML='<div class="game-dialog-head"><h2>'+e(title)+'</h2><button data-connected-close>'+e(t('close'))+'</button></div>'+content;
  d.querySelector('[data-connected-close]').onclick=()=>d.close();if(!d.open)d.showModal();return d;
 }
 async function fixture(id){
  const out=await api(path('/fixtures/'+id));
  const p=out.fixture;
  let content='<p>'+e(date(p.fixture.date))+' · '+e(p.teams.home.name)+' – '+e(p.teams.away.name)+'</p>'+notice();
  for(const side of ['home','away']){
   const team=p.teams[side];content+='<h3>'+e(team.name)+'</h3>';
   for(const starter of [true,false]){
    const rows=out.players.filter(x=>x.team_id===team.id&&x.starter===starter);
    content+='<h4>'+e(t(starter?'starters':'bench'))+'</h4>'+table([t('name'),t('role'),t('minutes'),'VT90'],rows.map(r=>'<tr><td>'+e(r.name)+'</td><td>'+e(r.role||'—')+'</td><td>'+n(r.minutes)+'</td><td>'+vote(r)+'</td></tr>').join(''));
   }
  }
  const d=dialog(t('ratings'),content);
  d.querySelectorAll('[data-connected-action="vote"]').forEach(b=>b.onclick=()=>T90Game.run(async()=>{
   const out=await api(path('/fixtures/'+id+'/players/'+b.dataset.id+'/vote'));
   const x=out.breakdown||{};
   dialog(t('explain')+' '+n(out.vt90),'<p>'+e(t('official'))+'</p>'+table(['',''],[['Base',x.base],['Eventi',x.livello_2],['Prestazione',x.livello_3_applicato],['Fattore minuti',x.k_min],['VT90',out.vt90]].map(([k,v])=>'<tr><td>'+e(k)+'</td><td>'+n(v)+'</td></tr>').join(''))+'<details><summary>'+e(t('explain'))+'</summary><pre class="connected-breakdown">'+e(JSON.stringify(x,null,2))+'</pre></details>');
  }));
 }
 function initialInfo(row){
  const x=row.initial_features||{},f=x.features||{},m=x.market,injury=x.injury||{};
  const injuryText=injury.injured_at_cutoff?'Infortunio attivo alla data iniziale':injury.recent_long_return?'Rientro recente da uno stop lungo':injury.uncertain?'Situazione non ricostruibile con certezza':injury.coverage==='unknown'?'Dati infortuni non disponibili':'Nessun periodo attivo rilevato nello storico';
  dialog(t('initialInfo')+' · '+row.name,'<p>'+e(t('initialNotice'))+'</p>'+table(['',''],[
   [t('initial'),row.initial_price],['Modello iniziale',row.initial_generated_price],
   ['Data della simulazione',x.cutoff||'—'],['Storico',x.prior_season||'—'],
   ['Minuti nello storico',n(x.history_minutes)],['Ambito storico',x.history_scope==='full_player_year'?'Anno richiesto per ID del giocatore':'Periodi disponibili nella cache: possibili trasferimenti da completare'],[t('confidence'),({high:'Alta',medium:'Media',low:'Bassa'})[x.confidence]||'—'],
   ['Impiego previsto',(f.available_usage??f.expected_usage)==null?'—':Math.round((f.available_usage??f.expected_usage)*100)+'% · stima'],
   ['Infortuni',injuryText],['Valore economico storico',m?n(m.value_eur)+' EUR · '+m.date:'Non disponibile'],
   ['Fonte valore',m?'transfermarkt-datasets · archivio fermo a giugno 2026':'—'],
   ['Effetto valore',x.market_used?n(x.market_adjustment*100)+'%':'Neutro'],
   ['Confronto',x.prediction_kind==='out_of_fold'?'Stima ottenuta escludendo questo giocatore dal campione di addestramento':x.prediction_kind==='projection_cross_league'?'Proiezione da modello calibrato in Serie A: validazione Premier ancora da fare':'Proiezione sperimentale da verificare']
  ].map(([label,value])=>'<tr><td>'+e(label)+'</td><td>'+e(value??'—')+'</td></tr>').join(''))+
   '<p>La gerarchia è ricostruita dallo storico: non è una probabilità di titolarità archiviata ad agosto. Le date effettive di recupero successive alla simulazione non sono usate come prognosi.</p>');
 }
 async function editInitial(row){
  if(!admin())throw Error(t('adminOnly'));
  const d=dialog(t('editInitial')+' · '+row.name,'<p>'+e(t('initialNotice'))+'</p><form id="connected-initial-edit" class="game-fields"><label>'+e(t('initial'))+'<input name="price" type="number" min="1" max="60" value="'+(row.initial_price??'')+'" required></label><label>'+e(t('reason'))+'<textarea name="reason" minlength="5" maxlength="500" required></textarea></label><button type="submit">'+e(t('save'))+'</button><button type="button" id="connected-initial-restore">'+e(t('restore'))+'</button></form><p id="connected-initial-error" role="alert"></p>'+button(t('history'),'initial-history')+'<div id="connected-initial-history"></div>');
  async function save(restore){
   const f=new FormData(d.querySelector('form'));
   try{
    await api(adminPath('/initial-quotations/'+row.player_id),{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({price:restore?null:Number(f.get('price')),revision:row.initial_revision,reason:String(f.get('reason')||'')})});
    d.close();await render('admin-quotes',host);
   }catch(error){d.querySelector('#connected-initial-error').textContent=error.message}
  }
  d.querySelector('form').onsubmit=event=>{event.preventDefault();T90Game.run(()=>save(false))};
  d.querySelector('#connected-initial-restore').onclick=()=>T90Game.run(()=>save(true));
  d.querySelector('[data-connected-action="initial-history"]').onclick=()=>T90Game.run(async()=>{
   const out=await api(adminPath('/initial-quotations/'+row.player_id+'/history'));
   d.querySelector('#connected-initial-history').innerHTML=out.items.length?table([t('time'),t('price'),t('reason')],out.items.map(x=>'<tr><td>'+e(date(x.created_at))+'</td><td>'+n(x.previous_price)+' → '+n(x.new_price)+'</td><td>'+e(x.reason)+'</td></tr>').join('')):'<p>'+e(t('noHistory'))+'</p>';
  });
 }
 async function edit(row){
  if(!admin())throw Error(t('adminOnly'));
  const d=dialog(t('edit')+' · '+row.name,'<p>'+e(t('current'))+': '+n(row.price)+' · '+e(t('generated'))+': '+n(row.generated_price)+'</p><form id="connected-quote-edit" class="game-fields"><label>'+e(t('price'))+'<input name="price" type="number" min="1" max="60" value="'+(row.price??'')+'" required></label><label>'+e(t('reason'))+'<textarea name="reason" minlength="5" maxlength="500" required></textarea></label><button type="submit">'+e(t('save'))+'</button><button type="button" id="connected-restore">'+e(t('restore'))+'</button></form><p id="connected-edit-error" role="alert"></p>'+button(t('history'),'history')+'<div id="connected-history"></div>');
  async function save(restore){
   const f=new FormData(d.querySelector('form')),reason=String(f.get('reason')||'');
   try{
    await api(adminPath('/quotations/'+row.player_id),{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({price:restore?null:Number(f.get('price')),revision:row.revision,reason})});
    d.close();await render('admin-quotes',host);
   }catch(error){d.querySelector('#connected-edit-error').textContent=error.message}
  }
  d.querySelector('form').onsubmit=event=>{event.preventDefault();T90Game.run(()=>save(false))};
  d.querySelector('#connected-restore').onclick=()=>T90Game.run(()=>save(true));
  d.querySelector('[data-connected-action="history"]').onclick=()=>T90Game.run(async()=>{
   const out=await api(adminPath('/quotations/'+row.player_id+'/history'));
   d.querySelector('#connected-history').innerHTML=out.items.length?table([t('time'),t('price'),t('reason')],out.items.map(x=>'<tr><td>'+e(date(x.created_at))+'</td><td>'+x.previous_price+' → '+x.new_price+'</td><td>'+e(x.reason)+'</td></tr>').join('')):'<p>'+e(t('noHistory'))+'</p>';
  });
 }
 window.T90Connected={render,label:t,reset:()=>{sequence++;quoteSort={key:'price',ascending:false};comparisonMode='current';filters={q:'',role:'',team:'',round:'',offset:0}}};
})();
