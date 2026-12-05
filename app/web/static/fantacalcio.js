const fantacalcioNav=document.createElement("button");
fantacalcioNav.className="nav";
fantacalcioNav.dataset.view="fantacalcio";
fantacalcioNav.textContent="Tattica Listone";
document.querySelector(".sidebar nav").insertBefore(fantacalcioNav,document.querySelector('[data-view="transfers"]'));
fantacalcioNav.onclick=()=>showView("fantacalcio");

const fcState={quotations:[],statistics:[],deals:[],loaded:false};
const fcNum=value=>value===null||value===undefined?"-":String(value);
const fcDate=value=>value?new Date(value).toLocaleString("it-IT"):"Mai";
const fcForecastLabel=value=>({
  probabile_aumento:"Probabile aumento",
  rischio_diminuzione:"Rischio diminuzione",
  stabile:"Probabile stabilità",
}[value]||value||"-");
const fcRole=value=>({p:"P",d:"D",c:"C",a:"A"}[value]||String(value||"-").toUpperCase());
const fcSortRows=(rows,key,order,valueGetter)=>{
  const direction=order==="desc"?-1:1;
  return rows.slice().sort((left,right)=>{
    const leftValue=valueGetter?valueGetter(left,key):left[key];
    const rightValue=valueGetter?valueGetter(right,key):right[key];
    if(leftValue===null||leftValue===undefined)return 1;
    if(rightValue===null||rightValue===undefined)return -1;
    if(typeof leftValue==="number"||typeof rightValue==="number"){
      return ((Number(leftValue)||0)-(Number(rightValue)||0))*direction;
    }
    return String(leftValue).localeCompare(String(rightValue),"it",{numeric:true})*direction;
  });
};
const fcPopulateSelect=(id,values,labelFormatter=value=>value)=>{
  const select=$(id);
  const current=select.value;
  const unique=[...new Set(values.filter(Boolean))].sort((a,b)=>String(a).localeCompare(String(b),"it"));
  select.innerHTML='<option value="">Tutti</option>'+unique.map(value=>'<option value="'+esc(value)+'">'+esc(labelFormatter(value))+"</option>").join("");
  if(unique.includes(current))select.value=current;
};
const fcDealValue=(row,key)=>({
  recent_starter_rate:row.system_metrics?.recent_starter_rate,
  average_rating:row.system_metrics?.average_rating,
  vt90:row.system_metrics?.vt90,
  fantasy_average:row.fantacalcio_stats?.fantasy_average,
  forecast:{rischio_diminuzione:0,stabile:1,probabile_aumento:2}[row.forecast],
}[key]??row[key]);

const fcPageKey=id=>({quotations:'fantacalcio-quotations',statistics:'fantacalcio-statistics',deals:'fantacalcio-deals',elevens:'fantacalcio-elevens',forecast:'fantacalcio-forecast',squad:'fantacalcio-squad',evaluate:'fantacalcio-squad','squad-builder':'fantacalcio-squad','squad-review':'fantacalcio-squad'}[id]);
const fcAllowed=id=>state.user?.role==='admin'||(id==='elevens'?['fantacalcio-elevens','fantacalcio-elevens-price','fantacalcio-elevens-trend'].some(key=>state.access?.allowed_pages?.includes(key)):state.access?.allowed_pages?.includes(fcPageKey(id)));
function showFantacalcioTab(id){
  if(!fcAllowed(id)){
    const first=[...document.querySelectorAll('[data-fc-tab]')].find(b=>fcAllowed(b.dataset.fcTab));
    if(!first)return;
    id=first.dataset.fcTab;
  }
  if(id!=='elevens')window.trackPageview?.(fcPageKey(id));
  document.querySelectorAll("[data-fc-tab]").forEach(button=>button.classList.toggle("active",button.dataset.fcTab===id));
  document.querySelectorAll("[data-fc-panel]").forEach(panel=>panel.classList.toggle("active",panel.dataset.fcPanel===id));
  if(id==="deals"&&!fcState.deals.length)loadFantacalcioDeals();
  if(id==="elevens"&&window.FantacalcioInsights)window.FantacalcioInsights.load();
}

function renderFantacalcioStatus(quotationRun,statRun){
  $("#fc-import-status").hidden=!fcAllowed("quotations")&&!fcAllowed("statistics");
  $("#fc-import-status").innerHTML=
    '<span><strong>Quotazioni</strong>'+fcDate(quotationRun?.captured_at)+'</span>'+
    '<span><strong>Statistiche</strong>'+fcDate(statRun?.captured_at)+'</span>';
}

