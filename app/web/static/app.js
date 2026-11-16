const state={season:"2026-2027",teams:[],activeJob:null,statsTab:"summary",playerMap:{}};
const $=s=>document.querySelector(s);
const api=async(url,options={})=>{const r=await fetch(url,options);if(!r.ok)throw new Error((await r.json()).detail||r.statusText);return r.json()};
const esc=v=>String(v??"-").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const badge=s=>`<span class="badge ${esc(s)}">${esc(s)}</span>`;
const val=v=>v===null||v===undefined?"-":v;
function toast(m){const e=$("#toast");e.textContent=m;e.classList.add("show");setTimeout(()=>e.classList.remove("show"),2600)}
function table(rows,cols){if(!rows.length)return '<div class="analysis-empty">Nessun dato per i filtri selezionati.</div>';return `<table class="sortable-table"><thead><tr>${cols.map((c,i)=>`<th data-column-index="${i}"><button type="button" class="table-sort-button">${esc(c[0])}<span></span></button></th>`).join("")}</tr></thead><tbody>${rows.map(r=>`<tr>${cols.map(c=>{const v=r[c[1]],sv=c[3]?c[3](v,r):v;return `<td data-sort-value="${esc(sv==null?"":String(sv))}">${c[2]?c[2](v,r):esc(v)}</td>`}).join("")}</tr>`).join("")}</tbody></table>`}
document.addEventListener("click",event=>{
  const button=event.target.closest(".table-sort-button");
  if(!button)return;
  const header=button.closest("th"),tableElement=button.closest("table");
  const index=Number(header.dataset.columnIndex);
  const previous=Number(tableElement.dataset.sortIndex);
  const direction=previous===index&&tableElement.dataset.sortDirection==="desc"?"asc":"desc";
  tableElement.dataset.sortIndex=String(index);
  tableElement.dataset.sortDirection=direction;
  tableElement.querySelectorAll("th").forEach(item=>{
    item.classList.remove("sorted");
    const arrow=item.querySelector(".table-sort-button span");
    if(arrow)arrow.textContent="";
  });
  header.classList.add("sorted");
  button.querySelector("span").textContent=direction==="desc"?" ↓":" ↑";
  const body=tableElement.tBodies[0];
  [...body.rows].sort((left,right)=>{
    const a=left.cells[index].dataset.sortValue||"";
    const b=right.cells[index].dataset.sortValue||"";
    if(a===""||b==="")return a===b?0:(a===""?1:-1);
    const na=Number(a),nb=Number(b);
    const result=!Number.isNaN(na)&&!Number.isNaN(nb)
      ?na-nb:a.localeCompare(b,"it",{numeric:true,sensitivity:"base"});
    return direction==="desc"?-result:result;
  }).forEach(row=>body.appendChild(row));
});
function importProgress(v,r){const current=r.current_team?` · ${esc(r.current_team)}`:"";const processes=r.active_processes>1?` · ${r.active_processes} processi`:"";return `<div class="progress-label"><strong>${v}%</strong><span>${r.processed}/${r.expected_teams}${current}${processes}</span></div><div class="progress-track"><span style="width:${Math.max(0,Math.min(100,v))}%"></span></div>`}
async function loadOverview(){const d=await api(`/api/overview?season=${state.season}`);$("#last-update").textContent=`Aggiornato ${new Date(d.generated_at).toLocaleTimeString("it-IT")}`;const labels={teams:"Squadre",active_players:"Giocatori attivi",matches:"Partite",advanced_stats:"Stats avanzate",active_injuries:"Infortuni attivi"};$("#metrics").innerHTML=Object.entries(d.counts).map(([k,v])=>`<div class="metric"><strong>${v}</strong><span>${labels[k]}</span></div>`).join("");$("#workflow").innerHTML=d.workflow.map((w,i)=>`<div class="workflow-item"><span class="workflow-index">${i+1}</span><div><strong>${esc(w.label)}</strong><small>${esc(w.description)}</small></div>${badge(w.status)}</div>`).join("");$("#imports-table").innerHTML=table(d.imports,[["Fonte","source"],["Campionato","league"],["Stagione","season"],["Stato","status",v=>badge(v)],["Avanzamento","progress",importProgress],["Complete","completed"],["Parziali","partial"],["Aggiornato","updated_at"]])}
async function loadTeams(){state.teams=await api(`/api/teams?season=${state.season}`);const opts=state.teams.map(t=>`<option>${esc(t.name)}</option>`).join("");$("#analysis-team").innerHTML=opts;$("#stats-team").innerHTML=`<option value="__all__">Tutta Serie A</option>${opts}`;$("#import-team").innerHTML=opts;renderTeams()}
function renderTeams(){const q=$("#team-search").value.toLowerCase();const rows=state.teams.filter(t=>t.name.toLowerCase().includes(q));$("#team-count").textContent=`${rows.length} squadre`;$("#team-grid").innerHTML=rows.map(t=>`<article class="team-card" data-team="${esc(t.name)}"><h3>${esc(t.name)}</h3><div class="team-meta"><div><strong>${t.players}</strong><span>ROSA</span></div><div><strong>${t.matches}</strong><span>PARTITE</span></div><div><strong>${t.active_injuries}</strong><span>INFORTUNI</span></div></div></article>`).join("");document.querySelectorAll(".team-card").forEach(c=>c.onclick=()=>{showView("statistics");$("#stats-team").value=c.dataset.team;loadStatistics()})}
async function loadJobs(){const rows=await api("/api/jobs");$("#jobs").innerHTML=rows.length?rows.map(j=>`<div class="job" data-job="${j.id}"><div><strong>${esc(j.kind)}</strong><small>${esc(j.started_at)} · ${Math.floor((j.runtime_seconds||0)/60)} min · ${esc(j.health||null)}</small></div><div class="job-actions">${badge(j.status)}${j.status==="running"?`<button class="stop-job" data-stop-job="${j.id}">Ferma</button>`:""}</div></div>`).join(""):"<p>Nessun processo avviato da questa sessione.</p>";document.querySelectorAll(".job").forEach(j=>j.onclick=()=>selectJob(j.dataset.job));document.querySelectorAll(".stop-job").forEach(b=>b.onclick=e=>{e.stopPropagation();cancelJob(b.dataset.stopJob)})}
function optionalNumber(id){const value=$(id).value.trim();return value===""?null:Number(value)}
function importFilters(kind){
  const body={kind,season:state.season};
  if(kind==="update-team")body.team=$("#import-team").value;
  if(kind==="update-tactical-missing")body.team=$("#analysis-team").value;
  const leagueKinds=["update-league","resume-league","retry-league"];
  const sofaKinds=["update-sofascore","refresh-sofascore"];
  if(leagueKinds.includes(kind)||sofaKinds.includes(kind))body.team_limit=optionalNumber("#import-team-limit");
  if(leagueKinds.includes(kind)){
    body.player_limit=optionalNumber("#import-player-limit");
    body.retries=optionalNumber("#import-retries");
    body.delay=optionalNumber("#import-delay");
    body.team_delay=optionalNumber("#import-team-delay");
  }
  if(sofaKinds.includes(kind)){
    body.since=$("#import-since").value||null;
    body.event_limit=optionalNumber("#import-event-limit");
  }
  return body;
}
async function startJob(kind){
  try{
    const body=importFilters(kind);
    const j=await api("/api/jobs",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
    state.activeJob=j.id;
    const labels={"update-team":"Aggiornamento "+body.team+" avviato","update-tactical-missing":"Aggiornamento ruoli mancanti di "+body.team+" avviato","refresh-sofascore":"Ricalcolo completo SofaScore avviato","update-sofascore":"Importazione novità SofaScore avviata"};
    toast(labels[kind]||"Processo avviato");
    showView("imports");
    await loadJobs();
    pollJob();
  }catch(e){toast(e.message)}
}
function resetImportFilters(){
  ["#import-team-limit","#import-player-limit","#import-retries","#import-delay","#import-team-delay","#import-since","#import-event-limit"].forEach(id=>$(id).value="");
  toast("Filtri importazione ripristinati");
}
async function cancelAllJobs(){
  if(!confirm("Fermare tutte le importazioni attive? I dati già salvati rimarranno nel database."))return;
  try{
    await api("/api/jobs/cancel-all",{method:"POST"});
    state.activeJob=null;
    $("#job-label").textContent="Arresto richiesto";
    $("#job-log").textContent+="\n\n[FantAgent] Arresto di tutte le importazioni richiesto.";
    toast("Arresto richiesto");
    await loadJobs();
  }catch(e){toast(e.message)}
}
async function selectJob(id){state.activeJob=id;await pollJob()}
async function cancelJob(id){if(!confirm("Fermare questa importazione? I dati già salvati rimarranno nel database."))return;try{await api(`/api/jobs/${id}/cancel`,{method:"POST"});toast("Importazione fermata");if(state.activeJob===id)state.activeJob=null;await loadJobs();$("#job-label").textContent="Processo interrotto";$("#job-log").textContent+="\n\n[FantAgent] Interruzione richiesta dall’utente."}catch(e){toast(e.message)}}
async function pollJob(){if(!state.activeJob)return;const j=await api(`/api/jobs/${state.activeJob}`);$("#job-label").textContent=`${j.kind} · ${j.status}`;$("#job-log").textContent=j.log||"Il processo è partito; in attesa di output…";$("#job-log").scrollTop=$("#job-log").scrollHeight;await loadJobs();if(j.status==="running")setTimeout(pollJob,2500);else loadOverview()}
function probabilityBar(value){
  if(value===null||value===undefined)return '<span class="muted-value">Senza dati</span>';
  const safe=Math.max(0,Math.min(100,Number(value)));
  return '<div class="probability-cell"><strong>'+safe.toFixed(1)+'%</strong><div class="mini-progress"><span style="width:'+safe+'%"></span></div></div>';
}
function tacticalRoleLabel(value){
  const labels={goalkeeper:"Portiere",right_back:"Terzino destro",left_back:"Terzino sinistro",centre_back:"Difensore centrale",right_wing_back:"Esterno destro",left_wing_back:"Esterno sinistro",defensive_midfield:"Mediano",central_midfield:"Centrocampista centrale",attacking_midfield:"Trequartista",right_midfield:"Centrocampista destro",left_midfield:"Centrocampista sinistro",right_winger:"Ala destra",left_winger:"Ala sinistra",centre_forward:"Punta centrale"};
  return labels[value]||value||"-";
}
function tacticalRoleCell(prediction){
  const primary=prediction.tactical_position;
  if(!primary)return '<span class="muted-value">Non disponibile</span>';
  const alternatives=(prediction.tactical_positions||[]).filter(value=>value&&value!==primary);
  return '<div class="tactical-role"><strong>'+esc(tacticalRoleLabel(primary))+'</strong>'+(alternatives.length?'<small>Alt: '+alternatives.map(tacticalRoleLabel).map(esc).join(", ")+'</small>':"")+'</div>';
}
function analysisStatus(value){
  const labels={active:"Disponibile",injured:"Indisponibile",suspended:"Squalificato",not_called:"Non convocato",doubtful:"In dubbio"};
  return labels[value]||value||"-";
}
function pitchLines(formation,players){
  const sizes={"4-3-3":[1,4,3,3],"3-4-3":[1,3,4,3],"3-5-2":[1,3,5,2],"4-2-3-1":[1,4,2,3,1],"4-3-2-1":[1,4,3,2,1],"4-4-2":[1,4,4,2],"3-4-2-1":[1,3,4,2,1]}[formation]||[1,4,3,3];
  const labels=sizes.length===5?["Portiere","Difesa","Mediana","Trequarti","Attacco"]:["Portiere","Difesa","Centrocampo","Attacco"];
  let offset=0;
  return sizes.map((size,index)=>{const line=players.slice(offset,offset+size);offset+=size;return {label:labels[index],players:line}});
}
function pitchPlayer(player,summary,team,season){
  const stats=summary["id:"+player.player_id]||summary[playerIdentityKey(player.player)]||{};
  const probability=player.starter_probability===null||player.starter_probability===undefined?"-":player.starter_probability+"%";
  return '<div class="pitch-player" data-player-id="'+esc(player.player_id)+'" data-team="'+esc(team)+'" data-season="'+esc(season)+'"><strong>'+esc(player.player)+'</strong><span>'+esc(player.lineup_slot)+' · '+esc(probability)+'</span><small>P '+val(stats.appearances)+' · G '+val(stats.goals)+' · A '+val(stats.assists)+' · Min '+val(stats.average_minutes)+' · Ass. '+val(stats.missed_matches)+'</small></div>';
}
function playerIdentityKey(name){return String(name||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/\u0131/g,"i").replace(/\u00f8/g,"o").replace(/\u0142/g,"l").replace(/[\u00f0\u0111]/g,"d").replace(/\u00fe/g,"th").replace(/\u00e6/g,"ae").replace(/\u0153/g,"oe").trim().split(/\s+/).sort().join(" ")}
async function runAnalysis(){
  const team=$("#analysis-team").value;
  $("#analysis-result").innerHTML='<div class="analysis-empty">Elaborazione analisi…</div>';
  try{
    const summaryParams=new URLSearchParams({season:state.season,sort_by:"position"});
    const [detail,a,summaries]=await Promise.all([
      api("/api/teams/"+encodeURIComponent(team)+"?season="+state.season),
      api("/api/teams/"+encodeURIComponent(team)+"/analysis?season="+state.season),
      api("/api/teams/"+encodeURIComponent(team)+"/summary?"+summaryParams)
    ]);
    const predictionRows=a.predictions||[];
    const predictionMap=Object.fromEntries(predictionRows.map(p=>[playerIdentityKey(p.player),p]));
    const predictionById=Object.fromEntries(predictionRows.map(p=>[String(p.player_id),p]));
    const seasonEnd=Number(String(state.season||"").split("-")[1]||0);
    const historicalSeason=seasonEnd>0&&new Date(seasonEnd,5,30)<new Date();
    const rawSourceRoster=historicalSeason?predictionRows.map(p=>({id:p.player_id,name:p.display_name||p.player,_prediction:p,position:p.position,role:null,depth_order:null,injured:p.current_status==="injured",unavailable:!["active","available"].includes(p.current_status)})):detail.roster.map(player=>{const prediction=predictionById[String(player.id)]||predictionMap[playerIdentityKey(player.name)];return {...player,id:prediction?.player_id||player.id,name:prediction?.display_name||player.name,_prediction:prediction}});
    const sourceRoster=[...new Map(
      rawSourceRoster.map(player=>[playerIdentityKey(player.name),player])
    ).values()];
    sourceRoster.forEach(p=>state.playerMap[p.name]=p.id);
    const summaryMap=Object.fromEntries(summaries.flatMap(s=>[["id:"+s.player_id,s],[playerIdentityKey(s.player),s]]));
    const lineupPlayerIds=[...new Set([...(a.lineup?.starters||[]),...(a.recent_lineup?.starters||[])].map(player=>player.player_id).filter(Boolean))];
    const lineupDetails=await Promise.all(lineupPlayerIds.map(id=>api("/api/players/"+id+"?season="+state.season).catch(()=>null)));
    lineupDetails.filter(Boolean).forEach(detail=>{
      const prediction=predictionRows.find(row=>row.player_id===detail.id);
      if(detail.summary&&prediction){summaryMap["id:"+prediction.player_id]=detail.summary;summaryMap[playerIdentityKey(prediction.player)]=detail.summary;summaryMap[playerIdentityKey(prediction.display_name||prediction.player)]=detail.summary}
    });
    const rosterData=sourceRoster.map(player=>({player,prediction:player._prediction||predictionById[String(player.id)]||predictionMap[playerIdentityKey(player.name)]||{}}));
    const rosterRoleOptions=[...new Set(rosterData.map(row=>row.player.position).filter(Boolean))].sort((a,b)=>a.localeCompare(b,"it")).map(value=>'<option value="'+esc(value)+'">'+esc(value)+'</option>').join("");
    const rosterTacticalOptions=[...new Set(rosterData.flatMap(row=>[row.prediction.tactical_position,...(row.prediction.tactical_positions||[])]).filter(Boolean))].sort((a,b)=>tacticalRoleLabel(a).localeCompare(tacticalRoleLabel(b),"it")).map(value=>'<option value="'+esc(value)+'">'+esc(tacticalRoleLabel(value))+'</option>').join("");
    const formation=a.lineup?.formation||"4-3-3";
    const starters=a.lineup?.starters||[];
    const lines=pitchLines(formation,starters);
    const pitch=lines.map(line=>'<div class="pitch-line"><span class="pitch-line-label">'+esc(line.label)+'</span><div class="pitch-players">'+line.players.map(p=>pitchPlayer(p,summaryMap,team,state.season)).join("")+'</div></div>').join("");
    const recentFormation=a.recent_lineup?.formation||formation;
    const recentStarters=a.recent_lineup?.starters||[];
    const recentLines=pitchLines(recentFormation,recentStarters);
    const recentPitch=recentLines.map(line=>'<div class="pitch-line"><span class="pitch-line-label">'+esc(line.label)+'</span><div class="pitch-players">'+line.players.map(p=>pitchPlayer(p,summaryMap,team,state.season)).join("")+'</div></div>').join("");
    const standardNames=new Set(starters.map(player=>player.player));
    const recentChanges=recentStarters.filter(player=>!standardNames.has(player.player)).map(player=>player.player);
    const recentChangeLabel=recentChanges.length?"Nuovi rispetto al modello standard: "+recentChanges.map(esc).join(", "):"Gli undici coincidono con il modello standard.";
    const next=a.next_match?esc(a.next_match.home_team)+" – "+esc(a.next_match.away_team):"Nessuna partita programmata";
    $("#analysis-result").innerHTML=
      '<article class="panel model-explainer"><div><p class="eyebrow">COME NASCE LA PERCENTUALE</p><h2>Modello di titolarità</h2><p>Il risultato combina dati pesati per recenza e qualità del campione. Un’indisponibilità verificata porta la probabilità finale a zero.</p></div><div class="weight-grid"><span><strong>50%</strong>Titolarità ultime 5</span><span><strong>20%</strong>Titolarità ultime 10</span><span><strong>15%</strong>Presenze ultime 10</span><span><strong>15%</strong>Minuti ultime 10</span></div></article>'+
      '<article class="panel roster-analysis"><div class="panel-head roster-head"><div><p class="eyebrow">ROSA COMPLETA</p><h2>'+esc(team)+' · '+rosterData.length+' giocatori</h2><span class="hint">Campione massimo: 10 partite</span></div><div class="roster-sort"><label>Ruolo<select id="analysis-roster-role-filter"><option value="">Tutti i ruoli</option>'+rosterRoleOptions+'</select></label><label>Ruolo tattico<select id="analysis-roster-tactical-filter"><option value="">Tutti i ruoli tattici</option>'+rosterTacticalOptions+'</select></label><label>Ordina per<select id="analysis-roster-sort"><option value="position">Ruolo</option><option value="player">Nome</option><option value="tactical_position">Ruolo tattico</option><option value="starter_probability">Probabilità titolare</option><option value="status">Stato</option><option value="sample_size">Campione</option><option value="confidence">Confidenza</option><option value="starts_3">Titolarità ultime 3</option><option value="minutes_3">Minuti ultime 3</option><option value="minutes_5">Minuti ultime 5</option><option value="recent_starts">Titolarità ultime 5</option><option value="starts_10">Titolarità ultime 10</option><option value="appearances_10">Presenze ultime 10</option><option value="minutes_10">Minuti ultime 10</option><option value="base_probability">Probabilità base</option></select></label><label>Direzione<select id="analysis-roster-order"><option value="asc">Crescente</option><option value="desc">Decrescente</option></select></label></div></div><div class="table-scroll"><table class="analysis-table"><thead><tr><th>Giocatore</th><th>Ruolo</th><th>Ruolo tattico</th><th>Prob. titolare</th><th>Stato</th><th>Campione</th><th>Confidenza</th><th>Tit. ultime 3</th><th>Min. ultime 3</th><th>Min. ultime 5</th><th>Tit. ultime 5 (50%)</th><th>Tit. 10 (20%)</th><th>Pres. 10 (15%)</th><th>Min. 10 (15%)</th><th>Prob. base</th></tr></thead><tbody id="analysis-roster-body"></tbody></table></div></article>'+
      '<article class="panel lineup-board"><div class="lineup-board-head"><div><p class="eyebrow">PROBABILE FORMAZIONE · MODELLO STANDARD</p><h2>'+esc(team)+' · '+esc(formation)+'</h2><p>'+next+' · probabilità media '+val(a.lineup?.average_probability)+'%</p></div><div class="pitch-legend">P presenze · G gol · A assist · Min media minuti · Ass. partite saltate</div></div><div class="football-pitch">'+pitch+'</div></article>'+
      '<article class="panel lineup-board recent-lineup-board"><div class="lineup-board-head"><div><p class="eyebrow">SECONDA FORMAZIONE · FORMA RECENTE</p><h2>'+esc(team)+' · '+esc(recentFormation)+'</h2><p>'+next+' · probabilità media '+val(a.recent_lineup?.average_probability)+'%</p><p class="recent-comparison">'+recentChangeLabel+'</p></div><div><div class="recent-weights"><span><strong>60%</strong>ultime 3</span><span><strong>40%</strong>ultime 5</span></div><div class="pitch-legend">In ogni finestra: titolarità 55% · presenze 15% · minuti 30%</div></div></div><div class="football-pitch recent-pitch">'+recentPitch+'</div></article>';
    const roleRank={goalkeeper:0,portiere:0,g:0,p:0,defender:1,difensore:1,d:1,midfielder:2,centrocampista:2,m:2,c:2,forward:3,attaccante:3,f:3,a:3};
    function rosterSortValue(row,key){
      const p=row.prediction;
      if(key==="position")return roleRank[String(row.player.position||"").toLowerCase()]??99;
      if(key==="player")return String(row.player.name||"").toLowerCase();
      if(key==="status")return analysisStatus(p.current_status).toLowerCase();
      if(key==="tactical_position")return tacticalRoleLabel(p.tactical_position).toLowerCase();
      return Number(p[key]??-1);
    }
    function renderRoster(){
      const key=$("#analysis-roster-sort").value;
      const order=$("#analysis-roster-order").value;
      const roleFilter=$("#analysis-roster-role-filter").value; const tacticalFilter=$("#analysis-roster-tactical-filter").value; const rows=[...rosterData].filter(row=>{const tacticalRoles=[row.prediction.tactical_position,...(row.prediction.tactical_positions||[])];return (!roleFilter||row.player.position===roleFilter)&&(!tacticalFilter||tacticalRoles.includes(tacticalFilter));}).sort((left,right)=>{
        const a=rosterSortValue(left,key),b=rosterSortValue(right,key);
        let result=typeof a==="string"?a.localeCompare(b,"it"):a-b;
        if(result===0)result=left.player.name.localeCompare(right.player.name,"it");
        return order==="desc"?-result:result;
      });
      $("#analysis-roster-body").innerHTML=rows.map(row=>{
        const player=row.player,p=row.prediction;
        return '<tr><td><a class="player-link" data-player-id="'+player.id+'" data-team="'+esc(team)+'">'+esc(player.name)+'</a></td><td>'+esc(player.position)+'</td><td>'+tacticalRoleCell(p)+'</td><td>'+probabilityBar(p.starter_probability)+'</td><td>'+esc(analysisStatus(p.current_status))+'</td><td>'+val(p.sample_size)+'</td><td>'+val(p.confidence)+'% · '+esc(p.confidence_label)+'</td><td>'+val(p.starts_3)+'%</td><td>'+val(p.minutes_3)+'%</td><td>'+val(p.minutes_5)+'%</td><td>'+val(p.recent_starts)+'%</td><td>'+val(p.starts_10)+'%</td><td>'+val(p.appearances_10)+'%</td><td>'+val(p.minutes_10)+'%</td><td>'+val(p.base_probability)+'%</td></tr>';
      }).join("");
      bindPlayerLinks();
    }
    $("#analysis-roster-sort").onchange=event=>{
      $("#analysis-roster-order").value=["position","player","tactical_position","status"].includes(event.target.value)?"asc":"desc";
      renderRoster();
    };
    $("#analysis-roster-role-filter").onchange=renderRoster; $("#analysis-roster-tactical-filter").onchange=renderRoster; $("#analysis-roster-order").onchange=renderRoster;
    renderRoster();
    document.querySelectorAll(".pitch-player[data-player-id]").forEach(card=>{if(card.dataset.playerId&&card.dataset.playerId!=="null")card.onclick=()=>openPlayer(card.dataset.playerId,card.dataset.season,card.dataset.team)});
  }catch(e){
    $("#analysis-result").innerHTML='<div class="analysis-empty">'+esc(e.message)+'</div>';
  }
}
function statsParams(){const team=$("#stats-team").value,comp=$("#stats-competition").value,p=new URLSearchParams();p.set("season",state.season);if($("#stats-player").value)p.set("player",$("#stats-player").value);if($("#stats-from").value)p.set("from_date",$("#stats-from").value);if($("#stats-to").value)p.set("to_date",$("#stats-to").value);p.set("scope",$("#stats-scope").value);if(comp==="official")p.set("official_only","true");if(comp==="friendly")p.set("friendlies_only","true");if(!["all","official","friendly"].includes(comp))p.set("competition",comp);return {team,p}}
async function loadStatistics(){const {team,p}=statsParams();$("#statistics-table").innerHTML='<div class="analysis-empty">Caricamento statistiche…</div>';try{const detail=await api(`/api/teams/${encodeURIComponent(team)}?season=${state.season}`);detail.roster.forEach(x=>state.playerMap[x.name]=x.id);let rows,cols;if(state.statsTab==="summary"){p.set("sort_by",$("#stats-sort").value);rows=await api(`/api/teams/${encodeURIComponent(team)}/summary?${p}`);cols=[["Giocatore","player",playerCell],["Ruolo","position"],["PG","appearances"],["Tit.","starts"],["Sub.","substitute_appearances"],["Minuti","minutes"],["Partite con min.","minutes_sample_size"],["Copertura min.","minutes_coverage",v=>v==null?"-":`${v}%`],["Media min.","average_minutes"],["% tit.","starter_percentage"],["Gol","goals"],["Rigori","penalty_goals"],["Assist","assists"],["Voto","average_rating"],["Parate","saves"],["NC","not_called"],["Inf.","injured"],["Squal.","suspended"],["Stato","current_status"]]}else if(state.statsTab==="matches"){const raw=$("#stats-sort").value,matchSort=["minutes","goals","penalty_goals","rating","saves"].includes(raw)?raw:"date";p.set("sort_by",matchSort);p.set("order","desc");rows=await api(`/api/teams/${encodeURIComponent(team)}/matches?${p}`);cols=[["Data","date"],["Giocatore","player",playerCell],["Partita","home_team",(v,r)=>`${esc(r.home_team)} – ${esc(r.away_team)}`],["Ris.","score"],["Competizione","competition"],["Titolare","starter",v=>v?"Sì":"No"],["Min.","minutes"],["Voto","rating"],["Gol","goals"],["Rigori","penalty_goals"],["Assist","assists"],["Parate","saves"],["Stato","absence_status"]]}else{const raw=$("#stats-sort").value,sofaSort=["minutes","goals","penalty_goals","assists","rating","saves"].includes(raw)?raw:"rating",sp=new URLSearchParams({team,season:state.season,sort_by:sofaSort,order:"desc",limit:"500"});if($("#stats-player").value)sp.set("player_name",$("#stats-player").value);rows=await api(`/api/sofascore/stats?${sp}`);cols=[["Data","date"],["Partita","match"],["Giocatore","player",playerCell],["Min.","minutes"],["Gol","goals"],["Rigori","penalty_goals"],["Assist","assists"],["Voto","rating"],["Passaggi","passes_completed",(v,r)=>`${val(v)}/${val(r.passes_attempted)}`],["Errati","passes_failed"],["Chiave","key_passes"],["Tiri","shots"],["In porta","shots_on_target"],["Contrasti","tackles"],["Intercetti","interceptions"],["Duelli","duels_won"],["Parate","saves"]]}$("#statistics-table").innerHTML=table(rows,cols);bindPlayerLinks()}catch(e){$("#statistics-table").innerHTML=`<div class="analysis-empty">${esc(e.message)}</div>`}}
function playerCell(v){const id=state.playerMap[v],element=document.querySelector("#stats-team"),team=element?element.value:"";return id?`<a class="player-link" data-player-id="${id}" data-team="${esc(team)}">${esc(v)}</a>`:esc(v)}
function bindPlayerLinks(){document.querySelectorAll(".player-link").forEach(a=>a.onclick=()=>openPlayer(a.dataset.playerId,state.season,a.dataset.team||null))}
async function openPlayer(id,season=state.season,team=null){const modal=$("#player-modal");modal.classList.add("open");$("#player-content").innerHTML='<div class="analysis-empty">Caricamento profilo giocatore…</div>';try{const params=new URLSearchParams({season});if(team)params.set("team",team);const p=await api(`/api/players/${id}?${params}`),s=p.summary||{};$("#player-content").innerHTML=`<div class="player-header"><div><p class="eyebrow">${esc(p.team)} · ${esc(p.position)}</p><h1>${esc(p.name)}</h1></div><label>Stagione<select id="player-season">${p.seasons.map(x=>`<option ${x===p.season?"selected":""}>${esc(x)}</option>`).join("")}</select></label></div><div class="player-kpis">${[["Presenze",s.appearances],["Titolare",s.starts],["Minuti",s.minutes],["Gol",s.goals],["Rigori",s.penalty_goals],["Assist",s.assists],["Voto",s.average_rating],["Assenze",s.missed_matches]].map(x=>`<div class="player-kpi"><strong>${val(x[1])}</strong><span>${x[0]}</span></div>`).join("")}</div><div class="grid two"><article class="panel table-scroll"><p class="eyebrow">DETTAGLIO PARTITE</p>${table(p.appearances,[["Data","date"],["Partita","home_team",(v,r)=>`${esc(r.home_team)} – ${esc(r.away_team)}`],["Ris.","score"],["Tit.","starter",v=>v?"Sì":"No"],["Min.","minutes"],["Voto","rating"],["G","goals"],["Rig.","penalty_goals"],["A","assists"]])}</article><article class="panel table-scroll"><p class="eyebrow">SOFASCORE</p>${table(p.sofascore,[["Data","date"],["Partita","match"],["Voto","rating"],["Pass.","passes_completed",(v,r)=>`${val(v)}/${val(r.passes_attempted)}`],["Tiri","shots"],["Contr.","tackles"],["Parate","saves"]])}</article></div><article class="panel table-scroll"><p class="eyebrow">PARTITE SALTATE</p>${table(p.missed_matches||[],[["Data","date"],["Partita","home_team",(v,r)=>`${esc(r.home_team)}  ${esc(r.away_team)}`],["Ris.","score"],["Competizione","competition"],["Motivo","reason"]])}</article><article class="panel"><p class="eyebrow">STORICO INFORTUNI</p>${table(p.injuries,[["Dal","start_date"],["Al","end_date"],["Tipo","injury_type"],["Giorni","days"],["Attivo","active",v=>v?badge("stale"):"No"],["Fonte","source"]])}</article>`;$("#player-season").onchange=e=>openPlayer(id,e.target.value,team)}catch(e){$("#player-content").innerHTML=`<div class="analysis-empty">${esc(e.message)}</div>`}}
const tools=[["Raccolta dati","collect · collect-league · collect-sofascore · collect-sofascore-league","Aggiorna rose, partite, infortuni e fonti avanzate.","imports"],["Stato e qualità","league-status · audit · doctor · data-freshness","Controlla copertura, errori, migrazioni e freschezza.","overview"],["Partite e riepiloghi","matches · summary · sofascore-matches · sofascore-stats","Consulta ogni partita, aggregati stagionali e statistiche avanzate.","statistics"],["Disponibilità","injuries · availability · suspensions · roster-history","Infortuni, squalifiche, non convocati e movimenti di rosa.","statistics"],["Scouting","ranking · depth-chart · tactical-roles","Ranking trasparente, gerarchie e ruoli tattici.","analysis"],["Previsioni","predict-starters · lineup · analyze · schedule-load","Probabilità di titolarità, formazione e rischio rotazione.","analysis"],["Valutazione modello","prediction-history · evaluate-ready · prediction-metrics · compare-models","Misura accuratezza, Brier score e confronta versioni.","analysis"],["Automazione","snapshot-ready · prediction-cycle · prediction-cycle-history","Snapshot, ciclo giornaliero e storico operativo.","imports"],["Manutenzione","reconcile-players · prune-injuries · validate-rotation","Riconcilia duplicati, pulisce storico e valida rotazioni.","tools"]];
async function loadTransfers(){
  const target=$("#transfers-table");
  const playerFilter=$("#transfer-player-filter");
  const fromFilter=$("#transfer-from-filter");
  const toFilter=$("#transfer-to-filter");
  target.innerHTML='<div class="analysis-empty">Caricamento trasferimenti...</div>';
  try{
    const rows=await api("/api/transfers?limit=1000");
    const options=values=>'<option value="">Tutte</option>'+[...new Set(values.filter(Boolean))].sort((a,b)=>a.localeCompare(b,"it")).map(value=>'<option value="'+esc(value)+'">'+esc(value)+'</option>').join("");
    fromFilter.innerHTML=options(rows.map(row=>row.from_team));
    toFilter.innerHTML=options(rows.map(row=>row.to_team));
    const render=()=>{
      const name=playerFilter.value.trim().toLowerCase();
      const filtered=rows.filter(row=>(!name||row.player.toLowerCase().includes(name))&&(!fromFilter.value||row.from_team===fromFilter.value)&&(!toFilter.value||row.to_team===toFilter.value));
      target.innerHTML=table(filtered,[["Data","date"],["Giocatore","player"],["Da","from_team"],["A","to_team"],["Fonte","source",v=>esc(v||"-")]]);
    };
    playerFilter.oninput=render;
    fromFilter.onchange=render;
    toFilter.onchange=render;
    $("#reset-transfer-filters").onclick=()=>{playerFilter.value="";fromFilter.value="";toFilter.value="";render()};
    render();
  }catch(e){target.innerHTML=`<div class="analysis-empty">${esc(e.message)}</div>`}
}
function renderTools(){$("#tool-grid").innerHTML=tools.map(t=>`<article class="tool-card"><span class="status-dot"></span><small>DISPONIBILE</small><h3>${t[0]}</h3><p>${t[2]}</p><div class="command">${t[1]}</div><div class="tool-actions"><button data-open="${t[3]}">Apri strumenti</button></div></article>`).join("");document.querySelectorAll("[data-open]").forEach(b=>b.onclick=()=>showView(b.dataset.open))}
async function loadCommandCatalog(){const rows=await api("/api/commands");$("#cli-command").innerHTML=rows.map(x=>`<option>${esc(x)}</option>`).join("")}
async function runCommand(){try{const j=await api("/api/commands",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({command:$("#cli-command").value,arguments:$("#cli-arguments").value})});state.activeJob=j.id;toast("Comando avviato");showView("imports");await loadJobs();pollJob()}catch(e){toast(e.message)}}
let probableLineupsData=null;
function probableSourceLabel(key){
  const source=(probableLineupsData?.sources||[]).find(item=>item.key===key);
  return source?source.label:key;
}
function sourceSignalCell(detail){
  const labels={
    published:[detail?.value==null?"Dato assente":val(detail.value)+"%",detail?.value==null?"escluso dalla media":"percentuale pubblicata"],
    starter:["Titolare","peso interno: 90"],
    ballot:["Ballottaggio","peso interno: 50"],
    bench:["Panchina","peso interno: 15"],
    unavailable:["Indisponibile","peso interno: 0"],
    mentioned:["Citato","peso interno: 85"],
    absent:["Dato assente","escluso dalla media"]
  };
  const copy=labels[detail?.status]||labels.absent;
  const suffix=detail?.opponent?' contro '+esc(detail.opponent):'';
  return '<td class="source-percentage source-signal '+esc(detail?.status||"absent")+'"><strong>'+esc(copy[0])+'</strong><small>'+esc(copy[1])+suffix+'</small></td>';
}
function renderProbableLineups(){
  if(!probableLineupsData)return;
  const fixtureFilter=$("#lineups-fixture").value;
  const teamFilter=$("#lineups-team").value;
  const query=$("#lineups-player").value.trim().toLowerCase();
  const fixtures=(probableLineupsData.fixtures||[]).filter(
    item=>!fixtureFilter||item.fixture===fixtureFilter
  );
  const sourceColumns=(probableLineupsData.sources||[]).filter(
    source=>source.status==="ok"
  );
  const cards=[];
  fixtures.forEach(fixture=>{
    fixture.teams.filter(team=>!teamFilter||team.team===teamFilter).forEach(team=>{
      const tacticalLines=pitchLines(team.formation||"4-3-3",team.starters||[]);
      const players=(team.starters||[]).filter(player=>!query||player.player.toLowerCase().includes(query));
      if(query&&!players.length)return;
      const playerRows=tacticalLines.map(line=>{
        const linePlayers=line.players.filter(player=>!query||player.player.toLowerCase().includes(query));
        if(!linePlayers.length)return "";
        return '<tr class="formation-group"><td colspan="'+(sourceColumns.length+2)+'">'+esc(line.label)+'</td></tr>'+linePlayers.map(player=>{
          const sourceCells=sourceColumns.map(source=>{
            return sourceSignalCell(player.source_details?.[source.key]);
          }).join("");
          return '<tr><td><strong>'+esc(player.player)+'</strong></td><td>'+probabilityBar(player.probability)+'</td>'+sourceCells+'</tr>';
        }).join("");
      }).join("");
      const ballots=(team.ballots||[]).map(item=>
        '<li><strong>'+esc(item.first)+' '+item.first_probability+'%</strong><span> contro </span>'+esc(item.second)+' '+item.second_probability+'%</li>'
      ).join("");
      cards.push(
        '<article class="panel probable-team-card"><div class="panel-head"><div><p class="eyebrow">'+esc(fixture.fixture)+'</p><h2>'+esc(team.team)+'</h2></div><div class="formation-badges"><span class="badge active">Modulo '+esc(team.formation||"-")+'</span><span class="badge">11 titolari</span></div></div>'+
        '<div class="table-scroll"><table><thead><tr><th>Giocatore</th><th>Consenso</th>'+sourceColumns.map(source=>'<th>'+esc(source.label)+'</th>').join("")+'</tr></thead><tbody>'+playerRows+'</tbody></table></div>'+
        '<div class="probable-notes"><strong>Nota formazione</strong><p>'+esc(team.notes)+'</p>'+(ballots?'<ul class="ballot-list">'+ballots+'</ul>':'')+'</div></article>'
      );
    });
  });
  $("#lineups-content").innerHTML=cards.length?cards.join(""):'<div class="analysis-empty">Nessuna formazione corrisponde ai filtri.</div>';
}
function populateProbableFilters(){
  const fixtures=probableLineupsData.fixtures||[];
  const oldFixture=$("#lineups-fixture").value;
  const oldTeam=$("#lineups-team").value;
  $("#lineups-fixture").innerHTML='<option value="">Tutte le partite</option>'+fixtures.map(item=>'<option>'+esc(item.fixture)+'</option>').join("");
  const teams=[...new Set(fixtures.flatMap(item=>item.teams.map(team=>team.team)))].sort((a,b)=>a.localeCompare(b,"it"));
  $("#lineups-team").innerHTML='<option value="">Tutte le squadre</option>'+teams.map(team=>'<option>'+esc(team)+'</option>').join("");
  if([...$("#lineups-fixture").options].some(option=>option.value===oldFixture))$("#lineups-fixture").value=oldFixture;
  if([...$("#lineups-team").options].some(option=>option.value===oldTeam))$("#lineups-team").value=oldTeam;
}
async function loadProbableLineups(refresh=false){
  const target=$("#lineups-content");
  target.innerHTML='<div class="analysis-empty">'+(refresh?'Aggiornamento di 8 testate in corso&':'Caricamento probabili formazioni&')+'</div>';
  try{
    probableLineupsData=await api(refresh?"/api/probable-lineups/refresh":"/api/probable-lineups",refresh?{method:"POST"}:{});
    populateProbableFilters();
    const date=new Date(probableLineupsData.generated_at);
    $("#lineups-meta").textContent=(probableLineupsData.fixtures||[]).length+' partite � aggiornato '+date.toLocaleString("it-IT");
    $("#lineups-sources").innerHTML=(probableLineupsData.sources||[]).map(source=>
      '<a class="source-status '+esc(source.status)+'" href="'+esc(source.url)+'" target="_blank" rel="noopener">'+
      '<span class="source-status-dot"></span><span class="source-status-copy"><strong>'+esc(source.label)+'</strong>'+
      '<small>'+(source.status==="ok"?"Disponibile e inclusa nel consenso":"Non disponibile � esclusa dal consenso")+'</small></span>'+
      '<span class="source-open">Apri fonte!�</span></a>'
    ).join("");
    renderProbableLineups();
    if(refresh)toast("Probabili formazioni aggiornate");
  }catch(error){
    target.innerHTML='<div class="analysis-empty">'+esc(error.message)+'</div>';
  }
}
$("#lineups-fixture").onchange=renderProbableLineups;
$("#lineups-team").onchange=renderProbableLineups;
$("#lineups-player").oninput=renderProbableLineups;
$("#lineups-refresh").onclick=()=>loadProbableLineups(true);
function showView(id){if(id==="imports")$("#import-season-label").textContent=state.season;document.querySelectorAll(".view").forEach(v=>v.classList.toggle("active",v.id===id));document.querySelectorAll(".nav").forEach(n=>n.classList.toggle("active",n.dataset.view===id));$("#page-title").textContent={overview:"Panoramica",imports:"Importazioni",teams:"Squadre",statistics:"Statistiche",analysis:"Analisi e previsioni",transfers:"Trasferimenti Serie A",tools:"Strumenti"}[id];if(id==="imports")loadJobs();if(id==="statistics")loadStatistics();if(id==="transfers")loadTransfers()}
async function loadSeasons(){
  const rows=await api("/api/seasons");
  const select=$("#season");
  select.innerHTML=rows.map(row=>'<option value="'+esc(row.value)+'">'+esc(row.label)+(row.is_next?" � prossima stagione":"")+"</option>").join("");
  const chosen=rows.find(row=>row.is_current)||rows[0];
  state.season=chosen.value;
  select.value=chosen.value;
}
document.querySelectorAll(".nav").forEach(n=>n.onclick=()=>showView(n.dataset.view));$("#reset-import-filters").onclick=resetImportFilters;$("#stop-all-jobs").onclick=cancelAllJobs;document.querySelectorAll(".job-start").forEach(b=>b.onclick=()=>startJob(b.dataset.kind));document.querySelectorAll(".tab").forEach(b=>b.onclick=()=>{state.statsTab=b.dataset.tab;document.querySelectorAll(".tab").forEach(x=>x.classList.toggle("active",x===b));loadStatistics()});$("#team-search").oninput=renderTeams;$("#run-analysis").onclick=runAnalysis;$("#load-stats").onclick=loadStatistics;$("#run-command").onclick=runCommand;$("#close-player").onclick=()=>$("#player-modal").classList.remove("open");$("#player-modal").onclick=e=>{if(e.target.id==="player-modal")e.currentTarget.classList.remove("open")};$("#season").onchange=async e=>{state.season=e.target.value;await Promise.all([loadOverview(),loadTeams()]);loadStatistics()};$("#refresh").onclick=()=>Promise.all([loadOverview(),loadTeams()]).then(()=>toast("Dati aggiornati"));renderTools();loadSeasons().then(()=>Promise.all([loadOverview(),loadTeams(),loadCommandCatalog()])).catch(e=>toast(e.message));

