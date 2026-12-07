
/* Account plan, effective access and Premium trials have distinct server-owned states. */
(() => {
 'use strict';let rows=[],filter='all',search='',working=false;
 const date=value=>value?new Date(value).toLocaleString('it-IT',{dateStyle:'short',timeStyle:'short'}):'—';
 const sourceLabels={basic:'Basic',trial:'Premium · prova',subscription:'Premium · abbonamento',grant:'Premium · concessione manuale',admin:'Amministratore'};
 const trialLabels={never:'Mai richiesta',active:'Attiva',expired:'Scaduta',revoked:'Terminata dall’admin'};
 const normalizePlan=value=>['pro','premium'].includes(value)?'premium':'basic';
 const target=()=>document.querySelector('#admin-users-table');
 const send=(id,body,suffix='',method='POST')=>api('/api/admin/users/'+id+suffix,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 function option(value,label,current){return '<option value="'+value+'"'+(value===current?' selected':'')+'>'+label+'</option>'}
 function matches(row){
  const clean=value=>String(value||'').toLocaleLowerCase('it-IT').replace(/[_\s]+/g,'');const needle=clean(search);
  if(needle&&![row.display_name,row.email,String(row.id)].some(v=>clean(v).includes(needle)))return false;
  return filter==='trial-active'?row.trial.active:filter==='trial-used'?row.trial.ever_claimed:filter==='trial-expired'?['expired','revoked'].includes(row.trial.state):filter==='eligible'?row.trial.eligible:filter==='suspended'?row.status==='suspended':true;
 }
 function status(text,error=false){const node=document.querySelector('#admin-user-status');if(node){node.textContent=text;node.classList.toggle('error',error)}}
 async function execute(work){
  if(working)return;working=true;target().setAttribute('aria-busy','true');
  try{await work()}catch(error){status(error.message,true)}finally{working=false;target()?.removeAttribute('aria-busy')}
 }
 function render(){
  const visible=rows.filter(matches),node=target();
  node.innerHTML='<div class="admin-user-summary"><span><strong>'+rows.length+'</strong> utenti</span><span><strong>'+rows.filter(r=>r.trial.active).length+'</strong> prove attive</span><span><strong>'+rows.filter(r=>r.trial.ever_claimed).length+'</strong> hanno già usato la prova</span></div>'+
   '<div class="admin-user-filters"><label>Cerca nome, email o ID<input id="admin-user-search" type="search" value="'+esc(search)+'" autocomplete="off"></label><label>Mostra<select id="admin-user-filter">'+[['all','Tutti gli utenti'],['trial-active','Prova attiva'],['trial-used','Prova già utilizzata'],['trial-expired','Prova scaduta o terminata'],['eligible','Può richiedere la prova'],['suspended','Sospesi']].map(([value,label])=>option(value,label,filter)).join('')+'</select></label><button type="button" class="secondary" id="admin-users-reload">Aggiorna elenco</button></div>'+
   '<p id="admin-user-status" class="ml-status" role="status">'+visible.length+' utenti visualizzati.</p><div class="admin-users-scroll"><table><thead><tr><th>Account</th><th>Piano base / accesso effettivo</th><th>Prova gratuita Premium</th><th>Ruolo e stato</th><th>Azioni</th></tr></thead><tbody>'+
   visible.map(row=>{
    const trial=row.trial,own=row.id===state.user?.id||row.is_superuser&&!state.user?.is_superuser,eligible=trial.eligible?'Può attivarla':trial.ever_claimed&&!trial.claimed?'Diritto ripristinato dopo un utilizzo precedente':'';
    return '<tr data-admin-row="'+row.id+'"><td><strong>'+esc(row.display_name||'Utente')+'</strong>'+(row.is_superuser?' <span class="admin-test-tag">SuperUser</span>':'')+''+((row.email||'').includes('+clerk_test')?' <span class="admin-test-tag">Test Clerk</span>':'')+'<br><span>'+esc(row.email)+'</span><small>ID '+row.id+' · Iscritto '+esc(date(row.created_at))+'</small><small>Ultimo accesso: '+esc(date(row.last_login_at))+'</small></td>'+
     '<td><label class="sr-only" for="admin-plan-'+row.id+'">Piano base</label><select id="admin-plan-'+row.id+'" data-user-field="plan" data-original="'+normalizePlan(row.plan)+'">'+option('basic','Basic',normalizePlan(row.plan))+option('premium','Premium manuale',normalizePlan(row.plan))+'</select><small class="admin-effective-access">'+esc(row.effective_access==='suspended'?'Accesso sospeso':sourceLabels[row.premium_source]||row.effective_plan)+'</small></td>'+
     '<td><strong class="'+(trial.active?'admin-trial-active':'')+'">'+esc(trialLabels[trial.state])+'</strong>'+(trial.claimed?'<small>Attivata '+esc(date(trial.started_at))+'</small><small>Scadenza '+esc(date(trial.expires_at))+'</small><small>'+trial.duration_days+' giorni'+(trial.revoked_at?' · Terminata '+esc(date(trial.revoked_at)):'')+'</small>':'')+(eligible?'<small>'+esc(eligible)+'</small>':'')+
     (row.role!=='admin'?'<details class="admin-trial-actions"><summary>Gestisci prova</summary><p><small>Termina: mantiene la prova come utilizzata. Ripristina diritto: termina la prova corrente e permette all’utente di richiederla nuovamente. Riavvia: assegna una nuova durata da oggi. Gli abbonamenti restano validi.</small></p><label>Giorni<input type="number" min="1" max="90" value="'+row.default_trial_days+'" data-trial-days="'+row.id+'"></label><div>'+(row.status==='active'?'<button type="button" data-trial-action="grant" data-user="'+row.id+'">'+(trial.claimed?'Riavvia prova':'Attiva prova')+'</button>':'')+(trial.active?'<button type="button" data-trial-action="revoke" data-user="'+row.id+'">Termina prova</button>':'')+(trial.claimed?'<button type="button" data-trial-action="reset" data-user="'+row.id+'">Ripristina diritto alla prova</button>':'')+'</div></details>':'')+'</td>'+
     '<td><label class="sr-only" for="admin-role-'+row.id+'">Ruolo</label><select id="admin-role-'+row.id+'" data-user-field="role" data-original="'+row.role+'"'+(own?' disabled':'')+'>'+option('user','Utente',row.role)+option('admin','Admin',row.role)+'</select><label class="sr-only" for="admin-status-'+row.id+'">Stato</label><select id="admin-status-'+row.id+'" data-user-field="status" data-original="'+row.status+'"'+(own?' disabled':'')+'>'+option('active','Attivo',row.status)+option('suspended','Sospeso',row.status)+'</select></td>'+
     '<td><button type="button" class="secondary" data-save-user="'+row.id+'" disabled>Salva modifiche</button><button type="button" class="secondary" data-user-history="'+row.id+'">Storico</button></td></tr>';
   }).join('')+'</tbody></table></div>';
  const searchNode=node.querySelector('#admin-user-search');
  searchNode.oninput=event=>{const cursor=event.target.selectionStart;search=event.target.value;render();const next=node.querySelector('#admin-user-search');next.focus();next.setSelectionRange(cursor,cursor)};
  node.querySelector('#admin-user-filter').onchange=event=>{filter=event.target.value;render()};
  node.querySelector('#admin-users-reload').onclick=()=>execute(loadAdminUsers);
  node.querySelectorAll('[data-user-field]').forEach(input=>input.onchange=()=>{
   const row=input.closest('tr');row.querySelector('[data-save-user]').disabled=![...row.querySelectorAll('[data-user-field]')].some(x=>x.value!==x.dataset.original);
  });
  node.querySelectorAll('[data-save-user]').forEach(button=>button.onclick=()=>execute(async()=>{
   const id=Number(button.dataset.saveUser),row=rows.find(r=>r.id===id),changes={revision:row.admin_revision};
   button.closest('tr').querySelectorAll('[data-user-field]').forEach(input=>{if(input.value!==input.dataset.original)changes[input.dataset.userField]=input.value});
   await send(id,changes,'','PATCH');await loadAdminUsers();status('Utente aggiornato.');if(id===state.user?.id)await api('/api/account');
  }));
  node.querySelectorAll('[data-trial-action]').forEach(button=>button.onclick=()=>execute(async()=>{
   const id=Number(button.dataset.user),row=rows.find(r=>r.id===id),days=Number(node.querySelector('[data-trial-days="'+id+'"]').value);
   await send(id,{action:button.dataset.trialAction,days,revision:row.admin_revision},'/trial');await loadAdminUsers();status('Prova aggiornata. I permessi si adeguano alla successiva richiesta dell’utente.');
  }));
  node.querySelectorAll('[data-user-history]').forEach(button=>button.onclick=()=>execute(()=>history(Number(button.dataset.userHistory))));
 }
 async function history(id){
  const data=await api('/api/admin/users/'+id+'/history'),user=rows.find(r=>r.id===id);
  let dialog=document.querySelector('#admin-user-history-dialog');if(!dialog){dialog=document.createElement('dialog');dialog.id='admin-user-history-dialog';dialog.className='ml-modal';document.body.append(dialog)}
  const actionLabels={TRIAL_STARTED:'Prova richiesta dall’utente',TRIAL_GRANTED:'Prova attivata/riavviata dall’admin',TRIAL_REVOKED:'Prova terminata dall’admin',TRIAL_RESET:'Diritto alla prova ripristinato',ACCOUNT_UPDATED:'Account modificato'};
  dialog.innerHTML='<div class="ml-head"><h2>Storico · '+esc(user.display_name)+'</h2><button type="button" id="admin-close-history">Chiudi</button></div><p>Ultime 50 operazioni. Le prove precedenti all’introduzione dello storico restano visibili nella scheda dell’utente.</p>'+
   (data.events.length?data.events.map(event=>'<article class="admin-audit-event"><strong>'+esc(actionLabels[event.action]||event.action)+'</strong><p>'+esc(date(event.created_at))+' · '+esc(event.actor_name||'Utente rimosso')+'</p>'+
    (event.action==='ACCOUNT_UPDATED'?'<p>'+Object.entries(event.after_data).map(([k,v])=>esc(({plan:'Piano',role:'Ruolo',status:'Stato'}[k]||k))+': '+esc(event.before_data[k])+' → '+esc(v)).join(' · ')+'</p>':
     event.after_data?.trial?'<p>Dal '+esc(date(event.after_data.trial.started_at))+' al '+esc(date(event.after_data.trial.expires_at))+'</p>':'')+'</article>').join(''):'<p>Nessuna operazione registrata.</p>');
  dialog.querySelector('#admin-close-history').onclick=()=>dialog.close();dialog.showModal();
 }
 loadAdminUsers=async function(){rows=await api('/api/admin/users');render()};
})();