function renderFantacalcioQuotations(){
  const search=$("#fc-quotation-search").value.trim().toLowerCase();
  const team=$("#fc-quotation-team").value;
  const role=$("#fc-quotation-role").value;
  const sort=$("#fc-quotation-sort").value;
  const order=$("#fc-quotation-order").value;
  const filtered=fcState.quotations.filter(row=>
    (!search||row.player_name.toLowerCase().includes(search))&&
    (!team||row.team_code===team)&&
    (!role||row.classic_role===role)
  );
  const rows=fcSortRows(filtered,sort,order);
  $("#fc-quotations-table").innerHTML=table(rows,[
    ["Calciatore","player_name",(v,r)=>r.player_id?`<a class="player-link" data-player-id="${Number(r.player_id)}">${esc(v)}</a>`:esc(v)],
    ["Squadra","team_code"],
    ["Ruolo C.","classic_role",fcRole],
    ["Ruoli Mantra","mantra_roles",value=>(value||[]).map(role=>esc(String(role).toUpperCase())).join(", ")||"-"],
    ["QI Classic","classic_initial",fcNum],
    ["QA Classic","classic_current",value=>'<strong>'+fcNum(value)+'</strong>'],
    ["FVM Classic","classic_fvm",fcNum],
    ["QI Mantra","mantra_initial",fcNum],
    ["QA Mantra","mantra_current",fcNum],
    ["FVM Mantra","mantra_fvm",fcNum],
    ["Collegato","player_id",value=>value?'<span class="badge ready">Sì</span>':'<span class="badge waiting">No</span>'],
  ]);
  bindPlayerLinks();
}

function renderFantacalcioStatistics(){
  const search=$("#fc-stat-search").value.trim().toLowerCase();
  const team=$("#fc-stat-team").value;
  const role=$("#fc-stat-role").value;
  const sort=$("#fc-stat-sort").value;
  const order=$("#fc-stat-order").value;
  const filtered=fcState.statistics.filter(row=>
    (!search||row.player_name.toLowerCase().includes(search))&&
    (!team||row.team_code===team)&&
    (!role||row.classic_role===role)
  );
  const rows=fcSortRows(filtered,sort,order);
  $("#fc-statistics-table").innerHTML=table(rows,[
    ["Calciatore","player_name",(v,r)=>r.player_id?`<a class="player-link" data-player-id="${Number(r.player_id)}">${esc(v)}</a>`:esc(v)],["Squadra","team_code"],
    ["Ruolo","classic_role",fcRole],["PV","appearances",fcNum],
    ["MV","average_rating",fcNum],["VT90","vt90",fcNum],["Fantamedia","fantasy_average",fcNum],
    ["Gol","goals",fcNum],["Gol subiti","goals_conceded",fcNum],
    ["Rigori segnati","penalties_scored",fcNum],
    ["Rigori tirati","penalties_taken",fcNum],
    ["Rigori parati","penalties_saved",fcNum],
    ["Assist","assists",fcNum],["Amm.","yellow_cards",fcNum],
    ["Esp.","red_cards",fcNum],
  ]);
  bindPlayerLinks();
}

function renderFantacalcioDeals(){
  const target=$("#fc-deals-table");
  const team=$("#fc-deal-team").value;
  const search=$("#fc-deal-search").value.trim().toLowerCase();
  const role=$("#fc-deal-role").value;
  const starterInput=$("#fc-deal-starter-min").value;
  const starterMinimum=starterInput===""?null:Number(starterInput)/100;
  const sort=$("#fc-deal-sort").value;
  const order=$("#fc-deal-order").value;
  const filtered=fcState.deals.filter(row=>
    (!search||row.player_name.toLowerCase().includes(search))&&
    (starterMinimum===null||(row.system_metrics?.recent_starter_rate||0)>starterMinimum)&&
    (!team||row.team_code===team)&&
    (!role||row.classic_role===role)
  );
  const rows=fcSortRows(filtered,sort,order,fcDealValue);
  target.innerHTML=table(rows,[
    ["Calciatore","player_name",(value,row)=>'<button class="match-link fc-open-forecast" data-fc-id="'+row.external_player_id+'">'+esc(value)+"</button>"],
    ["Squadra","team_code"],["Ruolo","classic_role",fcRole],
    ["QA","classic_current",value=>'<strong>'+fcNum(value)+'</strong>'],
    ["Titolarità recente","system_metrics",value=>Math.round((value?.recent_starter_rate||0)*100)+"%"],
    ["Voto medio","system_metrics",value=>fcNum(value?.average_rating)],["VT90","system_metrics",value=>fcNum(value?.vt90)],
    ["Fantamedia","fantacalcio_stats",value=>fcNum(value?.fantasy_average)],
    ["Score affare","deal_score",value=>'<strong>'+fcNum(value)+'</strong>'],
    ["Previsione","forecast",value=>'<span class="fc-trend '+value+'">'+fcForecastLabel(value)+"</span>"],
    ["Indicatore rialzo","increase_probability",value=>fcNum(value)+"%"],
    ["Copertura dati","confidence",value=>fcNum(value)+"%"],
    ["Indicazione","recommendation"],
  ]);
  document.querySelectorAll(".fc-open-forecast").forEach(button=>button.onclick=()=>{
    showFantacalcioTab("forecast");
    const quote=fcState.quotations.find(row=>row.external_player_id===Number(button.dataset.fcId));
    if(quote){
      $("#fc-player-search").value=fcPlayerOptionValue(quote);
      runFantacalcioForecast();
    }
  });
}

