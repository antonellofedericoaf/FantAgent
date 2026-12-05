(() => {
 'use strict';
 const M=window.ManagedLeagues,P=window.ManagedLeaguePitch,{e,n,button,option}=M;
 let context=null,draft=null,host=null,timer=null,sequence=0,selectedTeam=null,selectedRound=null,chosen=null,dragged=null,picker=null;
 const player=id=>context?.players.find(p=>p.player_id===id),labels=()=>P.slots(draft.formation,context.round.rules.game_mode);
 const locked=()=>!context||context.round.locked_at||Date.now()>=new Date(context.round.deadline).getTime()||context.can_edit===false;
 function compatible(id,kind,index){
  const p=player(id);if(!p)return false;if(kind==='bench')return true;
  const role=labels()[index];
  return context.round.rules.game_mode==='mantra'?String(p.mantra_roles||'').toUpperCase().split(/[^A-Z]+/).some(r=>role.split('/').includes(r)):p.role===role;
 }
 function location(id){
  const i=draft.starters.indexOf(id);if(i>=0)return {kind:'starters',index:i};
  const b=draft.bench.indexOf(id);return b>=0?{kind:'bench',index:b}:null;
 }
 function normalizeCaptains(){
  if(draft.captain_id&&!draft.starters.includes(draft.captain_id))draft.captain_id=null;
  if(draft.vice_captain_id&&!draft.starters.concat(draft.bench).includes(draft.vice_captain_id))draft.vice_captain_id=null;
 }
 function place(id,kind,index){
  if(locked())throw new Error('Formazioni bloccate alla scadenza.');
  if(!compatible(id,kind,index))throw new Error('Il ruolo del calciatore non è compatibile con questo posto.');
  const source=location(id),old=draft[kind][index];
  if(source?.kind===kind&&source.index===index)return;
  if(source)draft[source.kind][source.index]=old&&compatible(old,source.kind,source.index)?old:null;
  draft[kind][index]=id;chosen=null;
  normalizeCaptains();
 }
 function selectorsDisabled(value){host?.querySelectorAll('#ml-lineup-team,#ml-lineup-round').forEach(node=>node.disabled=value)}
 function selector(){
  const data=M.S.data,mine=M.myTeam(),rounds=data.competitions.flatMap(c=>c.rounds.map(r=>({...r,competition:c.name})));
  if(!data.commissioner&&!mine){host.innerHTML='<p>Richiedi prima l’assegnazione della tua squadra dalla sezione Rose.</p>';return}
  if(!rounds.length){host.innerHTML='<p>L’amministratore deve creare il calendario prima di inserire le formazioni.</p>';return}
  const teams=data.commissioner?data.teams:[mine];if(!teams.length){host.innerHTML='<p>Crea o importa prima le squadre.</p>';return}
  if(!teams.some(t=>t.id===selectedTeam))selectedTeam=mine?.id||teams.find(t=>t.roster_status!=='DRAFT')?.id||teams[0].id;
  const ordered=[...rounds].sort((a,b)=>a.deadline.localeCompare(b.deadline)),next=ordered.find(r=>new Date(r.deadline)>new Date())||ordered.at(-1);
  if(!ordered.some(r=>r.id===selectedRound))selectedRound=next.id;
  host.innerHTML='<div class="ml-toolbar">'+(data.commissioner?'<label>Squadra<select id="ml-lineup-team">'+teams.map(t=>option(t.id,t.team_name+(t.user_id?'':' · da assegnare'),t.id===selectedTeam)).join('')+'</select></label>':'')+
   '<label>Giornata<select id="ml-lineup-round">'+ordered.map(r=>option(r.id,r.competition+' · Serie A G'+r.real_round,r.id===selectedRound)).join('')+'</select></label><span id="ml-lineup-countdown" class="ml-chip" role="status"></span></div><div id="ml-lineup-editor"></div>';
  const refresh=()=>{selectedRound=host.querySelector('#ml-lineup-round').value;selectedTeam=host.querySelector('#ml-lineup-team')?.value||mine.id;return load(selectedRound,selectedTeam)};
  host.querySelector('#ml-lineup-round').onchange=()=>M.run(refresh);const teamSelect=host.querySelector('#ml-lineup-team');if(teamSelect)teamSelect.onchange=()=>M.run(refresh);
  load(selectedRound,selectedTeam).catch(error=>M.message(error.message,true));
 }
 async function load(rid,tid){
  clearInterval(timer);picker?.close();chosen=null;const nonce=++sequence,target=host,editor=target.querySelector('#ml-lineup-editor'),team=M.S.data.teams.find(t=>t.id===tid);
  if(team?.roster_status==='DRAFT'){context=null;editor.innerHTML='<p>Completa la rosa di '+e(team.team_name)+' prima di inserire la formazione.</p>'+(team.user_id===M.S.data.user_id?button('Crea la tua rosa','tab','market'):'');return}
  editor.innerHTML='<p role="status">Caricamento formazione…</p>';selectorsDisabled(true);let data;
  try{data=await api(M.base()+'/rounds/'+rid+'/teams/'+tid)}
  finally{if(nonce===sequence&&target===host)selectorsDisabled(false)}
  if(nonce!==sequence||target!==host||!target.isConnected||M.S.tab!=='lineup')return;
  context=data;const old=data.lineup;
  draft={formation:old?.formation||data.round.rules.allowed_formations[0],starters:Array(11).fill(null),bench:old?[...old.bench]:Array(14).fill(null),
   captain_id:old?.captain_id||null,vice_captain_id:old?.vice_captain_id||null,revision:old?.revision||0};
  if(old)draft.starters=P.assign(old.starters,context.players,draft.formation,data.round.rules.game_mode);
  render();timer=setInterval(()=>{if(host?.isConnected)countdown();else clearInterval(timer)},1000);countdown();
 }
 function countdown(){
  const node=host?.querySelector('#ml-lineup-countdown');if(!node||!context)return;
  const left=new Date(context.round.deadline)-Date.now();node.textContent=locked()?'Formazione bloccata':Math.max(0,Math.floor(left/3600000))+'h '+Math.floor((left%3600000)/60000)+'m '+Math.floor((left%60000)/1000)+'s alla scadenza';
  if(locked()){picker?.close();host.querySelectorAll('#ml-lineup-editor button,#ml-lineup-editor select').forEach(b=>b.disabled=true);host.querySelectorAll('[draggable]').forEach(n=>n.draggable=false)}
 }
 function slot(kind,index){
  const p=player(draft[kind][index]),label=kind==='bench'?'Panchina '+(index+1):labels()[index];
  return '<div class="'+(kind==='bench'?'ml-bench-slot':'ml-slot')+'" data-drop-kind="'+kind+'" data-drop-index="'+index+'"><button type="button" class="ml-player-slot" data-lineup-slot="'+kind+'" data-index="'+index+'"'+(p?' draggable="true" data-drag-player="'+p.player_id+'"':'')+
   ' aria-label="'+e((p?p.name+' · ': 'Scegli calciatore · ')+label)+'">'+(kind==='bench'?'<span class="ml-slot-number">'+(index+1)+'</span>':'')+
   (p?P.avatar(p):'<span class="ml-empty-avatar" aria-hidden="true">+</span>')+'<span class="ml-slot-name">'+e(p?.name||'Scegli '+label)+'</span><small>'+e(p?.player_team||label)+'</small></button></div>';
 }
 function render(){
  const editor=host.querySelector('#ml-lineup-editor'),used=new Set(draft.starters.concat(draft.bench).filter(Boolean)),captains=context.round.rules.modifiers?.captain?.enabled||context.round.rules.modifiers?.captain_double_bonus;
  editor.innerHTML='<h3>Formazione · '+e(context.team.team_name)+'</h3>'+(context.admin_edit?'<p class="ml-note">Stai gestendo la formazione di <strong>'+e(context.team.team_name)+'</strong> come amministratore. Il salvataggio viene registrato a tuo nome e rispetta la scadenza.</p>':'')+
   '<div class="ml-toolbar"><label>Modulo<select id="ml-formation">'+context.round.rules.allowed_formations.map(f=>option(f,f,f===draft.formation)).join('')+'</select></label><button type="button" data-lineup="recommend">Consiglia 11 con Tattica90</button><button type="button" data-lineup="save">Salva formazione</button></div>'+
   '<p><small>'+draft.starters.filter(Boolean).length+'/11 titolari · '+draft.bench.filter(Boolean).length+'/14 in panchina · Scadenza '+e(M.date(context.round.deadline))+'</small></p><p id="ml-placement-help" role="status">'+(chosen?'Selezionato '+e(player(chosen)?.name)+': scegli il posto sul campo o in panchina.':'Tocca un posto per scegliere il calciatore, oppure trascina un nome sul campo o su uno dei 14 posti in panchina.')+'</p>'+
   '<div class="ml-pitch-wrap"><div>'+P.pitch(draft.formation,i=>slot('starters',i))+'<h3>Panchina · scegli l’ordine di subentro</h3><div class="ml-bench-slots">'+Array.from({length:14},(_,i)=>slot('bench',i)).join('')+'</div></div>'+
   '<div class="ml-roster-pool"><h3>Rosa · '+e(context.team.team_name)+'</h3><p><small>I calciatori già schierati non sono selezionabili nella rosa. Per spostarli, trascina il loro avatar dal campo o dalla panchina.</small></p>'+
   ['P','D','C','A'].map(role=>'<h4>'+({P:'Portieri',D:'Difensori',C:'Centrocampisti',A:'Attaccanti'}[role])+'</h4>'+context.players.filter(p=>p.role===role).map(p=>'<div class="ml-roster-row"><button type="button" data-lineup-select="'+p.player_id+'" data-drag-player="'+p.player_id+'" draggable="'+(!used.has(p.player_id))+'"'+(used.has(p.player_id)?' disabled aria-label="'+e(p.name+' · già schierato')+'"':'')+' aria-pressed="'+(chosen===p.player_id)+'">'+P.avatar(p,'ml-avatar-small')+'<span><strong>'+e(p.name)+'</strong><small>'+e(p.player_team||'')+(context.round.rules.game_mode==='mantra'?' · '+e(p.mantra_roles):'')+' · '+(used.has(p.player_id)?'già schierato':'da schierare')+'</small></span></button><span class="ml-player-insights"><span>'+n(p.probability)+(p.probability!=null?'%':'')+'</span><small>IFF '+n(p.iff)+' · VT90 '+n(p.mean_vt90)+'</small></span></div>').join('')).join('')+'</div></div>'+
   (captains?'<details class="ml-card"><summary>Capitano · modificatore attivo</summary><div class="ml-fields"><label>Capitano<select id="ml-captain">'+option('','Scegli')+draft.starters.filter(Boolean).map(id=>option(id,player(id).name,id===draft.captain_id)).join('')+'</select></label><label>Vice capitano<select id="ml-vice">'+option('','Scegli')+[...used].filter(id=>id!==draft.captain_id).map(id=>option(id,player(id).name,id===draft.vice_captain_id)).join('')+'</select></label></div></details>':'');
  editor.querySelector('#ml-formation').onchange=event=>{draft.formation=event.target.value;draft.starters=P.assign(draft.starters.filter(Boolean),context.players,draft.formation,context.round.rules.game_mode);normalizeCaptains();render();countdown()};
  editor.querySelectorAll('[data-lineup]').forEach(b=>b.onclick=()=>M.run(()=>action(b.dataset.lineup)));
  editor.querySelectorAll('[data-lineup-select]').forEach(b=>b.onclick=()=>{if(locked()||location(Number(b.dataset.lineupSelect)))return;chosen=Number(b.dataset.lineupSelect);render()});
  editor.querySelectorAll('[data-lineup-slot]').forEach(b=>b.onclick=()=>M.run(async()=>{if(locked())return;const kind=b.dataset.lineupSlot,index=Number(b.dataset.index);if(chosen){place(chosen,kind,index);render()}else choose(kind,index)}));
  editor.querySelectorAll('[data-drag-player]').forEach(b=>{b.ondragstart=event=>{if(locked()||(b.hasAttribute('data-lineup-select')&&location(Number(b.dataset.dragPlayer)))){event.preventDefault();return}dragged=Number(b.dataset.dragPlayer);event.dataTransfer.setData('text/plain',String(dragged));event.dataTransfer.effectAllowed='move'};b.ondragend=()=>{dragged=null;editor.querySelectorAll('.ml-drop-active').forEach(n=>n.classList.remove('ml-drop-active'))}});
  editor.querySelectorAll('[data-drop-kind]').forEach(node=>{
   node.ondragover=event=>{if(!locked()&&compatible(dragged,node.dataset.dropKind,Number(node.dataset.dropIndex))){event.preventDefault();event.dataTransfer.dropEffect='move';node.classList.add('ml-drop-active')}};
   node.ondragleave=()=>node.classList.remove('ml-drop-active');
   node.ondrop=event=>{event.preventDefault();node.classList.remove('ml-drop-active');const id=Number(event.dataTransfer.getData('text/plain'));M.run(async()=>{place(id,node.dataset.dropKind,Number(node.dataset.dropIndex));dragged=null;render()})};
  });
  const cap=editor.querySelector('#ml-captain'),vice=editor.querySelector('#ml-vice');if(cap)cap.onchange=()=>{draft.captain_id=Number(cap.value)||null;if(draft.vice_captain_id===draft.captain_id)draft.vice_captain_id=null;render()};if(vice)vice.onchange=()=>draft.vice_captain_id=Number(vice.value)||null;
  countdown();
 }
 function choose(kind,index){
  if(!picker){picker=document.createElement('dialog');picker.id='ml-lineup-picker';picker.className='ml-modal';document.body.append(picker)}
  const eligible=context.players.filter(p=>compatible(p.player_id,kind,index)&&!location(p.player_id)),old=draft[kind][index];
  picker.innerHTML='<div class="ml-head"><h3>'+e(kind==='bench'?'Panchina · posto '+(index+1):'Scegli '+labels()[index])+'</h3><button type="button" data-picker-close>Chiudi</button></div><label>Cerca calciatore<input type="search" id="ml-picker-search" autocomplete="off"></label>'+
   '<p class="ml-muted">Sono disponibili solo i calciatori non ancora schierati. Per spostare un giocatore già inserito, trascina il suo avatar dal campo o dalla panchina.</p><div id="ml-picker-players">'+eligible.map(p=>{const loc=location(p.player_id);return '<button type="button" class="ml-picker-player" data-picker-player="'+p.player_id+'" data-player-search="'+e((p.name+' '+(p.player_team||'')).toLowerCase())+'">'+P.avatar(p,'ml-avatar-small')+'<span><strong>'+e(p.name)+'</strong><small>'+e(p.player_team||'')+' · '+e(p.mantra_roles||p.role)+(loc?' · '+(loc.kind==='bench'?'panchina '+(loc.index+1):'titolare'):'')+'</small></span></button>'}).join('')+(eligible.length?'':'<p class="ml-muted" role="status">Nessun calciatore disponibile per questo posto. Puoi liberare un posto oppure spostare un avatar già schierato.</p>')+'</div>'+(old?'<p><button type="button" data-picker-remove>Libera questo posto</button></p>':'');
  picker.querySelector('[data-picker-close]').onclick=()=>picker.close();
  picker.querySelector('#ml-picker-search').oninput=event=>{const q=event.target.value.toLowerCase();picker.querySelectorAll('[data-player-search]').forEach(n=>n.hidden=!n.dataset.playerSearch.includes(q))};
  picker.querySelectorAll('[data-picker-player]').forEach(b=>b.onclick=()=>M.run(async()=>{const id=Number(b.dataset.pickerPlayer);if(location(id))throw new Error('Il calciatore è già schierato. Scegline uno disponibile.');place(id,kind,index);picker.close();render()}));
  const remove=picker.querySelector('[data-picker-remove]');if(remove)remove.onclick=()=>{if(locked())return;draft[kind][index]=null;if(draft.captain_id===old)draft.captain_id=null;if(draft.vice_captain_id===old)draft.vice_captain_id=null;picker.close();render()};
  picker.showModal();picker.querySelector('#ml-picker-search').focus();
 }
 async function action(name){
  if(locked())throw new Error('Formazione bloccata alla scadenza.');selectorsDisabled(true);
  host.querySelectorAll('#ml-lineup-editor button,#ml-lineup-editor select').forEach(node=>node.disabled=true);
  try{
   if(name==='recommend'){
    const data=await api(M.base()+'/rounds/'+context.round.id+'/teams/'+context.team.id+'/recommend?formation='+encodeURIComponent(draft.formation));
    draft.starters=P.assign(data.starters,context.players,draft.formation,context.round.rules.game_mode);
    draft.bench=draft.bench.map(id=>draft.starters.includes(id)?null:id);normalizeCaptains();
    M.message(data.explanation+' Completa la panchina nell’ordine che preferisci.');
   }
   if(name==='save'){
    if(draft.starters.filter(Boolean).length!==11||draft.bench.filter(Boolean).length!==14)throw new Error('Completa gli 11 titolari e scegli tutti i 14 posti in panchina.');
    const saved=await M.json(M.base()+'/rounds/'+context.round.id+'/teams/'+context.team.id+'/lineup',draft,'PUT');draft.revision=saved.revision;M.message('Formazione di '+context.team.team_name+' salvata. Puoi modificarla fino alla scadenza.');
   }
   render();
  }finally{selectorsDisabled(false);host.querySelectorAll('#ml-lineup-editor button,#ml-lineup-editor select').forEach(node=>node.disabled=node.hasAttribute('data-lineup-select')&&!!location(Number(node.dataset.lineupSelect)));countdown()}
 }
 window.ManagedLeagueLineup={start:node=>{sequence++;clearInterval(timer);picker?.close();host=node;selector()}};
})();
