(() => {
 'use strict';
 const M=window.ManagedLeagues,{e,n,button}=M;
 const isListone=()=>M.S.data?.season.settings.roster_mode==='listone';
 const names={P:'Portieri',D:'Difensori',C:'Centrocampisti',A:'Attaccanti'},limits={P:3,D:8,C:8,A:6};
 function createForm(){return '<form id="ml-listone-team" class="ml-card"><h3>Crea una squadra a listone</h3><p>Ogni squadra riceve '+n(M.S.data.season.initial_budget)+' crediti. Dopo l’assegnazione, il partecipante sceglie i suoi 25 calciatori.</p><div class="ml-fields"><label>Nome squadra<input name="name" required maxlength="100"></label></div><button>Crea squadra</button></form>'}
 function bindTeam(host){
  const form=host.querySelector('#ml-listone-team');if(!form)return;
  form.onsubmit=event=>{event.preventDefault();M.run(async()=>{await M.json(M.base()+'/listone/teams',{name:new FormData(form).get('name')});await M.reload();M.message('Squadra creata. Ora puoi assegnarla a un partecipante.')})};
 }
 function renderRosters(host){
  const d=M.S.data;
  host.innerHTML='<h3>Lega a listone</h3><p>I calciatori possono essere scelti anche da altre squadre. Ogni partecipante costruisce una rosa da 25 entro il budget assegnato.</p>'+
   (d.commissioner&&!d.competitions.length?createForm():'')+
   (d.commissioner?'<details class="ml-card"><summary>Invita i partecipanti</summary><p>Invia un invito dalla squadra oppure condividi il codice: le richieste saranno approvate da te.</p><input readonly aria-label="Codice invito" value="'+e(d.league.invite_code)+'">'+button('Copia codice','copy-invite')+'</details>':'')+
   '<div class="ml-grid ml-section-title">'+d.teams.map(t=>{
    const roster=d.rosters.filter(p=>p.team_id===t.id);
    return '<article class="ml-card"><strong>'+e(t.team_name)+'</strong><p>'+n(t.credits)+' crediti · '+(t.user_id===d.user_id?'La tua squadra':t.user_id?'Assegnata':'Da assegnare')+'</p>'+
     (window.ManagedLeagueAssignments?.card(t,d)||'')+
     (t.user_id===d.user_id?button(t.roster_status==='DRAFT'?'Crea la tua rosa':'Gestisci rosa e cambi','tab','market','primary'):'')+
     '<details><summary>Rosa · '+roster.length+'/25 calciatori'+(t.roster_status==='DRAFT'?' · da costruire':'')+'</summary>'+
     roster.map(p=>'<div class="ml-roster-row"><span><span class="ml-chip">'+e(p.role)+'</span> '+e(p.name)+'</span><span>'+n(p.purchase_price)+'</span></div>').join('')+'</details></article>';
   }).join('')+'</div>';
  bindTeam(host);
 }
 async function renderMarket(host){
  const mine=M.myTeam(),d=M.S.data;
  host.innerHTML='<h3>Rosa e cambi a listone</h3>';
  if(!mine){host.innerHTML+='<p>Per costruire la rosa devi prima ricevere una squadra dall’amministratore o far approvare la tua richiesta.</p>';return}
  host.innerHTML+='<p role="status">Caricamento del listone e verifica apertura cambi…</p>';
  try{
   const data=await api(M.base()+'/teams/'+mine.id+'/listone');
   if(!host.isConnected||M.S.tab!=='market')return;
   const byId=new Map(data.players.map(p=>[p.player_id,p])),old=new Set(data.roster.map(p=>p.player_id)),selected=new Set(old),mantra=d.season.settings.game_mode==='mantra';
   let query='',role='P',maxPrice='',sort='price';
   function summary(){
    const incoming=[...selected].filter(id=>!old.has(id)),outgoing=[...old].filter(id=>!selected.has(id));
    const cost=incoming.reduce((a,id)=>a+(byId.get(id)?.price||0),0),sales=outgoing.reduce((a,id)=>a+(byId.get(id)?.price||0),0);
    const counts={P:0,D:0,C:0,A:0};selected.forEach(id=>counts[byId.get(id).role]++);
    const changes=data.initial?0:incoming.length,balance=data.team.credits+sales-cost;
    return {incoming,outgoing,cost,sales,counts,changes,balance,valid:selected.size===25&&counts.P===3&&(mantra||['D','C','A'].every(r=>counts[r]===limits[r]))&&balance>=0&&changes+data.used<=data.limit};
   }
   function locked(){return !data.window.open||(data.window.locks_at&&Date.now()>=new Date(data.window.locks_at).getTime())}
   function status(){
    const w=data.window;
    return '<div class="ml-note"><strong>'+(w.open?'Cambi aperti':'Cambi bloccati')+'</strong><p>'+e(w.reason)+'</p>'+
     (w.reopens_at?'<p>Riapertura: '+e(M.date(w.reopens_at))+'</p>':'')+
     (w.locks_at?'<p>Prossimo blocco: '+e(M.date(w.locks_at))+' (5 minuti prima della prima partita).</p>':'')+
     '<p>Riapertura '+d.season.settings.market_reopen_hours+' ore dopo la conclusione confermata dell’ultima partita. Le gare rinviate sono escluse dal blocco, anche quando si recuperano.</p></div>';
   }
   host.innerHTML='<h3>'+e(mine.team_name)+' · '+(data.initial?'Costruisci la rosa':'Rosa e cambi')+'</h3>'+status()+
    '<p>Acquisti e vendite alla quotazione corrente. Se un calciatore non ha più una quotazione, il rimborso è il suo prezzo di acquisto. La prima rosa non consuma cambi. Dopo un cambio dovrai riconsegnare le formazioni future interessate.</p>'+
    '<p><strong>Cambi per la giornata '+(data.window.round||'—')+': '+data.used+'/'+data.limit+'</strong></p>'+
    '<div class="ml-listone-grid"><section class="ml-card"><h4>Listone calciatori</h4><div class="ml-fields">'+
    '<label>Cerca<input id="ml-listone-search" type="search" placeholder="Nome o squadra"></label><label>Ruolo<select id="ml-listone-role">'+Object.keys(names).map(r=>'<option value="'+r+'">'+names[r]+'</option>').join('')+'</select></label>'+
    '<label>Prezzo massimo<input id="ml-listone-price" type="number" min="1" placeholder="Tutti"></label><label>Ordina<select id="ml-listone-sort"><option value="price">Prezzo crescente</option><option value="expensive">Prezzo decrescente</option><option value="name">Nome</option></select></label></div>'+
    '<p id="ml-listone-results" aria-live="polite"></p><div id="ml-listone-pool" class="ml-listone-pool"></div></section>'+
    '<section class="ml-card"><h4>La tua selezione</h4><div id="ml-listone-summary" aria-live="polite"></div><div id="ml-listone-selected"></div>'+
    '<p id="ml-listone-submit-note"></p><button id="ml-listone-save" type="button">'+(data.initial?'Conferma rosa da 25':'Conferma cambi')+'</button> '+button('Ricarica listone','tab','market')+'</section></div>'+
    '<h3>Storico movimenti</h3>'+d.movements.filter(m=>m.details.team_id===mine.id).slice(0,20).map(m=>'<p>'+e(M.date(m.created_at))+' · '+e(m.description)+'</p>').join('');
   const normalize=v=>String(v||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
   function renderPool(){
    const list=data.players.filter(p=>p.role===role&&!selected.has(p.player_id)&&p.price>0&&p.can_buy!==false&&(!maxPrice||p.price<=Number(maxPrice))&&normalize(p.name+' '+(p.team_code||p.player_team||'')).includes(normalize(query)))
     .sort((a,b)=>sort==='name'?a.name.localeCompare(b.name,'it'):sort==='expensive'?b.price-a.price:a.price-b.price);
    host.querySelector('#ml-listone-results').textContent=list.length+' disponibili · i calciatori già scelti compaiono nella tua selezione';
    host.querySelector('#ml-listone-pool').innerHTML=list.map(p=>'<div class="ml-roster-row"><span><strong>'+e(p.name)+'</strong><small> '+e(p.team_code||p.player_team||'')+(mantra?' · '+e(p.mantra_roles||''):'')+'</small></span><span>'+n(p.price)+' cr <button type="button" data-listone-add="'+p.player_id+'" aria-label="Aggiungi '+e(p.name)+'"'+(locked()||selected.size>=25?' disabled':'')+'>+</button></span></div>').join('')||'<p>Nessun calciatore con questi filtri.</p>';
   }
   function renderSelection(){
    const s=summary();
    host.querySelector('#ml-listone-summary').innerHTML='<p><strong>'+selected.size+'/25 calciatori · '+n(s.balance)+' crediti residui</strong></p><p>Acquisti: '+n(s.cost)+' · Vendite: '+n(s.sales)+'</p><p>'+(data.initial?'Prima rosa: nessun cambio consumato':'Cambi selezionati: '+s.changes+' · disponibili: '+Math.max(0,data.limit-data.used))+'</p>';
    host.querySelector('#ml-listone-selected').innerHTML=Object.entries(names).map(([r,label])=>'<details open><summary>'+label+' · '+s.counts[r]+(mantra?(r==='P'?'/3':''):'/'+limits[r])+'</summary>'+[...selected].map(id=>byId.get(id)).filter(p=>p.role===r).map(p=>'<div class="ml-roster-row"><span>'+e(p.name)+'</span><span>'+n(p.price)+' <button type="button" data-listone-remove="'+p.player_id+'" aria-label="Rimuovi '+e(p.name)+'"'+(locked()?' disabled':'')+'>×</button></span></div>').join('')+'</details>').join('');
    host.querySelector('#ml-listone-save').disabled=locked()||!s.valid||(!data.initial&&!s.changes);
    host.querySelector('#ml-listone-submit-note').textContent=locked()?'Il mercato è bloccato. Ricarica il listone dopo la riapertura.':s.balance<0?'Il budget non copre gli acquisti.':!s.valid?'Completa i 25 posti e rispetta ruoli e limite cambi.':'Controlla selezione e crediti prima della conferma.';
   }
   host.querySelector('#ml-listone-search').oninput=event=>{query=event.target.value;renderPool()};
   host.querySelector('#ml-listone-role').onchange=event=>{role=event.target.value;renderPool()};
   host.querySelector('#ml-listone-price').oninput=event=>{maxPrice=event.target.value;renderPool()};
   host.querySelector('#ml-listone-sort').onchange=event=>{sort=event.target.value;renderPool()};
   host.addEventListener('click',event=>{
    const b=event.target.closest('[data-listone-add],[data-listone-remove]');if(!b||locked())return;
    if(b.dataset.listoneAdd)selected.add(Number(b.dataset.listoneAdd));else selected.delete(Number(b.dataset.listoneRemove));
    renderPool();renderSelection();
   });
   host.querySelector('#ml-listone-save').onclick=()=>M.run(async()=>{
    const s=summary();if(locked()||!s.valid)throw new Error('Verifica apertura mercato, rosa e budget.');
    const quotes={};[...s.incoming,...s.outgoing].forEach(id=>quotes[id]=byId.get(id)?.quote_id??null);
    const result=await M.json(M.base()+'/teams/'+mine.id+'/listone',{player_ids:[...selected],quotes,revision:data.team.roster_revision,request_key:crypto.randomUUID()},'PUT');
    await M.reload();M.message('Rosa salvata. '+(result.lineups_cleared?'Riconsegna le formazioni future dopo i cambi.':'Crediti disponibili: '+n(result.credits)+'.'));
   });
   renderPool();renderSelection();
  }catch(error){if(host.isConnected)M.message(error.message,true)}
 }
 window.LeagueListone={isListone,renderRosters,renderMarket,createForm,bindTeam};
})();