async function loadFantacalcioDeals(){
  const target=$("#fc-deals-table");
  target.innerHTML='<div class="analysis-empty">Calcolo rapporto prezzo/rendimento…</div>';
  try{
    const result=await api("/api/fantacalcio/deals?season="+encodeURIComponent(state.season)+"&limit=1000");
    fcState.deals=result.rows||[];
    fcPopulateSelect("#fc-deal-team",fcState.deals.map(row=>row.team_code));
    fcPopulateSelect("#fc-deal-role",fcState.deals.map(row=>row.classic_role),fcRole);
    renderFantacalcioDeals();
  }catch(error){target.innerHTML='<div class="analysis-empty">'+esc(error.message)+"</div>"}
}

const fcPlayerOptionValue=row=>row.player_name+" · "+(row.team_code||"-");
function renderFantacalcioPlayerOptions(){
  $("#fc-player-options").innerHTML=fcState.quotations
    .slice()
    .sort((a,b)=>a.player_name.localeCompare(b.player_name,"it"))
    .map(row=>'<option value="'+esc(fcPlayerOptionValue(row))+'"></option>')
    .join("");
}

async function runFantacalcioForecast(){
  const input=$("#fc-player-search").value.trim().toLowerCase();
  const quote=[...fcState.quotations,...fcState.deals].find(row=>
    fcPlayerOptionValue(row).toLowerCase()===input||
    row.player_name.toLowerCase()===input
  );
  if(!quote){toast("Seleziona un calciatore dall’elenco");return}
  const target=$("#fc-forecast-result"),request=fcState.forecastRequest=(fcState.forecastRequest||0)+1,season=state.season;
  target.innerHTML='<article class="panel analysis-empty">Analisi in corso…</article>';
  try{
    const row=await api("/api/fantacalcio/forecast/"+quote.external_player_id+"?season="+encodeURIComponent(season));
    if(request!==fcState.forecastRequest||season!==state.season||input!==$("#fc-player-search").value.trim().toLowerCase())return;
    const metrics=row.system_metrics||{};
    const stats=row.fantacalcio_stats||{};
    target.innerHTML=
      '<article class="panel fc-forecast-card"><div class="fc-forecast-title"><div><p class="eyebrow">'+esc(row.team_code||"SERIE A")+'</p><h2>'+esc(row.player_name)+'</h2><p>QA '+fcNum(row.classic_current)+' · score affare '+fcNum(row.deal_score)+'</p></div><span class="fc-forecast-badge '+row.forecast+'">'+fcForecastLabel(row.forecast)+'</span></div>'+
      '<div class="fc-forecast-kpis"><span><strong>'+fcNum(row.increase_probability)+'%</strong>Indicatore rialzo</span><span><strong>'+fcNum(row.decrease_probability)+'%</strong>Indicatore calo</span><span><strong>'+fcNum(row.confidence)+'%</strong>Copertura dati</span><span><strong>'+Math.round((metrics.recent_starter_rate||0)*100)+'%</strong>Titolarità recente</span><span><strong>'+fcNum(stats.average_rating??metrics.average_rating)+'</strong>Voto usato nel punteggio</span><span><strong>'+fcNum(stats.fantasy_average)+'</strong>Fantamedia</span></div>'+
      '<div class="profile-kpis"><div><strong>'+fcNum(metrics.vt90)+'</strong><span>VT90</span></div></div>'+
      '<p class="fc-recommendation">'+esc(row.recommendation)+'</p><ul>'+row.reasons.map(reason=>'<li>'+esc(reason)+'</li>').join("")+'</ul>'+
      '<p class="hint">Modello '+esc(row.model_version||"fantacalcio_value_v1.0")+'. Stima euristica non calibrata: gli indicatori percentuali sono pesi del modello, non probabilità validate. L’orizzonte è il prossimo aggiornamento distinto delle quotazioni.</p></article>';
    if(window.FantacalcioInsights)window.FantacalcioInsights.renderForecast(row);
  }catch(error){if(request===fcState.forecastRequest&&season===state.season)target.innerHTML='<article class="panel analysis-empty">'+esc(error.message)+"</article>"}
}

