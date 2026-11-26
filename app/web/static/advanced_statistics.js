/* Local, display-only statistics. This code never calls the source provider. */
(() => {
 const has=data=>Boolean(data?.groups?.some(g=>g.items.some(i=>i.value!=null)));
 const fmt=value=>Number(value).toLocaleString('it-IT',{maximumFractionDigits:3});
 function render(data){
  if(!has(data))return '';
  const aggregate=data.scope==='aggregate';
  return `<p class="hint">Fonte ${esc(data.source)} · ${Number(data.matches)} ${data.matches===1?'partita disponibile':'partite disponibili'}. Queste statistiche non modificano VT90.${aggregate?' I totali riguardano soltanto le partite disponibili; la velocità indica il massimo rilevato.':''}</p>`+data.groups.map(group=>`<section class="stat-group"><h4>${esc(group.title)}</h4>${FootballPresentation.cards(group.items.filter(i=>i.value!=null).map(i=>[i.label+(aggregate?' · '+i.samples+'/'+data.matches+' gare':''),fmt(i.value),i.unit?' '+i.unit:'']))}</section>`).join('');
 }
 function section(data){return has(data)?`<details class="profile-section advanced-statistics"><summary>Statistiche avanzate</summary>${render(data)}</details>`:''}
 async function attach(rows,scope,context,options={}){
  rows=rows.map(r=>({...r,advanced_available:false}));
  const ids=[...new Set(rows.map(r=>Number(r.player_id)).filter(n=>Number.isInteger(n)&&n>0))];
  if(!ids.length||ids.length>300)return rows;
  const params=new URLSearchParams({season:context.season,player_ids:ids.join(',')});
  if(context.team&&context.team!=='__all__')params.set('team',context.team);
  if(context.competition)params.set('competition',context.competition);
  if(context.friendlies_only)params.set('friendlies_only','true');
  try{
   const data=await api('/api/football/advanced/availability?'+params,options),matches=new Set(data.matches);
   return rows.map(r=>({...r,advanced_available:scope==='match'?matches.has(r.player_id+':'+r.match_id):Boolean(data.players[String(r.player_id)]),_advanced_context:{...context,team:context.team==='__all__'?null:context.team,scope,match_id:scope==='match'?r.match_id:null}}));
  }catch(error){if(error.name==='AbortError')throw error;return rows}
 }
 function column(rows){
  if(!rows.some(r=>r.advanced_available))return null;
  return ['Statistiche avanzate','advanced_available',(value,row)=>value?`<button type="button" class="secondary" data-advanced-stats="${Number(row.player_id)}" data-advanced-name="${esc(row.player)}" data-advanced-context="${esc(JSON.stringify(row._advanced_context))}" aria-label="${esc('Statistiche avanzate di '+row.player)}">Apri dettagli</button>`:'<button type="button" class="secondary" disabled title="Dati avanzati non disponibili per questa selezione">Non disponibili</button>'];
 }
 const modal=document.createElement('div');modal.className='modal';modal.id='advanced-statistics-modal';modal.setAttribute('role','dialog');modal.setAttribute('aria-modal','true');modal.setAttribute('aria-label','Statistiche avanzate del calciatore');
 modal.innerHTML='<div class="modal-card"><button type="button" class="modal-close" aria-label="Chiudi statistiche avanzate">×</button><div class="advanced-statistics-content"></div></div>';document.body.append(modal);
 const content=modal.querySelector('.advanced-statistics-content'),closeButton=modal.querySelector('.modal-close');let controller=null,sequence=0,returnFocus=null;
 function close(){sequence++;controller?.abort();modal.classList.remove('open');document.body.classList.toggle('profile-open',document.querySelector('#player-modal').classList.contains('open'));returnFocus?.focus?.()}
 closeButton.onclick=close;modal.onclick=e=>{if(e.target===modal)close()};
 document.addEventListener('keydown',e=>{if(!modal.classList.contains('open'))return;if(e.key==='Escape'){close();return}if(e.key==='Tab'){const controls=[...modal.querySelectorAll('button,[tabindex="0"]')].filter(el=>!el.disabled&&el.getClientRects().length);const first=controls[0],last=controls.at(-1);if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus()}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus()}}});
 async function open(button){
  const context=JSON.parse(button.dataset.advancedContext),token=++sequence;controller?.abort();controller=new AbortController();returnFocus=button;
  modal.classList.add('open');document.body.classList.add('profile-open');content.textContent='Caricamento statistiche avanzate…';closeButton.focus();
  const params=new URLSearchParams({season:context.season});
  for(const key of ['match_id','team','competition'])if(context[key]&&context[key]!=='__all__')params.set(key,context[key]);
  if(context.friendlies_only)params.set('friendlies_only','true');
  try{const data=await api(`/api/football/advanced/players/${Number(button.dataset.advancedStats)}?`+params,{signal:controller.signal});if(token!==sequence)return;content.innerHTML=`<h2>${esc(button.dataset.advancedName)} · Statistiche avanzate</h2>`+render(data);modal.querySelector('.modal-card').scrollTop=0}
  catch(error){if(error.name!=='AbortError'&&token===sequence){content.textContent=error.message;button.disabled=true}}
 }
 document.addEventListener('click',event=>{const button=event.target.closest('[data-advanced-stats]');if(button&&!button.disabled)open(button)});
 window.AdvancedStats={section,render,attach,column};
})();
