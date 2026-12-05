/* Club pages and season standings use the local archive, including explicit coverage dates. */
(() => {
  const ui=window.FootballUI,p=window.FootballPresentation;
  const container=document.querySelector('#teams');
  const detail=document.createElement('article');detail.className='panel club-detail';detail.id='club-detail';detail.hidden=true;container.append(detail);
  const seasonView=document.createElement('section');seasonView.className='view';seasonView.id='current-season';document.querySelector('main').append(seasonView);
  const nav=document.createElement('button');nav.className='nav';nav.dataset.view='current-season';nav.textContent='Stagione in corso';document.querySelector('[data-view="teams"]').after(nav);
  let catalog=null,catalogSeason=null,catalogPending=null,teamRequest=0,seasonRequest=0,activeClub=null,clubSeason=null,activeTab='summary';
  const safeLogo=url=>/^https:\/\/media\.api-sports\.io\/football\/teams\/\d+\.png$/.test(url||'')?`<img src="${esc(url)}" alt="" loading="lazy" onerror="this.remove()">`:'';
  const empty=text=>`<p class="analysis-empty">${esc(text)}</p>`;
  const fmt=v=>esc(ui.number(v));
  function drawCatalog(){
    const q=document.querySelector('#team-search').value.toLocaleLowerCase('it-IT');
    const rows=(catalog?.teams||[]).filter(t=>t.name.toLocaleLowerCase('it-IT').includes(q));
    document.querySelector('#team-count').textContent=`${rows.length} squadre · Serie A ${state.season}`;
    document.querySelector('#team-grid').innerHTML=rows.map(t=>`<article class="team-card club-card"><button class="club-title" data-club="${t.api_team_id}" data-club-tab="summary">${safeLogo(t.logo)}<span><strong>${esc(t.name)}</strong><small>Statistiche della stagione →</small></span></button><div class="team-meta"><button data-club="${t.api_team_id}" data-club-tab="roster"><strong>${t.players}</strong><span>ROSA</span></button><button data-club="${t.api_team_id}" data-club-tab="matches"><strong>${t.matches}</strong><span>PARTITE</span></button><button data-club="${t.api_team_id}" data-club-tab="injuries"><strong>${t.active_injuries}</strong><span>INFORTUNI</span></button></div><small class="hint club-card-note">Assenze segnalate all’ultima gara · ${p.date(t.injury_reference)}</small></article>`).join('')||empty('Nessuna squadra disponibile per questa ricerca o stagione.');
  }
  renderTeams=function(){
    if(state.user?.role!=="admin" && !state.access?.allowed_pages?.includes("teams"))return;
    if(catalogSeason===state.season&&catalog){drawCatalog();return}
    const season=state.season;if(catalogPending===season)return;catalogPending=season;
    document.querySelector('#team-grid').innerHTML=empty('Caricamento squadre…');
    api('/api/football/teams?'+new URLSearchParams({season})).then(data=>{if(state.season!==season)return;catalog=data;catalogSeason=season;drawCatalog()}).catch(error=>{if(state.season===season)document.querySelector('#team-grid').innerHTML=empty(error.message)}).finally(()=>{if(catalogPending===season)catalogPending=null});
  };
  document.querySelector('#team-search').oninput=()=>renderTeams();
  document.querySelector('#team-grid').onclick=e=>{const b=e.target.closest('[data-club]');if(b)openClub(Number(b.dataset.club),b.dataset.clubTab)};
  function closeClub(){teamRequest++;detail.hidden=true;container.classList.remove('club-open');activeClub=null;clubSeason=null;document.querySelector('#team-search').focus()}
  function overview(data){
    const s=data.statistics||{},rank=data.standing;
    return `<h3>La stagione in Serie A</h3>${p.cards([['Posizione',rank?.rank],['Punti',rank?.points],['Partite',s.fixtures?.played?.total],['Vittorie',s.fixtures?.wins?.total],['Gol fatti',s.goals?.for?.total?.total],['Gol subiti',s.goals?.against?.total?.total]])}<p class="hint">Aggiornato al ${p.date(data.statistics_updated_at)} · API-Football. I riepiloghi riguardano la Serie A; l’elenco partite include anche le altre competizioni importate.</p>`;
  }
  function roster(data){
    const positions={Goalkeeper:'Portiere',Defender:'Difensore',Midfielder:'Centrocampista',Attacker:'Attaccante'};
    const rows=[...data.roster].sort((a,b)=>['Goalkeeper','Defender','Midfielder','Attacker'].indexOf(a.position)-['Goalkeeper','Defender','Midfielder','Attacker'].indexOf(b.position)||a.name.localeCompare(b.name));
    return `<h3>Rosa ${esc(data.season)}</h3><p class="hint">Rosa fotografata al ${p.date(data.roster_updated_at)}. Le statistiche si riferiscono alla Serie A con questa squadra; clicca un nome per la scheda completa.</p>`+p.table(['N°','Calciatore','Ruolo','Età','Presenze','Minuti','Gol','Assist','Voto API-Football','VT90'],rows.map(r=>{const s=r.season_statistics[0]||{};return [fmt(r.number),ui.playerLink(r.api_player_id,r.name,r.local_player_id),esc(positions[r.position]||r.position||'—'),fmt(r.age),fmt(s.games?.appearences),fmt(s.games?.minutes),fmt(s.goals?.total),fmt(s.goals?.assists),fmt(s.games?.rating),fmt(r.vt90)]}));
  }
  function statTiles(stats){return stats?.length?p.cards(stats.map(s=>[ui.label(s.type),s.value])):empty('Statistiche non presenti nell’archivio per questa gara.');}
  function matches(data){
    const played=data.matches.filter(r=>['FT','AET','PEN'].includes(r.fixture?.status?.short));
    return overview(data)+`<div class="club-match-filter"><h3>Partite disputate · ${played.length}</h3><label>Competizione<select id="club-competition"><option value="">Tutte</option>${[...new Set(played.map(m=>m.league?.name))].sort().map(name=>`<option>${esc(name)}</option>`).join('')}</select></label></div><div id="club-games"></div>`;
  }
  function drawMatches(data,competition=''){
    const rows=data.matches.filter(r=>['FT','AET','PEN'].includes(r.fixture?.status?.short)&&(!competition||r.league?.name===competition));
    detail.querySelector('#club-games').innerHTML=rows.map((r,i)=>`<details class="profile-game club-game" data-club-game="${i}"><summary><span><strong>${esc(r.teams?.home?.name)} – ${esc(r.teams?.away?.name)}</strong><small>${p.date(r.fixture?.date)} · ${esc(r.league?.name)} · ${esc(r.league?.round||'')}</small></span><span class="profile-match-score">${fmt(r.goals?.home)}:${fmt(r.goals?.away)}</span><span>${r.own_side==='home'?'In casa':'In trasferta'}</span></summary><div class="profile-game-body"></div></details>`).join('')||empty('Nessuna partita disputata presente.');
    detail.querySelectorAll('[data-club-game]').forEach(el=>el.addEventListener('toggle',()=>{if(!el.open||el.dataset.loaded)return;const r=rows[Number(el.dataset.clubGame)];el.querySelector('.profile-game-body').innerHTML=`<h4>Statistiche di ${esc(data.team.name)} · partita completa</h4>${statTiles(r.statistics)}${r.statistics_1h?.length?`<details class="profile-section"><summary>Primo tempo</summary>${statTiles(r.statistics_1h)}</details>`:''}${r.statistics_2h?.length?`<details class="profile-section"><summary>Secondo tempo</summary>${statTiles(r.statistics_2h)}</details>`:''}${p.pretty({arbitro:r.fixture?.referee,stadio:r.fixture?.venue?.name,intervallo:r.score?.halftime,finale:r.score?.fulltime,supplementari:r.score?.extratime,rigori:r.score?.penalty})}`;el.dataset.loaded='1'}));
  }
  function injuries(data){
    const latest=data.matches.find(r=>['FT','AET','PEN'].includes(r.fixture?.status?.short))?.fixture?.date?.slice(0,10);
    const current=data.injuries.filter(r=>latest&&r.fixture?.date?.slice(0,10)===latest);
    const render=rows=>p.table(['Calciatore','Motivo','Tipo di assenza','Data gara','Rientro / fine periodo','Competizione'],rows.map(r=>[ui.playerLink(r.api_player_id,r.player?.name,r.local_player_id),esc(r.player?.reason||'Non indicato'),esc(r.player?.type||'—'),p.date(r.fixture?.date),r.return_date?p.date(r.return_date):'Non indicato',esc(r.league?.name||'—')]));
    return `<h3>Infortuni e indisponibilità</h3><p class="hint">Segnalazioni per l’ultima gara disputata: ${p.date(latest)}. La fonte include anche malattie e altre assenze; non certifica l’indisponibilità di oggi.</p>${render(current)}<details class="profile-section"><summary>Tutte le segnalazioni della stagione · ${data.injuries.length}</summary>${render(data.injuries)}</details>`;
  }
  function drawClub(data,tab){
    activeTab=tab;
    const tabs=[['summary','Stagione'],['roster','Rosa'],['matches','Partite'],['injuries','Infortuni']];
    detail.innerHTML=`<button class="secondary club-back" type="button">← Tutte le squadre</button><header class="club-hero">${safeLogo(data.team.logo)}<div><p class="eyebrow">SERIE A · ${esc(data.season)}</p><h2>${esc(data.team.name)}</h2><p>${esc(data.venue?.name||'Stadio non indicato')} · ${esc(data.venue?.city||'')} ${data.venue?.capacity?'· '+fmt(data.venue.capacity)+' posti':''}</p></div></header><div class="club-tabs" role="group" aria-label="Viste squadra">${tabs.map(([key,label])=>`<button type="button" class="form-mode-tab ${tab===key?'active':''}" aria-pressed="${tab===key}" data-club-view="${key}">${label}</button>`).join('')}</div><div class="club-body">${tab==='roster'?roster(data):tab==='matches'?matches(data):tab==='injuries'?injuries(data):overview(data)+p.teamStats(data.statistics)+`<details class="profile-section"><summary>Società, stadio e allenatori</summary>${p.pretty({società:data.team,stadio:data.venue,allenatori:data.coaches.map(c=>({nome:c.name,nazionalità:c.nationality,carriera:c.career}))})}</details>`}</div>`;
    detail.querySelector('.club-back').onclick=closeClub;
    detail.querySelectorAll('[data-club-view]').forEach(b=>b.onclick=()=>drawClub(data,b.dataset.clubView));
    if(tab==='matches'){drawMatches(data);detail.querySelector('#club-competition').onchange=e=>drawMatches(data,e.target.value)}
    ui.bind(detail,data.season);
  }
  async function openClub(id,tab='summary'){
    if(window.FantagentAccess&&!window.FantagentAccess.allowed('teams')){window.FantagentAccess.gate();return;}
    const token=++teamRequest,season=state.season;clubSeason=season;
    showView('teams');container.classList.add('club-open');detail.hidden=false;detail.innerHTML=empty('Caricamento squadra…');
    try{const data=await api(`/api/football/teams/${Number(id)}/profile?`+new URLSearchParams({season}));if(token!==teamRequest||season!==state.season)return;activeClub=data;drawClub(data,tab);detail.scrollIntoView({block:'start',behavior:'smooth'})}catch(error){if(token===teamRequest){detail.innerHTML=`<button class="secondary club-back">← Tutte le squadre</button>${empty(error.message)}`;detail.querySelector('button').onclick=closeClub}}
  }
  function standings(data){
    return p.table(['Pos.','Squadra','Pt','G','V','N','P','GF','GS','DR','Ultime 5'],data.standings.map(r=>[fmt(r.rank),`<button class="football-player-link" data-season-team="${Number(r.team?.id)}">${esc(r.team?.name)}</button>`,`<strong>${fmt(r.points)}</strong>`,fmt(r.all?.played),fmt(r.all?.win),fmt(r.all?.draw),fmt(r.all?.lose),fmt(r.all?.goals?.for),fmt(r.all?.goals?.against),fmt(r.goalsDiff),`<span class="club-form">${String(r.form||'').split('').map(letter=>`<span class="form-${esc(letter)}" title="${esc(({W:'Vittoria',D:'Pareggio',L:'Sconfitta'})[letter]||letter)}">${esc(({W:'V',D:'N',L:'P'})[letter]||letter)}</span>`).join('')}</span>`]));
  }
  async function loadSeason(){
    const token=++seasonRequest,season=state.season;seasonView.innerHTML=empty('Caricamento stagione…');
    try{const data=await api('/api/football/season?'+new URLSearchParams({season}));if(token!==seasonRequest||season!==state.season)return;
      const labels={standings:'Classifica Serie A',goals:'Marcatori',assists:'Assist',contributions:'Gol + assist',yellow:'Ammonizioni',red:'Espulsioni',minutes:'Minuti giocati'};
      seasonView.innerHTML=`<article class="panel football-intro"><p class="eyebrow">IL CAMPIONATO</p><h2>Serie A ${esc(season)}</h2><p>Classifica, protagonisti e disciplina della stagione selezionata.</p><p class="hint">Classifica aggiornata al ${p.date(data.standings_updated_at)} · Statistiche calciatori al ${p.date(data.statistics_updated_at)} · ${data.player_count} calciatori in archivio.</p></article><article class="panel"><div class="club-tabs" role="group" aria-label="Classifiche">${Object.entries(labels).map(([key,label])=>`<button type="button" class="form-mode-tab ${key==='standings'?'active':''}" aria-pressed="${key==='standings'}" data-ranking="${key}">${label}</button>`).join('')}</div><div id="season-ranking"></div></article>`;
      function ranking(key){
        const body=seasonView.querySelector('#season-ranking');seasonView.querySelectorAll('[data-ranking]').forEach(b=>{b.classList.toggle('active',b.dataset.ranking===key);b.setAttribute('aria-pressed',String(b.dataset.ranking===key))});
        body.innerHTML=`<h3>${esc(labels[key])}</h3>`+(key==='standings'?standings(data):`<p class="hint">Statistiche stagionali Serie A disponibili in archivio. I calciatori a pari valore hanno la stessa posizione. I dati mancanti non diventano zero. Le espulsioni comprendono rosso diretto e doppia ammonizione.</p>`+p.table(['Pos.','Calciatore','Squadra',labels[key],...(key==='contributions'?['Gol','Assist']:[])],(data.leaderboards[key]||[]).map((r,i,all)=>[fmt(all.findIndex(other=>other[key]===r[key])+1),ui.playerLink(r.api_player_id,r.name,r.id),esc(r.teams.join(' · ')),`<strong>${fmt(r[key])}</strong>`,...(key==='contributions'?[fmt(r.goals),fmt(r.assists)]:[])])));
        ui.bind(body,season);body.querySelectorAll('[data-season-team]').forEach(b=>b.onclick=()=>openClub(Number(b.dataset.seasonTeam)));
      }
      seasonView.querySelectorAll('[data-ranking]').forEach(b=>b.onclick=()=>ranking(b.dataset.ranking));ranking('standings');
    }catch(error){if(token===seasonRequest)seasonView.innerHTML=empty(error.message)}
  }
  const base=showView;showView=function(id){base(id);if(id==='current-season'){document.querySelector('#page-title').textContent='Stagione in corso';loadSeason()}if(id==='teams'){if(clubSeason&&clubSeason!==state.season)closeClub();renderTeams()}};
  nav.onclick=()=>showView('current-season');
  window.openFootballTeam=openClub;
  if(state.teams?.length)renderTeams();
})();
