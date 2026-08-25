const formNav=document.createElement("button");
formNav.className="nav";formNav.dataset.view="player-form";formNav.textContent="Forma calciatori";
document.querySelector('button[data-view="analysis"]').after(formNav);
const formSection=document.createElement("section");
formSection.id="player-form";formSection.className="view";
formSection.innerHTML=
'<article class="panel form-intro"><div><p class="eyebrow">SOFASCORE · SOLO CLUB</p><h2>Stato di forma e andamento</h2><p>Forma confronta i calciatori dello stesso ruolo. Chi sale e Chi scende confrontano le ultime N partite con le N immediatamente precedenti. Sono richieste N gare giocate per Forma e 2 × N per l’andamento.</p></div><label>Finestra<select id="form-window"><option value="3">Ultime 3</option><option value="5" selected>Ultime 5</option><option value="8">Ultime 8</option><option value="10">Ultime 10</option><option value="15">Ultime 15</option><option value="30">Ultime 30</option></select></label></article>'+
'<div class="tabs trend-tabs"><button class="trend-tab active" data-trend="">Più in forma</button><button class="trend-tab" data-trend="rising">Chi sale</button><button class="trend-tab" data-trend="falling">Chi scende</button></div>'+
'<div class="tabs form-tabs"><button class="form-tab active" data-role="">Tutti</button><button class="form-tab" data-role="goalkeeper">Portieri</button><button class="form-tab" data-role="defender">Difensori</button><button class="form-tab" data-role="midfielder">Centrocampisti</button><button class="form-tab" data-role="forward">Attaccanti</button></div>'+
'<article class="panel form-method"><p class="eyebrow">PESI DEL MODELLO</p><div id="form-weights" class="weight-grid"></div></article>'+
'<article class="panel table-scroll"><div id="player-form-table" class="analysis-empty">Apri la pagina per calcolare la forma.</div></article>';
document.querySelector("#tools").before(formSection);
let activeFormRole="",activeFormTrend="";
const formWeights={
goalkeeper:[["Voto medio",35],["Titolare",10],["Parate / 90",40],["Minuti per gara",15]],
defender:[["Voto medio",25],["Titolare",10],["Contrasti / 90",20],["Intercetti / 90",20],["Duelli vinti / 90",15],["Gol + assist / 90",10]],
midfielder:[["Voto medio",25],["Titolare",10],["Passaggi chiave / 90",20],["Precisione passaggi",15],["Azioni difensive / 90",10],["Assist / 90",10],["Gol / 90",10]],
forward:[["Voto medio",25],["Titolare",10],["Gol / 90",25],["Assist / 90",15],["Tiri in porta / 90",15],["Passaggi chiave / 90",10]]};
const allWeightLabels=[["Portieri","Voto, titolarità, parate e continuità"],["Difensori","Voto, titolarità, contrasti, intercetti e duelli"],["Centrocampisti","Voto, titolarità, creazione e fase difensiva"],["Attaccanti","Voto, titolarità, gol, assist e pericolosità"]];
function formScore(value){const safe=Math.max(0,Math.min(100,Number(value||0)));return '<div class="form-score"><strong>'+safe.toFixed(1)+'</strong><span><i style="width:'+safe+'%"></i></span></div>'}
function trendScore(value){const n=Number(value||0),positive=n>0;return '<strong class="trend-value '+(positive?"up":"down")+'">'+(positive?"+":"")+n.toFixed(1)+'</strong>'}
function renderFormWeights(role){const rows=role?formWeights[role]:allWeightLabels;$("#form-weights").innerHTML=rows.map(item=>'<span><strong>'+esc(role?item[1]+"%":item[0])+'</strong>'+esc(role?item[0]:item[1])+'</span>').join("")}
async function loadPlayerForm(){
$("#player-form-table").innerHTML='<div class="analysis-empty">Calcolo in corso…</div>';renderFormWeights(activeFormRole);
try{const params=new URLSearchParams({season:state.season,window:$("#form-window").value});if(activeFormRole)params.set("role",activeFormRole);if(activeFormTrend)params.set("trend",activeFormTrend);
const rows=await api("/api/player-form?"+params);
const comparison=activeFormTrend?[["Variazione","trend_delta",trendScore],["Forma precedente","previous_score",formScore],["Voto precedente","previous_rating"],["Tit. precedente","previous_starter_percentage",v=>v+"%"]]:[];
const columns=[["#","rank",(v,row)=>String(rows.indexOf(row)+1)],...comparison,["Forma attuale","form_score",formScore],["Giocatore","player",(v,row)=>'<a class="player-link" data-player-id="'+row.player_id+'">'+esc(v)+'</a>'],["Squadra","team"],["Ruolo","role_label"],["PG","matches"],["Tit.","starts"],["Titolarità","starter_percentage",v=>v+"%"],["Minuti","minutes"],["Voto","average_rating"],["Gol","goals"],["Rigori","penalty_goals"],["Assist","assists"],["Gol/90","goals_per90"],["Assist/90","assists_per90"],["Parate/90","saves_per90"],["Contrasti/90","tackles_per90"],["Intercetti/90","interceptions_per90"],["Duelli/90","duels_per90"],["Chiave/90","key_passes_per90"],["In porta/90","shots_on_target_per90"],["Precisione","pass_accuracy",v=>v==null?"-":v+"%"]];
$("#player-form-table").innerHTML=table(rows,columns);bindPlayerLinks()}catch(error){$("#player-form-table").innerHTML='<div class="analysis-empty">'+esc(error.message)+'</div>'}}
document.querySelectorAll(".form-tab").forEach(button=>button.onclick=()=>{activeFormRole=button.dataset.role;document.querySelectorAll(".form-tab").forEach(item=>item.classList.toggle("active",item===button));loadPlayerForm()});
document.querySelectorAll(".trend-tab").forEach(button=>button.onclick=()=>{activeFormTrend=button.dataset.trend;document.querySelectorAll(".trend-tab").forEach(item=>item.classList.toggle("active",item===button));loadPlayerForm()});
$("#form-window").onchange=loadPlayerForm;
const originalShowViewForForm=showView;showView=function(id){originalShowViewForForm(id);if(id==="player-form"){$("#page-title").textContent="Forma calciatori";loadPlayerForm()}};
formNav.onclick=()=>showView("player-form");
const statisticsWithLeagueSofa=loadStatistics;
loadStatistics=async function(){
if(state.statsTab!=="sofa-aggregate"||$("#stats-team").value!=="__all__")return statisticsWithLeagueSofa();
configureStatisticsSort(state.statsTab);$("#statistics-table").innerHTML='<div class="analysis-empty">Aggregazione di tutta la Serie A…</div>';
try{const params=new URLSearchParams({season:state.season});if($("#stats-player").value)params.set("player_name",$("#stats-player").value);let rows=await api("/api/leagues/serie-a/sofascore/aggregate?"+params);const position=$("#stats-position").value;if(position)rows=rows.filter(row=>matchPositionGroup(row.position)===position);const key=$("#stats-sort").value,direction=$("#stats-order").value==="asc"?1:-1;rows.sort((a,b)=>((a[key]??-Infinity)-(b[key]??-Infinity))*direction);
$("#statistics-table").innerHTML=table(rows,[["Giocatore","player",playerCell],["Squadra","team"],["Ruolo","position"],["PG","appearances"],["Minuti","minutes"],["Gol","goals"],["Rigori","penalty_goals"],["Assist","assists"],["Voto medio","rating"],["Partite con voto","rating_sample_size"],["Precisione","pass_accuracy",v=>v==null?"-":v+"%"],["Chiave","key_passes"],["Tiri","shots"],["In porta","shots_on_target"],["Contrasti","tackles"],["Intercetti","interceptions"],["Duelli","duels_won"],["Parate","saves"]]);bindPlayerLinks()}catch(error){$("#statistics-table").innerHTML='<div class="analysis-empty">'+esc(error.message)+'</div>'}};
