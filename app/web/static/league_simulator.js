(() => {
 'use strict';
 function showUsage(account){
  const node=document.getElementById('sim-trial-usage');if(!node)return;
  const usage=account.entitlements?.league_simulation;
  node.textContent=account.user?.role==='guest'?'Prova pubblica: una partita per caricamento.':
   account.entitlements?.premium?'Simulazioni senza il limite di prova Basic.':
   usage?usage.remaining+' di '+usage.limit+' simulazioni distinte Basic ancora disponibili per account. Correzioni e ricalcoli della stessa partita non consumano altre prove.':'';
 }
 accountReady.then(showUsage);
 window.addEventListener('api:response',e=>{
  if(String(e.detail?.url||'').split('?')[0]==='/api/account')showUsage(e.detail.data);
  if(e.detail?.data?.simulation_usage)api('/api/account').catch(()=>{});
 });
 const ui=window.LeagueSimulatorUI,esc=ui.esc,num=ui.num,ruleUi=window.LeagueSimulatorRules;
 const root=document.createElement('section');root.id='league-simulator';root.className='view';
 root.innerHTML='<article class="panel"><p class="eyebrow">LA TUA LEGA, I VOTI VT90</p><h2>Carica la partita, guarda il confronto</h2><p>Carica Excel/CSV di Leghe Fantacalcio o uno screenshot: abbiniamo i calciatori e mostriamo subito i voti delle due squadre. Ti chiediamo di intervenire soltanto sui dati dubbi.</p><p class="hint">Classic e Mantra · massimo 4 MB e 20 partite. OCR locale per PNG/JPEG. Configura il sistema di gioco e i modificatori della tua lega. Le sostituzioni seguono l’ordine della panchina.</p><p id="sim-trial-usage" class="hint" role="status"></p><form id="sim-form"><div class="sim-fields"><label>Cambio modulo<select id="sim-substitution-mode"><option value="traditional">No · solo stesso ruolo</option><option value="hybrid">Sì · prima stesso ruolo (Hybrid)</option><option value="dynamic">Sì · ordine panchina (Dynamic)</option></select></label><label>Max sostituzioni<select id="sim-subs"><option>1</option><option>2</option><option selected>3</option><option>4</option><option>5</option><option>6</option><option>7</option><option>8</option><option>9</option><option>10</option><option>11</option></select></label><label>Riserva d’ufficio<select id="sim-office-mode"><option value="off">Disattivata</option><option value="standard">Standard · entro il limite cambi</option><option value="unlimited">Unlimited · tutti i posti vacanti</option><option value="unique">Unica · conta come cambio</option><option value="unique_extra">Unica Extra · non conta come cambio</option></select></label></div><div id="sim-office-settings" hidden><div class="sim-fields"><label>Voto riserva portiere<input id="sim-office-goalkeeper" type="number" min="0" max="10" step="0.5" value="3"></label><label>Voto riserva di movimento<input id="sim-office-outfield" type="number" min="0" max="10" step="0.5" value="4"></label></div><p class="hint">Voti politici configurabili: non sono voti statistici VT90. Le riserve entrano soltanto dopo aver esaurito i subentri consentiti.</p></div><details id="sim-modules" hidden><summary>Moduli consentiti per il cambio</summary><div class="sim-fields"><label class="sim-check"><input type="checkbox" data-sim-module value="3-4-3" checked>3-4-3</label><label class="sim-check"><input type="checkbox" data-sim-module value="3-5-2" checked>3-5-2</label><label class="sim-check"><input type="checkbox" data-sim-module value="4-3-3" checked>4-3-3</label><label class="sim-check"><input type="checkbox" data-sim-module value="4-4-2" checked>4-4-2</label><label class="sim-check"><input type="checkbox" data-sim-module value="4-5-1" checked>4-5-1</label><label class="sim-check"><input type="checkbox" data-sim-module value="5-3-2" checked>5-3-2</label><label class="sim-check"><input type="checkbox" data-sim-module value="5-4-1" checked>5-4-1</label></div></details><p id="sim-lineup-hint" class="hint">Senza sostituti validi la squadra gioca in 10, 9 o meno: sommiamo soltanto i voti effettivi. Il portiere può essere sostituito soltanto da un portiere.</p><section class="sim-upload-guides" aria-labelledby="sim-guide-title"><h3 id="sim-guide-title">Come ottenere il file da caricare</h3><p class="hint">Scegli una guida: puoi caricare l’immagine della partita oppure il file Excel della giornata.</p><div class="sim-upload-guide-grid"><details class="sim-upload-guide"><summary>Immagine dall’app <span>JPG / PNG</span></summary><div class="sim-upload-guide-content"><ol><li>Nell’app Leghe Fantacalcio scegli la giornata e apri la partita.</li><li>Apri <strong>Condividi il match</strong> e scegli <strong>Lista</strong>, per avere le due formazioni affiancate.</li><li>Premi <strong>Condividi ora</strong> e salva l’immagine sul dispositivo. Mantieni leggibili titolari, panchine e voti.</li><li>Qui sotto seleziona l’immagine salvata e premi <strong>Carica e confronta</strong>.</li></ol><div class="sim-guide-controls"><button type="button" class="secondary" data-guide-play aria-pressed="false">Riproduci guida animata</button><a href="/static/league_guides/guida-immagine.gif" target="_blank" rel="noopener">Apri la GIF in una nuova scheda</a></div><img class="sim-guide-image" data-guide-src="/static/league_guides/guida-immagine.gif" width="288" height="624" decoding="async" alt="Guida animata: aprire una partita nell’app, condividere il match e scegliere la visualizzazione Lista." hidden></div></details><details class="sim-upload-guide"><summary>Excel dal sito <span>XLSX</span></summary><div class="sim-upload-guide-content"><ol><li>Dal sito Leghe Fantacalcio apri <strong>Calendario</strong> e scegli la giornata che vuoi confrontare.</li><li>Apri una partita della giornata, poi premi <strong>Scarica Excel</strong>, sopra le formazioni.</li><li>Salva il file <strong>.xlsx</strong>: contiene le formazioni della giornata.</li><li>Qui sotto seleziona il file scaricato e premi <strong>Carica e confronta</strong>.</li></ol><div class="sim-guide-controls"><button type="button" class="secondary" data-guide-play aria-pressed="false">Riproduci guida animata</button><a href="/static/league_guides/guida-excel.gif" target="_blank" rel="noopener">Apri la GIF in una nuova scheda</a></div><img class="sim-guide-image" data-guide-src="/static/league_guides/guida-excel.gif" width="1054" height="873" decoding="async" alt="Guida animata: aprire una giornata nel calendario del sito Leghe Fantacalcio e premere Scarica Excel." hidden></div></details></div></section><div class="sim-fields"><label>File della partita o della giornata<input id="sim-file" type="file" accept=".xlsx,.csv,.png,.jpg,.jpeg"></label><button class="primary" id="sim-upload" type="button">Carica e confronta</button></div><div id="sim-selection" hidden><p id="sim-context" class="sim-context"></p><div id="sim-round-notice" class="sim-round-notice" role="status" hidden></div><div class="sim-fields"><label>Partita<select id="sim-fixture"></select></label></div><details id="sim-settings"><summary>Cambia giornata o regole della lega</summary><p class="hint">Confrontiamo presenze e bonus/malus con le giornate archiviate della stagione selezionata. Se la giornata non è riconoscibile, partiamo dall’ultima trascorsa nel calendario Serie A: controllala qui. La giornata della lega può avere una numerazione diversa.</p><div class="sim-fields"><label>Stagione<input id="sim-season" pattern="20[0-9]{2}-20[0-9]{2}" maxlength="9" required></label><label>Giornata Serie A<input id="sim-round" type="number" min="1" max="38" required></label><label>Primo gol<select id="sim-first"><option>66</option><option>68</option><option>70</option></select></label><label>Intervallo gol<select id="sim-interval"><option>3</option><option selected>4</option><option>5</option><option>6</option></select></label><label>Fattore campo casa<select id="sim-home"><option>0</option><option>1</option><option>2</option></select></label><label>Formato card<select id="sim-layout"><option value="post">Feed · 1080 × 1350</option><option value="story">Storia · 1080 × 1920</option></select></label></div><button id="sim-calculate" class="primary" type="button">Aggiorna confronto</button><button id="sim-all" class="secondary" type="button">Confronta tutta la lega</button></details><p id="sim-guest-info" class="hint"></p></div></form></article><p id="sim-status" class="panel sim-live-status" role="status" aria-live="polite" tabindex="-1" hidden></p><div id="sim-doubts"></div><div id="sim-results"></div><div id="sim-source"></div>';
 document.querySelector('main').append(root);
 ruleUi.setup(root);
 function playGuide(details,playing){
  const image=details.querySelector('[data-guide-src]'),button=details.querySelector('[data-guide-play]');
  if(playing){image.src=image.dataset.guideSrc;image.hidden=false;}
  else{image.removeAttribute('src');image.hidden=true;}
  button.setAttribute('aria-pressed',String(playing));
  button.textContent=playing?'Ferma animazione':'Riproduci guida animata';
 }
 root.querySelectorAll('.sim-upload-guide').forEach(details=>{
  details.querySelector('[data-guide-play]').onclick=()=>playGuide(details,details.querySelector('[data-guide-play]').getAttribute('aria-pressed')!=='true');
  details.addEventListener('toggle',()=>{if(!details.open)playGuide(details,false);});
 });
 const get=id=>root.querySelector('#sim-'+id),status=get('status');
 let imported=null,prepared=null,assignments={},corrections={},teamCorrections={},lastOptions=null,lastSnapshots=new Map(),running=false,account=null,currentSeason=null;
 const json=(url,data)=>api(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 const selection=()=>({game_mode:get('game').value,season:get('season').value,round:Number(get('round').value),match_index:Number(get('fixture').value||0)});
 function say(text,error=false){status.hidden=false;status.textContent=text;status.classList.toggle('sim-error',error);status.setAttribute('role',error?'alert':'status');if(error){status.scrollIntoView({block:'center',behavior:'smooth'});status.focus({preventScroll:true});}}
 async function run(action){
  if(running)return;running=true;
  const states=[...root.querySelectorAll('button,input,select')].map(node=>[node,node.disabled]);
  states.forEach(([node])=>node.disabled=true);
  try{await action();}catch(error){say(error.message||'Confronto non riuscito. Riprova.',true);}
  finally{states.forEach(([node,disabled])=>{if(node.isConnected)node.disabled=disabled;});running=false;get('results').setAttribute('aria-busy','false');get('all').disabled=!account?.user?.id;get('fixture').disabled=!!(imported?.guest&&prepared);root.querySelectorAll('[data-sim-apply]').forEach(n=>n.disabled=false);}
 }
 function invalidate(){lastOptions=null;lastSnapshots.clear();get('results').replaceChildren();get('doubts').replaceChildren();get('source').replaceChildren();}
 function options(all=false){
  if(!imported)throw new Error('Carica prima una partita.');
  const selectedModules=[...root.querySelectorAll('[data-sim-module]:checked')].map(n=>n.value);
  if(get('substitution-mode').value!=='traditional'&&!selectedModules.length)throw new Error('Seleziona almeno un modulo consentito.');
  const allowedModules=selectedModules.length?selectedModules:[...root.querySelectorAll('[data-sim-module]')].map(n=>n.value);
  if(get('office-mode').value!=='off'&&[get('office-goalkeeper'),get('office-outfield')].some(n=>!n.value||!n.checkValidity()))throw new Error('Indica i voti delle riserve d’ufficio fra 0 e 10.');
  if(!get('season').checkValidity()||!get('round').value||!get('round').checkValidity())throw new Error('Inserisci stagione e giornata valide in “Cambia giornata”.');
  return {...selection(),automatic:true,assignments:{...assignments},corrections:{...corrections},team_corrections:{...teamCorrections},all_matches:all,
   rules:{modifiers:ruleUi.collect(root),mantra_substitution_mode:get('mantra-mode').value,mantra_penalty_in_fantasy:get('mantra-penalty').value===''?null:get('mantra-penalty').value==='included',vote_type:'pure',first_goal:Number(get('first').value),goal_interval:Number(get('interval').value),max_substitutions:Number(get('subs').value),home_advantage:Number(get('home').value),allow_short_teams:true,substitution_mode:get('substitution-mode').value,allowed_formations:allowedModules,office_reserve_mode:get('office-mode').value,office_goalkeeper_vote:Number(get('office-goalkeeper').value),office_outfield_vote:Number(get('office-outfield').value)}};
 }
 function roundNotice(check){
  const host=get('round-notice');host.hidden=false;host.replaceChildren();
  const text=document.createElement('p');text.textContent=check.notice;host.append(text);
  if(check.latest_round){const latest=document.createElement('p');latest.className='hint';latest.textContent='Ultima giornata di riferimento: '+check.latest_round+' · stagione '+get('season').value+'. Il riconoscimento è indicativo: bonus personalizzati o letture incomplete possono renderlo incerto.';host.append(latest);}
  if(check.status==='different'){
   const actions=document.createElement('div');actions.className='access-actions';
   for(const [label,day] of [['Usa giornata '+check.suggested_round,check.suggested_round],['Mantieni giornata '+check.selected_round,check.selected_round]]){
    const button=document.createElement('button');button.type='button';button.className=day===check.suggested_round?'primary':'secondary';button.textContent=label;
    button.onclick=()=>run(async()=>{get('round').value=day;host.replaceChildren();const chosen=document.createElement('p');chosen.textContent='Giornata Serie A '+day+' scelta per il confronto.';host.append(chosen);await calculate();});
    actions.append(button);
   }
   host.append(actions);
  }
 }
 async function checkRound(){
  say('Verifica della giornata tramite presenze e bonus/malus…');
  const check=await json('/api/league-simulator/'+imported.id+'/detect-round',selection());
  roundNotice(check);
  if(check.status==='different'){
   invalidate();say('Il file sembra riferirsi a un’altra giornata. Scegli quale usare prima del confronto.');
   get('round-notice').scrollIntoView({behavior:'smooth',block:'center'});
   return false;
  }
  return true;
 }
 async function calculate(all=false){
  const next=selection();
  if(prepared&&(prepared.season!==next.season||prepared.round!==next.round||prepared.game_mode!==next.game_mode)){assignments={};corrections={};teamCorrections={};}
  say('Associazione dei nomi e confronto con i voti VT90…');
  lastOptions=null;get('results').replaceChildren();get('results').setAttribute('aria-busy','true');
  prepared={...await json('/api/league-simulator/'+imported.id+'/prepare',next),...next};
  const remembered=prepared.remembered_file_corrections||{};
  assignments={...remembered.assignments,...assignments};
  for(const [key,patch] of Object.entries(remembered.corrections||{}))corrections[key]={...patch,...corrections[key]};
  for(const [key,patch] of Object.entries(remembered.team_corrections||{}))teamCorrections[key]={...patch,...teamCorrections[key]};

  if(!ruleUi.prepareTeams(root,prepared,teamCorrections,imported)){say('Completa modulo Mantra e/o capitani delle due squadre, poi premi “Applica regole e confronta”.');get('special-teams').scrollIntoView({block:'center',behavior:'smooth'});return;}
  const snapshot=options(all),response=await json('/api/league-simulator/'+imported.id+'/calculate',snapshot);
  lastOptions=snapshot;lastSnapshots=new Map(response.results.map(r=>[r.index,r.snapshot_token]));
  get('context').textContent='Stagione '+snapshot.season+' · Serie A, giornata '+snapshot.round+(imported.round_hint?' · Giornata della lega nel file: '+imported.round_hint:'');
  get('results').innerHTML=response.results.map(r=>ui.report(r,true)).join('');
  renderDoubts(response.results);renderSource(response.results);
  const doubts=response.results.reduce((n,r)=>n+(r.doubts?.length||0),0),done=response.results.filter(r=>r.complete).length;
  say(response.results[0]?.availability_notice||((done===response.results.length?'Confronto pronto.':done+' di '+response.results.length+' confronti completi.')+(doubts?' Rivedi soltanto '+doubts+' righe dubbie qui sotto.':'')+(done!==response.results.length?' I dettagli da risolvere sono segnalati nel riepilogo.':'')));
 }
 get('upload').onclick=()=>run(async()=>{
  const file=get('file').files[0];
  if(!file)throw new Error('Scegli Excel, CSV oppure uno screenshot PNG/JPEG.');
  if(file.size>4*1024*1024)throw new Error('Il file deve essere inferiore a 4 MB.');
  say(/\.(png|jpe?g)$/i.test(file.name)?'Lettura locale dello screenshot…':'Lettura delle formazioni…');
  invalidate();prepared=null;assignments={};corrections={};teamCorrections={};get('selection').hidden=true;get('round-notice').hidden=true;get('special-teams').hidden=true;
  imported=await api('/api/league-simulator/upload?filename='+encodeURIComponent('formazioni.'+file.name.split('.').pop().toLowerCase()),{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:file});
  if(imported.game_hint)get('game').value=imported.game_hint;ruleUi.update(root);
  get('season').value=currentSeason||state.season;
  const defaults=await api('/api/league-simulator/catalogue?season='+encodeURIComponent(get('season').value));
  get('round').value=defaults.default_round||'';
  get('fixture').innerHTML=imported.fixtures.map(f=>'<option value="'+f.index+'">'+esc(f.home)+' — '+esc(f.away)+(f.score?' · '+f.score.join('–'):'')+'</option>').join('');
  get('selection').hidden=false;
  get('guest-info').textContent=imported.guest?'Prova pubblica: prima partita del file e fino a 5 caricamenti in 24 ore. Registrati per scegliere gli altri incontri della lega.':'I nomi confermati valgono per tutte le giornate. Le correzioni dei voti si recuperano sullo stesso file e giornata finché il caricamento privato è disponibile (24 ore).';
  if(!get('round').value){get('settings').open=true;throw new Error('Non trovo una giornata nel calendario locale. Indicala in “Cambia giornata”.');}
  if(await checkRound()){await calculate();get('status').scrollIntoView({behavior:'smooth',block:'start'});}
 });
 get('calculate').onclick=()=>run(()=>calculate());
 root.addEventListener('click',event=>{if(event.target.closest('[data-sim-apply-game]'))run(()=>calculate());});
 get('all').onclick=()=>run(()=>calculate(true));
 get('fixture').onchange=()=>run(async()=>{if(await checkRound())await calculate();});
 get('form').onsubmit=event=>{event.preventDefault();run(()=>calculate());};
 const candidateLabel=c=>c.id+' · '+c.name+' · '+(c.club||c.role);
 function candidateOptions(pid){
  return '<option value="">Scegli il calciatore…</option>'+prepared.candidates.map(c=>'<option value="'+c.id+'"'+(c.id===pid?' selected':'')+'>'+esc(c.name)+' · '+esc(c.club||c.role)+((c.has_pure_vt90??c.has_vt90)?' · VT90 disponibile':' · VT90 assente nella giornata')+'</option>').join('');
 }
 function renderDoubts(results){
  let markup='';
  for(const result of results){
   const rows=result.doubts||[];if(!rows.length)continue;
   markup+='<article class="panel sim-review"><h3>Solo i dubbi · '+esc(result.home.name)+' / '+esc(result.away.name)+'</h3><p class="hint">Le altre righe sono già abbinate. Il nome confermato viene ricordato per tutte le giornate. Ogni giornata conserva i propri voti; sullo stesso file recuperiamo le correzioni confermate per 24 ore. Il ruolo della tua lega resta valido.</p><div class="sim-doubt-grid">';
   for(const p of rows){
    const matched=prepared.candidates.find(c=>c.id===(p.selected_id??assignments[p.key]));
    const known=prepared.players.find(row=>row.key===p.key)?.remembered;
    markup+='<div class="sim-doubt" data-sim-doubt="'+esc(p.key)+'"><strong>'+esc(matched?.name||p.name)+' · '+esc(p.role)+'</strong>'+(matched&&matched.name!==p.name?'<p class="hint">Nel file: '+esc(p.name)+'</p>':'')+'<p>'+esc(p.reasons.join(' · '))+'</p>';
    markup+='<p class="hint">'+(known?'Nome già confermato per tutte le giornate.':matched?'Calciatore riconosciuto: '+esc(matched.name):'Abbinamento del nome da verificare')+'</p>';

    if((p.missing_vt90||p.reasons.some(r=>r.startsWith('Nome')||r.startsWith('Ruolo'))))markup+='<label>Calciatore associato<select data-fix-id>'+candidateOptions(p.selected_id??assignments[p.key])+'</select></label>';
    if(p.reasons.some(r=>r.startsWith('Presenza')))markup+='<label>Stato<select data-fix-field="appearance"><option value="unknown">Da verificare</option><option value="played">Con voto</option><option value="sv">Senza voto</option></select></label>';
    if(p.reasons.some(r=>r.startsWith('Fantavoto')))markup+='<label>Fantavoto originale<input data-fix-field="fantasy_vote" type="number" min="-20" max="40" step="0.01" value="'+(p.fantasy_vote??'')+'"></label>';
    if(p.reasons.some(r=>r.startsWith('Bonus')))markup+='<label>Bonus/malus totale della lega<input data-fix-field="confirmed_bonus" type="number" min="-20" max="20" step="0.01" placeholder="Es. 0 oppure 3" value="'+(p.confirmed_bonus??'')+'"></label>';
    if(p.missing_vt90)markup+='<p class="hint">Se il calciatore associato è corretto, occorre aggiornare i dati o ricalcolare i voti dalle Importazioni. Un dato VT90 mancante non va inserito a mano. Gli S.V. confermati, invece, attivano automaticamente le sostituzioni.</p>';
    markup+='</div>';
   }
   markup+='</div><button type="button" class="primary" data-sim-apply>Applica correzioni e ricorda</button></article>';
  }
  get('doubts').innerHTML=markup;
 }
 function renderSource(results){
  // Optional corrections, never an obligatory all-player confirmation.
  const result=results.find(r=>r.index===prepared.match_index);if(!result)return;
  const fixture=prepared.fixture,mantra=get('game').value==='mantra';
  let markup='<details class="panel sim-source-details"><summary>Correggi altri dati letti dal file (facoltativo)</summary><p class="hint">Apri solo se noti un errore in un nome, voto, panchina o totale. In Classic possiamo stimare i bonus standard VT90 quando manca il voto base. In Mantra conferma il voto base e i malus di posizione. Puoi correggere qui gli eventi necessari ai modificatori.</p>';
  markup+='<datalist id="sim-source-candidates">'+prepared.candidates.map(c=>'<option value="'+esc(candidateLabel(c))+'"></option>').join('')+'</datalist>';
  for(const side of ['home','away']){
   const team=fixture[side],teamKey=prepared.match_index+'-'+side,patch=teamCorrections[teamKey]||{};
   markup+='<h3>'+esc(team.name)+'</h3><div class="sim-fields" data-sim-team="'+teamKey+'"><label>Nome squadra<input data-team-field="name" value="'+esc(patch.name??team.name)+'"></label><label>Totale originale<input data-team-field="total" type="number" step="0.01" value="'+(patch.total??team.total??'')+'"></label><label>Modulo iniziale<input data-team-field="formation" pattern="(?:[1-5]-){2,3}[1-5]" value="'+esc(patch.formation??team.formation)+'"></label>'+ruleUi.teamExtras(team,patch,mantra)+'</div>';
   markup+='<div class="table-scroll"><table class="sim-source-table"><thead><tr><th>Calciatore</th><th>Associazione</th>'+(mantra?'':'<th>Ruolo</th>')+'<th>Panchina</th><th>Stato</th><th>V</th><th>FV</th><th>Bonus lega</th>'+(mantra?'<th>Ruoli Mantra</th><th>Posizione Mantra</th><th>Malus Mantra già nel FV</th>':'')+'<th>Gol/assist/rigore sbagliato</th><th>Cartellini</th></tr></thead><tbody>';
   for(const raw of team.players){
    const row={...raw,...result[side].lineup_review?.find(p=>p.key===raw.key),...result[side].players.find(p=>p.key===raw.key)},p={...raw,...row,...corrections[raw.key],mantra_slot:Object.hasOwn(corrections[raw.key]||{},'mantra_slot')?corrections[raw.key].mantra_slot:(raw.mantra_slot??null)},pid=row.player_id??assignments[raw.key]??prepared.players.find(r=>r.key===raw.key)?.selected_id;
    const appearance=p.appearance|| (p.vote!=null?'played':'sv');
    markup+='<tr data-sim-edit="'+esc(p.key)+'"><td><input data-edit-field="name" value="'+esc(p.name)+'" aria-label="Nome nel file"></td><td><input data-edit-id list="sim-source-candidates" aria-label="Calciatore associato" value="'+esc(prepared.candidates.some(c=>c.id===pid)?candidateLabel(prepared.candidates.find(c=>c.id===pid)):'')+'"></td>'+(mantra?'':'<td><select data-edit-field="role">'+['P','D','C','A'].map(r=>'<option'+(r===p.role?' selected':'')+'>'+r+'</option>').join('')+'</select></td>')+'<td><input data-edit-field="bench" type="checkbox"'+(p.bench?' checked':'')+' aria-label="Panchina"></td><td><select data-edit-field="appearance">'+[['played','Con voto'],['sv','S.V.'],['unknown','Da verificare']].map(([v,t])=>'<option value="'+v+'"'+(v===appearance?' selected':'')+'>'+t+'</option>').join('')+'</select></td>'+['vote','fantasy_vote','confirmed_bonus'].map(field=>'<td><input data-edit-field="'+field+'" type="number" step="0.01" value="'+(p[field]??(field==='confirmed_bonus'?row.bonus_points:null)??'')+'" aria-label="'+esc(field)+'"></td>').join('')+ruleUi.rowExtras(p,patch.formation??team.formation,mantra)+'</tr>';
   }
   markup+='</tbody></table></div>';
  }
  markup+='<button type="button" class="primary" data-sim-save-source>Applica le modifiche</button></details>';
  get('source').innerHTML=markup;
 }
 root.addEventListener('change',event=>{
  const input=event.target,edit=input.closest('[data-sim-edit]'),team=input.closest('[data-sim-team]');
  if(edit){
   const key=edit.dataset.simEdit;
   if(input.hasAttribute('data-edit-id'))assignments[key]=prepared.candidates.find(c=>candidateLabel(c)===input.value)?.id??null;
   else if(input.dataset.editField){
    const field=input.dataset.editField;
    const value=input.type==='checkbox'?input.checked:['attack_event','has_cards'].includes(field)?(input.value===''?null:input.value==='yes'):['mantra_slot','mantra_source_penalty'].includes(field)?(input.value===''?null:Number(input.value)):input.type==='number'?(input.value===''?null:Number(input.value)):input.value;
    corrections[key]={...corrections[key],[field]:value,source_confirmed:true};
   }
   lastOptions=null;root.querySelectorAll('.sim-result-actions').forEach(n=>n.hidden=true);
  }
  if(team&&input.dataset.teamField){const field=input.dataset.teamField;teamCorrections[team.dataset.simTeam]={...teamCorrections[team.dataset.simTeam],[field]:input.type==='checkbox'?input.checked:input.type==='number'?(input.value===''?null:Number(input.value)):input.value};lastOptions=null;root.querySelectorAll('.sim-result-actions').forEach(n=>n.hidden=true);}
  if(input.matches('#sim-season,#sim-round,#sim-game'))get('round-notice').hidden=true;
  if(input.id==='sim-office-mode')get('office-settings').hidden=input.value==='off';
  if(input.id==='sim-substitution-mode')get('modules').hidden=(input.value==='traditional'||get('game').value==='mantra');
  if(input.id==='sim-layout')root.querySelectorAll('[data-sim-share]').forEach(n=>n.replaceChildren());
  if(input.closest('#sim-modifiers')||input.matches('#sim-game,#sim-mantra-mode,#sim-mantra-penalty,#sim-season,#sim-round,#sim-first,#sim-interval,#sim-subs,#sim-home,#sim-substitution-mode,#sim-office-mode,#sim-office-goalkeeper,#sim-office-outfield,[data-sim-module]')){
   lastOptions=null;root.querySelectorAll('.sim-result-actions').forEach(n=>n.hidden=true);say('Parametri modificati: premi “Aggiorna confronto” per applicarli.');
  }
 });
 root.addEventListener('sim:rules-changed',()=>{lastOptions=null;root.querySelectorAll('.sim-result-actions').forEach(n=>n.hidden=true);say('Regole modificate: aggiorna il confronto per applicarle.');});
 root.addEventListener('click',event=>{
  if(event.target.closest('[data-sim-apply]'))run(async()=>{
   get('doubts').querySelectorAll('[data-sim-doubt]').forEach(row=>{
    const key=row.dataset.simDoubt,id=row.querySelector('[data-fix-id]');
    if(id)assignments[key]=id.value?Number(id.value):null;
    row.querySelectorAll('[data-fix-field]').forEach(input=>{
     const field=input.dataset.fixField;
     if(input.value!==''&&input.value!=='unknown')corrections[key]={...corrections[key],[field]:input.type==='number'?Number(input.value):input.value,source_confirmed:true};
    });
   });
   await calculate();say('Correzioni applicate. '+status.textContent);
  });
  if(event.target.closest('[data-sim-save-source]'))run(()=>calculate());
 });

 async function binary(url,data){
  const response=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
  if(!response.ok){const body=await response.json().catch(()=>({}));throw new Error(typeof body.detail==='string'?body.detail:body.detail?.message||'Card non disponibile.');}
  return response.blob();
 }
 function download(blob){
  const url=URL.createObjectURL(blob),anchor=document.createElement('a');anchor.href=url;anchor.download='tattica90-simulazione.png';document.body.append(anchor);anchor.click();anchor.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
 }
 function shareActions(index,link,blob){
  const host=root.querySelector('[data-sim-share="'+index+'"]');host.replaceChildren();
  const url=new URL(link.url,location.origin).href,text='Come sarebbe finita la nostra partita con i voti statistici VT90? Guarda il confronto su Tattica 90:';
  const row=document.createElement('div');row.className='access-actions sim-share-links';
  const anchor=document.createElement('a');anchor.href=url;anchor.textContent='Apri risultato pubblico ↗';anchor.target='_blank';anchor.rel='noopener';row.append(anchor);
  const button=(title,action)=>{const b=document.createElement('button');b.type='button';b.className='secondary';b.textContent=title;b.onclick=action;row.append(b);};
  button('Copia link',async()=>{try{await navigator.clipboard.writeText(url);say('Link copiato.');}catch(_){say('Copia questo link: '+url);}});
  const file=new File([blob],'tattica90-simulazione.png',{type:'image/png'});
  if(navigator.canShare?.({files:[file]}))button('Condividi dal telefono',async()=>{try{await navigator.share({files:[file],text,url});}catch(error){if(error.name!=='AbortError')say('Condivisione non disponibile: scarica la card o copia il link.');}});
  for(const [name,target] of [['WhatsApp','https://api.whatsapp.com/send?text='+encodeURIComponent(text+' '+url)],['Telegram','https://t.me/share/url?url='+encodeURIComponent(url)+'&text='+encodeURIComponent(text)],['Facebook','https://www.facebook.com/sharer/sharer.php?u='+encodeURIComponent(url)],['X','https://twitter.com/intent/tweet?text='+encodeURIComponent(text)+'&url='+encodeURIComponent(url)]]){
   const a=document.createElement('a');a.className='plan-manage';a.textContent=name;a.href=target;a.target='_blank';a.rel='noopener noreferrer';row.append(a);
  }
  button('Scarica per Instagram / TikTok',async()=>{let copied=false;try{await navigator.clipboard.writeText(url);copied=true;}catch(_){}download(blob);say(copied?'Card scaricata e link copiato. Carica la foto nell’app e aggiungi il link dove consentito.':'Card scaricata. Copia il link del risultato e aggiungilo nell’app dove consentito.');});
  if(window.ClipboardItem&&navigator.clipboard?.write)button('Copia immagine',async()=>{try{await navigator.clipboard.write([new ClipboardItem({'image/png':blob})]);say('Immagine copiata.');}catch(_){say('Copia immagine non supportata: usa Scarica PNG.');}});
  host.append(row);
 }
 root.addEventListener('click',event=>{
  const button=event.target.closest('[data-sim-download],[data-sim-publish]');
  if(!button||!lastOptions)return;
  const index=Number(button.dataset.simDownload??button.dataset.simPublish),snapshot={...lastOptions,all_matches:false,match_index:index,snapshot_token:lastSnapshots.get(index)};
  run(async()=>{
   if(button.dataset.simDownload!=null){say('Preparazione PNG…');download(await binary('/api/league-simulator/'+imported.id+'/card?layout='+get('layout').value,snapshot));say('Card PNG scaricata.');}
   else{
    say('Preparazione del link pubblico e della card…');
    const link=await json('/api/league-simulator/'+imported.id+'/share',snapshot),response=await fetch(link.card_url+'?layout='+get('layout').value);
    if(!response.ok)throw new Error('Link creato, ma card temporaneamente non disponibile. Riprova.');
    shareActions(index,link,await response.blob());say('Link pronto. Scegli come condividerlo.');
   }
  });
 });
 const base=showView;
 showView=function(id){base(id);if(id==='league-simulator')document.getElementById('page-title').textContent='Simulatore lega VT90';};
 accountReady.then(value=>{account=value;currentSeason=value.access?.current_season||state.season;get('all').disabled=!value.user?.id;}).catch(()=>{});
 window.addEventListener('api:response',event=>{if(event.detail?.url==='/api/account'){account=event.detail.data;get('all').disabled=!account.user?.id;}});
})();
