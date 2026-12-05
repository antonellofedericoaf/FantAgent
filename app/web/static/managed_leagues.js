
(() => {
 'use strict';
 const root=document.createElement('section');root.id='managed-leagues';root.className='view managed-leagues';document.querySelector('main').append(root);
 const e=esc,n=v=>v==null?'—':Number(v).toLocaleString('it-IT',{maximumFractionDigits:2}),date=v=>new Date(v).toLocaleString('it-IT');
 const S={data:null,tab:'rosters',preview:null};let busy=false;
 const json=(url,data,method='POST')=>api(url,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 const base=()=>'/api/leagues/'+S.data.league.id+'/seasons/'+S.data.season.id;
 function message(text,error=false){if(error)toast(text);const node=root.querySelector('#ml-status');if(node){node.textContent=text;node.classList.toggle('error',error)}else toast(text)}
 async function run(work){if(busy)return;busy=true;root.setAttribute('aria-busy','true');try{await work()}catch(error){message(error.message+(error.detail?.issues?'\n'+error.detail.issues.join('\n'):error.detail?.matches?'\n'+error.detail.matches.join(', '):''),true)}finally{busy=false;root.removeAttribute('aria-busy')}}
 const button=(label,action,id='',cls='secondary')=>'<button type="button" class="'+cls+'" data-ml="'+action+'" data-id="'+e(id)+'">'+e(label)+'</button>';
 const option=(id,label,selected=false)=>'<option value="'+e(id)+'"'+(selected?' selected':'')+'>'+e(label)+'</option>';
 function note(){return '<p class="ml-note">I voti già calcolati delle partite concluse sono visibili come provvisori e possono cambiare con i ricalcoli delle statistiche. Diventano ufficiali dopo la validazione definitiva della giornata.</p>'}
 async function home(){
  const data=await api('/api/leagues');S.invitations=data.invitations||[];S.defaults=data.defaults;S.schema=data.settings_schema;S.data=null;
  root.innerHTML='<article class="panel"><div class="ml-head"><div><p class="eyebrow">LE TUE SQUADRE · I TUOI CAMPIONATI</p><h2>Le mie leghe</h2></div></div><p id="ml-status" role="status" class="ml-status"></p>'+note()+
   (window.ManagedLeagueAssignments?.inbox(S.invitations)||'')+'<div class="ml-grid">'+data.leagues.map(l=>'<article class="ml-card"><strong>'+e(l.name)+'</strong><p>'+e(l.season)+' · '+n(l.teams)+' squadre · '+e(l.status==='ACTIVE'?'Attiva':'Da completare')+'</p>'+button('Apri lega','open',l.id+'/'+l.season_id)+'</article>').join('')+'</div>'+
   '<div class="ml-grid ml-section-title"><form id="ml-create" class="ml-card"><h3>Crea una lega</h3><div class="ml-fields"><label>Nome lega<input name="name" required maxlength="100"></label><label>Stagione<input name="season" value="'+e(state.season)+'" pattern="20[0-9]{2}-20[0-9]{2}" required></label><label>Massimo squadre<input name="max_teams" type="number" min="2" max="64" value="10" required></label><label>Budget iniziale per squadra<input name="budget" type="number" min="1" max="1000000000" value="1000" required></label><label>Gestione rose<select name="roster_mode"><option value="exclusive">Rose esclusive / asta</option><option value="listone">Lega a listone · acquisti con budget</option></select></label><label>Sistema di gioco<select name="game"><option value="classic">Classic</option><option value="mantra">Mantra</option></select></label></div><p><small>25 calciatori per squadra. In Classic: 3 P, 8 D, 8 C e 6 A.</small></p><button>Crea lega</button></form>'+
   '<form id="ml-join" class="ml-card"><h3>Partecipa a una lega</h3><p>Inserisci il codice ricevuto dall’amministratore. Puoi richiedere una squadra e attendere l’approvazione, oppure accettare l’invito inviato dall’amministratore.</p><div class="ml-fields"><label>Codice invito<input name="invite" required maxlength="100" autocomplete="off"></label></div><button>Entra nella lega</button></form></div></article>';
  await window.ManagedLeagueAssignments?.checkLink();
  root.querySelector('#ml-create').onsubmit=event=>{event.preventDefault();run(async()=>{const f=new FormData(event.target),settings=structuredClone(S.defaults);settings.game_mode=f.get('game');settings.roster_mode=f.get('roster_mode');if(settings.game_mode==='mantra')settings.allowed_formations=Object.keys(window.LeagueSimulatorRules.slots);
   const created=await json('/api/leagues',{name:f.get('name'),season:f.get('season'),max_teams:Number(f.get('max_teams')),budget:Number(f.get('budget')),settings});await open(created.id,created.season_id);message(settings.roster_mode==='listone'?'Lega creata. Crea le squadre e assegnale ai partecipanti.':'Lega creata. Importa le rose per iniziare.')})};
  root.querySelector('#ml-join').onsubmit=event=>{event.preventDefault();run(async()=>{await json('/api/leagues/join',{invite_code:new FormData(event.target).get('invite')});await home();message('Partecipazione registrata. Apri la lega e richiedi la tua squadra.')})};
 }
 async function open(lid,sid){S.data=await api('/api/leagues/'+lid+'/seasons/'+sid);render();}
 async function reload(){await open(S.data.league.id,S.data.season.id)}
 function render(){
  const d=S.data,listone=d.season.settings.roster_mode==='listone';
  if(S.tab==='market'&&!listone)S.tab='rosters';
  root.innerHTML='<article class="panel"><div class="ml-head"><div><p class="eyebrow">'+e(d.season.season)+' · '+d.teams.length+'/'+d.season.max_teams+' squadre</p><h2>'+e(d.league.name)+'</h2></div>'+button('Tutte le leghe','home')+'</div><p id="ml-status" class="ml-status" role="status"></p>'+note()+
   '<nav class="ml-tabs" aria-label="Sezioni della lega">'+[['rosters','Rose'],['lineup','Formazione'],['standings','Classifica'],['calendar','Calendario'],...(listone?[['market','Mercato']]:[]),...(d.commissioner?[['settings','Amministrazione'+(d.claims.length?' ('+d.claims.length+')':'')]]:[])].map(([key,label])=>'<button type="button" data-ml="tab" data-id="'+key+'" aria-selected="'+(S.tab===key)+'">'+label+'</button>').join('')+'</nav><div id="ml-content"></div></article>';
  const content=root.querySelector('#ml-content');
  if(S.tab==='rosters')renderRosters(content);
  if(S.tab==='standings')renderStandings(content);
  if(S.tab==='calendar')renderCalendar(content);
  if(S.tab==='settings')window.ManagedLeagueSettings.render(content);
  if(S.tab==='lineup')window.ManagedLeagueLineup.start(content);
  if(S.tab==='market'&&listone)window.LeagueListone.renderMarket(content);
 }
 const teamName=id=>S.data.teams.find(t=>t.id===id)?.team_name||'Riposo';
 const myTeam=()=>S.data.teams.find(t=>t.user_id===S.data.user_id);
 function renderRosters(content){
  if(window.LeagueListone?.isListone()){window.LeagueListone.renderRosters(content);return}
  const d=S.data;
  content.innerHTML=(d.season.status==='DRAFT'&&d.commissioner?'<div class="ml-card"><h3>Importa tutte le rose</h3><p>XLSX o CSV, fino a 4 MB. Riconosciamo squadre affiancate e CSV con colonne Squadra, Calciatore, Ruolo, Costo.</p><input id="ml-roster-file" type="file" accept=".xlsx,.csv"><p>'+button('Leggi e controlla','upload')+'</p></div>':'')+
   (d.commissioner?'<details class="ml-card"><summary>Invita i partecipanti</summary><p>Condividi questo codice con i partecipanti. Le squadre vengono assegnate solo dopo la tua approvazione.</p><input value="'+e(d.league.invite_code)+'" readonly aria-label="Codice invito"><p>'+button('Copia codice','copy-invite')+'</p></details>':'')+
   '<div id="ml-import-preview"></div><div class="ml-grid ml-section-title">'+d.teams.map(t=>'<article class="ml-card"><strong>'+e(t.team_name)+'</strong><p>'+n(t.credits)+' crediti · '+(t.user_id===d.user_id?'La tua squadra':t.user_id?'Assegnata':'Da assegnare')+'</p>'+
   (window.ManagedLeagueAssignments?.card(t,d)||'')+'<details><summary>Rosa · 25 calciatori</summary>'+d.rosters.filter(p=>p.team_id===t.id).map(p=>'<div class="ml-roster-row"><span><span class="ml-chip">'+e(p.role)+'</span> '+e(p.name)+(p.mantra_roles?' <small>'+e(p.mantra_roles)+'</small>':'')+'</span><span>'+n(p.purchase_price)+'</span></div>').join('')+'</details></article>').join('')+'</div>';
  if(S.preview)renderPreview();
 }
 async function upload(){
  const file=root.querySelector('#ml-roster-file').files[0];if(!file)throw new Error('Scegli il file delle rose.');
  message('Lettura e abbinamento dei calciatori…');
  S.preview=await api(base()+'/import-rosters?filename='+encodeURIComponent(file.name),{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:file});renderPreview();message('Controlla i nomi e conferma i crediti reali delle squadre.');
 }
 function renderPreview(){
  const d=S.preview,host=root.querySelector('#ml-import-preview');if(!host)return;
  host.innerHTML='<h3>Controllo prima dell’importazione</h3><p>I crediti suggeriti sono budget meno costo della rosa. Se la lega ha già fatto mercato, inserisci i saldi effettivi. I costi nel file restano invariati.</p>'+
   '<datalist id="ml-players">'+d.candidates.map(p=>'<option value="'+e(p.player+' · '+p.classic_role+' #'+p.player_id)+'">'+e(p.team_code||'')+'</option>').join('')+'</datalist>'+
   d.teams.map((t,ti)=>'<details class="ml-import-team"'+(t.players.some(p=>!p.selected_id)?' open':'')+'><summary>'+e(t.name)+' · '+t.players.filter(p=>!p.selected_id).length+' da associare</summary><div class="ml-fields"><label>Crediti residui da confermare<input data-balance="'+ti+'" type="number" min="0" max="1000000000" value="'+(t.suggested_credits<0?'':t.suggested_credits)+'" required></label></div><div class="ml-scroll"><table><thead><tr><th>Nome nel file</th><th>Ruolo</th><th>Calciatore associato</th><th>Costo</th></tr></thead><tbody>'+
    t.players.map(p=>{const c=d.candidates.find(x=>x.player_id===p.selected_id);return '<tr><td>'+e(p.name)+'</td><td>'+e(p.role)+'</td><td><input data-assignment="'+e(p.key)+'" list="ml-players" value="'+e(c?c.player+' · '+c.classic_role+' #'+c.player_id:'')+'" aria-label="Associazione di '+e(p.name)+'"></td><td>'+n(p.price)+'</td></tr>'}).join('')+'</tbody></table></div></details>').join('')+
   '<p><label class="ml-check"><input id="ml-confirm-balances" type="checkbox">Ho verificato gli abbinamenti e i crediti residui di tutte le squadre.</label></p>'+button('Conferma e crea le rose','confirm-import','','primary');
 }
 async function confirmImport(){
  if(!root.querySelector('#ml-confirm-balances').checked)throw new Error('Conferma il controllo delle rose e dei saldi.');
  const assignments={},balances={};
  root.querySelectorAll('[data-assignment]').forEach(node=>{const match=node.value.match(/#(\d+)$/);if(!match)throw new Error('Completa tutte le associazioni.');assignments[node.dataset.assignment]=Number(match[1])});
  root.querySelectorAll('[data-balance]').forEach(node=>{if(node.value==='')throw new Error('Inserisci tutti i crediti residui.');balances[node.dataset.balance]=Number(node.value)});
  await json(base()+'/imports/'+S.preview.import_id+'/confirm',{assignments,balances});S.preview=null;await reload();message('Rose importate. Puoi assegnare le squadre e creare il calendario.');
 }
 function renderStandings(host){
  host.innerHTML=S.data.competitions.length?S.data.competitions.map(c=>'<h3>'+e(c.name)+' <small>'+e(c.type==='PUNTI_TOTALI'?'Punti totali':'Scontri diretti')+'</small></h3><p><small>A parità: punti totali, differenza reti, gol fatti. Un turno di riposo non assegna punti partita.</small></p><div class="ml-scroll"><table><thead><tr>'+['Pos','Squadra','PT','G','V','N','P','GF','GS','DR','Punti totali'].map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+c.standings.map((t,i)=>'<tr><td>'+(i+1)+'</td><td>'+e(t.team_name)+'</td>'+['points','played','won','drawn','lost','gf','ga','gd','total'].map(k=>'<td>'+n(t[k])+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>').join(''):'<p>Crea una competizione per vedere la classifica.</p>';
 }
 function renderCalendar(host){
  if(S.data.competitions.length){window.ManagedLeagueCalendar.render(host);return}
  if(!S.data.competitions.length){
   const ready=S.data.season.status==='ACTIVE'&&S.data.teams.length>=2;
   host.innerHTML=ready?'<div class="ml-card"><h3>Rose importate: '+S.data.teams.length+' squadre</h3><p>Il calendario non è ancora stato generato. Prima scegli la formula della competizione e le giornate da giocare.</p><p class="ml-note">Puoi generarlo anche se alcune squadre non sono ancora associate ai partecipanti. Le assegnazioni possono essere completate successivamente.</p>'+(S.data.commissioner?button('Crea competizione e calendario','configure-calendar','','primary'):'<p>La creazione del calendario spetta all’amministratore della lega.</p>')+'</div>':'<p>Prima di generare il calendario occorre importare le rose delle squadre.</p>';
   if(window.LeagueListone?.isListone()){
    const heading=host.querySelector('h3');if(heading)heading.textContent='Squadre create: '+S.data.teams.length;
    if(!ready)host.innerHTML='<p>Crea almeno due squadre a listone prima di generare il calendario.</p>';
   }
   return;
  }
 }
 async function results(rid,match){return window.ManagedLeagueScorecards.start(rid,match)}
 async function vote(pid,mid){
  if(!mid)throw new Error('Voto d’ufficio: non è un voto statistico VT90.');
  const data=await api('/api/official-vt90/players/'+pid+'/matches/'+mid+'?season='+encodeURIComponent(S.data.season.season));showVote(data);
 }
 function showVote(data){
  let dialog=document.querySelector('#ml-vote-dialog');if(!dialog){dialog=document.createElement('dialog');dialog.id='ml-vote-dialog';dialog.className='ml-modal';document.body.append(dialog)}
  const breakdown=data.breakdown||{};
  function tree(value){if(value==null)return '—';if(typeof value!=='object')return e(value);return '<dl>'+Object.entries(value).map(([k,v])=>'<dt>'+e(k.replaceAll('_',' '))+'</dt><dd>'+(typeof v==='object'?tree(v):e(v))+'</dd>').join('')+'</dl>'}
  dialog.innerHTML='<div class="ml-head"><h2>'+e(data.player)+' · VT90 '+n(data.vt90)+'</h2><button type="button" id="ml-close-vote">Chiudi</button></div><p>Pubblicazione '+data.revision+' · '+date(data.published_at)+' · '+e(data.model)+'</p><p>Base 6,00, eventi e prestazione di campo. I bonus e malus della lega vengono aggiunti separatamente.</p>'+tree(breakdown);
  dialog.querySelector('#ml-close-vote').onclick=()=>dialog.close();dialog.showModal();
 }
 root.addEventListener('click',event=>{const b=event.target.closest('[data-ml]');if(!b)return;const id=b.dataset.id;
  run(async()=>{switch(b.dataset.ml){
   case 'home':S.preview=null;await home();break;
   case 'open':S.preview=null;S.tab='rosters';await open(...id.split('/'));break;
   case 'tab':S.tab=id;render();break;
   case 'configure-calendar':S.tab='settings';render();root.querySelector('#ml-schedule')?.scrollIntoView({block:'start',behavior:'smooth'});root.querySelector('#ml-schedule input[name="name"]')?.focus({preventScroll:true});break;
   case 'upload':await upload();break;
   case 'confirm-import':await confirmImport();break;
   case 'copy-invite':await navigator.clipboard.writeText(S.data.league.invite_code);message('Codice copiato.');break;
   case 'claim':await json(base()+'/teams/'+id+'/claim',{});await reload();message('Richiesta inviata all’amministratore della lega.');toast('Richiesta inviata: in attesa di approvazione.');break;
   case 'results':await results(id,b.dataset.scoreMatch);break;
   case 'calculate':{const r=S.data.competitions.flatMap(c=>c.rounds).find(r=>r.id===id);const out=await json(base()+'/rounds/'+id+'/calculate',{recalculate:!!r.calculated_at});await reload();message(out.unchanged?'Risultati già aggiornati.':'Giornata calcolata.');break}
   case 'vote':await vote(Number(b.dataset.player),b.dataset.match);break;
   default:await window.ManagedLeagueSettings?.action(b);await window.ManagedLeagueMarket?.action(b);await window.ManagedLeagueAssignments?.action(b);
  }});
 });
 window.ManagedLeagues={S,root,base,json,run,message,reload,e,n,date,button,option,myTeam,teamName,showVote,home,open};
 const previous=showView;showView=function(id){const result=previous(id);if(id==='managed-leagues'&&document.getElementById(id).classList.contains('active'))run(home);return result};
})();
