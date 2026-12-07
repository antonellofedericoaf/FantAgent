/* Serie A overview: authorized reads from the existing league APIs only. */
(() => {
 'use strict';
 const M=ManagedLeagues,e=esc,t=k=>T90I18n.t(k);
 let sequence=0,selection={league:null,team:null,competition:null,round:null};
 const copy={
  it:{chooseLeague:'Lega',competition:'Competizione',teamPreview:'Anteprima squadra',noLeagues:'Non partecipi ancora a una lega Serie A.',noTeam:'Non hai ancora una squadra assegnata in questa lega.',pendingClaim:'La richiesta della tua squadra è in attesa di approvazione.',manageLeagues:'Apri le mie leghe',manageRoster:'Apri rose e partecipanti',noCalendar:'Il calendario della lega non è ancora stato creato.',noStandings:'La classifica sarà disponibile dopo la creazione della competizione.',noPlayers:'La rosa non è ancora stata completata.',noOpponent:'Riposo',totals:'Punti totali',upcoming:'Prossimo confronto',current:'Confronto di giornata',last:'Ultimo confronto',final:'Finale',partial:'Parziale',waiting:'In attesa dei voti',private:'La formazione avversaria sarà visibile dopo la scadenza.',deadline:'Consegna formazioni',noLineup:'Formazione non consegnata',lineupSaved:'Formazione consegnata',partialInfo:'Il parziale somma i fantavoti disponibili dei titolari; può cambiare fino al calcolo definitivo. Sostituzioni e modificatori si applicano nel risultato finale.',rosterVotes:'Voti della tua rosa',roundVotes:'VT90 della giornata selezionata',roundUnavailable:'Nessuna giornata disponibile.',refresh:'Aggiorna riepilogo',chooseTeam:'Scegli una squadra per l’anteprima',readError:'Alcuni voti non sono disponibili: puoi verificarli nel tabellino.',openLineup:'Apri formazione',balance:'Crediti residui',games:'G',goalDiff:'DR',fantasyPoints:'Totale FV'},
  en:{chooseLeague:'League',competition:'Competition',teamPreview:'Team preview',noLeagues:'You have not joined a Serie A league yet.',noTeam:'You do not have an assigned team in this league yet.',pendingClaim:'Your team request is awaiting approval.',manageLeagues:'Open my leagues',manageRoster:'Open squads and participants',noCalendar:'This league has no fixtures yet.',noStandings:'Standings will appear after a competition is created.',noPlayers:'The squad has not been completed yet.',noOpponent:'Bye',totals:'Total points',upcoming:'Next match-up',current:'Matchday match-up',last:'Last match-up',final:'Final',partial:'Partial',waiting:'Awaiting ratings',private:'The opposing line-up will be visible after the deadline.',deadline:'Line-up deadline',noLineup:'No line-up submitted',lineupSaved:'Line-up submitted',partialInfo:'Partial scores sum available fantasy ratings for starters and may change until final calculation. Substitutions and modifiers apply to the final result.',rosterVotes:'Your squad ratings',roundVotes:'VT90 for the selected matchday',roundUnavailable:'No matchday available.',refresh:'Refresh overview',chooseTeam:'Choose a team to preview',readError:'Some ratings are unavailable. Check the scorecard for details.',openLineup:'Open line-up',balance:'Credits remaining',games:'P',goalDiff:'GD',fantasyPoints:'Total FV'},
  es:{chooseLeague:'Liga',competition:'Competición',teamPreview:'Vista previa del equipo',noLeagues:'Todavía no participas en una liga de Serie A.',noTeam:'Todavía no tienes un equipo asignado en esta liga.',pendingClaim:'La solicitud de tu equipo está pendiente de aprobación.',manageLeagues:'Abrir mis ligas',manageRoster:'Abrir plantillas y participantes',noCalendar:'El calendario de esta liga todavía no se ha creado.',noStandings:'La clasificación estará disponible después de crear la competición.',noPlayers:'La plantilla todavía no está completa.',noOpponent:'Descanso',totals:'Puntos totales',upcoming:'Próximo enfrentamiento',current:'Enfrentamiento de la jornada',last:'Último enfrentamiento',final:'Final',partial:'Parcial',waiting:'Esperando notas',private:'La alineación rival estará disponible después del cierre.',deadline:'Cierre de alineaciones',noLineup:'Alineación no presentada',lineupSaved:'Alineación presentada',partialInfo:'El parcial suma las notas fantasy disponibles de los titulares y puede cambiar hasta el cálculo definitivo. Las sustituciones y modificadores se aplican al resultado final.',rosterVotes:'Notas de tu plantilla',roundVotes:'VT90 de la jornada seleccionada',roundUnavailable:'No hay jornadas disponibles.',refresh:'Actualizar resumen',chooseTeam:'Elige un equipo para la vista previa',readError:'Algunas notas no están disponibles. Consulta el acta.',openLineup:'Abrir alineación',balance:'Créditos restantes',games:'PJ',goalDiff:'DG',fantasyPoints:'Total FV'}
 };
 const text=key=>copy[T90I18n.locale][key]||copy.it[key]||key;
 const number=v=>v==null?'—':Number(v).toLocaleString(T90I18n.locale,{maximumFractionDigits:2});
 const date=value=>value?new Intl.DateTimeFormat(T90I18n.locale,{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',timeZone:'Europe/Rome'}).format(new Date(value)):'—';
 const option=(value,label,selected)=>'<option value="'+e(value)+'"'+(selected?' selected':'')+'>'+e(label)+'</option>';
 const action=(label,kind,primary=false)=>'<button type="button" class="'+(primary?'primary':'')+'" data-overview-action="'+kind+'">'+e(label)+'</button>';
 function bestRound(rounds){
  const ordered=[...rounds].sort((a,b)=>new Date(a.deadline)-new Date(b.deadline));
  const started=ordered.filter(r=>new Date(r.deadline).getTime()<=Date.now());
  return started.at(-1)||ordered[0]||null;
 }
 function selectors(leagues,data,team,cp,round){
  const teams=data?(data.commissioner?data.teams:data.teams.filter(x=>x.user_id===data.user_id)):[];
  return '<div class="game-fields game-overview-selectors"><label>'+e(text('chooseLeague'))+'<select id="overview-league">'+leagues.map(l=>option(l.id+'/'+l.season_id,l.name+' · '+l.season,data?.season.id===l.season_id)).join('')+'</select></label>'+
   (teams.length>1?'<label>'+e(t('team'))+'<select id="overview-team">'+teams.map(x=>option(x.id,x.team_name,x.id===team?.id)).join('')+'</select></label>':'')+
   (data?.competitions.length>1?'<label>'+e(text('competition'))+'<select id="overview-competition">'+data.competitions.map(x=>option(x.id,x.name,x.id===cp?.id)).join('')+'</select></label>':'')+
   (cp?.rounds.length?'<label>'+e(t('round'))+'<select id="overview-round">'+[...cp.rounds].sort((a,b)=>new Date(a.deadline)-new Date(b.deadline)).map(x=>option(x.id,t('round')+' '+x.real_round,x.id===round?.id)).join('')+'</select></label>':'')+'</div>';
 }
 function standings(cp,team){
  if(!cp?.standings.length)return '<p>'+e(text('noStandings'))+'</p>';
  return '<div class="game-scroll"><table><thead><tr><th>#</th><th>'+e(t('team'))+'</th><th>'+e(t('points'))+'</th><th>'+e(text('games'))+'</th><th>'+e(text('fantasyPoints'))+'</th></tr></thead><tbody>'+
   cp.standings.map((row,index)=>'<tr'+(row.id===team?.id?' class="overview-own-team"':'')+'><td>'+(index+1)+'</td><td>'+e(row.team_name)+'</td><td>'+number(row.points)+'</td><td>'+number(row.played)+'</td><td>'+number(row.total)+'</td></tr>').join('')+'</tbody></table></div>';
 }
 function roster(data,team,info,round){
  if(!team)return '';
  const review=new Map((info?.result?.detail?.lineup_review||[]).map(p=>[p.player_id,p]));
  const enriched=new Map((info?.players||[]).map(p=>[p.player_id,p]));
  const players=data.rosters.filter(p=>p.team_id===team.id).map(p=>{
   const live=enriched.get(p.player_id),record=review.get(p.player_id)||live?.official||live?.provisional;
   return {...p,rating:record?.vote??record?.vt90??null,provisional:!review.has(p.player_id)&&!live?.official&&!!live?.provisional};
  }).sort((a,b)=>(b.rating??-1)-(a.rating??-1)||a.name.localeCompare(b.name)).slice(0,5);
  if(!players.length)return '<p>'+e(text('noPlayers'))+'</p>';
  return '<p class="small">'+e(round?text('roundVotes')+' · '+t('round')+' '+round.real_round:text('roundUnavailable'))+'</p><div class="game-scroll"><table><thead><tr><th>'+e(t('player'))+'</th><th>'+e(t('role'))+'</th><th>VT90</th></tr></thead><tbody>'+
   players.map(p=>'<tr><td>'+e(p.name)+'</td><td>'+e(p.role)+'</td><td>'+number(p.rating)+(p.provisional?'<small class="overview-vote-status">'+e(text('partial'))+'</small>':'')+'</td></tr>').join('')+'</tbody></table></div>';
 }
 function points(info,match,side){
  if(match?.is_calculated)return {value:match[side+'_points'],kind:'final'};
  if(info?.result)return {value:info.result.points??info.result.detail?.points,kind:'final'};
  if(info?.partial?.points!=null)return {value:info.partial.points,kind:'partial'};
  return {value:null,kind:'waiting'};
 }
 function shield(team,fallback){
  const name=team?.team_name||fallback;
  const initials=name.split(/\s+/).map(s=>s[0]).slice(0,2).join('').toUpperCase();
  return '<span class="team-initial" aria-hidden="true">'+e(initials)+'</span><span>'+e(name)+'</span>';
 }
 function matchup(data,team,cp,round,homeInfo,awayInfo,match,privateAway){
  if(!round)return '<section class="game-card"><h3>'+e(text('noCalendar'))+'</h3><div class="game-actions">'+action(t('calendar'),'calendar')+'</div></section>';
  const total=cp.type==='PUNTI_TOTALI',h=data.teams.find(x=>x.id===match?.home_team_id)||team,a=data.teams.find(x=>x.id===match?.away_team_id);
  const ownIsHome=!match||match.home_team_id===team.id;
  const home=points(homeInfo,match,'home'),away=points(awayInfo,match,'away');
  const final=!!round.calculated_at||home.kind==='final';
  const provisional=!final&&(home.kind==='partial'||away.kind==='partial');
  const upcoming=new Date(round.deadline).getTime()>Date.now();
  const badge=final?'final':provisional?'partial':'waiting';
  const rosterCount=data.rosters.filter(p=>p.team_id===team.id).length;
  const rank=cp.standings.findIndex(row=>row.id===team.id);
  return '<section class="game-card" id="overview-match"><div class="game-card-head"><div><p class="small">'+e(cp.name)+' · '+e(t('round'))+' '+round.real_round+'</p><h3>'+e(text(upcoming?'upcoming':final?'last':'current'))+'</h3></div><span class="mode-badge" data-overview-score-state="'+badge+'">'+e(text(badge))+'</span></div>'+
   '<div class="game-duel"><div>'+shield(h,text('noTeam'))+'</div><div class="overview-score"><strong class="game-score">'+number(home.value)+(a?' – '+number(away.value):'')+'</strong><span class="small">'+e(t('points'))+'</span>'+
   (match?.is_calculated&&a?'<small>'+match.home_goals+' – '+match.away_goals+' · gol</small>':'')+'</div><div>'+(a?shield(a,''):total?'<strong>'+e(text('totals'))+'</strong>':'<strong>'+e(text('noOpponent'))+'</strong>')+'</div></div>'+
   '<div class="game-meta"><span>'+e(t('position'))+': '+(rank>=0?rank+1:'—')+' / '+data.teams.length+'</span><span>'+rosterCount+' / 25 '+e(t('rosterCount'))+'</span><span>'+number(team.credits)+' '+e(t('credits'))+'</span></div>'+
   '<div class="game-actions">'+action(text('openLineup'),'lineup',true)+action(t('openScore'),'score')+action(t('calendar'),'calendar')+'</div>'+
   '<div class="overview-match-notes"><p class="small">'+e(text('deadline'))+': '+e(date(round.deadline))+'</p>'+
   '<p class="small">'+e(text((ownIsHome?homeInfo:awayInfo)?.lineup?'lineupSaved':'noLineup'))+'</p>'+
   (privateAway?'<p class="small">'+e(text('private'))+'</p>':'')+
   (provisional?'<p class="small">'+e(text('partialInfo'))+'</p>':'')+
   (!homeInfo&&!awayInfo&&!upcoming?'<p class="small">'+e(text('readError'))+'</p>':'')+'</div></section>';
 }
 async function start(host,requested={}){
  const nonce=++sequence,version=T90Context.version,userId=state.user?.id;
  const current=()=>nonce===sequence&&host.isConnected&&T90Context.version===version&&state.user?.id===userId&&T90Game.active==='serie-a'&&T90Game.view==='overview';
  host.innerHTML='<p class="game-card" role="status">'+e(t('loading'))+'</p>';
  try{
   const listing=await api('/api/leagues');if(!current())return;
   const leagues=listing.leagues;
   M.S.defaults=listing.defaults;M.S.schema=listing.settings_schema;M.S.invitations=listing.invitations||[];
   if(!leagues.length){
    host.innerHTML='<div class="game-page-head"><h2>'+e(t('overview'))+'</h2></div><div class="game-card"><p>'+e(text('noLeagues'))+'</p><div class="game-actions">'+action(text('manageLeagues'),'leagues',true)+'</div></div>';
    bind(host,{},null,null,null,null);return;
   }
   const existing=M.S.data?.user_id===userId?M.S.data:null;
   const preferred=requested.league|| (existing?existing.league.id+'/'+existing.season.id:selection.league);
   const chosen=leagues.find(l=>l.id+'/'+l.season_id===preferred)||
    leagues.find(l=>l.season===state.season&&l.admin_user_id===userId)||
    leagues.find(l=>l.season===state.season)||leagues[0];
   const leagueKey=chosen.id+'/'+chosen.season_id;
   M.S.tab='rosters';await M.open(chosen.id,chosen.season_id);
   if(!current())return;
   const data=M.S.data;selection.league=leagueKey;
   const candidates=data.commissioner?data.teams:data.teams.filter(x=>x.user_id===data.user_id);
   const team=candidates.find(x=>x.id===(requested.team||selection.team))||
    candidates.find(x=>x.user_id===data.user_id)||candidates[0]||null;
   selection.team=team?.id||null;
   const cp=data.competitions.find(x=>x.id===(requested.competition||selection.competition))||data.competitions[0]||null;
   selection.competition=cp?.id||null;
   const round=cp?.rounds.find(r=>r.id===(requested.round||selection.round))||bestRound(cp?.rounds||[]);
   selection.round=round?.id||null;
   let match=round?.matches.find(x=>x.home_team_id===team?.id||x.away_team_id===team?.id);
   let homeInfo=null,awayInfo=null,privateAway=false;
   const info=new Map();
   if(round&&team){
    const ids=match?[match.home_team_id,match.away_team_id].filter(Boolean):[team.id];
    await Promise.all(ids.map(async id=>{
     const side=data.teams.find(x=>x.id===id);
     if(!data.commissioner&&side?.user_id!==data.user_id&&!round.locked_at){privateAway=true;return}
     try{
      const payload=await api('/api/leagues/'+data.league.id+'/seasons/'+data.season.id+'/rounds/'+round.id+'/teams/'+id);
      info.set(id,payload);
     }catch(error){if(error.status===403)privateAway=true}
    }));
    if(!current())return;
    homeInfo=info.get(match?.home_team_id||team.id)||null;awayInfo=info.get(match?.away_team_id)||null;
   }
   const ownInfo=team?info.get(team.id):null;
   const preview=team&&team.user_id!==data.user_id;
   const pending=data.own_claims?.length>0;
   host.innerHTML='<div class="game-page-head"><div><p class="eyebrow">'+e(t('overview'))+' · '+e(data.league.name)+'</p><h2>'+e(team?.team_name||t('overview'))+'</h2><p>'+e(data.season.season)+(preview?' · '+e(text('teamPreview')):'')+'</p></div><div class="game-actions">'+action(text('refresh'),'refresh')+action(text('manageLeagues'),'leagues')+'</div></div>'+
    selectors(leagues,data,team,cp,round)+
    (team?matchup(data,team,cp,round,homeInfo,awayInfo,match,privateAway):
      '<div class="game-card"><h3>'+e(text('noTeam'))+'</h3><p>'+e(pending?text('pendingClaim'):text('chooseTeam'))+'</p><div class="game-actions">'+action(text('manageRoster'),'rosters',true)+'</div></div>')+
    '<div class="game-grid" style="margin-top:20px"><section class="game-card"><div class="game-card-head"><h3>'+e(t('standings'))+'</h3>'+action(t('open'),'standings')+'</div>'+standings(cp,team)+'</section>'+
    '<section class="game-card"><div class="game-card-head"><h3>'+e(text('rosterVotes'))+'</h3>'+action(t('rosters'),'rosters')+'</div>'+(team?roster(data,team,ownInfo,round):'<p>'+e(text('noTeam'))+'</p>')+'</section></div>';
   bind(host,data,team,cp,round,match);
  }catch(error){
   if(!current())return;
   host.innerHTML='<div class="game-card" role="alert"><p>'+e(error.message)+'</p><div class="game-actions">'+action(t('retry'),'refresh')+action(text('manageLeagues'),'leagues')+'</div></div>';
   bind(host,{},null,null,null,null);
  }
 }
 function bind(host,data,team,cp,round,match){
  const selects={league:'overview-league',team:'overview-team',competition:'overview-competition',round:'overview-round'};
  for(const [key,id] of Object.entries(selects)){
   const select=host.querySelector('#'+id);if(!select)continue;
   select.onchange=()=>T90Game.run(()=>start(host,{[key]:select.value}));
  }
  host.querySelectorAll('[data-overview-action]').forEach(button=>button.onclick=()=>T90Game.run(async()=>{
   const action=button.dataset.overviewAction;
   if(action==='refresh'){await start(host);return}
   if(action==='score'){
    if(!round){await T90Game.navigate('calendar');return}
    await T90Game.navigate('calendar',false);
    await M.run(()=>ManagedLeagueScorecards.start(round.id,match?.id));return;
   }
   if(action==='lineup'){
    await T90Game.navigate('lineup');
    const select=M.root.querySelector('#ml-lineup-team'),roundSelect=M.root.querySelector('#ml-lineup-round');
    let changed=null;
    if(select&&team&&[...select.options].some(o=>o.value===team.id)&&select.value!==team.id){select.value=team.id;changed=select}
    if(roundSelect&&round&&[...roundSelect.options].some(o=>o.value===round.id)&&roundSelect.value!==round.id){roundSelect.value=round.id;changed=roundSelect}
    changed?.dispatchEvent(new Event('change'));
    return;
   }
   await T90Game.navigate(action);
  }));
 }
 window.T90RealOverview={start,reset:()=>{sequence++;selection={league:null,team:null,competition:null,round:null}}};
})();
