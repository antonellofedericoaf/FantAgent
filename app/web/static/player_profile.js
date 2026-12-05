/* One modal owner for all providers. Cancel stale requests when switching player/season. */
(() => {
  const ui=window.FootballUI, modal=document.querySelector('#player-modal'),content=document.querySelector('#player-content');
  const present=window.FootballPresentation;
  let controller=null,request=0,focusReturn=null;
  modal.setAttribute('role','dialog');modal.setAttribute('aria-modal','true');modal.setAttribute('aria-label','Scheda calciatore');
  function close(){request++;controller?.abort();modal.classList.remove('open');document.body.classList.remove('profile-open');focusReturn?.focus?.();}
  document.querySelector('#close-player').onclick=close;
  modal.onclick=e=>{if(e.target===modal)close()};
  document.addEventListener('keydown',e=>{
    if(!modal.classList.contains('open'))return;
    if(e.key==='Escape'){close();return;}
    if(e.key==='Tab'){
      const focusable=[...modal.querySelectorAll('button,a[href],input,select,summary,[tabindex="0"]')].filter(el=>!el.disabled&&el.getClientRects().length);
      if(!focusable.length)return;const first=focusable[0],last=focusable.at(-1);
      if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus()}
      else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus()}
    }
  });
  function chart(rows){return '<div class="profile-rating-chart"></div>';}
  function matchStatus(r){
    if(r.played)return (r.starter===true?'Titolare':r.starter===false?'Subentrato':'In campo')+' · '+(r.minutes??'—')+' min';
    return r.on_bench?'Panchina · non entrato':r.absence_status||'Presenza da verificare';
  }
  function matchBonuses(r){
    const values={...r.bonuses,yellow_cards:r.yellow_cards,red_cards:r.red_cards};
    const icons=[['goals','⚽','Gol'],['assists','🅰️','Assist'],['penalty_goals','Ⓡ','Di cui gol su rigore'],['penalties_saved','🧤Ⓡ','Rigori parati'],['own_goals','↩️⚽','Autogol'],['goals_conceded','🥅','Gol subiti'],['yellow_cards','🟨','Ammonizioni'],['red_cards','🟥','Espulsioni']];
    const items=icons.filter(([key])=>Number(values[key])>0);
    return items.length?`<span class="profile-bonuses">${items.map(([key,icon,label])=>`<span class="profile-bonus ${['own_goals','goals_conceded','red_cards'].includes(key)?'malus':key==='yellow_cards'?'yellow-card-bonus':''}" title="${esc(label+': '+values[key])}" aria-label="${esc(label+': '+values[key])}"><span aria-hidden="true" class="${key==='yellow_cards'?'match-card-yellow':key==='red_cards'?'match-card-red':''}">${['yellow_cards','red_cards'].includes(key)?'':icon}</span> ${Number(values[key])}</span>`).join('')}</span>`:'';
  }

  function absenceCards(summary){
    if(!summary)return '';
    const values=[['Partite saltate',summary.missed],['Infortunio',summary.injury],['Squalifica',summary.suspended],['Scelta tecnica / panchina',summary.bench],['Non convocato',summary.not_in_squad],['Da verificare',summary.unknown]];
    return `<section class="profile-attendance"><h3>Impiego e assenze</h3><div class="profile-kpis">${values.map(([label,value])=>`<div><strong>${Number(value||0)}</strong><span>${esc(label)}</span></div>`).join('')}</div><p class="hint">Le gare senza informazioni sufficienti sulle presenze restano da verificare. La panchina indica che il calciatore era convocato ma non è entrato.</p></section>`;
  }
  function matchIndicators(row,playerId) {
    if (!row.performance_metrics) return "";
    return `<h4>Statistiche del calciatore in questa partita</h4>${present.metrics(row.performance_metrics)}${window.AdvancedStats?.section(row.advanced_statistics)||''}<details class="vt90-profile-explanation" data-vt90-player="${Number(playerId)}" data-vt90-game="${Number(row.match_id)}"><summary>Come sono calcolati i due VT90</summary><div class="vt90-profile-body"></div></details>`;
  }

  function matchRatings(row){
    const values=row.source==='api_football'
      ? [['API-Football',row.rating],['Diretta',row.diretta_rating],['VT90',row.vt90]]
      : [[row.source==='diretta'?'Diretta':row.source,row.rating],['VT90',row.vt90]];
    return `<span class="profile-match-ratings">${values.map(([source,value])=>`<span><small>Voto ${esc(source)}</small><strong class="${value==null?'rating-unavailable':'profile-rating'}">${value==null?'Non disponibile':esc(ui.number(value))}</strong></span>`).join('')}</span>`;
  }

  function gamesTable(rows,legacy=false){
    if(!rows.length)return '<p class="analysis-empty">Nessuna partita registrata per questa stagione.</p>';
    return `<div class="profile-game-list">${rows.map((r,i)=>`<details class="profile-game" data-game="${i}" ${legacy?'data-legacy="1"':''}><summary><span><strong>${esc(r.home_team)} – ${esc(r.away_team)}</strong><small>${esc(r.date)} · ${esc(r.competition)}${r.source==='api_football'?'':' · storico '+esc(r.source)}</small></span><span class="profile-match-score">${esc(r.home_score??'—')}:${esc(r.away_score??'—')}</span><span>${esc(matchStatus(r))}</span>${matchRatings(r)}${matchBonuses(r)}</summary><div class="profile-game-body"></div></details>`).join('')}</div>`;
  }
  function render(data,chosen=null){
    const competitions=Object.keys(data.competition_summaries||{});
    const selected=chosen??(competitions.find(c=>c.toLowerCase()==='serie a')||'');
    const matches=selected?data.matches.filter(r=>r.competition===selected):data.matches;
    const p=data.player,s=selected?data.competition_summaries[selected]:data.summary,season=data.season;
    const seasons=[...new Set([season,...data.seasons])].sort().reverse();
    const identity=[p.team,({goalkeeper:'Portiere',defender:'Difensore',midfielder:'Centrocampista',forward:'Attaccante'})[p.position]||p.position,p.nationality,p.age!=null?p.age+' anni':null,p.height?String(p.height).replace(/\s*cm$/,'')+' cm':null,p.weight?String(p.weight).replace(/\s*kg$/,'')+' kg':null].filter(Boolean);
    const fields=[['Presenze',s.appearances],['Da titolare',s.starts],['Minuti',s.minutes],['Gol',s.goals],['Assist',s.assists],['Voto API-Football',s.rating],['VT90 medio',s.vt90]];
    const quote=data.fantacalcio;
    content.innerHTML=(data.vt90_snapshot?.is_stale?'<p class="hint" role="status">'+esc(data.vt90_snapshot.message)+'</p>':'')+`<article class="unified-profile"><div class="profile-hero"><div class="profile-photo profile-avatar" title="${data.avatar?.kind==='neutral_illustration'?'Avatar neutro':'Avatar illustrato'}"><span aria-hidden="true">${esc((p.name||'?').split(' ').filter(Boolean).map(n=>n[0]).slice(0,2).join(''))}</span>${p.photo?`<img src="${esc(p.photo)}" alt="${esc((data.avatar?.kind==='neutral_illustration'?'Avatar neutro di ':'Avatar illustrato di ')+p.name)}" loading="lazy" referrerpolicy="no-referrer">`:''}</div><div class="profile-identity"><p class="eyebrow">LA SCHEDA DEL CALCIATORE</p><h2 id="profile-player-name">${esc(p.name)}</h2><p>${identity.map(esc).join(' · ')}</p>${p.birth?.date?`<small>Nato il ${esc(new Date(p.birth.date+'T12:00:00').toLocaleDateString('it-IT'))}${p.birth.place?' · '+esc(p.birth.place):''}</small>`:''}</div><div class="profile-season-kit">${present.jersey(data.jersey,p)}<label>Stagione<select id="player-season">${seasons.map(v=>`<option ${v===season?'selected':''}>${esc(v)}</option>`).join('')}</select></label></div></div><div class="profile-context"><h3>Rendimento ${esc(season)}</h3><label>Competizione<select id="profile-competition"><option value="">Tutte le competizioni</option>${competitions.map(c=>`<option value="${esc(c)}" ${c===selected?'selected':''}>${esc(c)}</option>`).join('')}</select></label></div><div class="profile-kpis">${fields.map(([k,v])=>`<div><strong>${esc(ui.number(v))}</strong><span>${esc(k)}</span></div>`).join('')}</div><p class="hint">Riepilogo delle partite registrate nelle competizioni indicate sotto. Rating disponibile in ${s.rating_samples} presenze; minuti in ${s.minutes_samples}. Le statistiche stagionali del fornitore restano separate per campionato e squadra.</p>${absenceCards(s.absence_summary)}${quote?`<div class="profile-fantasy-banner"><strong>Fantacalcio.it</strong><span>Ruolo ${esc(quote.classic_role)} · Quotazione ${esc(quote.classic_current)} crediti</span><small>Al ${esc(new Date(quote.captured_at).toLocaleDateString('it-IT'))}</small></div>`:''}${chart(matches)}<section class="profile-section"><h3>Partite e rendimento</h3><p class="hint">Titolare o subentrato, bonus e malus sono visibili nella riga. Apri la partita per gli altri indicatori. I rating sportivi non sono fantavoti.</p><p class="hint profile-bonus-legend">⚽ gol · 🅰️ assist · Ⓡ di cui su rigore · 🧤Ⓡ rigore parato · ↩️⚽ autogol · 🥅 gol subiti · <span class="match-card-yellow" aria-hidden="true"></span> ammonizione · <span class="match-card-red" aria-hidden="true"></span> espulsione</p>${gamesTable(matches)}</section><div id="profile-data-groups"></div><details class="profile-section"><summary>Anagrafica completa</summary>${present.pretty({nome:p.firstname,cognome:p.lastname,nascita:p.birth,nazionalità:p.nationality,altezza:p.height,peso:p.weight,età:p.age,indisponibile_alla_raccolta:p.injured})}</details>${data.fantasy_statistics?`<details class="profile-section"><summary>Voti e statistiche Fantacalcio.it</summary>${present.fantasy(data.fantasy_statistics)}</details>`:''}${data.quotations?.length?`<details class="profile-section"><summary>Evoluzione delle quotazioni · ${Math.max(0,data.quotations.length-1)} variazioni</summary>${present.quotations(data.quotations)}</details>`:''}${data.injuries.length?`<details class="profile-section"><summary>Storico indisponibilita · ${data.injuries.length} segnalazioni</summary><p class="hint">Sono eventi storici; una segnalazione non certifica un’assenza attuale.</p>${present.table(['Indisponibilità','Inizio','Fine','Fonte'],data.injuries.map(r=>[esc(r.injury_type||'Non indicata'),present.date(r.start_date),present.date(r.end_date),esc(r.source)]))}</details>`:''}${data.legacy_matches.length?`<details class="profile-section"><summary>Archivio Diretta e altre fonti · ${data.legacy_matches.length} righe</summary><p class="hint">Conservato per consultazione. Queste righe non si sommano alle partite del riepilogo: i calendari delle fonti possono differire.</p>${gamesTable(data.legacy_matches,true)}</details>`:''}</article>`;
    const photo=content.querySelector('.profile-photo img');if(photo){const initials=content.querySelector('.profile-photo>span');initials.hidden=true;photo.onerror=()=>{photo.remove();initials.hidden=false;};}
    window.ProfileRatingChart.mount(content.querySelector('.profile-rating-chart'),matches,{renderBonuses:matchBonuses});
    const groups={};for(const row of data.datasets){if(['player_profile','player_seasons','fixture_event'].includes(row.kind))continue;if(row.kind==='trophies'&&String(row.payload.place).toLowerCase()!=='winner')continue;(groups[row.kind]??=[]).push(row)}
    const names={player_season:'Statistiche stagionali complete',injury:'Assenze per partita',transfers:'Cronologia trasferimenti',sidelined:'Periodi di indisponibilita',trophies:'Palmares',player_teams:'Carriera nelle squadre',player_seasons:'Stagioni disponibili',topscorers:'Posizione tra i marcatori',topassists:'Posizione tra gli assistman',topyellowcards:'Classifica ammonizioni',topredcards:'Classifica espulsioni'};
    content.querySelector('#profile-data-groups').innerHTML=Object.entries(groups).map(([kind,rows])=>`<details class="profile-section" data-profile-kind="${esc(kind)}"><summary>${esc(names[kind]||ui.label(kind))} · ${rows.length}</summary><div class="profile-group-body"></div></details>`).join('');
    content.querySelectorAll('[data-profile-kind]').forEach(detail=>detail.addEventListener('toggle',()=>{if(!detail.open||detail.dataset.loaded)return;const body=detail.querySelector('.profile-group-body');body.innerHTML=present.profileGroup(detail.dataset.profileKind,groups[detail.dataset.profileKind]);detail.dataset.loaded='1';ui.bind(body,season);}));
    content.querySelectorAll('[data-game]').forEach(detail=>detail.addEventListener('toggle',()=>{if(!detail.open||detail.dataset.loaded)return;const row=(detail.dataset.legacy?data.legacy_matches:matches)[Number(detail.dataset.game)];detail.querySelector('.profile-game-body').innerHTML=detail.dataset.legacy?present.pretty({...row,raw_stats:row.raw_stats?.api_football||row.raw_stats}):matchIndicators(row,data.id);detail.dataset.loaded='1';}));
    content.querySelector('#profile-competition').onchange=e=>{render(data,e.target.value);content.querySelector('#profile-competition').focus()};
    content.querySelector('#player-season').onchange=e=>load(data.id||data.api_player_id,e.target.value,!data.id);
    content.querySelectorAll('[data-game]').forEach(game=>game.addEventListener('toggle',()=>{
      const explanation=game.querySelector('.vt90-profile-explanation');if(!explanation||explanation.dataset.bound)return;explanation.dataset.bound='1';
      explanation.addEventListener('toggle',async()=>{if(!explanation.open||explanation.dataset.loaded)return;const target=explanation.querySelector('.vt90-profile-body');target.textContent='Caricamento calcolo…';
        try{const detail=await api(`/api/vt90/players/${Number(explanation.dataset.vt90Player)}/matches/${Number(explanation.dataset.vt90Game)}?`+new URLSearchParams({season}),{signal:controller.signal});if(!content.contains(explanation))return;target.innerHTML=window.VT90UI.breakdown(detail,false);explanation.dataset.loaded='1'}catch(error){if(error.name!=='AbortError')target.textContent=error.message}
      });
    }));
    ui.bind(content,season);
  }
  async function load(id,season,external=false){
    if(!modal.classList.contains('open'))focusReturn=document.activeElement;
    const token=++request;controller?.abort();controller=new AbortController();
    modal.classList.add('open');document.body.classList.add('profile-open');
    content.innerHTML='<div class="analysis-empty" role="status">Caricamento scheda calciatore…</div>';
    document.querySelector('#close-player').focus();
    try{
      const url=external?`/api/football/players/${Number(id)}/profile`:`/api/players/${Number(id)}/profile`;
      const data=await api(url+'?'+new URLSearchParams({season:season||state.season}),{signal:controller.signal});
      if(token!==request||!modal.classList.contains('open'))return;
      render(data);modal.querySelector('.modal-card').scrollTop=0;
    }catch(error){if(error.name!=='AbortError'&&token===request){
        if(['registration_required','guest_profile_limit','page_access_denied'].includes(error.detail?.code)&&window.FantagentAccess)
          content.replaceChildren(window.FantagentAccess.notice(error.detail));
        else content.textContent=error.message;
      }}
  }
  openPlayer=(id,season)=>load(id,season,false);
  window.openFootballPlayer=(id,season)=>load(id,season,true);
})();