async function importFantacalcio(kind,button){
  const label=button.textContent;
  try{
    button.disabled=true;
    button.textContent="Importazione…";
    const result=await api("/api/fantacalcio/import/"+kind+"?season="+encodeURIComponent(state.season),{method:"POST"});
    toast(result.row_count+" calciatori importati, "+result.matched_count+" collegati");
    fcState.loaded=false;
    fcState.deals=[];
    fcPopulateSelect("#fc-quotation-team",fcState.quotations.map(row=>row.team_code));
    fcPopulateSelect("#fc-quotation-role",fcState.quotations.map(row=>row.classic_role),fcRole);
    fcPopulateSelect("#fc-stat-team",fcState.statistics.map(row=>row.team_code));
    fcPopulateSelect("#fc-stat-role",fcState.statistics.map(row=>row.classic_role),fcRole);
    await loadFantacalcio();
  }catch(error){toast(error.message)}
  finally{button.disabled=false;button.textContent=label}
}

async function loadFantacalcio(){
  const quoteTarget=$("#fc-quotations-table");
  const statTarget=$("#fc-statistics-table");
  quoteTarget.innerHTML='<div class="analysis-empty">Caricamento quotazioni…</div>';
  statTarget.innerHTML='<div class="analysis-empty">Caricamento statistiche…</div>';
  try{
    const [quotations,statistics]=await Promise.all([
      fcAllowed("quotations") ? api("/api/fantacalcio/quotations?season="+encodeURIComponent(state.season)) : fcAllowed("forecast") ? api("/api/fantacalcio/forecast-options?season="+encodeURIComponent(state.season)) : Promise.resolve({rows:[]}),
      fcAllowed("statistics") ? api("/api/fantacalcio/statistics?season="+encodeURIComponent(state.season)) : Promise.resolve({rows:[]}),
    ]);
    fcState.quotations=quotations.rows||[];
    fcState.statistics=statistics.rows||[];
    fcPopulateSelect("#fc-quotation-team",fcState.quotations.map(row=>row.team_code));
    fcPopulateSelect("#fc-quotation-role",fcState.quotations.map(row=>row.classic_role),fcRole);
    fcPopulateSelect("#fc-stat-team",fcState.statistics.map(row=>row.team_code));
    fcPopulateSelect("#fc-stat-role",fcState.statistics.map(row=>row.classic_role),fcRole);
    fcState.loaded=true;
    renderFantacalcioStatus(quotations.run,statistics.run);
    renderFantacalcioQuotations();
    renderFantacalcioStatistics();
    renderFantacalcioPlayerOptions();
  }catch(error){
    quoteTarget.innerHTML='<div class="analysis-empty">'+esc(error.message)+"</div>";
    statTarget.innerHTML='<div class="analysis-empty">'+esc(error.message)+"</div>";
  }
}

document.querySelectorAll("[data-fc-tab]").forEach(button=>button.onclick=()=>showFantacalcioTab(button.dataset.fcTab));
$("#fc-quotation-search").oninput=renderFantacalcioQuotations;
$("#fc-quotation-team").onchange=renderFantacalcioQuotations;
$("#fc-quotation-role").onchange=renderFantacalcioQuotations;
$("#fc-quotation-sort").onchange=renderFantacalcioQuotations;
$("#fc-quotation-order").onchange=renderFantacalcioQuotations;
$("#fc-stat-search").oninput=renderFantacalcioStatistics;
$("#fc-stat-team").onchange=renderFantacalcioStatistics;
$("#fc-stat-role").onchange=renderFantacalcioStatistics;
$("#fc-stat-sort").onchange=renderFantacalcioStatistics;
$("#fc-stat-order").onchange=renderFantacalcioStatistics;
$("#fc-deal-team").onchange=renderFantacalcioDeals;
$("#fc-deal-role").onchange=renderFantacalcioDeals;
$("#fc-deal-sort").onchange=renderFantacalcioDeals;
$("#fc-deal-order").onchange=renderFantacalcioDeals;
$("#fc-deal-search").oninput=renderFantacalcioDeals;
$("#fc-deal-starter-min").oninput=renderFantacalcioDeals;
$("#fc-import-quotations").onclick=event=>importFantacalcio("quotations",event.currentTarget);
$("#fc-import-statistics").onclick=event=>importFantacalcio("statistics",event.currentTarget);
$("#fc-run-forecast").onclick=runFantacalcioForecast;

const baseShowViewForFantacalcio=showView;
showView=function(id){
  baseShowViewForFantacalcio(id);
  if(id==="fantacalcio"){
    document.querySelectorAll('[data-fc-tab]').forEach(b=>b.hidden=!fcAllowed(b.dataset.fcTab));
    const selected=document.querySelector('[data-fc-tab].active');
    showFantacalcioTab(selected?.dataset.fcTab||'quotations');
    $("#page-title").textContent="Tattica Listone";
    if(!fcState.loaded)loadFantacalcio();
  }
};
