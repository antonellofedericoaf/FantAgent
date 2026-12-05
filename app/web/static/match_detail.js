/* Compact match box score: archived metrics, no provider calls. */
(() => {
 'use strict';
 const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const number=v=>v==null?'—':typeof v==='number'&&Number.isFinite(v)?v.toLocaleString('it-IT',{maximumFractionDigits:2}):'—';
 const pair=(a,b)=>number(a)+' / '+number(b);
 const fold=v=>String(v||'').toLowerCase().replace(/[øæþðłđıß]/g,c=>({ø:'o',æ:'ae',þ:'th',ð:'d',ł:'l',đ:'dj',ı:'i',ß:'ss'}[c])).normalize('NFKD').replace(/\p{M}/gu,'');
 const groups=[
  ['Attacco',[['goals','Gol'],['assists','Assist'],['shots','Tiri totali'],['shots_on_target','Tiri in porta'],['shots_on_target_percentage','Precisione tiri','%'],['offsides','Fuorigioco']]],
  ['Passaggi',[['passes_completed','Riusciti'],['passes_attempted','Tentati'],['passes_failed','Errati'],['pass_accuracy_percentage','Precisione','%'],['key_passes','Passaggi chiave']]],
  ['Duelli e dribbling',[['duels_won','Duelli vinti'],['duels_total','Duelli totali'],['duels_lost','Duelli persi'],['duels_won_percentage','Duelli vinti','%'],['dribbles_successful','Dribbling riusciti'],['dribbles_attempted','Dribbling tentati'],['dribbled_past','Dribbling subiti']]],
  ['Difesa e disciplina',[['tackles','Interventi difensivi'],['interceptions','Intercetti'],['blocks','Tiri respinti'],['clearances','Spazzate'],['fouls_committed','Falli commessi'],['fouls_suffered','Falli subiti'],['yellow_cards','Ammonizioni'],['red_cards','Espulsioni']]],
  ['Portiere e rigori',[['saves','Parate'],['goals_conceded','Gol subiti'],['penalties_scored','Rigori segnati'],['penalties_saved','Rigori parati'],['penalties_missed','Rigori sbagliati'],['penalties_won','Rigori procurati'],['penalties_committed','Rigori causati']]]
 ];
 function playerDetails(player){
  const sections=groups.map(([title,metrics])=>{
   const available=metrics.filter(([field])=>player[field]!=null);
   return available.length?'<section><h5>'+esc(title)+'</h5><dl>'+available.map(([field,label,suffix=''])=>'<div><dt>'+esc(label)+'</dt><dd>'+number(player[field])+esc(suffix)+'</dd></div>').join('')+'</dl></section>':'';
  }).join('');
  return sections?'<div class="match-extra-grid">'+sections+'</div>':'<p class="hint">Nessun altro dato statistico disponibile per questo calciatore.</p>';
 }
 function teamStatistics(match){
  const data=match.team_statistics||[];
  const available=data.map(team=>({team:team.team,metrics:new Map((team.statistics||[]).filter(r=>r.value!=null).map(r=>[r.type,r.value]))}));
  const labels=[['expected_goals','Gol attesi (xG)'],['Ball Possession','Possesso palla'],['Total Shots','Tiri totali'],['Shots on Goal','Tiri in porta'],['Corner Kicks','Calci d’angolo'],['Total passes','Passaggi totali'],['Passes accurate','Passaggi riusciti'],['Fouls','Falli'],['Offsides','Fuorigioco'],['Goalkeeper Saves','Parate']];
  const rows=labels.filter(([key])=>available.some(t=>t.metrics.has(key)));
  if(!rows.length)return '';
  return '<details class="match-team-statistics"><summary>Statistiche della partita</summary><table><thead><tr><th>Dato</th>'+available.map(t=>'<th>'+esc(t.team)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(([key,label])=>'<tr><th scope="row">'+esc(label)+'</th>'+available.map(t=>'<td>'+esc(t.metrics.get(key)??'—')+'</td>').join('')+'</tr>').join('')+'</tbody></table></details>';
 }
 function content(match){
  const formations=(match.lineups||[]).map(r=>esc(r.team)+': <strong>'+esc(r.formation)+'</strong>'+(r.inferred?' (ultimo modulo noto)':'')).join(' · ');
  const teams=[...new Set(match.players.map(p=>p.team).filter(Boolean))];
  return '<div class="match-detail-view"><div class="match-detail-heading"><p class="eyebrow">'+esc(match.competition)+' · '+esc(match.date)+'</p><h1>'+esc(match.home_team)+' <span>'+esc(match.score)+'</span> '+esc(match.away_team)+'</h1>'+(formations?'<p>'+formations+'</p>':'')+(match.data_quality?.warning?'<p class="alert stale">'+esc(match.data_quality.warning)+'</p>':'')+'</div>'+teamStatistics(match)+'<article class="panel match-detail-panel"><div class="match-filters filters"><label>Calciatore<input id="match-player-filter" placeholder="Cerca un nome"></label><label>Squadra<select id="match-team-filter"><option value="">Entrambe</option>'+teams.map(t=>'<option>'+esc(t)+'</option>').join('')+'</select></label><label>Ruolo<select id="match-position-filter"><option value="">Tutti</option><option value="goalkeeper">Portieri</option><option value="defender">Difensori</option><option value="midfielder">Centrocampisti</option><option value="forward">Attaccanti</option></select></label><label>Impiego<select id="match-starter-filter"><option value="">Tutti</option><option value="starter">Titolari</option><option value="bench">Subentrati</option></select></label><label>Ordina<select id="match-sort"><option value="position">Ruolo</option><option value="player">Nome</option><option value="minutes">Minuti</option><option value="vt90">VT90</option><option value="rating">Voto</option><option value="goals">Gol</option><option value="assists">Assist</option><option value="passes_completed">Passaggi</option><option value="shots">Tiri</option><option value="tackles">Interventi difensivi</option><option value="saves">Parate</option></select></label><label>Direzione<select id="match-order"><option value="asc">Crescente</option><option value="desc">Decrescente</option></select></label></div><p class="hint match-stat-legend">G/A: gol e assist · Tiri: in porta / totali · Pass.: riusciti / tentati. Apri i dettagli del calciatore per le altre statistiche disponibili. — = dato assente.</p><div id="match-player-table"></div></article></div>';
 }
 function renderPlayers(match){
  const get=id=>document.getElementById(id).value;
  const query=fold(get('match-player-filter')),team=get('match-team-filter'),position=get('match-position-filter'),employment=get('match-starter-filter'),sort=get('match-sort'),direction=get('match-order')==='desc'?-1:1;
  const role=p=>matchPositionGroup(p.position);
  const ranks={goalkeeper:0,defender:1,midfielder:2,forward:3,other:4};
  const rows=match.players.filter(p=>(!query||fold(p.player).includes(query))&&(!team||p.team===team)&&(!position||role(p)===position)&&(!employment||(employment==='starter'?p.starter===true:p.starter===false)));
  rows.sort((a,b)=>{
   let x=sort==='position'?ranks[role(a)]??4:a[sort],y=sort==='position'?ranks[role(b)]??4:b[sort];
   if(x==null&&y!=null)return 1;if(y==null&&x!=null)return -1;
   let diff=typeof x==='string'?x.localeCompare(String(y),'it',{sensitivity:'base'}):x==null?0:x-y;
   return diff*direction||(sort==='position'?(a.lineup_order??999)-(b.lineup_order??999):0)||a.player.localeCompare(b.player,'it');
  });
  const teams=[...new Set(match.players.map(p=>p.team||'Squadra non disponibile'))].filter(name=>rows.some(p=>(p.team||'Squadra non disponibile')===name));
  const labels={goalkeeper:'P',defender:'D',midfielder:'C',forward:'A'};
  let index=0;
  const target=document.getElementById('match-player-table');
  target.innerHTML=teams.length?teams.map(name=>{
   const players=rows.filter(p=>(p.team||'Squadra non disponibile')===name);
   return '<section class="match-team-players"><h3>'+esc(name)+' <small>'+players.length+' calciatori</small></h3><div class="match-compact-scroll"><table class="match-compact-table"><thead><tr>'+[['Calciatore','Calciatore e impiego'],['Min','Minuti giocati'],['VT90','Voto Tattica90'],['Voto','Voto disponibile nella partita'],['G/A','Gol / assist'],['Tiri','In porta / totali'],['Pass.','Riusciti / tentati'],['Dettagli','Altre statistiche']].map(([label,title])=>'<th scope="col" title="'+title+'">'+label+'</th>').join('')+'</tr></thead><tbody>'+players.map(p=>{
    const id='match-extra-'+index++,cards=(p.yellow_cards>0?'<span class="match-yellow-count" title="Ammonizioni" aria-label="'+number(p.yellow_cards)+' ammonizioni">▰ '+number(p.yellow_cards)+'</span>':'')+(p.red_cards>0?'<span class="match-red-count" title="Espulsioni" aria-label="'+number(p.red_cards)+' espulsioni">▰ '+number(p.red_cards)+'</span>':'');
    const name=p.player_id?'<a class="player-link" data-player-id="'+Number(p.player_id)+'" data-team="'+esc(p.team)+'">'+esc(p.player)+'</a>':esc(p.player);
    return '<tr class="match-player-row"><td class="match-player-name">'+name+'<small>'+esc(labels[role(p)]||p.position||'—')+' · '+(p.starter===true?'Titolare':p.starter===false?'Subentrato':'Impiego da verificare')+' '+cards+'</small></td>'+[['Min',number(p.minutes)],['VT90',p.vt90_status==='sv'?'S.V.':number(p.vt90)],['Voto',number(p.rating)],['G/A',pair(p.goals,p.assists)],['Tiri',pair(p.shots_on_target,p.shots)],['Pass.',pair(p.passes_completed,p.passes_attempted)]].map(([label,value])=>'<td data-label="'+label+'">'+value+'</td>').join('')+'<td class="match-player-action"><button type="button" class="secondary match-extra-button" aria-label="Statistiche di '+esc(p.player)+'" aria-expanded="false" aria-controls="'+id+'">Dettagli</button></td></tr><tr id="'+id+'" class="match-extra-row" hidden><td colspan="8">'+playerDetails(p)+'</td></tr>';
   }).join('')+'</tbody></table></div></section>';
  }).join(''):'<p class="analysis-empty">Nessun calciatore con questi filtri.</p>';
  target.querySelectorAll('.match-extra-button').forEach(button=>button.onclick=()=>{
   const details=document.getElementById(button.getAttribute('aria-controls')),open=button.getAttribute('aria-expanded')!=='true';
   button.setAttribute('aria-expanded',String(open));button.textContent=open?'Chiudi':'Dettagli';details.hidden=!open;
  });
  bindPlayerLinks();
 }
 window.MatchDetailUI={content,renderPlayers,playerDetails,teamStatistics};
})();