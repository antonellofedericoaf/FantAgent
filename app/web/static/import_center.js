/* Daily imports, persistent schedules and operational overview. */
(() => {
  const q = s => document.querySelector(s);
  const labels = {api_football:"API-Football",sofascore:"SofaScore",diretta:"Diretta",fantacalcio:"Fantacalcio.it",probable_lineups:"Probabili formazioni"};
  const descriptions = {
    api_football:"Calendario, risultati, statistiche delle partite e stagionali, classifiche individuali, squadre, rose, trasferimenti e infortuni. Ricalcolo VT90 al termine.",
    sofascore:"Episodi VT90 e statistiche aggiuntive delle partite recenti, quando disponibili.",
    diretta:"Rose e voti delle partite recenti. Recuperi mirati con presenze API-Football e tentativi distanziati; storico recuperabile separatamente.",
    fantacalcio:"Nuove istantanee di quotazioni e statistiche ufficiali.",
    probable_lineups:"Controlla tutte le fonti editoriali per le prossime gare."
  };
  const statuses = {queued:"In attesa",running:"In corso",completed:"Completato",partial:"Parziale",failed:"Errore",cancelled:"Interrotto",interrupted:"Interrotto",skipped:"Saltato",disabled:"Disattivato",quota_paused:"Limite API raggiunto",ok:"Disponibile"};
  const days = ["Lun","Mar","Mer","Gio","Ven","Sab","Dom"];
  let model = {schedules:[],runs:[]}, editing = null, selected = null, loading = false;
  const stamp = value => value ? new Date(value).toLocaleString("it-IT",{timeZone:"Europe/Rome",dateStyle:"short",timeStyle:"short"}) : "Mai eseguito";
  const status = value => '<span class="badge '+(["completed","ok"].includes(value)?"ready":["failed","partial","interrupted"].includes(value)?"partial":"waiting")+'">'+esc(statuses[value]||value)+'</span>';
  const busy = row => ["queued","running"].includes(row.status);
  function stageText(stage,run){
    if(stage.status!=="quota_paused")return statuses[stage.status]||stage.status;
    const r=stage.result||{},reason=r.stop_reason||(r.requests_remaining===0?"daily":r.requests_remaining>0&&r.requests_made>=(run.config?.max_requests||120)?"run_limit":"quota");
    return reason==="daily"?"Quota giornaliera esaurita":reason==="run_limit"?"Limite del singolo avvio raggiunto":reason==="minute"?"Pausa per limite al minuto":"Pausa per limite API";
  }
  const stageBadge=(s,r)=>status(s.status).replace(esc(statuses[s.status]||s.status),esc(stageText(s,r)));

  async function send(path, method, body) {
    return api("/api/admin/imports"+path,{method,headers:{"Content-Type":"application/json"},...(body?{body:JSON.stringify(body)}:{})});
  }
  function config() {
    const number = (id,fallback) => q(id).value===""?fallback:Number(q(id).value);
    return {sources:[...document.querySelectorAll("[data-daily-source]:checked")].map(n=>n.value),
      days:number("#daily-days",7),event_limit:number("#daily-events",3),max_requests:7500,
      team_limit:number("#daily-teams",null),player_limit:number("#daily-players",null),
      delay:number("#daily-delay",2),team_delay:number("#daily-team-delay",3),include_cups:q("#daily-cups").checked,
      diretta_history_repair:q("#daily-diretta-history").checked,diretta_force_ratings:q("#daily-diretta-force").checked};
  }
  function summary(c=config()) {
    return c.sources.map(s=>labels[s]).join(" · ")+" — ultimi "+c.days+" giorni, fino a "+c.event_limit+
      " partite recenti per squadra; API-Football: massimo 7.500 richieste al giorno condivise tra tutti gli avvii; "+(c.team_limit||"tutte le")+" squadre."+
      (c.sources.includes("diretta")?" Diretta: "+(c.diretta_history_repair?"includi lacune storiche":"recuperi recenti")+
        (c.diretta_force_ratings?", forza controllo voti.":", rispetta attesa tra tentativi."):"");
  }
  function updateSummary() {
    q("#daily-summary").textContent=summary();
    q("#daily-start").disabled=!config().sources.length;
    q("#schedule-config").textContent="Configurazione da salvare: "+summary();
  }
  function applyConfig(c) {
    document.querySelectorAll("[data-daily-source]").forEach(n=>n.checked=c.sources.includes(n.value));
    for(const [id,key] of [["days","days"],["events","event_limit"],["budget","max_requests"],["teams","team_limit"],
      ["players","player_limit"],["delay","delay"],["team-delay","team_delay"]])q("#daily-"+id).value=key==="max_requests"?7500:(c[key]??"");
    q("#daily-cups").checked=c.include_cups;
    q("#daily-diretta-history").checked=!!c.diretta_history_repair;
    q("#daily-diretta-force").checked=!!c.diretta_force_ratings;
    updateSummary();
  }
  async function launch(c=config(), season=state.season) {
    try {
      if(!c.sources.length)throw Error("Seleziona almeno una fonte.");
      const row=await send("/runs","POST",{config:c,season});
      selected=row.id;
      showView("imports");
      q("#workflow-log-panel").open=true;
      await load();
      await log();
      toast("Aggiornamento avviato");
    } catch(error) { toast(error.message); }
  }
  function resetSchedule() {
    editing=null;q("#schedule-name").value="";q("#schedule-times").value="08:00, 15:00, 23:30";
    q("#schedule-enabled").checked=false;q("#schedule-current").checked=true;
    document.querySelectorAll("[data-schedule-day]").forEach(n=>n.checked=true);
    q("#schedule-form button[type=submit]").textContent="Salva programma";
    updateSummary();
  }
  async function saveSchedule(event) {
    event.preventDefault();
    const body={name:q("#schedule-name").value.trim(),times:q("#schedule-times").value.split(",").map(t=>t.trim()).filter(Boolean),
      weekdays:[...document.querySelectorAll("[data-schedule-day]:checked")].map(n=>Number(n.value)),
      enabled:q("#schedule-enabled").checked,season:q("#schedule-current").checked?null:state.season,config:config()};
    try {
      await send("/schedules"+(editing?"/"+editing:""),editing?"PUT":"POST",body);
      resetSchedule();await load();toast("Programma salvato");
    } catch(error) {toast(error.message);}
  }
  function render() {
    const quota=model.api_quota;
    if(q("#api-daily-status"))q("#api-daily-status").textContent=quota?"API-Football oggi: "+quota.used.toLocaleString("it-IT")+" / 7.500 richieste conteggiate · "+quota.remaining.toLocaleString("it-IT")+" disponibili. Reset: "+stamp(quota.resets_at)+".":"Il limite di 7.500 richieste giornaliere riguarda solo API-Football.";
    q("#import-schedules").innerHTML=model.schedules.length?model.schedules.map(s=>
      '<article class="schedule-row"><div><strong>'+esc(s.name)+'</strong> '+status(s.enabled?"ok":"disabled")+
      '<p>'+esc(s.weekdays.map(i=>days[i]).join(", ")+" · "+s.times.join(", ")+" · "+(s.season||"Stagione corrente"))+
      '</p><small>'+esc(summary(s.config))+'</small><p>Prossima esecuzione: '+(s.enabled?esc(stamp(s.next_run_at)):"in pausa")+
      '</p></div><div class="import-button-group"><button class="secondary" data-schedule-edit="'+s.id+'">Modifica</button>'+
      '<button class="secondary" data-schedule-toggle="'+s.id+'">'+(s.enabled?"Pausa":"Attiva")+'</button>'+
      '<button class="secondary" data-schedule-run="'+s.id+'">Esegui ora</button>'+
      '<button class="secondary" data-schedule-delete="'+s.id+'">Elimina</button></div></article>').join(""):
      '<p class="hint">Nessun programma. Scegli fonti, giorni e orari, poi salva.</p>';
    const runs=model.runs.filter(r=>r.season===state.season);
    q("#workflow-history").innerHTML=runs.length?runs.slice(0,15).map(r=>
      '<article class="workflow-run"><div class="panel-head"><button class="run-select" data-run="'+r.id+'">'+esc(r.schedule_name||"Avvio manuale")+
      ' · '+esc(stamp(r.started_at))+'</button>'+status(r.status)+(busy(r)?'<button class="secondary" data-run-cancel="'+r.id+'">Interrompi</button>':"")+
      '</div><div class="workflow-stages">'+(r.stages||[]).map(s=>'<span>'+esc(s.label)+' '+stageBadge(s,r)+'</span>').join("")+
      '</div>'+(r.message?'<p>'+esc(r.message)+'</p>':"")+'</article>').join(""):'<p class="hint">Le esecuzioni avviate dal nuovo centro compariranno qui, con il risultato di ogni fonte.</p>';
    q("#daily-start").disabled=model.runs.some(busy)||!config().sources.length;
  }
  async function log() {
    if(!selected)return;
    const row=await api("/api/admin/imports/runs/"+selected);
    q("#workflow-log").textContent=(row.stages||[]).map(s=>(s.label||s.source)+": "+stageText(s,row)+
      (s.result?.message?" — "+s.result.message:"")+(s.message?" — "+s.message:"")).join("\n")+"\n\n"+(row.log||"In attesa di output…");
  }
  async function load() {
    if(loading||state.user?.role!=="admin")return;
    loading=true;
    try {model=await api("/api/admin/imports");render();if(selected&&q("#workflow-log-panel").open)await log();}
    finally {loading=false;}
  }
  async function overview() {
    if(state.user?.role!=="admin")return;
    const [d,current]=await Promise.all([api("/api/overview?season="+encodeURIComponent(state.season)),api("/api/admin/imports")]);
    model=current;
    const runs=model.runs.filter(r=>r.season===state.season);
    const latestSuccess=model.runs.filter(r=>r.status==="completed"&&r.finished_at)[0];
    q("#last-update").textContent=latestSuccess?"Ultimo import: "+stamp(latestSuccess.finished_at):"Consulta lo stato delle singole fonti";
    const metricLabels={teams:"Squadre Serie A in archivio",active_players:"Giocatori registrati in Serie A",matches:"Partite in archivio",advanced_stats:"Presenze con statistiche avanzate",active_injuries:"Infortuni aperti nelle rose attuali"};
    const sources=Object.entries(labels).map(([key,label])=>{
      const run=runs.find(r=>(r.stages||[]).some(s=>s.source===key));
      const stage=run?.stages.find(s=>s.source===key);
      const old=(model.source_activity||[]).find(s=>s.source===key&&s.season===state.season)||(d.imports||[]).find(s=>s.source===key);
      const updated=stage?.finished_at||stage?.started_at||old?.updated_at;
      const maxHours={api_football:12,sofascore:24,diretta:48,fantacalcio:192,probable_lineups:6}[key];
      const outdated=updated&&(Date.now()-new Date(updated).getTime())>maxHours*3600000;
      return '<article class="source-health"><strong>'+esc(label)+'</strong>'+
        (stage?stageBadge(stage,run):old?status(old.status):'<span class="badge waiting">Da verificare</span>')+
        (outdated?'<span class="badge partial">Da aggiornare</span>':"")+
        '<p>'+(stage?esc(stamp(stage.finished_at||stage.started_at)):old?esc(stamp(old.updated_at)):"Nessun esito registrato nel centro")+
        '</p><button class="secondary" data-open-source="'+key+'">Apri importazioni</button></article>';
    }).join("");
    const active=model.runs.filter(busy);
    const next=model.schedules.filter(s=>s.enabled&&s.next_run_at).sort((a,b)=>new Date(a.next_run_at)-new Date(b.next_run_at));
    q("#overview").innerHTML='<article class="panel import-overview-intro"><p class="eyebrow">CENTRO OPERATIVO · '+esc(state.season)+
      '</p><h2>Controlla i dati, poi scegli cosa aggiornare</h2><p>Qui trovi gli esiti delle fonti, gli aggiornamenti in corso e i prossimi orari. “Aggiorna vista” rilegge lo stato; per scaricare dati usa Importazioni.</p>'+
      '<button class="primary" data-open-imports>Apri aggiornamento quotidiano</button></article>'+
      '<div class="metrics">'+Object.entries(d.counts).map(([k,v])=>'<div class="metric"><strong>'+v+'</strong><span>'+esc(metricLabels[k])+'</span></div>').join("")+
      '</div><article class="panel"><h2>Stato delle fonti</h2><div class="source-health-grid">'+sources+'</div></article>'+
      '<div class="grid two"><article class="panel"><h2>In esecuzione</h2>'+
      (active.length?active.map(r=>'<p>'+esc(r.schedule_name||"Aggiornamento manuale")+' · '+status(r.status)+
        ' <button class="secondary" data-show-run="'+r.id+'">Apri avanzamento</button></p>').join(""):'<p>Nessun aggiornamento globale attivo.</p>')+
      '<p class="hint">I processi mirati e lo storico manuale si trovano in Importazioni.</p></article>'+
      '<article class="panel"><h2>Prossime esecuzioni</h2>'+(next.length?next.slice(0,5).map(s=>'<p><strong>'+esc(s.name)+'</strong><br>'+esc(stamp(s.next_run_at))+
        ' · '+esc(s.config.sources.map(k=>labels[k]).join(", "))+'</p>').join(""):'<p>Nessun programma attivo.</p>')+
      '<button class="secondary" data-open-imports>Gestisci programmi</button></article></div>'+
      '<details class="panel"><summary>Copertura degli import precedenti</summary>'+
      table(d.imports,[["Fonte","source"],["Stagione","season"],["Stato","status",v=>status(v)],["Complete","completed"],["Parziali","partial"],["Aggiornato","updated_at",v=>esc(stamp(v))]])+'</details>';
  }
  q("#daily-sources").innerHTML=Object.entries(labels).map(([key,label])=>
    '<label class="daily-source"><span><input type="checkbox" data-daily-source value="'+key+'" '+"checked"+
    '><strong>'+esc(label)+'</strong></span><small>'+esc(descriptions[key])+'</small></label>').join("");
  q("#schedule-days").innerHTML=days.map((day,i)=>'<label class="check-label"><input data-schedule-day type="checkbox" value="'+i+'" checked>'+day+'</label>').join("");
  q("#daily-start").onclick=()=>launch();
  q("#import-open-vt90").onclick=()=>showView("vt90");
  q("#schedule-form").onsubmit=saveSchedule;
  q("#schedule-reset").onclick=resetSchedule;
  q("#schedule-new").onclick=()=>{resetSchedule();q("#schedule-name").focus();};
  q(".import-daily").addEventListener("input",updateSummary);
  q(".import-daily").addEventListener("change",updateSummary);
  document.addEventListener("click",async event=>{
    const target=event.target.closest("button");
    if(!target)return;
    try {
      if(target.hasAttribute("data-open-imports")||target.hasAttribute("data-open-source")){
        if(target.dataset.openSource)applyConfig({...config(),sources:[target.dataset.openSource]});
        showView("imports");q(".import-daily").scrollIntoView({behavior:"smooth"});await load();
      }
      const id=target.dataset.scheduleEdit||target.dataset.scheduleToggle||target.dataset.scheduleDelete||target.dataset.scheduleRun;
      if(id){
        const row=model.schedules.find(s=>s.id===id);
        if(!row)return;
        if(target.dataset.scheduleEdit){
          editing=id;applyConfig(row.config);q("#schedule-name").value=row.name;q("#schedule-times").value=row.times.join(", ");
          q("#schedule-enabled").checked=row.enabled;q("#schedule-current").checked=!row.season;
          if(row.season){state.season=row.season;q("#season").value=row.season;q("#import-season-label").textContent=row.season;}
          document.querySelectorAll("[data-schedule-day]").forEach(n=>n.checked=row.weekdays.includes(Number(n.value)));
          q("#schedule-form button[type=submit]").textContent="Salva modifiche";
          q("#schedule-form").scrollIntoView({behavior:"smooth"});
        } else if(target.dataset.scheduleToggle){
          await send("/schedules/"+id,"PUT",{...row,enabled:!row.enabled});await load();
        } else if(target.dataset.scheduleDelete){
          if(confirm("Eliminare il programma “"+row.name+"”? Lo storico resta disponibile.")){await send("/schedules/"+id,"DELETE");await load();}
        } else {await launch(row.config,row.season);}
      }
      if(target.dataset.run||target.dataset.showRun){
        selected=target.dataset.run||target.dataset.showRun;showView("imports");q("#workflow-log-panel").open=true;
        await log();q("#workflow-log-panel").scrollIntoView({behavior:"smooth"});
      }
      if(target.dataset.runCancel&&confirm("Interrompere l’aggiornamento? I dati già salvati restano disponibili.")){
        await send("/runs/"+target.dataset.runCancel+"/cancel","POST");await load();
      }
    } catch(error){toast(error.message);}
  });
  window.importCenter={overview,load,launch};
  updateSummary();
  function organizeMenu(){
    const nav=q(".sidebar nav");
    const definitions=[
      ["consult","Consultazione",["current-season","league-simulator","teams","statistics","fantacalcio","transfers"]],
      ["analysis","Analisi",["analysis","probable-lineups","player-form","vt90"]],
      ["account","Account",["account-settings"]],
      ["admin","Amministrazione",["overview","imports","vt90-review","tools","admin-analytics","admin-users","football-data"]]
    ];
    for(const [key,label,views] of definitions){
      let group=nav.querySelector('[data-menu-group="'+key+'"]');
      if(!group){group=document.createElement("details");group.dataset.menuGroup=key;group.open=innerWidth>900?(key==="admin"||key==="consult"):key==="admin";
        const title=document.createElement("summary");title.textContent=label;group.append(title);nav.append(group);}
      for(const view of views){const button=nav.querySelector('.nav[data-view="'+view+'"]');if(button&&button.parentElement!==group)group.append(button);}
      group.hidden=![...group.querySelectorAll(".nav")].some(n=>!n.hidden&&n.style.display!=="none"&&(!n.hasAttribute("data-admin-only")||state.user?.role==="admin"));
    }
  }
  accountReady.then(async account=>{
    organizeMenu();
    new MutationObserver(organizeMenu).observe(q(".sidebar nav"),{childList:true});
    if(account.user.role==="admin"){await load();if(q("#overview").classList.contains("active"))await overview();}
  }).catch(error=>toast(error.message));
  setInterval(()=>{
    if(state.user?.role!=="admin"||document.hidden)return;
    if(q("#imports").classList.contains("active"))load().catch(()=>{});
    else if(q("#overview").classList.contains("active")&&model.runs.some(busy))overview().catch(()=>{});
  },5000);
  q("#season").addEventListener("change",()=>load().catch(error=>toast(error.message)));
})();
