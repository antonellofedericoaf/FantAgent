(() => {
 'use strict';const M=window.ManagedLeagues,P=window.ManagedLeaguePitch,{e,n,button}=M;let mode='pitch',loaded=null,token=0,selectedMatch=null;
 function reviewed(info,pid){const p=info.players.find(p=>p.player_id===pid);return info.result?.detail?.lineup_review?.find(p=>p.player_id===pid)||p?.official||p?.provisional}
 function waiting(info,pid){
  const player=info.players.find(p=>p.player_id===pid),status=player?.fixture_status,when=player?.fixture_kickoff;
  if(status==='NS'&&when){
   const date=new Date(when);
   if(Number.isFinite(date.getTime())&&date>Date.now())return '<small class="ml-kickoff"><time datetime="'+e(when)+'">'+e(new Intl.DateTimeFormat('it-IT',{weekday:'short',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',timeZone:'Europe/Rome'}).format(date))+'</time></small>';
  }
  const message=status==='TBD'?'Orario da definire':status==='PST'?'Partita rinviata':status==='CANC'?'Partita annullata':['SUSP','INT','ABD'].includes(status)?'Partita sospesa':['1H','HT','2H','ET','BT','P'].includes(status)?'Partita in corso':'Attesa validazione';
  return '<small>'+message+'</small>';
 }
 function vote(info,pid){
  const row=reviewed(info,pid),value=row?.vote??row?.vt90,mid=row?.match_id;
  if(!row)return waiting(info,pid);
  if(value==null)return '<span class="ml-muted">'+(row.appearance==='sv'?'S.V.':'Voto in aggiornamento')+'</span>';
  if(row.provisional)return '<span class="ml-provisional-vote" title="Voto provvisorio, soggetto a ricalcolo">'+n(value)+'<small>Provvisorio</small></span>';
  return mid?'<button type="button" class="ml-vote" data-ml="vote" data-player="'+pid+'" data-match="'+mid+'">'+n(value)+'</button>':'<span>'+n(value)+'</span>';
 }
 function fantasy(info,pid){const row=reviewed(info,pid);return row?.fantasy_pending?'<small title="'+e(row.fantasy_message)+'">FV in attesa</small>':n(row?.fantasy_vote)}
 function partial(info){
  const p=info?.partial;if(!p)return '';
  return '<div class="ml-partial" role="status"><span>'+p.counted+'/'+p.total+' titolari con fantavoto disponibile'+(p.sv_player_ids.length?' · '+p.sv_player_ids.length+' S.V.':'')+'</span><small>'+e(p.notice)+'</small>'+(p.calculated_at?'<small>Ultimo calcolo: '+e(new Date(p.calculated_at).toLocaleString('it-IT'))+'</small>':'')+'</div>';
 }
 function scoreLabel(info){
  const final=info?.result?.detail,partial=info?.partial;
  if(!final&&!partial)return '';
  return '<span class="ml-team-points"><strong>'+n(final?final.points:partial.points)+'</strong><small>pt · '+(final?'Finale':'Parziale')+'</small></span>';
 }
 function marker(info,pid){
  const subs=info.result?.detail?.substitutions||[];
  return subs.some(s=>s.in_key===String(pid))?'<span class="ml-good" title="Subentrato">⇄✓</span>':subs.some(s=>s.out_key===String(pid))?'<span class="ml-muted" title="Sostituito">⇄✗</span>':'';
 }
 function role(info,p){return info.round.rules.game_mode==='mantra'?(Array.isArray(p?.mantra_roles)?p.mantra_roles.join('/'):p?.mantra_roles)||p?.role||'—':p?.role||'—'}
 function list(info){
  if(!info?.lineup)return '<p>'+e(info?.private?'Formazione visibile dopo la scadenza.':'Formazione non consegnata.')+'</p>';
  function group(title,ids,bench){
   return '<tbody aria-label="'+title+'"><tr class="ml-score-section"><th colspan="3" scope="rowgroup">'+title+'</th></tr>'+ids.map((pid,i)=>{
    const p=info.players.find(p=>p.player_id===pid),rated=reviewed(info,pid);
    return '<tr class="ml-score-player-row"><td><span class="ml-score-player">'+P.avatar(p,'ml-avatar-small')+'<span><span>'+marker(info,pid)+' '+e(p?.name||pid)+'</span><small>'+e(role(info,p))+' · '+(bench?'Panchina '+(i+1):'Titolare')+'</small></span></span></td><td>'+vote(info,pid)+'</td><td>'+fantasy(info,pid)+'</td></tr>';
   }).join('')+'</tbody>';
  }
  return '<div class="ml-score-list"><table><thead><tr><th>Calciatore</th><th>VT90</th><th>FV</th></tr></thead>'+
   group('Titolari',info.lineup.starters,false)+group('Panchina',info.lineup.bench,true)+'</table></div>';
 }
 function field(info,opponent){
  if(!info?.lineup)return list(info);
  const result=info.result?.detail,formation=result?.formation||info.lineup.formation;
  const profiles=new Map(info.players.map(p=>[p.player_id,p])),effective=result?.players?.length?result.players.map(p=>({...profiles.get(p.player_id),...p,player_id:p.player_id||p.key})):info.lineup.starters.map(pid=>profiles.get(pid)).filter(Boolean);
  const ids=P.assign(effective.map(p=>p.player_id),effective,formation,info.round.rules.game_mode);
  return P.pitch(formation,i=>{const p=effective.find(p=>p.player_id===ids[i]);return '<div class="ml-slot ml-score-slot">'+
   (p?P.avatar(p)+'<span class="ml-slot-name">'+marker(info,p.player_id)+' '+e(p.name)+'</span><span class="ml-field-vote">'+vote(info,p.player_id)+'</span><small>FV '+fantasy(info,p.player_id)+'</small>':'<span class="ml-empty-avatar">—</span><small>Posto scoperto</small>')+'</div>'},opponent)+
   '<h4>Panchina · ordine consegnato</h4><div class="ml-score-bench">'+info.lineup.bench.map((pid,i)=>{const p=profiles.get(pid);return '<div><span class="ml-slot-number">'+(i+1)+'</span>'+P.avatar(p,'ml-avatar-small')+'<span class="ml-chip ml-bench-role" aria-label="Ruolo">'+e(role(info,p))+'</span><span>'+marker(info,pid)+' '+e(p?.name||pid)+'</span>'+vote(info,pid)+'<small>FV '+fantasy(info,pid)+'</small></div>'}).join('')+'</div>';
 }
 function draw(host){
  const {data,details}=loaded,matches=data.matches.length?data.matches:M.S.data.teams.map(t=>({id:t.id,home_team_id:t.id}));
  if(!matches.some(m=>m.id===selectedMatch))selectedMatch=matches[0]?.id;
  host.innerHTML=button('Torna al calendario','tab','calendar')+'<div class="ml-head"><h3>Tabellini · giornata Serie A '+data.round.real_round+'</h3><div class="ml-toolbar" role="group" aria-label="Vista tabellino"><button type="button" data-score-mode="list" aria-pressed="'+(mode==='list')+'">Elenco</button><button type="button" data-score-mode="pitch" aria-pressed="'+(mode==='pitch')+'">In campo</button></div></div>'+
   '<button type="button" id="ml-score-refresh">Aggiorna voti e parziali</button><label>Incontro<select id="ml-score-match">'+matches.map(m=>M.option(m.id,M.teamName(m.home_team_id)+(m.away_team_id?' — '+M.teamName(m.away_team_id):''),m.id===selectedMatch)).join('')+'</select></label>'+
   '<p class="ml-note">Sono visibili i voti già calcolati delle partite concluse. I voti provvisori e i parziali possono cambiare con i ricalcoli delle statistiche fino al termine della giornata e alla validazione definitiva. Sostituzioni e risultato finale vengono definiti con il calcolo ufficiale.</p><p><small>Versione risultato: '+data.round.calculation_revision+' · ⇄✓ subentrato · ⇄✗ sostituito</small></p>'+
   matches.filter(m=>m.id===selectedMatch).map(match=>{
    const sides=[match.home_team_id,match.away_team_id].filter(Boolean);
    return '<article class="ml-match-card"><div class="ml-match-banner"><strong>'+e(M.teamName(match.home_team_id))+'</strong><span class="ml-calendar-score">'+(match.is_calculated&&match.away_team_id?match.home_goals+' – '+match.away_goals:'VS')+'</span><strong>'+e(match.away_team_id?M.teamName(match.away_team_id):data.round.competition_type==='PUNTI_TOTALI'?'Punti totali':'Riposo')+'</strong></div><div class="ml-match">'+sides.map((tid,index)=>{
     const info=details.get(tid),result=info?.result?.detail;
     return '<section class="ml-match-team"><h4 class="ml-team-heading"><span>'+e(M.teamName(tid))+'</span>'+scoreLabel(info)+'</h4>'+(!info?'<p>Formazione visibile dopo la scadenza.</p>':mode==='list'?list(info):field(info,index===1))+
      partial(info)+(result?'<p><small>Modificatori: '+n(result.modifier_points)+' · '+e((result.short_team||[]).join(' '))+'</small></p>':'')+'</section>';
    }).join('')+'</div></article>';
   }).join('');
  host.querySelector('#ml-score-refresh').onclick=()=>start(data.round.id,selectedMatch).catch(error=>{host.innerHTML='<p role="alert">'+e(error.message)+'</p>'});
  host.querySelector('#ml-score-match').onchange=event=>{selectedMatch=event.target.value;draw(host)};
  host.querySelectorAll('[data-score-mode]').forEach(b=>b.onclick=()=>{mode=b.dataset.scoreMode;draw(host)});
 }
 async function start(rid,match){
  selectedMatch=match||null;
  const nonce=++token,host=M.root.querySelector('#ml-content'),base=M.base();host.innerHTML='<p role="status">Caricamento tabellini…</p>';
  const data=await api(base+'/rounds/'+rid+'/results'),details=new Map(),mine=M.myTeam();
  const teams=M.S.data.teams.filter(t=>data.round.locked_at||M.S.data.commissioner||mine?.id===t.id);
  const values=await Promise.all(teams.map(async t=>[t.id,await api(base+'/rounds/'+rid+'/teams/'+t.id)]));
  values.forEach(([id,info])=>details.set(id,info));
  if(nonce!==token||!host.isConnected)return;
  loaded={data,details};draw(host);
 }
 window.ManagedLeagueScorecards={start};
})();
