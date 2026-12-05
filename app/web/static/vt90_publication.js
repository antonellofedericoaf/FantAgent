
(() => {
 'use strict';const e=esc,n=v=>v==null?'—':Number(v).toLocaleString('it-IT',{maximumFractionDigits:2});
 const root=document.createElement('section');root.id='vt90-publication';root.className='view managed-leagues';document.querySelector('main').append(root);
 let current=null,mid=null,catalog=null,busy=false;
 const json=(url,data,method='POST')=>api(url,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 function status(value,error=false){const node=root.querySelector('#pub-status');if(node){node.textContent=value;node.classList.toggle('error',error)}}
 async function run(work){if(busy)return;busy=true;root.setAttribute('aria-busy','true');try{await work()}catch(error){status(error.message+(error.detail?.issues?'\n'+error.detail.issues.join('\n'):''),true)}finally{busy=false;root.removeAttribute('aria-busy')}}
 const path=()=>'/api/admin/vt90-publication/matches';
 function shell(){root.innerHTML='<article class="panel"><div class="ml-head"><div><p class="eyebrow">AMMINISTRAZIONE GENERALE</p><h2>Validazione e pubblicazione VT90</h2></div></div><p class="ml-note">Pubblica i voti solo quando la partita è conclusa e tutti i dati e gli episodi sono stati verificati. Le leghe ricevono esclusivamente queste versioni ufficiali. Ogni ripubblicazione resta nello storico.</p><div class="ml-toolbar"><label>Giornata Serie A <input id="pub-round" type="number" min="1" max="38" value="13"></label><button type="button" id="pub-load">Carica partite</button></div><p id="pub-status" class="ml-status" role="status"></p><div id="pub-matches"></div><div id="pub-review"></div></article>';root.querySelector('#pub-load').onclick=()=>run(load)}
 async function load(){
  const data=await api(path()+'?season='+encodeURIComponent(state.season)+'&round='+Number(root.querySelector('#pub-round').value));
  root.querySelector('#pub-matches').innerHTML='<div class="ml-grid ml-section-title">'+data.matches.map(m=>'<article class="ml-card"><strong>'+e(m.home)+' — '+e(m.away)+'</strong><p>'+e(m.score?.home??'—')+'–'+e(m.score?.away??'—')+' · '+e(m.validation_status==='VALIDATED'?'Pubblicata v'+m.publication.revision:m.validation_status==='PENDING_VALIDATION'?'Da validare':'In programma')+'</p><p><small>'+m.pending_drafts+' segnalazioni in attesa</small></p>'+(m.match_id?'<button type="button" data-pub-open="'+m.match_id+'">Rivedi partita</button>':'<small>Partita da acquisire nelle Importazioni.</small>')+'</article>').join('')+'</div>';
  status(data.matches.length+' partite in calendario.');
 }
 async function review(id){
  mid=id;current=await api(path()+'/'+id+'?season='+encodeURIComponent(state.season));catalog=catalog||await api('/api/admin/vt90/manual-events/catalogue');
  const p=current,host=root.querySelector('#pub-review'),automatic=p.drafts.filter(d=>d.status==='approved'&&d.applied_automatically&&d.gravita==='AUTO_OPTA');
  host.innerHTML='<article class="ml-card ml-section-title"><div class="ml-head"><h3>'+e(p.match.home_team)+' — '+e(p.match.away_team)+'</h3><button type="button" data-pub-refresh>Ricarica anteprima</button></div>'+
   (p.changed_since_publication?'<p class="ml-note">I dati sono cambiati dopo la pubblicazione precedente. I voti ufficiali restano quelli della versione pubblicata fino alla nuova validazione.</p>':'')+
   '<h4>Stato dei dati</h4><p>'+e(p.ready?'Controlli automatici superati. Completa la revisione prima di pubblicare.':p.issues.join(' · '))+'</p><p><small>'+p.sources.map(s=>e(s.kind)+' · '+new Date(s.imported_at).toLocaleString('it-IT')).join('<br>')+'</small></p>'+
   '<h4>Segnalazioni automatiche</h4>'+(p.drafts.length?p.drafts.map(d=>'<div class="ml-modifier"><strong>'+e(d.source_player_name)+' · '+e(d.stat_key)+'</strong><p>'+e(d.status)+' · '+e(d.gravita||'')+'</p>'+
    (d.status==='pending'&&d.id_giocatore?'<button type="button" data-pub-draft="'+d.id+'" data-decision="GRAVE">Conferma Grave</button> <button type="button" data-pub-draft="'+d.id+'" data-decision="GRAVISSIMO">Conferma Gravissimo</button> ':'')+
    (d.status==='pending'?'<button type="button" data-pub-draft="'+d.id+'" data-decision="dismiss">Scarta</button>':'')+
    (d.status==='approved'?'<button type="button" data-pub-draft="'+d.id+'" data-decision="GRAVE">Grave</button> <button type="button" data-pub-draft="'+d.id+'" data-decision="GRAVISSIMO">Gravissimo</button> <button type="button" data-pub-draft="'+d.id+'" data-decision="remove">Rimuovi</button>':'')+
    (!d.id_giocatore&&d.status==='pending'?'<p><small>Abbina prima il calciatore in Revisione VT90.</small></p>':'')+'</div>').join(''):'<p>Nessuna segnalazione rilevata.</p>')+
   (automatic.length?'<p><label class="ml-check"><input id="pub-ack-auto" type="checkbox">Confermo di mantenere AUTO_OPTA per i '+automatic.length+' episodi automatici applicati.</label></p>':'')+
   '<details class="ml-modifier"><summary>Aggiungi un episodio manuale</summary><form id="pub-manual"><div class="ml-fields"><label>Calciatore<select name="player">'+p.players.filter(x=>x.played||x.minutes>0).map(x=>'<option value="'+x.player_id+'">'+e(x.player)+'</option>').join('')+'</select></label><label>Episodio<select name="code">'+catalog.events.map(x=>'<option value="'+e(x.code)+'">'+e(x.label)+'</option>').join('')+'</select></label><label>Gravità<select name="severity"><option value="GRAVE">Grave</option><option value="GRAVISSIMO">Gravissimo</option></select></label><label>Nota<input name="note" maxlength="2000"></label></div><button>Aggiungi e ricalcola anteprima</button></form></details>'+
   '<details class="ml-modifier"><summary>Episodi manuali presenti · '+p.events.filter(x=>!x.deleted_at).length+'</summary>'+p.events.filter(x=>!x.deleted_at).map(x=>'<p>'+e(p.players.find(y=>y.player_id===x.id_giocatore)?.player||x.id_giocatore)+' · '+e(x.codice_evento)+' · '+e(x.gravita)+'</p>').join('')+'</details>'+
   '<h4>Anteprima VT90</h4><div class="ml-scroll" style="max-height:650px"><table><thead><tr><th>Calciatore</th><th>Minuti</th><th>VT90</th><th>Stato</th></tr></thead><tbody>'+p.players.map(x=>'<tr><td>'+e(x.player)+'</td><td>'+n(x.minutes)+'</td><td>'+(x.vt90!=null?'<button type="button" class="ml-vote" data-pub-vote="'+x.player_id+'">'+n(x.vt90)+'</button>':'—')+'</td><td>'+e(x.appearance==='sv'?'S.V.':x.appearance==='played'?'Con voto':'Da verificare')+'</td></tr>').join('')+'</tbody></table></div>'+
   '<p><label class="ml-check"><input id="pub-reviewed" type="checkbox">Ho verificato statistiche ed episodi e confermo la pubblicazione ufficiale di questa versione.</label></p><button type="button" id="pub-publish"'+(!p.ready?' disabled':'')+'>Valida partita e pubblica voti VT90</button></article>';
  host.querySelector('#pub-manual').onsubmit=event=>{event.preventDefault();run(async()=>{const f=new FormData(event.target);await json('/api/admin/vt90/manual-events',{id_partita:Number(mid),id_giocatore:Number(f.get('player')),codice_evento:f.get('code'),gravita:f.get('severity'),note_opzionali:f.get('note')||null,request_id:crypto.randomUUID()});await review(mid);status('Episodio salvato. Controlla l’anteprima aggiornata.')})};
  host.querySelector('#pub-publish').onclick=()=>run(async()=>{
   if(!host.querySelector('#pub-reviewed').checked)throw new Error('Conferma di aver revisionato la partita.');
   if(automatic.length&&!host.querySelector('#pub-ack-auto').checked)throw new Error('Conferma gli episodi che restano AUTO_OPTA.');
   const out=await json(path()+'/'+mid+'?season='+encodeURIComponent(state.season),{fingerprint:p.fingerprint,automatic_ack:p.automatic_ack});
   await load();await review(mid);status('Voti pubblicati · versione '+out.revision+'. Le giornate complete delle leghe sono state calcolate.');
  });
  host.scrollIntoView({block:'start',behavior:'smooth'});
 }
 root.addEventListener('click',event=>{const open=event.target.closest('[data-pub-open]'),refresh=event.target.closest('[data-pub-refresh]'),vote=event.target.closest('[data-pub-vote]'),draft=event.target.closest('[data-pub-draft]');
  if(open)run(()=>review(Number(open.dataset.pubOpen)));
  if(refresh)run(()=>review(mid));
  if(vote){const p=current.players.find(p=>p.player_id===Number(vote.dataset.pubVote));window.ManagedLeagues.showVote({...p,revision:'anteprima',published_at:new Date().toISOString(),model:'VT90 · non pubblicato'})}
  if(draft)run(async()=>{const d=current.drafts.find(x=>x.id===Number(draft.dataset.pubDraft)),decision=draft.dataset.decision;
   if(['dismiss','remove'].includes(decision))await json('/api/admin/vt90/drafts/'+d.id+'/'+decision,{revision:d.revision});
   else if(d.status==='pending')await json('/api/admin/vt90/drafts/'+d.id+'/approve',{id_partita:Number(mid),id_giocatore:d.id_giocatore,codice_evento:d.suggested_code,gravita:decision,revision:d.revision,note_opzionali:null});
   else await json('/api/admin/vt90/drafts/'+d.id+'/severity',{revision:d.revision,gravita:decision});
   await review(mid);status('Episodio aggiornato. Controlla l’anteprima prima di pubblicare.');
  });
 });
 const previous=showView;showView=function(id){const result=previous(id);if(id==='vt90-publication'&&state.user?.role==='admin'){shell();run(load)}return result};
})();
