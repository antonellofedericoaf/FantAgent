
(() => {
 'use strict';const M=window.ManagedLeagues,{e,button}=M,key='tattica90-team-invite';
 const raw=new URLSearchParams(location.hash.slice(1)).get('team-invite');
 if(raw&&/^[a-zA-Z0-9_-]{24}\.[a-f0-9]{64}$/.test(raw)){try{sessionStorage.setItem(key,raw)}catch{}}
 const pendingToken=()=>{try{return sessionStorage.getItem(key)}catch{return null}};
 function clearToken(){try{sessionStorage.removeItem(key)}catch{}if(location.hash.includes('team-invite='))history.replaceState(null,'',location.pathname+location.search)}
 const link=token=>location.origin+'/app?view=managed-leagues#team-invite='+token;
 function inbox(items){
  return '<div id="ml-invitation-inbox">'+(items.length?'<h3>Inviti a gestire una squadra</h3><div class="ml-grid">'+items.map(i=>'<article class="ml-card"><strong>'+e(i.team_name)+'</strong><p>'+e(i.league_name)+' · '+e(i.season)+'</p><p><small>Accetta per associare questa squadra al tuo account. Scadenza '+e(M.date(i.expires_at))+'.</small></p>'+button('Accetta squadra','accept-team-invite',i.id)+button('Rifiuta invito','decline-team-invite',i.id)+'</article>').join('')+'</div><hr>':'')+'</div>';
 }
 function card(team,data){
  const pending=(data.own_claims||[]).some(c=>c.team_id===team.id),mine=M.myTeam();
  const invitation=(data.team_invitations||[]).find(i=>i.team_id===team.id&&new Date(i.expires_at)>new Date());
  return (data.commissioner&&invitation?'<p class="ml-chip">Invito in attesa · '+e(invitation.recipient_email)+'</p>':'')+(team.user_id?'<p><small>Gestore: '+e(team.assigned_name||'Partecipante')+(data.commissioner&&team.assigned_email?' · '+e(team.assigned_email):'')+'</small></p>':'')+
   (!team.user_id&&!mine?(pending?'<p class="ml-note">Richiesta inviata · in attesa di approvazione dell’amministratore.</p>':button('Richiedi questa squadra','claim',team.id)):'')+
   (data.commissioner?'<p>'+button('Gestisci assegnazione','manage-assignment',team.id)+'</p>':'');
 }
 function formError(dialog,error){const status=dialog.querySelector('[data-assignment-status]');status.textContent=error.message;status.classList.add('error')}
 function manage(tid){
  const team=M.S.data.teams.find(t=>t.id===tid);if(!team)return;
  let dialog=document.querySelector('#ml-assignment-dialog');if(!dialog){dialog=document.createElement('dialog');dialog.id='ml-assignment-dialog';dialog.className='ml-modal managed-leagues';document.body.append(dialog)}
  const invitations=(M.S.data.team_invitations||[]).filter(i=>i.team_id===tid);
  dialog.innerHTML='<div class="ml-head"><h2>Assegnazione · '+e(team.team_name)+'</h2><button type="button" data-assignment-close>Chiudi</button></div>'+
   '<p>'+(team.user_id?'Associata a <strong>'+e(team.assigned_name||'Partecipante')+'</strong> · '+e(team.assigned_email||''):'Squadra ancora da assegnare.')+'</p>'+
   '<p class="ml-note">Puoi approvare una richiesta dalla sezione Amministrazione oppure invitare il partecipante tramite email. L’invito viene accettato usando un account con la stessa email verificata. Se la squadra ha già un gestore, la riassegnazione avviene solo all’accettazione.</p>'+
   '<p data-assignment-status class="ml-status" role="status"></p><form id="ml-send-team-invitation"><div class="ml-fields"><label>Email del partecipante<input name="email" type="email" maxlength="320" required autocomplete="off"></label></div><button>Invita a gestire la squadra</button></form><div id="ml-invitation-result"></div>'+
   (invitations.length?'<h3>Invito in attesa</h3>'+invitations.map(i=>'<div class="ml-modifier"><strong>'+e(i.recipient_email)+'</strong><p><small>Scadenza '+e(M.date(i.expires_at))+'</small></p><button type="button" data-copy-team-token="'+e(i.token)+'">Copia link dell’invito</button> <button type="button" data-revoke-team-invite="'+e(i.id)+'">Annulla invito</button></div>').join(''):'')+
   (team.user_id?'<details class="ml-modifier"><summary>Rimuovi l’associazione attuale</summary><p>Il partecipante perderà la gestione di questa squadra. Rosa, crediti, formazioni e risultati restano conservati. Le proposte di scambio e gli inviti in attesa verranno annullati. Dopo la rimozione puoi creare il nuovo invito.</p><button type="button" id="ml-remove-team-assignment">Rimuovi associazione a '+e(team.assigned_name||'questo partecipante')+'</button></details>':'');
  const work=fn=>M.run(async()=>{try{await fn()}catch(error){formError(dialog,error)}});
  dialog.querySelector('[data-assignment-close]').onclick=()=>dialog.close();
  dialog.querySelector('#ml-send-team-invitation').onsubmit=event=>{event.preventDefault();work(async()=>{
   const email=new FormData(event.target).get('email');
   const result=await M.json(M.base()+'/teams/'+tid+'/invitations',{email,revision:team.assignment_revision});
   await M.reload();
   dialog.querySelector('[data-assignment-status]').textContent=result.message;
   dialog.querySelector('[data-assignment-status]').classList.remove('error');
   const resultHost=dialog.querySelector('#ml-invitation-result');
   resultHost.innerHTML='<div class="ml-modifier"><p>Link personale per il destinatario:</p><input readonly aria-label="Link invito" value="'+e(link(result.token))+'" style="width:100%"><p><button type="button" data-new-copy>Copia link</button></p><small>Valido fino al '+e(M.date(result.expires_at))+'.</small></div>';
   resultHost.querySelector('[data-new-copy]').onclick=()=>work(async()=>{await navigator.clipboard.writeText(link(result.token));dialog.querySelector('[data-assignment-status]').textContent='Link copiato.'});
   event.target.querySelector('button').disabled=true;
  })};
  dialog.querySelectorAll('[data-copy-team-token]').forEach(b=>b.onclick=()=>work(async()=>{await navigator.clipboard.writeText(link(b.dataset.copyTeamToken));dialog.querySelector('[data-assignment-status]').textContent='Link copiato.'}));
  dialog.querySelectorAll('[data-revoke-team-invite]').forEach(b=>b.onclick=()=>work(async()=>{await M.json(M.base()+'/team-invitations/'+b.dataset.revokeTeamInvite+'/revoke',{});dialog.close();await M.reload();M.message('Invito annullato.');toast('Invito annullato.')}));
  const remove=dialog.querySelector('#ml-remove-team-assignment');
  if(remove)remove.onclick=()=>work(async()=>{
   await M.json(M.base()+'/teams/'+tid+'/unassign',{revision:team.assignment_revision,expected_user_id:team.user_id,reason:'Associazione rimossa dall’amministratore della lega'});
   dialog.close();await M.reload();M.message('Associazione rimossa. Puoi invitare un altro partecipante o approvare una nuova richiesta.');toast('Associazione rimossa: '+team.team_name);
  });
  dialog.showModal();
 }
 async function action(b){
  if(b.dataset.ml==='manage-assignment'){manage(b.dataset.id);return}
  if(!['accept-team-invite','decline-team-invite'].includes(b.dataset.ml))return;
  const accepted=b.dataset.ml==='accept-team-invite',out=await M.json('/api/leagues/team-invitations/'+b.dataset.id+'/respond',{accept:accepted});clearToken();
  if(accepted){M.S.tab='rosters';await M.open(out.league_id,out.season_id);M.message('Invito accettato: la squadra è ora associata al tuo account.');toast('Squadra associata al tuo account.')}
  else{await M.home();M.message('Invito rifiutato.')}
 }
 async function checkLink(){
  const token=pendingToken();if(!token)return;
  try{
   const invite=await M.json('/api/leagues/team-invitations/preview',{token});
   M.message('Invito per '+invite.team_name+': usa “Accetta squadra” per confermare.');
  }catch(error){M.message(error.message,true);if([404,409].includes(error.status))clearToken()}
 }
 window.ManagedLeagueAssignments={card,inbox,action,checkLink};
 window.addEventListener('load',()=>{accountReady.then(()=>{if(pendingToken())showView('managed-leagues')}).catch(()=>{})});
})();
