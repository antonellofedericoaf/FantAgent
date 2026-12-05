
(() => {
 'use strict';const M=window.ManagedLeagues,{e,n,button,option}=M;let free=[];
 async function render(host){
  const d=M.S.data,mine=M.myTeam(),open=d.season.settings.market_open;
  host.innerHTML='<h3>Mercato di lega · '+(open?'aperto':'chiuso')+'</h3><p>Ogni operazione mantiene la rosa a 25 calciatori. Gli acquisti dei liberi usano la quotazione del listone al momento della conferma. Rimborso svincoli: '+d.season.settings.refund_pct+'% del costo di acquisto, arrotondato per difetto.</p><div id="ml-market-forms"></div><h3>Proposte di scambio</h3>'+
   (d.trades.length?d.trades.map(t=>{
    const proposer=d.teams.find(x=>x.id===t.proposer_team_id),receiver=d.teams.find(x=>x.id===t.receiver_team_id),names=ids=>ids.map(id=>d.rosters.find(p=>p.player_id===id)?.name||'#'+id).join(', '),
     active=['PENDING','PENDING_ADMIN'].includes(t.status)&&new Date(t.expires_at)>new Date();
    return '<article class="ml-card"><h4>'+e(proposer?.team_name)+' → '+e(receiver?.team_name)+'</h4><p>Offre: '+e(names(t.offered_player_ids))+' + '+n(t.offered_credits)+' crediti</p><p>Chiede: '+e(names(t.requested_player_ids))+' + '+n(t.requested_credits)+' crediti</p><p><span class="ml-chip">'+e(({PENDING:'In attesa del destinatario',PENDING_ADMIN:'In attesa dell’amministratore',ACCEPTED:'Concluso',REJECTED:'Rifiutato',CANCELLED:'Annullato',EXPIRED:'Scaduto'}[active?t.status:['PENDING','PENDING_ADMIN'].includes(t.status)?'EXPIRED':t.status]))+'</span> <small>Scadenza '+e(M.date(t.expires_at))+'</small></p>'+
     (active&&t.status==='PENDING'&&receiver?.user_id===d.user_id?button('Accetta','trade-accept',t.id)+button('Rifiuta','trade-reject',t.id):'')+
     (active&&proposer?.user_id===d.user_id?button('Annulla proposta','trade-cancel',t.id):'')+
     (active&&t.status==='PENDING_ADMIN'&&d.commissioner?button('Approva e concludi','trade-approve',t.id)+button('Rifiuta','trade-reject',t.id):'')+'</article>';
   }).join(''):'<p>Nessuna proposta.</p>')+
   '<h3>Storico movimenti</h3><div class="ml-scroll"><table><thead><tr><th>Data</th><th>Operazione</th><th>Descrizione</th></tr></thead><tbody>'+d.movements.map(m=>'<tr><td>'+e(M.date(m.created_at))+'</td><td>'+e(m.action_type.replaceAll('_',' '))+'</td><td>'+e(m.description)+'</td></tr>').join('')+'</tbody></table></div>';
  if(!mine||!open)return;
  try{
   free=(await api(M.base()+'/free-agents')).players;
   const roster=d.rosters.filter(p=>p.team_id===mine.id),forms=host.querySelector('#ml-market-forms');
   if(!forms)return;
   forms.innerHTML='<div class="ml-grid"><form id="ml-replace" class="ml-card"><h3>Svincola e acquista un libero</h3><p><strong>'+n(mine.credits)+' crediti disponibili</strong></p><div class="ml-fields"><label>Da svincolare<select name="outgoing">'+roster.map(p=>option(p.player_id,p.name+' · '+p.role+' · rimborso '+Math.floor(p.purchase_price*d.season.settings.refund_pct/100))).join('')+'</select></label><label>Libero da acquistare<select name="incoming"></select></label></div><p id="ml-purchase-summary"></p><button>Conferma svincolo e acquisto</button></form>'+
    '<form id="ml-propose" class="ml-card"><h3>Proponi uno scambio</h3><div class="ml-fields"><label>Squadra destinataria<select name="receiver">'+d.teams.filter(t=>t.id!==mine.id&&t.user_id).map(t=>option(t.id,t.team_name)).join('')+'</select></label><label>I tuoi calciatori<select name="offered" multiple size="7">'+roster.map(p=>option(p.player_id,p.name+' · '+p.role)).join('')+'</select></label><label>Calciatori richiesti<select name="requested" multiple size="7"></select></label><label>Crediti offerti<input type="number" min="0" max="'+mine.credits+'" name="offered_credits" value="0" required></label><label>Crediti richiesti<input type="number" min="0" max="1000000000" name="requested_credits" value="0" required></label></div><p><small>Seleziona lo stesso numero di giocatori, mantenendo i ruoli della rosa. La disponibilità viene ricontrollata alla conclusione.</small></p><button>Invia proposta</button></form></div>';
   const replace=forms.querySelector('#ml-replace'),incoming=replace.elements.incoming,outgoing=replace.elements.outgoing;
   function refreshFree(){const p=roster.find(p=>p.player_id===Number(outgoing.value));incoming.innerHTML=free.filter(x=>d.season.settings.game_mode==='mantra'?(x.role==='P')===(p.role==='P'):x.role===p.role).map(x=>option(x.player_id,x.name+' · '+x.role+' · '+x.price+' crediti')).join('');summary()}
   function summary(){const p=roster.find(p=>p.player_id===Number(outgoing.value)),q=free.find(x=>x.player_id===Number(incoming.value));replace.querySelector('#ml-purchase-summary').textContent=q?'Rimborso '+Math.floor(p.purchase_price*d.season.settings.refund_pct/100)+' − acquisto '+q.price+' = saldo finale '+(mine.credits+Math.floor(p.purchase_price*d.season.settings.refund_pct/100)-q.price)+' crediti.':'Nessun libero disponibile per questo ruolo.'}
   outgoing.onchange=refreshFree;incoming.onchange=summary;refreshFree();
   replace.onsubmit=event=>{event.preventDefault();M.run(async()=>{const q=free.find(x=>x.player_id===Number(incoming.value));if(!q)throw new Error('Scegli un libero disponibile.');await M.json(M.base()+'/teams/'+mine.id+'/replace',{outgoing_id:Number(outgoing.value),incoming_id:q.player_id,quote_id:q.quote_id,request_key:crypto.randomUUID()});await M.reload();M.message('Svincolo e acquisto conclusi. Crediti e rose aggiornati.')})};
   const proposal=forms.querySelector('#ml-propose');
   function receiver(){proposal.elements.requested.innerHTML=d.rosters.filter(p=>p.team_id===proposal.elements.receiver.value).map(p=>option(p.player_id,p.name+' · '+p.role)).join('')}
   proposal.elements.receiver.onchange=receiver;receiver();
   proposal.onsubmit=event=>{event.preventDefault();M.run(async()=>{const f=proposal.elements;await M.json(M.base()+'/teams/'+mine.id+'/trades',{receiver_team_id:f.receiver.value,offered_player_ids:[...f.offered.selectedOptions].map(x=>Number(x.value)),requested_player_ids:[...f.requested.selectedOptions].map(x=>Number(x.value)),offered_credits:Number(f.offered_credits.value),requested_credits:Number(f.requested_credits.value)});await M.reload();M.message('Proposta di scambio inviata.')})};
  }catch(error){M.message(error.message,true)}
 }
 async function action(b){if(!b.dataset.ml.startsWith('trade-'))return;await M.json(M.base()+'/trades/'+b.dataset.id,{action:b.dataset.ml.slice(6)});await M.reload();M.message('Proposta aggiornata.')}
 window.ManagedLeagueMarket={render,action};
})();
