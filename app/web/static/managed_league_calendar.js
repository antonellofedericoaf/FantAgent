(() => {
 'use strict';const M=window.ManagedLeagues,{e,n,button,option}=M;let competition=null,round=null;
 function render(host){
  const d=M.S.data;if(!d.competitions.some(c=>c.id===competition))competition=d.competitions[0].id;
  const cp=d.competitions.find(c=>c.id===competition);
  if(!cp.rounds.some(r=>r.id===round))round=(cp.rounds.find(r=>r.calculation_status?.current)||cp.rounds.find(r=>new Date(r.deadline)>new Date())||cp.rounds.at(-1))?.id;
  const r=cp.rounds.find(r=>r.id===round);if(!r){host.innerHTML='<p>Nessun turno disponibile.</p>';return}
  const index=cp.rounds.indexOf(r),state=r.calculation_status||{},calculated=!!r.calculated_at;
  host.innerHTML='<div class="ml-calendar-head"><div><p class="eyebrow">'+e(cp.type==='PUNTI_TOTALI'?'PUNTI TOTALI':'SCONTRI DIRETTI')+'</p><h3>'+e(cp.name)+'</h3></div><div class="ml-fields">'+
   '<label>Competizione<select id="ml-calendar-competition">'+d.competitions.map(c=>option(c.id,c.name,c.id===cp.id)).join('')+'</select></label><label>Giornata<select id="ml-calendar-round">'+cp.rounds.map(r=>option(r.id,'Turno '+r.ordinal+' · Serie A G'+r.real_round,r.id===round)).join('')+'</select></label></div></div>'+
   '<div class="ml-toolbar"><button type="button" id="ml-calendar-prev"'+(index===0?' disabled':'')+'>← Precedente</button><span class="ml-chip">'+e(calculated?'Calcolata · versione '+r.calculation_revision:state.current?'Giornata in corso':r.locked_at?'In attesa di calcolo':'Da giocare')+'</span><button type="button" id="ml-calendar-next"'+(index===cp.rounds.length-1?' disabled':'')+'>Successiva →</button></div>'+
   '<p><small>Consegna formazioni: '+e(M.date(r.deadline))+'</small></p><div class="ml-scroll ml-calendar-table"><table><thead><tr>'+(cp.type==='SCONTRI_DIRETTI'?'<th>Casa</th><th class="ml-score-column">Risultato</th><th>Trasferta</th><th>Punti</th>':'<th>Squadra</th><th>Punti giornata</th><th>Stato</th>')+'<th>Dettaglio</th></tr></thead><tbody>'+
   (cp.type==='SCONTRI_DIRETTI'?r.matches.map(m=>'<tr><td>'+team(m.home_team_id)+'</td><td class="ml-score-column"><span class="ml-calendar-score">'+(m.is_calculated&&m.away_team_id?m.home_goals+' – '+m.away_goals:'—')+'</span></td><td>'+team(m.away_team_id)+'</td><td>'+(m.is_calculated?n(m.home_points)+(m.away_team_id?' / '+n(m.away_points):''):'—')+'</td><td>'+button('Tabellino','results',r.id).replace('data-ml="results"','data-ml="results" data-score-match="'+e(m.id)+'"')+'</td></tr>').join(''):
    d.teams.map(t=>'<tr><td>'+team(t.id)+'</td><td data-round-score="'+e(t.id)+'">—</td><td>'+e(calculated?'Calcolata':'In attesa')+'</td><td>'+button('Tabellino','results',r.id)+'</td></tr>').join(''))+
   '</tbody></table></div><p class="ml-note">'+e(state.reason||'Il calcolo attende la fine delle partite, l’aggiornamento completo del martedì e i voti VT90 validati.')+'</p>'+
   (d.commissioner&&state.current&&state.can_calculate?button(calculated?'Ricalcola con VT90 validati':'Calcola con VT90 validati','calculate',r.id,'primary'):'');
  host.querySelector('#ml-calendar-competition').onchange=event=>{competition=event.target.value;round=null;render(host)};
  host.querySelector('#ml-calendar-round').onchange=event=>{round=event.target.value;render(host)};
  host.querySelector('#ml-calendar-prev').onclick=()=>{round=cp.rounds[index-1].id;render(host)};
  host.querySelector('#ml-calendar-next').onclick=()=>{round=cp.rounds[index+1].id;render(host)};
  if(cp.type==='PUNTI_TOTALI'&&calculated)api(M.base()+'/rounds/'+r.id+'/results').then(data=>{if(!host.isConnected||round!==r.id)return;for(const score of data.results){const node=host.querySelector('[data-round-score="'+CSS.escape(score.team_id)+'"]');if(node)node.textContent=n(score.points)}}).catch(error=>M.message(error.message,true));
 }
 function team(id){const name=id?M.teamName(id):'Riposo';return '<span class="ml-team-cell"><span class="ml-team-initial" aria-hidden="true">'+e(name.slice(0,2).toUpperCase())+'</span><span>'+e(name)+'</span></span>'}
 window.ManagedLeagueCalendar={render};
})();
