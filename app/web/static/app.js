const state={season:"2026-2027",teams:[],activeJob:null,statsTab:"summary",playerMap:{}};
const $=s=>document.querySelector(s);
const api=async(url,options={})=>{
 let r,data;
 for(let attempt=0;;attempt++){
  r=await fetch(url,options);
  try{data=await r.json()}catch(error){throw new Error("Risposta del server non disponibile.")}
  if(r.status!==202||data.detail?.code!=="snapshot_pending")break;
  window.dispatchEvent(new CustomEvent("snapshot:pending",{detail:{url:String(url)}}));
  if(attempt>=59)throw new Error("Preparazione ancora in corso. Riapri la vista tra poco.");
  await new Promise((resolve,reject)=>{const signal=options.signal;const abort=()=>{clearTimeout(timer);reject(new DOMException("Aborted","AbortError"))};const timer=setTimeout(()=>{signal?.removeEventListener("abort",abort);resolve()},3000);if(signal?.aborted)abort();else signal?.addEventListener("abort",abort,{once:true})});
 }
 if(!r.ok){const detail=data.detail||r.statusText;const message=typeof detail==="string"?detail:detail.message||"Operazione non disponibile.";
  if(detail&&typeof detail==="object"&&detail.code==="premium_required")window.dispatchEvent(new CustomEvent("premium-required",{detail}));
  if(detail&&typeof detail==="object"&&["registration_required","guest_profile_limit","page_access_denied"].includes(detail.code))window.dispatchEvent(new CustomEvent("access-required",{detail}));
  const error=new Error(message);error.status=r.status;error.detail=detail;throw error;
 }
 window.dispatchEvent(new CustomEvent("api:response",{detail:{url:String(url),data}}));return data;
};
const accountReady=api("/api/account").then(account=>{state.user=account.user;state.access=account.access;return account;});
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
async function loadOverview(){if(state.user?.role!=="admin")return;if(window.importCenter)return window.importCenter.overview();const d=await api(`/api/overview?season=${state.season}`);$("#last-update").textContent=`Aggiornato ${new Date(d.generated_at).toLocaleTimeString("it-IT")}`;const labels={teams:"Squadre",active_players:"Giocatori attivi",matches:"Partite",advanced_stats:"Stats avanzate",active_injuries:"Infortuni attivi"};$("#metrics").innerHTML=Object.entries(d.counts).map(([k,v])=>`<div class="metric"><strong>${v}</strong><span>${labels[k]}</span></div>`).join("");$("#workflow").innerHTML=d.workflow.map((w,i)=>`<div class="workflow-item"><span class="workflow-index">${i+1}</span><div><strong>${esc(w.label)}</strong><small>${esc(w.description)}</small></div>${badge(w.status)}</div>`).join("");$("#imports-table").innerHTML=table(d.imports,[["Fonte","source"],["Campionato","league"],["Stagione","season"],["Stato","status",v=>badge(v)],["Avanzamento","progress",importProgress],["Complete","completed"],["Parziali","partial"],["Aggiornato","updated_at"]])}
function leagueTeamKey(name){const words=String(name||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,' ').trim().split(/\s+/).filter(w=>!['ac','as','ss','ssc','fc','sc','ita','1908'].includes(w));const key=words.join(' ');return {'internazionale':'inter','internazionale milano':'inter'}[key]||key}
function isSerieASelectionTeam(name){const key=leagueTeamKey(name);return state.teams.some(team=>leagueTeamKey(team.name)===key)}
async function loadTeams(){state.teams=await api(`/api/teams?season=${state.season}`);const opts=state.teams.map(t=>`<option>${esc(t.name)}</option>`).join("");$("#analysis-team").innerHTML=opts;$("#stats-team").innerHTML=`<option value="__all__">Tutta Serie A</option>${opts}`;$("#import-team").innerHTML=opts;renderTeams()}
function renderTeams(){const q=$("#team-search").value.toLowerCase();const rows=state.teams.filter(t=>t.name.toLowerCase().includes(q));$("#team-count").textContent=`${rows.length} squadre`;$("#team-grid").innerHTML=rows.map(t=>`<article class="team-card" data-team="${esc(t.name)}"><h3>${esc(t.name)}</h3><div class="team-meta"><div><strong>${t.players}</strong><span>ROSA</span></div><div><strong>${t.matches}</strong><span>PARTITE</span></div><div><strong>${t.active_injuries}</strong><span>INFORTUNI</span></div></div></article>`).join("");document.querySelectorAll(".team-card").forEach(c=>c.onclick=()=>{showView("statistics");$("#stats-team").value=c.dataset.team;loadStatistics()})}
async function loadJobs(){const rows=await api("/api/jobs");$("#jobs").innerHTML=rows.length?rows.map(j=>`<div class="job" data-job="${j.id}"><div><strong>${esc(j.kind)}</strong><small>${esc(j.started_at)} · ${Math.floor((j.runtime_seconds||0)/60)} min · ${esc(j.health||null)}</small></div><div class="job-actions">${badge(j.status)}${j.status==="running"?`<button class="stop-job" data-stop-job="${j.id}">Ferma</button>`:""}</div></div>`).join(""):"<p>Nessun processo avviato da questa sessione.</p>";document.querySelectorAll(".job").forEach(j=>j.onclick=()=>selectJob(j.dataset.job));document.querySelectorAll(".stop-job").forEach(b=>b.onclick=e=>{e.stopPropagation();cancelJob(b.dataset.stopJob)})}
function optionalNumber(id){const value=$(id).value.trim();return value===""?null:Number(value)}
function importFilters(kind){
  const body={kind,season:state.season};
  if(kind==="update-team")body.team=$("#import-team").value;
  if(kind==="update-tactical-missing")body.team=$("#analysis-team").value;
  const leagueKinds=["update-league","resume-league","retry-league"];
  const sofaKinds=["update-api-football","refresh-api-football","full-api-football"];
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
    const labels={"update-team":"Aggiornamento "+body.team+" avviato","update-tactical-missing":"Aggiornamento ruoli mancanti di "+body.team+" avviato","refresh-api-football":"Ricalcolo completo API-Football avviato","update-api-football":"Importazione novità API-Football avviata"};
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
  const parsed=String(formation||"").split("-").map(Number);
  const sizes=parsed.length>=3&&parsed.every(n=>Number.isInteger(n)&&n>=1&&n<=5)&&parsed.reduce((a,b)=>a+b,0)===10?[1,...parsed]:[1,4,3,3];
  const knownLayers=["4-2-3-1","4-3-2-1","3-4-2-1"].includes(formation);
  const labels=knownLayers?["Portiere","Difesa","Mediana","Trequarti","Attacco"]:sizes.map((_,i)=>i===0?"Portiere":i===1?"Difesa":i===sizes.length-1?"Attacco":"Centrocampo");
  let offset=0;
  return sizes.map((size,index)=>{const line=players.slice(offset,offset+size);offset+=size;return {label:labels[index],players:line}});
}
function completeAnalysisPitch(lineup){
  const counts=[1,...String(lineup?.formation||"4-3-3").split("-").map(Number)];
  const total=counts.reduce((a,b)=>a+b,0),players=lineup?.starters||[];
  if(total!==11)return players;
  const slots=Array(11).fill(null);
  players.forEach((player,index)=>{const target=Number.isInteger(player.lineup_slot_index)?player.lineup_slot_index:index;if(target>=0&&target<11)slots[target]=player;});
  return slots.map((player,index)=>{
    if(player)return player;
    const last=11-counts.at(-1);
    const label=index===0?"Portiere":index<=counts[1]?"Difensore":index>=last?"Attaccante":"Centrocampista";
    return {player:label+" da confermare",is_placeholder:true};
  });
}
function pitchPlayer(player,summary,team,season){
  if(player.is_placeholder)return `<div class="pitch-player pitch-unconfirmed" data-placeholder="1"><strong>${esc(player.player)}</strong><small>Disponibilità o impiego insufficienti</small></div>`;
  const stats=summary["id:"+player.player_id]||summary[playerIdentityKey(player.player)]||{};
  const probability=player.starter_probability===null||player.starter_probability===undefined?"-":player.starter_probability+" /100";
  return '<div class="pitch-player" data-player-id="'+esc(player.player_id)+'" data-team="'+esc(team)+'" data-season="'+esc(season)+'"><strong>'+esc(player.player)+'</strong><span>'+esc(player.lineup_slot)+' · '+esc(probability)+'</span><small>P '+val(stats.appearances)+' · G '+val(stats.goals)+' · A '+val(stats.assists)+' · Min '+val(stats.average_minutes)+' · Ass. '+val(stats.missed_matches)+'</small></div>';
}
function playerIdentityKey(name){return String(name||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/\u0131/g,"i").replace(/\u00f8/g,"o").replace(/\u0142/g,"l").replace(/[\u00f0\u0111]/g,"d").replace(/\u00fe/g,"th").replace(/\u00e6/g,"ae").replace(/\u0153/g,"oe").trim().split(/\s+/).sort().join(" ")}
async function runAnalysis(){
  const team=$("#analysis-team").value;
  $("#analysis-result").innerHTML='<div class="analysis-empty">Caricamento analisi…</div>';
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
    const rawSourceRoster=(historicalSeason||a.algorithm_version?.startsWith("api_lineup_"))?predictionRows.map(p=>({id:p.player_id,name:p.display_name||p.player,_prediction:p,position:p.position,role:null,depth_order:null,injured:p.current_status==="injured",unavailable:!["active","available"].includes(p.current_status)})):detail.roster.map(player=>{const prediction=predictionById[String(player.id)]||predictionMap[playerIdentityKey(player.name)];return {...player,id:prediction?.player_id||player.id,name:prediction?.display_name||player.name,_prediction:prediction}});
    const sourceRoster=[...new Map(
      rawSourceRoster.map(player=>[playerIdentityKey(player.name),player])
    ).values()];
    sourceRoster.forEach(p=>state.playerMap[p.name]=p.id);
    const summaryMap=Object.fromEntries(summaries.flatMap(s=>[["id:"+s.player_id,s],[playerIdentityKey(s.player),s]]));
    const lineupPlayerIds=[...new Set([...(a.lineup?.starters||[]),...(a.recent_lineup?.starters||[])].map(player=>player.player_id).filter(Boolean))];
    const missingLineupPlayerIds=lineupPlayerIds.filter(id=>!summaryMap["id:"+id]);
    const lineupDetails=await Promise.all(missingLineupPlayerIds.map(id=>api("/api/players/"+id+"?season="+state.season).catch(()=>null)));
    lineupDetails.filter(Boolean).forEach(detail=>{
      const prediction=predictionRows.find(row=>row.player_id===detail.id);
      if(detail.summary&&prediction){summaryMap["id:"+prediction.player_id]=detail.summary;summaryMap[playerIdentityKey(prediction.player)]=detail.summary;summaryMap[playerIdentityKey(prediction.display_name||prediction.player)]=detail.summary}
    });
    const rosterData=sourceRoster.map(player=>({player,prediction:player._prediction||predictionById[String(player.id)]||predictionMap[playerIdentityKey(player.name)]||{}}));
    const rosterRoleOptions=[...new Set(rosterData.map(row=>row.player.position).filter(Boolean))].sort((a,b)=>a.localeCompare(b,"it")).map(value=>'<option value="'+esc(value)+'">'+esc(value)+'</option>').join("");
    const rosterTacticalOptions=[...new Set(rosterData.flatMap(row=>[row.prediction.tactical_position,...(row.prediction.tactical_positions||[])]).filter(Boolean))].sort((a,b)=>tacticalRoleLabel(a).localeCompare(tacticalRoleLabel(b),"it")).map(value=>'<option value="'+esc(value)+'">'+esc(tacticalRoleLabel(value))+'</option>').join("");
    const formation=a.lineup?.formation||"4-3-3";
    const starters=a.lineup?.starters||[];
    const lines=pitchLines(formation,completeAnalysisPitch(a.lineup));
    const pitch=lines.map(line=>'<div class="pitch-line"><span class="pitch-line-label">'+esc(line.label)+'</span><div class="pitch-players">'+line.players.map(p=>pitchPlayer(p,summaryMap,team,state.season)).join("")+'</div></div>').join("");
    const recentFormation=a.recent_lineup?.formation||formation;
    const recentStarters=a.recent_lineup?.starters||[];
    const recentLines=pitchLines(recentFormation,completeAnalysisPitch(a.recent_lineup));
    const recentPitch=recentLines.map(line=>'<div class="pitch-line"><span class="pitch-line-label">'+esc(line.label)+'</span><div class="pitch-players">'+line.players.map(p=>pitchPlayer(p,summaryMap,team,state.season)).join("")+'</div></div>').join("");
    const standardNames=new Set(starters.map(player=>player.player));
    const recentChanges=recentStarters.filter(player=>!standardNames.has(player.player)).map(player=>player.player);
    const recentChangeLabel=recentChanges.length?"Nuovi rispetto al modello combinato: "+recentChanges.map(esc).join(", "):"Gli undici coincidono con il modello combinato.";
    const next=a.next_match?esc(a.next_match.home_team)+" – "+esc(a.next_match.away_team):"Nessuna partita programmata";
    $("#analysis-result").innerHTML=
      '<article class="panel model-explainer"><div><p class="eyebrow">COME NASCE IL PUNTEGGIO</p><h2>Modello di titolarità</h2><p>Gerarchie sulle ultime 10 gare convocabili e breve periodo sulle ultime 4. Infortuni e squalifiche sono esclusi dalle medie. Prior iniziale 50/100, rientro lungo ×0,85 e sostituto di emergenza ×0,75 quando verificati. Il punteggio non è una probabilità calibrata.</p></div><div class="weight-grid"><span><strong>55%</strong>Gerarchie · titolarità 45%, minuti 35%, subentri 20%</span><span><strong>45%</strong>Breve · titolarità 65%, minuti 35%</span><span><strong>SciPy</strong>Assegnazione globale di 11 ruoli</span><span><strong>+2%</strong>Continuità con l’ultimo modulo</span></div></article>'+
      '<article class="panel roster-analysis"><div class="panel-head roster-head"><div><p class="eyebrow">ROSA COMPLETA</p><h2>'+esc(team)+' · '+rosterData.length+' giocatori</h2><span class="hint">Campione: gare convocabili · ruoli da API-Football</span></div><div class="roster-sort"><label>Ruolo<select id="analysis-roster-role-filter"><option value="">Tutti i ruoli</option>'+rosterRoleOptions+'</select></label><label>Ruolo tattico<select id="analysis-roster-tactical-filter"><option value="">Tutti i ruoli tattici</option>'+rosterTacticalOptions+'</select></label><label>Ordina per<select id="analysis-roster-sort"><option value="position">Ruolo</option><option value="player">Nome</option><option value="tactical_position">Ruolo tattico</option><option value="starter_probability">Punteggio titolarità</option><option value="status">Stato</option><option value="sample_size">Campione</option><option value="confidence">Confidenza</option><option value="starts_3">Titolarità ultime 3</option><option value="minutes_3">Minuti ultime 3</option><option value="minutes_5">Minuti ultime 5</option><option value="recent_starts">Titolarità ultime 5</option><option value="starts_10">Titolarità ultime 10</option><option value="appearances_10">Presenze ultime 10</option><option value="minutes_10">Minuti ultime 10</option><option value="base_probability">Probabilità base</option></select></label><label>Direzione<select id="analysis-roster-order"><option value="asc">Crescente</option><option value="desc">Decrescente</option></select></label></div></div><div class="table-scroll"><table class="analysis-table"><thead><tr><th>Giocatore</th><th>Ruolo</th><th>Ruolo tattico</th><th>Punteggio /100</th><th>Stato</th><th>Campione</th><th>Confidenza</th><th>Tit. ultime 3</th><th>Min. ultime 3</th><th>Min. ultime 4</th><th>Tit. ultime 4</th><th>Tit. ultime 10</th><th>Pres. ultime 10</th><th>Min. ultime 10</th><th>Base /100</th></tr></thead><tbody id="analysis-roster-body"></tbody></table></div></article>'+
      '<article class="panel lineup-board"><div class="lineup-board-head"><div><p class="eyebrow">MODELLO COMBINATO · GERARCHIE E BREVE PERIODO</p><h2>'+esc(team)+' · '+esc(formation)+'</h2><p>'+next+' · punteggio medio '+val(a.lineup?.average_probability)+' /100</p></div><div class="pitch-legend">P presenze · G gol · A assist · Min media minuti · Ass. partite saltate</div></div><div class="football-pitch">'+pitch+'</div></article>'+
      '<article class="panel lineup-board recent-lineup-board"><div class="lineup-board-head"><div><p class="eyebrow">FORMA RECENTE · ULTIME 4 GARE CONVOCABILI</p><h2>'+esc(team)+' · '+esc(recentFormation)+'</h2><p>'+next+' · punteggio medio '+val(a.recent_lineup?.average_probability)+' /100</p><p class="recent-comparison">'+recentChangeLabel+'</p><p class="hint">Questo campetto usa il solo breve periodo; la tabella della rosa mostra il punteggio combinato.</p></div><div><div class="recent-weights"><span><strong>65%</strong>Titolarità</span><span><strong>35%</strong>Minuti</span></div><div class="pitch-legend">Stesse regole per disponibilità, rientri, prior e sostituti d’emergenza. Modulo e ruoli ottimizzati con SciPy.</div></div></div><div class="football-pitch recent-pitch">'+recentPitch+'</div></article>';

    if(a.editorial_crosscheck){
      const check=a.editorial_crosscheck,card=document.createElement("article");card.className="panel lineup-crosscheck";
      card.innerHTML='<h2>Confronto con le probabili formazioni</h2><p>'+esc(check.message)+'</p>'+(check.differences?.length?'<ul>'+check.differences.map(row=>'<li><strong>'+esc(row.player)+'</strong> · '+(row.in_standard?'presente':'assente')+' nel modello standard · '+(row.in_recent?'presente':'assente')+' nel recente · stato nei dati: '+esc(row.current_status||'da verificare')+'</li>').join('')+'</ul>':check.status==='compared'?'<p>I due modelli includono i titolari editoriali riconciliati.</p>':'');
      $("#analysis-result").append(card);
    }
    if(a.calculation){
      const note=document.createElement("p");note.className="hint";note.setAttribute("role","status");
      note.textContent=(a.calculation.generated_at?"Analisi preparata il "+new Date(a.calculation.generated_at).toLocaleString("it-IT")+". ":"")+(a.calculation.message||"Aggiornata quando cambiano i dati o la disponibilità.");
      $("#analysis-result").prepend(note);
    }
    [[a.lineup,".lineup-board:not(.recent-lineup-board)"],[a.recent_lineup,".recent-lineup-board"]].forEach(([lineup,selector])=>{
      const panel=document.querySelector("#analysis-result "+selector);if(!panel||!lineup)return;
      if((lineup.starters||[]).length<11){const missing=document.createElement("p");missing.className="hint";missing.textContent="Formazione parziale: "+(lineup.starters||[]).length+" calciatori selezionati su 11. I posti non coperti restano da confermare; consulta le assenze segnalate.";panel.querySelector(".lineup-board-head").after(missing);}
      const history=lineup.formation_analysis||{};
      if(lineup.formation_is_fallback||lineup.formation_status==="insufficient_data"){
        panel.querySelector("h2").textContent=team+" · Modulo non stimabile";
        const warning=document.createElement("p");warning.className="job-health warning";
        warning.textContent="Dati tattici insufficienti: lo schema è indicativo e non costituisce una formazione confermata.";
        panel.querySelector(".lineup-board-head").after(warning);
      }
      if(history.latest_observation_date){const age=document.createElement("p");age.className="hint";age.textContent="Ultima formazione schierata disponibile: "+new Date(history.latest_observation_date+"T12:00:00").toLocaleDateString("it-IT")+".";panel.querySelector(".lineup-board-head").append(age)}
    });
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
        return '<tr><td><a class="player-link" data-player-id="'+player.id+'" data-team="'+esc(team)+'">'+esc(player.name)+'</a></td><td>'+esc(player.position)+'</td><td>'+tacticalRoleCell(p)+'</td><td>'+probabilityBar(p.starter_probability).replace('%',' /100')+'</td><td>'+esc(analysisStatus(p.current_status))+'</td><td>'+val(p.sample_size)+'</td><td>'+val(p.confidence)+'% · '+esc(p.confidence_label)+'</td><td>'+val(p.starts_3)+'%</td><td>'+val(p.minutes_3)+'%</td><td>'+val(p.minutes_5)+'%</td><td>'+val(p.recent_starts)+'%</td><td>'+val(p.starts_10)+'%</td><td>'+val(p.appearances_10)+'%</td><td>'+val(p.minutes_10)+'%</td><td>'+val(p.base_probability)+' /100</td></tr>';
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
async function loadStatistics(){const {team,p}=statsParams();$("#statistics-table").innerHTML='<div class="analysis-empty">Caricamento statistiche…</div>';try{const detail=await api(`/api/teams/${encodeURIComponent(team)}?season=${state.season}`);detail.roster.forEach(x=>state.playerMap[x.name]=x.id);let rows,cols;if(state.statsTab==="summary"){p.set("sort_by",$("#stats-sort").value);rows=await api(`/api/teams/${encodeURIComponent(team)}/summary?${p}`);cols=[["Giocatore","player",playerCell],["Ruolo","position"],["PG","appearances"],["Tit.","starts"],["Sub.","substitute_appearances"],["Minuti","minutes"],["Partite con min.","minutes_sample_size"],["Copertura min.","minutes_coverage",v=>v==null?"-":`${v}%`],["Media min.","average_minutes"],["% tit.","starter_percentage"],["Gol","goals"],["Rigori","penalty_goals"],["Assist","assists"],["Voto","average_rating"],["VT90","vt90"],["Parate","saves"],["NC","not_called"],["Inf.","injured"],["Squal.","suspended"],["Stato","current_status"]]}else if(state.statsTab==="matches"){const raw=$("#stats-sort").value,matchSort=["minutes","goals","penalty_goals","rating","saves","vt90"].includes(raw)?raw:"date";p.set("sort_by",matchSort);p.set("order","desc");rows=await api(`/api/teams/${encodeURIComponent(team)}/matches?${p}`);cols=[["Data","date"],["Giocatore","player",playerCell],["Partita","home_team",(v,r)=>`${esc(r.home_team)} – ${esc(r.away_team)}`],["Ris.","score"],["Competizione","competition"],["Titolare","starter",v=>v?"Sì":"No"],["Min.","minutes"],["Voto","rating"],["VT90","vt90"],["Gol","goals"],["Rigori","penalty_goals"],["Assist","assists"],["Parate","saves"],["Stato","absence_status"]]}else{const raw=$("#stats-sort").value,sofaSort=["minutes","goals","penalty_goals","assists","rating","saves"].includes(raw)?raw:"rating",sp=new URLSearchParams({team,season:state.season,sort_by:sofaSort,order:"desc",limit:"500"});if($("#stats-player").value)sp.set("player_name",$("#stats-player").value);rows=await api(`/api/api-football/stats?${sp}`);cols=[["Data","date"],["Partita","match"],["Giocatore","player",playerCell],["Min.","minutes"],["Gol","goals"],["Rigori","penalty_goals"],["Assist","assists"],["Voto","rating"],["VT90","vt90"],["Passaggi","passes_completed",(v,r)=>`${val(v)}/${val(r.passes_attempted)}`],["Errati","passes_failed"],["Chiave","key_passes"],["Tiri","shots"],["In porta","shots_on_target"],["Contrasti","tackles"],["Intercetti","interceptions"],["Duelli","duels_won"],["Parate","saves"]]}$("#statistics-table").innerHTML=table(rows,cols);bindPlayerLinks()}catch(e){$("#statistics-table").innerHTML=`<div class="analysis-empty">${esc(e.message)}</div>`}}
function playerCell(v){const id=state.playerMap[v],element=document.querySelector("#stats-team"),team=element?element.value:"";return id?`<a class="player-link" data-player-id="${id}" data-team="${esc(team)}">${esc(v)}</a>`:esc(v)}
function bindPlayerLinks(){document.querySelectorAll(".player-link").forEach(a=>a.onclick=()=>openPlayer(a.dataset.playerId,state.season,a.dataset.team||null))}
async function openPlayer(id,season=state.season,team=null){const modal=$("#player-modal");modal.classList.add("open");$("#player-content").innerHTML='<div class="analysis-empty">Caricamento profilo giocatore…</div>';try{const params=new URLSearchParams({season});if(team)params.set("team",team);const p=await api(`/api/players/${id}?${params}`),s=p.summary||{};$("#player-content").innerHTML=`<div class="player-header"><div><p class="eyebrow">${esc(p.team)} · ${esc(p.position)}</p><h1>${esc(p.name)}</h1></div><label>Stagione<select id="player-season">${p.seasons.map(x=>`<option ${x===p.season?"selected":""}>${esc(x)}</option>`).join("")}</select></label></div><div class="player-kpis">${[["Presenze",s.appearances],["Titolare",s.starts],["Minuti",s.minutes],["Gol",s.goals],["Rigori",s.penalty_goals],["Assist",s.assists],["Voto",s.average_rating],["Assenze",s.missed_matches]].map(x=>`<div class="player-kpi"><strong>${val(x[1])}</strong><span>${x[0]}</span></div>`).join("")}</div><div class="grid two"><article class="panel table-scroll"><p class="eyebrow">DETTAGLIO PARTITE</p>${table(p.appearances,[["Data","date"],["Partita","home_team",(v,r)=>`${esc(r.home_team)} – ${esc(r.away_team)}`],["Ris.","score"],["Tit.","starter",v=>v?"Sì":"No"],["Min.","minutes"],["Voto","rating"],["VT90","vt90"],["G","goals"],["Rig.","penalty_goals"],["A","assists"]])}</article><article class="panel table-scroll"><p class="eyebrow">API-FOOTBALL</p>${table(p.api_football,[["Data","date"],["Partita","match"],["Voto","rating"],["VT90","vt90"],["Pass.","passes_completed",(v,r)=>`${val(v)}/${val(r.passes_attempted)}`],["Tiri","shots"],["Contr.","tackles"],["Parate","saves"]])}</article></div><article class="panel table-scroll"><p class="eyebrow">PARTITE SALTATE</p>${table(p.missed_matches||[],[["Data","date"],["Partita","home_team",(v,r)=>`${esc(r.home_team)}  ${esc(r.away_team)}`],["Ris.","score"],["Competizione","competition"],["Motivo","reason"]])}</article><article class="panel"><p class="eyebrow">STORICO INFORTUNI</p>${table(p.injuries,[["Dal","start_date"],["Al","end_date"],["Tipo","injury_type"],["Giorni","days"],["Attivo","active",v=>v?badge("stale"):"No"],["Fonte","source"]])}</article>`;$("#player-season").onchange=e=>openPlayer(id,e.target.value,team)}catch(e){$("#player-content").innerHTML=`<div class="analysis-empty">${esc(e.message)}</div>`}}
const tools=[
 ["Aggiornamenti e importazioni","Fonti e storico","Gestisci le sincronizzazioni e consulta log ed errori.","imports"],
 ["Revisione voti VT90","Episodi individuali","Valuta gli episodi e controlla i voti pubblicati.","vt90-review"],
 ["Copertura e stato","Qualità dell’archivio","Verifica lo stato delle fonti e le ultime importazioni.","overview"],
 ["Accessi e limiti","Impostazioni del sito","Configura visibilità delle pagine, prove e limiti Basic.","account-settings"],
 ["Utilizzo del sito","Pagine e attività","Controlla visite, sessioni e uso delle nuove sezioni.","admin-analytics"],
 ["Archivio completo","Dati importati","Ispeziona i dati tecnici delle fonti senza avviare nuovi import.","football-data"]
];
async function loadTransfers(){
  const target=$("#transfers-table");
  const playerFilter=$("#transfer-player-filter");
  const fromFilter=$("#transfer-from-filter");
  const toFilter=$("#transfer-to-filter");
  target.innerHTML='<div class="analysis-empty">Caricamento trasferimenti...</div>';
  try{
    const rows=await api("/api/transfers?limit=1000");
    const options=values=>'<option value="">Tutte</option>'+[...new Set(values.filter(value=>value&&isSerieASelectionTeam(value)))].sort((a,b)=>a.localeCompare(b,"it")).map(value=>'<option value="'+esc(value)+'">'+esc(value)+'</option>').join("");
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
function renderTools(){$("#tool-grid").innerHTML=tools.map(t=>`<article class="tool-card"><span class="status-dot"></span><small>DISPONIBILE</small><h3>${t[0]}</h3><p>${t[2]}</p><div class="command">${t[1]}</div><div class="tool-actions"><button data-open="${t[3]}">Apri pagina</button></div></article>`).join("");document.querySelectorAll("[data-open]").forEach(b=>b.onclick=()=>showView(b.dataset.open))}
async function loadCommandCatalog(){const rows=await api("/api/commands");$("#cli-command").innerHTML=rows.map(x=>`<option>${esc(x)}</option>`).join("")}
async function runCommand(){try{const j=await api("/api/commands",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({command:$("#cli-command").value,arguments:$("#cli-arguments").value})});state.activeJob=j.id;toast("Comando avviato");showView("imports");await loadJobs();pollJob()}catch(e){toast(e.message)}}
let probableLineupsData=null;
function probableSourceLabel(key){
  const source=(probableLineupsData?.sources||[]).find(item=>item.key===key);
  return source?source.label:key;
}
const probableSourceCodes={gazzetta:"GAZ",fantacalcio:"FC",sosfanta:"SOS",sky:"SKY",corriere:"CDS",fantamaster:"FM"};
function sourceSignalCell(detail,availability){
  const available=availability===true||availability?.status==="available";
  if(!available)return '<td class="source-percentage source-signal source-unavailable" title="'+esc(availability?.reason||"La fonte non ha una formazione aggiornata per questa squadra e partita")+'"><span>Fonte non<br>disponibile</span></td>';
  const alternatives=detail?.alternatives||[];
  const chosen=detail?.selection_status==="starter"||(!detail?.selection_status&&detail?.status==="starter");
  const published=detail?.published_probability??(detail?.status==="published"?detail.value:null);
  let title="",main="";
  if(published!=null){main=esc(published)+"%";title="Percentuale pubblicata dalla fonte per questo calciatore.";}
  else if(chosen){main="100%";title="Indicato titolare dalla redazione, senza percentuale pubblicata. Il 100% rappresenta la scelta nell’undici, non una certezza.";}
  else if(detail?.status==="ballot"){main="Ball.";title="Ballottaggio senza percentuale pubblicata.";}
  else if(detail?.selection_status==="bench"||detail?.status==="bench"){main="Panc.";title="Giocatore indicato in panchina dalla fonte.";}
  else if(detail?.status==="unavailable"){main="Indisp.";title="Giocatore indicato come indisponibile dalla fonte.";}
  else {main=alternatives.length?"":"Non indicato";title="La fonte non indica questo calciatore tra i propri titolari.";}
  const alt=alternatives.map(item=>{
    const chance=item.published_probability!=null?" "+esc(item.published_probability)+"%":item.selection_status==="starter"?" 100%":"";
    const caption=item.basis==="published_ballot"?"Ball. ":"Alt. ";
    const explanation=item.basis==="published_ballot"?"Ballottaggio pubblicato dalla redazione.":"Alternativa ricavata dal confronto degli undici; non è un ballottaggio dichiarato dalla redazione.";
    return '<span class="source-alternative" title="'+esc(explanation)+'">'+caption+esc(item.player)+chance+'</span>';
  }).join("");
  return '<td class="source-percentage source-signal '+(chosen?"source-selected":alternatives.length?"source-contested":"source-not-selected")+
    (published==null&&chosen?" source-qualitative":"")+'" title="'+esc(title)+'">'+(main?'<strong>'+main+'</strong>':"")+alt+'</td>';
}
function renderProbableLineups(){
  if(!probableLineupsData)return;
  const fixtureFilter=$("#lineups-fixture").value;
  const teamFilter=$("#lineups-team").value;
  const query=$("#lineups-player").value.trim().toLowerCase();
  const fixtures=(probableLineupsData.fixtures||[]).filter(
    item=>!fixtureFilter||item.fixture===fixtureFilter
  );
  const allSourceColumns=(probableLineupsData.sources||[]).filter(s=>!["dazn","sportmediaset"].includes(s.key)).sort((a,b)=>Object.keys(probableSourceCodes).indexOf(a.key)-Object.keys(probableSourceCodes).indexOf(b.key));
  const cards=[];
  let legend=$("#lineups-legend");
  if(!legend){legend=document.createElement("p");legend.id="lineups-legend";legend.className="probable-source-legend";$("#lineups-sources").after(legend);}
  legend.innerHTML=allSourceColumns.map(source=>'<span><strong>'+esc(probableSourceCodes[source.key]||source.key)+'</strong> = '+esc(source.label)+'</span>').join(" · ")+
    '<br><span><strong>100%</strong> senza percentuale pubblicata = scelto titolare, non certezza. Le percentuali pubblicate restano quelle della fonte.</span>'+
    '<br><span><strong>Ball.</strong> = ballottaggio pubblicato; <strong>Alt.</strong> = alternativa ricavata confrontando gli undici. <strong>Non indicato</strong> = calciatore escluso dai titolari; <strong>Fonte non disponibile</strong> = nessun undici aggiornato utilizzabile per questa squadra.</span>';
  fixtures.forEach(fixture=>{
    const sourceColumns=allSourceColumns.slice().sort((a,b)=>Object.keys(probableSourceCodes).indexOf(a.key)-Object.keys(probableSourceCodes).indexOf(b.key));
    fixture.teams.filter(team=>!teamFilter||team.team===teamFilter).forEach(team=>{
      const tacticalLines=pitchLines(team.formation||"4-3-3",team.starters||[]);
      const players=(team.starters||[]).filter(player=>!query||player.player.toLowerCase().includes(query));
      if(query&&!players.length)return;
      const playerRows=tacticalLines.map(line=>{
        const linePlayers=line.players.filter(player=>!query||player.player.toLowerCase().includes(query));
        if(!linePlayers.length)return "";
        return '<tr class="formation-group"><td colspan="'+(sourceColumns.length+2)+'">'+esc(line.label)+'</td></tr>'+linePlayers.map(player=>{
          const sourceCells=sourceColumns.map(source=>{
            return sourceSignalCell(player.source_details?.[source.key],team.source_availability?.[source.key]||fixture.source_availability?.[source.key]);
          }).join("");
          return '<tr><td><strong>'+esc(player.player)+'</strong></td><td>'+probabilityBar(player.probability)+'</td>'+sourceCells+'</tr>';
        }).join("");
      }).join("");
      const evidence={official:"Formazione ufficiale",corroborated:"Fonti concordi",single_source:"Una sola fonte",disputed:"Fonti in disaccordo",insufficient_data:"Dati insufficienti"};
      const evidenceLabel=evidence[team.confidence]||evidence[team.status]||"Evidenza editoriale";
      const ballots=(team.ballots||[]).map(item=>
        '<li><strong>'+esc(item.first)+(item.first_probability!=null?' '+esc(item.first_probability)+'%':'')+'</strong><span> contro </span>'+esc(item.second)+(item.second_probability!=null?' '+esc(item.second_probability)+'%':'')+'</li>'
      ).join("");
      cards.push(
        '<article class="panel probable-team-card"><div class="panel-head"><div><p class="eyebrow">'+esc(fixture.fixture)+'</p><h2>'+esc(team.team)+'</h2></div><div class="formation-badges"><span class="badge active">Modulo '+esc(team.formation||"-")+'</span><span class="badge">'+(team.starters||[]).length+' titolari</span></div></div>'+
        '<div class="table-scroll"><table><thead><tr><th>Giocatore</th><th>Consenso</th>'+sourceColumns.map(source=>'<th scope="col"><abbr title="'+esc(source.label)+'">'+esc(probableSourceCodes[source.key]||source.label)+'</abbr></th>').join("")+'</tr></thead><tbody>'+(playerRows||'<tr><td colspan="'+(sourceColumns.length+2)+'">Probabile formazione non ancora disponibile per questa partita.</td></tr>')+'</tbody></table></div>'+
        '<details class="probable-notes"><summary>Indisponibili e infortunati</summary>'+((team.injuries||[]).length?'<ul>'+team.injuries.map(row=>'<li><strong>'+esc(row.player)+'</strong> · '+esc(row.reason)+' · '+esc(row.return_label)+'</li>').join('')+'</ul>':'<p>Nessuna assenza segnalata nei dati disponibili.</p>')+'</details>'+
        '<div class="probable-notes"><strong>'+esc(evidenceLabel)+'</strong><p>'+esc(team.notes)+'</p>'+(ballots?'<ul class="ballot-list">'+ballots+'</ul>':'')+'</div></article>'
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
  const teams=[...new Set(fixtures.flatMap(item=>item.teams.map(team=>team.team)))].filter(isSerieASelectionTeam).sort((a,b)=>a.localeCompare(b,"it"));
  $("#lineups-team").innerHTML='<option value="">Tutte le squadre</option>'+teams.map(team=>'<option>'+esc(team)+'</option>').join("");
  if([...$("#lineups-fixture").options].some(option=>option.value===oldFixture))$("#lineups-fixture").value=oldFixture;
  if([...$("#lineups-team").options].some(option=>option.value===oldTeam))$("#lineups-team").value=oldTeam;
}
async function loadProbableLineups(refresh=false){
  const refreshButton=$("#lineups-refresh"), refreshLabel=refreshButton?.textContent;
  if(refresh&&refreshButton?.disabled)return;
  if(refresh&&refreshButton){refreshButton.disabled=true;refreshButton.textContent="Controllo fonti…";}
  const target=$("#lineups-content");
  const meta=$("#lineups-meta");
  const showWarning=message=>{
    let notice=meta.querySelector("[data-lineups-warning]");
    if(!notice){
      notice=document.createElement("p");
      notice.dataset.lineupsWarning="";
      notice.className="job-health warning";
      notice.style.margin="10px 0 0";
      notice.setAttribute("role","status");
      meta.append(notice);
    }
    notice.textContent=message;
  };
  target.innerHTML='<div class="analysis-empty">'+(refresh?'Aggiornamento delle fonti in corso…':'Caricamento probabili formazioni…')+'</div>';
  try{
    probableLineupsData=await api(refresh?"/api/probable-lineups/refresh":"/api/probable-lineups",refresh?{method:"POST"}:{});
    populateProbableFilters();
    const date=new Date(probableLineupsData.generated_at);
    const stale=probableLineupsData.stale===true;
    const warning=probableLineupsData.warning;
    const age=probableLineupsData.cache_age_seconds;
    const generated=probableLineupsData.generated_at&&!Number.isNaN(date.getTime())
      ? "ultimo controllo fonti "+date.toLocaleString("it-IT") : "aggiornamento non disponibile";
    meta.textContent=(probableLineupsData.fixtures||[]).length+" partite · "+generated;
    if(stale&&warning)showWarning(warning);
    if(Number.isInteger(age)&&age>=0)meta.append(" · cache di "+(age<60?age+" s":Math.floor(age/60)+" min"));
    $("#lineups-sources").innerHTML=(probableLineupsData.sources||[]).slice().sort((a,b)=>Object.keys(probableSourceCodes).indexOf(a.key)-Object.keys(probableSourceCodes).indexOf(b.key)).map(source=>
      '<a class="source-status '+esc(source.status)+'" title="'+esc(source.label)+'" href="'+esc(source.url)+'" target="_blank" rel="noopener">'+
      '<span class="source-status-dot"></span><span class="source-status-copy"><strong>'+esc(probableSourceCodes[source.key]||source.label)+'</strong>'+
      '<small>'+(source.status==="ok"?"Fonte consultata: disponibilità indicata per ogni partita":source.status==="stale"?"Pubblicazione precedente: in attesa di aggiornamento":"Non disponibile · esclusa dal consenso")+'</small></span>'+
      '<span class="source-open">Apri fonte ↗</span></a>'
    ).join("");
    renderProbableLineups();
    if(probableLineupsData.refresh_status==="checked_no_current_lineups"){const message=document.createElement("p");message.className="hint";message.textContent=probableLineupsData.message;meta.append(message);if(refresh)toast(probableLineupsData.message);}
    else if(refresh&&!stale&&!warning)toast("Probabili formazioni aggiornate");
  }catch(error){
    if(refresh)showWarning("Aggiornamento non riuscito. "+error.message);
    target.innerHTML='<div class="analysis-empty">'+esc(error.message)+'</div>';
  }finally{if(refresh&&refreshButton){refreshButton.disabled=false;refreshButton.textContent=refreshLabel;}}
}
$("#lineups-fixture").onchange=renderProbableLineups;
$("#lineups-team").onchange=renderProbableLineups;
$("#lineups-player").oninput=renderProbableLineups;
$("#lineups-refresh").onclick=()=>loadProbableLineups(true);
window.trackPageview=view=>fetch("/api/analytics/pageview",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({view})}).catch(()=>{});
function showView(id){
if(!state.user)return;
if(state.user.role!=="admin"&&["overview","imports","tactical-roles","tools","admin-users","admin-analytics","vt90-review","vt90-publication","football-data"].includes(id))return;
fetch("/api/analytics/pageview",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({view:id})}).catch(()=>{});if(id==="imports")$("#import-season-label").textContent=state.season;document.querySelectorAll(".view").forEach(v=>v.classList.toggle("active",v.id===id));document.querySelectorAll(".nav").forEach(n=>n.classList.toggle("active",n.dataset.view===id));const activeMenu=document.querySelector(".sidebar .nav.active")?.closest("details");if(activeMenu)activeMenu.open=true;$("#page-title").textContent={"managed-leagues":"Le mie leghe","vt90-publication":"Pubblicazione VT90",overview:"Panoramica",imports:"Importazioni",teams:"Squadre",statistics:"Statistiche",analysis:"Analisi Tattica90",fantacalcio:"Tattica Listone","tactical-roles":"Ruoli Tattici",transfers:"Trasferimenti Serie A",tools:"Strumenti","account-settings":"Impostazioni","admin-users":"Utenti","admin-analytics":"Analytics","probable-lineups":"Probabili formazioni","player-form":"Forma calciatori"}[id]||"Tattica 90";if(id==="imports")loadJobs();if(id==="statistics")loadStatistics();if(id==="transfers")loadTransfers()}
async function loadSeasons(){
  const rows=await api("/api/seasons");
  const select=$("#season");
  select.innerHTML=rows.map(row=>'<option value="'+esc(row.value)+'">'+esc(row.label)+(row.is_next?" � prossima stagione":"")+"</option>").join("");
  const chosen=rows.find(row=>row.is_current)||rows[0];
  state.season=chosen.value;
  select.value=chosen.value;
}
document.querySelectorAll(".nav").forEach(n=>n.onclick=()=>showView(n.dataset.view));$("#reset-import-filters").onclick=resetImportFilters;$("#stop-all-jobs").onclick=cancelAllJobs;document.querySelectorAll(".job-start").forEach(b=>b.onclick=()=>startJob(b.dataset.kind));document.querySelectorAll(".tab").forEach(b=>b.onclick=()=>{state.statsTab=b.dataset.tab;document.querySelectorAll(".tab").forEach(x=>x.classList.toggle("active",x===b));loadStatistics()});$("#team-search").oninput=renderTeams;$("#run-analysis").onclick=runAnalysis;$("#load-stats").onclick=loadStatistics;$("#run-command").onclick=runCommand;$("#close-player").onclick=()=>$("#player-modal").classList.remove("open");$("#player-modal").onclick=e=>{if(e.target.id==="player-modal")e.currentTarget.classList.remove("open")};$("#season").onchange=async e=>{state.season=e.target.value;try{await Promise.all([loadOverview(),loadTeams()]);const active=document.querySelector(".view.active");if(active)showView(active.id);if(typeof fcState!=="undefined"){fcState.loaded=false;if(active?.id==="fantacalcio")await loadFantacalcio()}}catch(error){toast(error.message)}};$("#refresh").onclick=()=>Promise.all([loadOverview(),loadTeams()]).then(()=>toast("Dati aggiornati")).catch(error=>toast(error.message));renderTools();accountReady.then(account=>loadSeasons().then(()=>Promise.all([
  account.user.role==="admin"?loadOverview():Promise.resolve(),
  loadTeams(),
  account.user.role==="admin"?loadCommandCatalog():Promise.resolve()
]))).catch(e=>toast(e.message));


window.addEventListener("DOMContentLoaded",()=>{
  const logout=document.querySelector("#logout");
  if(!logout)return;
  logout.addEventListener("click",async()=>{
    if(state.user?.role==="guest"){window.location.assign("/?login=1");return;}
    logout.disabled=true;
    try{await window.fantagentSignOut();window.location.assign("/");}
    catch(error){logout.disabled=false;toast(error.message||"Uscita non riuscita. Riprova.");}
  });
});

async function loadAdminUsers(){
  const rows=await api("/api/admin/users");
  const target=document.querySelector("#admin-users-table");
  target.innerHTML='<table><thead><tr><th>Account</th><th>Piano</th><th>Ruolo</th><th>Stato</th><th>Ultimo accesso</th><th></th></tr></thead><tbody>'+rows.map(row=>'<tr><td><strong>'+esc(row.display_name||"")+'</strong><br><small>'+esc(row.email)+'</small></td><td><select data-field="plan" data-user-id="'+row.id+'"><option value="scout" '+(row.plan==="scout"?"selected":"")+'>Basic</option><option value="pro" '+(row.plan==="pro"?"selected":"")+'>Premium</option><option value="admin" '+(row.plan==="admin"?"selected":"")+'>Admin</option></select></td><td><select data-field="role" data-user-id="'+row.id+'"><option value="user" '+(row.role==="user"?"selected":"")+'>Utente</option><option value="admin" '+(row.role==="admin"?"selected":"")+'>Admin</option></select></td><td><select data-field="status" data-user-id="'+row.id+'"><option value="active" '+(row.status!=="suspended"?"selected":"")+'>Attivo</option><option value="suspended" '+(row.status==="suspended"?"selected":"")+'>Sospeso</option></select></td><td>'+esc(row.last_login_at||"Mai")+'</td><td><button class="secondary admin-user-save" data-user-id="'+row.id+'">Salva</button></td></tr>').join('')+'</tbody></table>';
  target.querySelectorAll(".admin-user-save").forEach(button=>button.onclick=async()=>{
    const id=button.dataset.userId;
    const values={};
    target.querySelectorAll('[data-user-id="'+id+'"]').forEach(input=>{if(input.dataset.field)values[input.dataset.field]=input.value});
    try{await api("/api/admin/users/"+id,{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify(values)});toast("Utente aggiornato");await loadAdminUsers()}catch(error){toast(error.message)}
  });
}

async function loadAdminAnalytics(){
  const data=await api("/api/admin/analytics?days="+document.querySelector("#analytics-window").value);
  const totals=data.totals;
  document.querySelector("#admin-analytics-metrics").innerHTML=[
    ["Utenti attivi",totals.active_users_15m,"ultimi 15 min"],["Sessioni attive",totals.active_sessions_15m,"ultimi 15 min"],["Account totali",totals.total_users,totals.verified_users+" verificati"],["Eventi",totals.events,"finestra selezionata"]
  ].map(item=>'<article class="metric"><small>'+item[0]+'</small><strong>'+item[1]+'</strong><span>'+item[2]+'</span></article>').join('');
  document.querySelector("#analytics-pages").innerHTML='<table><thead><tr><th>Percorso</th><th>Visite</th><th>Utenti</th></tr></thead><tbody>'+data.top_pages.map(row=>'<tr><td>'+esc(row.label||row.path)+'</td><td>'+row.views+'</td><td>'+row.users+'</td></tr>').join('')+'</tbody></table>';
  document.querySelector("#analytics-daily").innerHTML='<table><thead><tr><th>Giorno</th><th>Utenti</th><th>Sessioni</th><th>Eventi</th></tr></thead><tbody>'+data.daily.map(row=>'<tr><td>'+esc(row.day)+'</td><td>'+row.users+'</td><td>'+row.sessions+'</td><td>'+row.events+'</td></tr>').join('')+'</tbody></table>';
  document.querySelector("#analytics-recent").innerHTML='<table><thead><tr><th>Quando</th><th>Utente</th><th>Metodo</th><th>Percorso</th><th>Esito</th><th>ms</th></tr></thead><tbody>'+data.recent.map(row=>'<tr><td>'+esc(row.created_at)+'</td><td>'+esc(row.display_name||"Anonimo")+'</td><td>'+esc(row.method)+'</td><td>'+esc(row.path)+'</td><td>'+row.status_code+'</td><td>'+row.duration_ms+'</td></tr>').join('')+'</tbody></table>';
}

window.addEventListener("DOMContentLoaded",async()=>{
  try{
    const account=await accountReady;
    if(account.user.role!=="admin"){
      document.querySelectorAll("[data-admin-only]").forEach(item=>item.hidden=true);
      showView(account.access?.audience==="guest" ? (account.access.allowed_pages.find(id=>id!=="player-profile")||"current-season") : (account.access?.allowed_pages.includes("fantacalcio")?"fantacalcio":account.access?.allowed_pages.find(id=>id!=="player-profile")||"current-season"));
    }else{
      document.querySelectorAll("[data-admin-only]").forEach(item=>item.removeAttribute("data-admin-only"));
    }
    const requestedView=new URLSearchParams(location.search).get("view");
    if(requestedView&&account.access?.allowed_pages?.includes(requestedView))showView(requestedView);
    const premium=account.user.role==="admin"||["pro","premium"].includes(account.user.plan);
    if(premium)document.querySelectorAll("[data-premium-only]").forEach(item=>item.removeAttribute("data-premium-only"));
    else if(account.user.role!=="guest"){
      const note=document.createElement("p");note.className="hint";
      note.textContent="Piano Basic: prova Crea rosa e Valuta rosa con i limiti indicati nei rispettivi tab. Con Premium tutte le funzioni rosa sono illimitate.";
      document.querySelector(".fc-tabs").after(note);
    }
    const eyebrow=document.querySelector("header .eyebrow");
    if(eyebrow)eyebrow.textContent=account.user.role==="admin"?"CENTRO OPERATIVO":"IL TUO FANTACALCIO";
    const plan=document.querySelector("#account-plan");
    if(plan)plan.textContent=account.user.role==="admin"?"Admin":account.user.role==="guest"?"Ospite":premium?"Premium":"Basic";
    const adminNav=document.querySelector('[data-view="admin-users"]');
    if(adminNav) adminNav.addEventListener("click",loadAdminUsers);
    const analyticsNav=document.querySelector('[data-view="admin-analytics"]');
    if(analyticsNav) analyticsNav.addEventListener("click",loadAdminAnalytics);
    const analyticsWindow=document.querySelector("#analytics-window");
    if(analyticsWindow) analyticsWindow.onchange=loadAdminAnalytics;
  }catch(error){document.querySelectorAll("[data-admin-only]").forEach(item=>item.hidden=true)}
});
window.addEventListener("DOMContentLoaded",async()=>{
  const form=document.querySelector("#account-preferences-form");
  if(!form)return;
  try{
    const account=await accountReady;
    if(account.user.role==="guest")return;
    const workspace=document.querySelector("#workspace-name");
    const favorite=document.querySelector("#favorite-team");
    workspace.value=account.user.workspace_name||"";
    const teams=await api("/api/teams?season="+state.season);
    favorite.innerHTML='<option value="">Nessuna squadra preferita</option>'+teams.map(team=>'<option value="'+esc(team.name)+'">'+esc(team.name)+'</option>').join("");
    favorite.value=account.user.favorite_team||"";
    form.onsubmit=async event=>{
      event.preventDefault();
      const message=document.querySelector("#preferences-message");
      try{
        await api("/api/account/preferences",{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify({workspace_name:workspace.value,favorite_team:favorite.value})});
        const badge=document.querySelector("#account-workspace");if(badge){badge.textContent=workspace.value||"Workspace";badge.title=favorite.value?"Squadra preferita: "+favorite.value:"Nessuna squadra preferita"}
        message.textContent="Preferenze salvate.";toast("Preferenze aggiornate");
      }catch(error){message.textContent=error.message}
    };
  }catch(error){form.innerHTML="<p>Impossibile caricare le impostazioni.</p>"}
});
