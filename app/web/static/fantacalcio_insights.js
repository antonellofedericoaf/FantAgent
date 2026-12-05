/* Compact deal view, explanatory evidence and sufficiently sampled season elevens. */
(() => {
 const fmt=(v,d=1)=>v==null?'—':Number(v).toLocaleString('it-IT',{maximumFractionDigits:d,minimumFractionDigits:d});
 const signed=(v,d=1)=>v==null?'—':(v>0?'+':'')+fmt(v,d);
 const labels={probabile_aumento:'Rialzo',rischio_diminuzione:'Calo',stabile:'Stabilità'};
 let page=1,filterKey='',insightData=null,insightSeason=null,sequence=0;
 function forecastButton(row){
  return '<button class="match-link fc-open-forecast" data-fc-id="'+Number(row.external_player_id)+'">'+esc(row.player_name)+'</button>';
 }
 function bindForecast(root){
  root.querySelectorAll('[data-fc-id]').forEach(button=>button.onclick=async()=>{
   let q=fcState.quotations.find(r=>r.external_player_id===Number(button.dataset.fcId))||fcState.deals.find(r=>r.external_player_id===Number(button.dataset.fcId));
   if(!fcAllowed('forecast')){if(button.dataset.playerId)openPlayer(Number(button.dataset.playerId));return;}
   if(!q){
    await loadFantacalcio();
    q=fcState.quotations.find(r=>r.external_player_id===Number(button.dataset.fcId));
   }
   if(!q)return;
   showFantacalcioTab('forecast');$('#fc-player-search').value=fcPlayerOptionValue(q);runFantacalcioForecast();
  });
 }
 renderFantacalcioDeals=function(){
  const target=$('#fc-deals-table');if(!target)return;
  target.closest('article').classList.add('fc-deals-compact');
  const team=$('#fc-deal-team').value,search=$('#fc-deal-search').value.trim().toLocaleLowerCase('it-IT'),
        role=$('#fc-deal-role').value,input=$('#fc-deal-starter-min').value,sort=$('#fc-deal-sort').value,order=$('#fc-deal-order').value;
  const next=JSON.stringify([team,search,role,input,sort,order,state.season]);
  if(filterKey!==next){page=1;filterKey=next;}
  const minimum=input===''?null:Number(input)/100;
  const all=fcSortRows(fcState.deals.filter(r=>(!search||r.player_name.toLocaleLowerCase('it-IT').includes(search))&&
   (!team||r.team_code===team)&&(!role||r.classic_role===role)&&
   (minimum===null||(r.system_metrics?.recent_starter_rate||0)>minimum)),sort,order,fcDealValue);
  const pages=Math.max(1,Math.ceil(all.length/30));page=Math.max(1,Math.min(page,pages));
  const rows=all.slice((page-1)*30,page*30);
  const name=row=>forecastButton(row)+'<small>'+esc(row.team_code||'—')+' · '+esc(fcRole(row.classic_role))+'</small>';
  const price=row=>'<strong>'+fmt(row.classic_current,0)+'</strong><small>QI '+fmt(row.classic_initial,0)+' · '+signed(row.classic_initial==null?null:row.classic_current-row.classic_initial,0)+'</small>';
  const vote=row=>'<strong>'+fmt(row.system_metrics?.vt90,2)+'</strong><small>'+(row.system_metrics?.vt90_sample_size||0)+' voti</small>';
  const starts=row=>row.system_metrics?.starter_rate_observed===false?'—':fmt(100*(row.system_metrics?.recent_starter_rate||0),0)+'%';
  const trend=row=>'<span class="fc-trend '+esc(row.forecast)+'">'+esc(labels[row.forecast]||'—')+'</span><small>Indicatore '+fmt(row.increase_probability,0)+'% rialzo</small>';
  target.innerHTML='<div class="fc-deal-desktop">'+table(rows,[
   ['Calciatore','player_name',(_,r)=>name(r)],['QA','classic_current',(_,r)=>price(r)],
   ['VT90','system_metrics',(_,r)=>vote(r)],['FM','fantacalcio_stats',v=>fmt(v?.fantasy_average,2)],
   ['Titol.','system_metrics',(_,r)=>starts(r)],['Affare','deal_score',v=>'<strong>'+fmt(v)+'</strong>'],
   ['Scenario','forecast',(_,r)=>trend(r)]
  ])+'</div><div class="fc-deal-mobile">'+rows.map(r=>'<article><div>'+name(r)+'</div><dl>'+
   [['QA',price(r)],['VT90',vote(r)],['FM',fmt(r.fantacalcio_stats?.fantasy_average,2)],['Titol.',starts(r)],['Affare',fmt(r.deal_score)],['Scenario',trend(r)]].map(([k,v])=>'<div><dt>'+esc(k)+'</dt><dd>'+v+'</dd></div>').join('')+'</dl></article>').join('')+'</div>'+
   (!rows.length?'<p class="analysis-empty">Nessun calciatore con questi filtri.</p>':'')+
   '<div class="fc-deal-pagination"><span>'+all.length+' calciatori · pagina '+page+' di '+pages+'</span><button type="button" class="secondary" data-fc-page="-1" '+(page===1?'disabled':'')+'>Precedente</button><button type="button" class="secondary" data-fc-page="1" '+(page===pages?'disabled':'')+'>Successiva</button></div>';
  bindForecast(target);
  target.querySelectorAll('[data-fc-page]').forEach(b=>b.onclick=()=>{page+=Number(b.dataset.fcPage);renderFantacalcioDeals();});
 };
 function chart(history){
  if(history.length<2)return '<p class="hint">Servono almeno due date di quotazione per mostrare l’andamento.</p>';
  const w=700,h=180,pad=30,values=history.map(r=>r.qa),dates=history.map(r=>Date.parse(r.date+'T00:00:00Z'));
  let lo=Math.min(...values),hi=Math.max(...values);
  if(lo===hi){lo=Math.max(0,lo-1);hi+=1;}
  const span=Math.max(1,dates.at(-1)-dates[0]);
  const xy=history.map((r,i)=>[pad+(dates[i]-dates[0])*(w-2*pad)/span,h-pad-(r.qa-lo)*(h-2*pad)/Math.max(1,hi-lo)]);
  return '<svg class="fc-qa-chart" viewBox="0 0 '+w+' '+h+'" role="img" aria-label="Andamento delle quotazioni osservate"><path d="M'+xy.map(p=>p.join(',')).join(' L')+'" fill="none" stroke="currentColor" stroke-width="3"/>'+
   xy.map(([x,y],i)=>'<circle cx="'+x+'" cy="'+y+'" r="4"><title>'+esc(history[i].date)+' · QA '+fmt(history[i].qa,0)+'</title></circle>').join('')+
   '<text x="'+pad+'" y="'+(h-5)+'">'+esc(history[0].date)+'</text><text x="'+(w-pad)+'" y="'+(h-5)+'" text-anchor="end">'+esc(history.at(-1).date)+'</text>'+
   '<text x="4" y="'+pad+'">'+fmt(hi,0)+'</text><text x="4" y="'+(h-pad)+'">'+fmt(lo,0)+'</text></svg>';
 }
 function renderForecast(row){
  const target=$('#fc-forecast-result'),x=row.value_explanation;if(!x)return;
  const article=document.createElement('article');article.className='panel fc-value-evidence';
  article.innerHTML='<h3>I dati che motivano la convenienza</h3><div class="fc-evidence-kpis">'+
   [['Presenze',x.appearances],['Minuti',x.minutes],['Minuti medi',x.average_minutes],['VT90',x.vt90],['Voti VT90',x.vt90_sample_size],['Variazione dalla QI',signed(x.season_qa_change,0)]]
    .map(([k,v])=>'<div><strong>'+esc(typeof v==='number'?fmt(v,Number.isInteger(v)?0:2):v??'—')+'</strong><span>'+esc(k)+'</span></div>').join('')+'</div>'+
   '<div class="table-scroll">'+FootballPresentation.table(['Fattore','Dato osservato','Peso','Contributo al rendimento'],x.components.map(c=>[
    esc(c.label)+'<small>'+esc(c.source)+'</small>',esc(c.observed==null?'—':fmt(c.observed,c.label==='Ampiezza del campione'?0:2)),
    esc(fmt(c.weight*100,0)+'%'),esc(fmt(c.contribution,2))]))+'</div>'+
   '<p class="hint">Il rendimento viene corretto per il prezzo con un fattore '+fmt(x.price_factor,3)+': lo score affare risultante è '+fmt(x.reconstructed_deal_score)+'. VT90 è mostrato come confronto e non cambia questo punteggio.</p>'+
   '<h3>Come leggere l’evoluzione della quotazione</h3><p>Scenario del modello: <strong>'+esc(labels[row.forecast]||'Stabilità')+'</strong>, riferito al '+esc(x.horizon)+'. La quota di confronto associata al rendimento attuale è <strong>'+fmt(x.reference_qa,2)+'</strong>, rispetto alla QA '+fmt(row.classic_current,0)+' ('+signed(x.gap_to_reference,2)+'). Questo riferimento esprime il rapporto prezzo/rendimento; non è il valore previsto al prossimo aggiornamento.</p>'+
   '<ul>'+x.conditions.map(s=>'<li>'+esc(s)+'</li>').join('')+'</ul>'+
   '<p class="hint">Valutazione riferita al '+esc(fcDate(x.evidence_as_of))+' · statistiche Fantacalcio.it acquisite il '+esc(fcDate(x.statistics_as_of))+'. Gli indicatori percentuali restano euristici.</p>'+
   '<h3>Quotazioni osservate</h3>'+chart(x.quotation_history_by_day)+
   '<details><summary>Mostra le date e le quotazioni</summary>'+FootballPresentation.table(['Data','QA'],x.quotation_history_by_day.map(r=>[esc(r.date),esc(fmt(r.qa,0))]))+'</details>';
  target.append(article);
 }
 function host(){
  let root=$('#fc-elevens');
  if(!root){
   root=document.createElement('article');root.id='fc-elevens';root.className='panel';
   root.innerHTML='<div class="fc-eleven-header"><div><p class="eyebrow">RENDIMENTO CON UN CAMPIONE SUFFICIENTE</p><h3>Gli undici della stagione</h3></div><label>Confronto<select id="fc-eleven-kind"><option value="price">Resa rispetto al prezzo iniziale</option><option value="trend">Andamento dei voti nel tempo</option><option value="absolute">Migliori e peggiori assoluti per VT90</option></select></label></div><p id="fc-eleven-explanation" class="hint"></p><div id="fc-eleven-content"></div>';
   document.querySelector('[data-fc-panel="elevens"]').append(root);
   root.querySelector('select').value='absolute';
   root.querySelector('select').onchange=load;
  }
  return root;
 }
 function lineup(line,title,kind){
  if(line.status!=='ready')return '<section class="fc-eleven-team"><h4>'+esc(title)+'</h4><p>Campione insufficiente per un 3-4-3 completo, rispettando ruoli e minuti.</p></section>';
  const metric=r=>kind==='price'?signed(r.price_gap,1)+' p.p.':kind==='trend'?signed(r.trend,2)+' VT90':fmt(r.vt90_mean,2)+' VT90';
  return '<section class="fc-eleven-team"><h4>'+esc(title)+' <small>'+esc(line.formation)+'</small></h4><div class="fc-eleven-pitch">'+
   ['a','c','d','p'].map(role=>'<div class="fc-eleven-line">'+line.players.filter(r=>r.role===role).map(r=>
    '<div class="fc-eleven-player"><span class="fc-eleven-role">'+esc(fcRole(r.role))+'</span>'+
    (r.external_player_id?'<button class="match-link" data-player-id="'+Number(r.player_id)+'" data-fc-id="'+Number(r.external_player_id)+'">'+esc(r.name)+'</button>':'<strong>'+esc(r.name)+'</strong>')+
    '<small>'+esc(r.team||'—')+'</small><b>'+esc(metric(r))+'</b><small>'+r.rated_matches+' voti · '+r.minutes+' min</small></div>').join('')+'</div>').join('')+
   '</div><details><summary>Dati dei giocatori selezionati</summary><div class="table-scroll">'+FootballPresentation.table(
    ['Calciatore','VT90','Presenze / voti','Minuti / media',...(kind==='price'?['QI','QA','Scarto nel ruolo']:kind==='trend'?['Ultime 3','Precedenti','Variazione']:[])],
    line.players.map(r=>[esc(r.name),esc(fmt(r.vt90_mean,2)),esc(r.appearances+' / '+r.rated_matches),esc(r.minutes+' / '+fmt(r.average_minutes,1)),
     ...(kind==='price'?[esc(fmt(r.initial_qa,0)),esc(fmt(r.current_qa,0)),esc(signed(r.price_gap,1))]:kind==='trend'?[esc(fmt(r.recent_vt90,2)),esc(fmt(r.previous_vt90,2)),esc(signed(r.trend,2))]:[])]))+'</div></details></section>';
 }
 function renderElevens(){
  const root=host();if(!insightData||insightSeason!==state.season)return;
  const kind=$('#fc-eleven-kind').value,c=insightData.criteria;
  $('#fc-eleven-explanation').textContent=insightData.definitions[kind]+' Modulo 3-4-3. Almeno '+c.minimum_vt90_matches+' presenze con VT90, '+c.minimum_minutes+' minuti complessivi e '+c.minimum_average_minutes+' minuti medi. Per il confronto temporale, almeno '+c.minimum_minutes_each_window+' minuti in ciascuna finestra. '+insightData.eligible_count+' giocatori idonei.'+(insightData.preview_limited?' La tua anteprima include solo i calciatori disponibili nel piano.':'');
  $('#fc-eleven-content').className='fc-elevens-grid';
  $('#fc-eleven-content').innerHTML=kind==='absolute'?lineup(insightData.absolute.best,'Miglior undici stagionale','absolute')+
   lineup(insightData.absolute.worst,'Peggior undici stagionale','absolute'):
   lineup(insightData[kind].best,kind==='price'?'Sopra la fascia di prezzo iniziale':'In miglioramento',kind)+
   lineup(insightData[kind].worst,kind==='price'?'Sotto la fascia di prezzo iniziale':'In flessione',kind);
  bindForecast(root);
 }
 async function load(){
  const root=host(),season=state.season,token=++sequence,select=$('#fc-eleven-kind');
  for(const option of select.options){
   const key=option.value==='absolute'?'fantacalcio-elevens':'fantacalcio-elevens-'+option.value;
   option.hidden=option.disabled=state.user?.role!=='admin'&&!state.access?.allowed_pages?.includes(key);
  }
  if(select.selectedOptions[0]?.disabled)select.value=[...select.options].find(o=>!o.disabled)?.value||'absolute';
  const kind=select.value;
  select.closest('label').hidden=[...select.options].filter(o=>!o.disabled).length===1;
  window.trackPageview?.(kind==='absolute'?'fantacalcio-elevens':'fantacalcio-elevens-'+kind);
  $('#fc-eleven-content').innerHTML='<p class="analysis-empty">Analisi delle presenze e del rendimento…</p>';
  try{
   const data=await api('/api/fantacalcio/insights?'+new URLSearchParams({season,kind}));
   if(token!==sequence||season!==state.season)return;
   insightData=data;insightSeason=season;renderElevens();
  }catch(error){if(token===sequence)$('#fc-eleven-content').innerHTML='<p class="hint">'+esc(error.message)+'</p>';}
 }
 window.FantacalcioInsights={load,renderForecast};
 document.addEventListener('change',e=>{if(e.target.matches('#season')){insightSeason=null;sequence++;}});
})();
