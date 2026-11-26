/* Compact statistics and local fixture browsing. No provider requests. */
(() => {
 const codes={player:'Calciatore',team:'Squadra',position:'R',is_new_signing:'N',from_team:'Prov.',team_matches:'PS',appearances:'PG',starts:'TIT',substitute_appearances:'SUB',minutes:'MIN',minutes_sample_size:'PM',minutes_coverage:'CM%',average_minutes:'MM',starter_percentage:'TIT%',goals:'G',penalty_goals:'GR',assists:'A',average_rating:'VM',rating:'VAF',diretta_rating:'VD',vt90:'VT90-P',vt90_calibrated:'VT90-C',saves:'PAR',current_status:'Stato',missed_matches:'ASS',missed_technical_choice:'ST',missed_injured:'INF',missed_suspended:'SQ',missed_not_called:'NC',missed_unused_bench:'PNE',passes_attempted:'PC/PT',passes_failed:'PE',pass_accuracy:'P%',key_passes:'PCH',shots:'TS/TT',shot_accuracy:'T%',dribbles_attempted:'DR/DA',dribble_accuracy:'DR%',duels_total:'DV/DU',duels_lost:'DP',duels_won_percentage:'DU%',tackles:'ID',interceptions:'INT',blocks:'TM',clearances:'SP',dribbled_past:'DS',fouls_committed:'FC/FS',offsides:'FG',goals_conceded:'GS',yellow_cards:'AMM',red_cards:'ESP',advanced_statistics:'ADV'};
 const compact=columns=>columns.map(c=>[codes[c[1]]||c[0],...c.slice(1)]);
 const legend=columns=>`<details class="statistics-legend"><summary>Legenda delle sigle</summary><div>${columns.map(c=>`<span><strong>${esc(codes[c[1]]||c[0])}</strong> ${esc(c[0])}</span>`).join('')}</div></details>`;
 const decorate=(root,columns)=>{root.classList.add('statistics-compact');root.querySelectorAll('th').forEach((th,i)=>{if(columns[i]){th.title=columns[i][0];th.querySelector('button')?.setAttribute('aria-label',columns[i][0])}})};
 const dateFormat=new Intl.DateTimeFormat('it-IT',{timeZone:'Europe/Rome',day:'2-digit',month:'2-digit',year:'numeric'});
 const timeFormat=new Intl.DateTimeFormat('it-IT',{timeZone:'Europe/Rome',hour:'2-digit',minute:'2-digit',hour12:false});
 function kickoff(row){const d=new Date(row.kickoff_at||'');return Number.isNaN(d.getTime())?{date:row.date||'—',time:'Da definire'}:{date:dateFormat.format(d),time:timeFormat.format(d)}}
 async function fixtures({team,params,request,upcoming=false,advanced=false}){
  const target=$('#statistics-table');params.set('page_size','15');params.set('page','1');if(team!=='__all__')params.set('team',team);
  if(upcoming)params.set('upcoming','true');
  const endpoint=advanced?'/api/statistics/advanced-matches':'/api/statistics/fixtures';
  const root=document.createElement('div');root.className='statistics-fixtures';let page=1,total=0,shown=0,busy=false;
  const items=document.createElement('div'),status=document.createElement('p'),more=document.createElement('button');
  status.className='hint';status.setAttribute('role','status');more.className='secondary statistics-load-more';more.type='button';more.textContent='Carica altre 15 partite';
  root.append(status,items,more);
  async function next(){
   if(busy||!request.current())return;busy=true;more.disabled=true;params.set('page',String(page));
   try{
    const data=await api(endpoint+'?'+params,request.options);if(!request.current())return;
    if(page===1)target.replaceChildren(root);total=data.total;
    if(advanced){
     const rows=data.matches.flatMap(m=>m.rows);const holder=document.createElement('div');
     holder.innerHTML=sofaMatchCards(rows,team==='__all__',true,true);items.append(holder);
     holder.querySelectorAll('.sofa-match-card').forEach((card,i)=>card.addEventListener('toggle',async()=>{
      if(!card.open||card.dataset.loaded)return;card.dataset.loaded='true';const group=data.matches[i].rows;
      const identity=[['Giocatore','player',(v,r)=>r.player_id?`<a class="player-link" data-player-id="${Number(r.player_id)}">${esc(v)}</a>`:esc(v)],...(team==='__all__'?[['Squadra','team']]:[]),['Ruolo','position']];
      const body=card.querySelector('.sofa-match-body');body.innerHTML='<p class="hint">Caricamento statistiche…</p>';
      try{
       const enriched=window.AdvancedStats?await AdvancedStats.attach(group,'match',{season:params.get('season'),team,competition:params.get('competition'),friendlies_only:params.get('friendlies_only')==='true'},request.options):group;
       if(!request.current()||!card.isConnected)return;
       const columns=footballStatsColumns(enriched,identity);body.innerHTML=legend(columns)+'<div class="table-scroll">'+sofaSortableTable(enriched,compact(columns))+'</div>';decorate(body,columns);bindSofaHeaderSorts();bindPlayerLinks();
      }catch(error){delete card.dataset.loaded;if(error.name!=='AbortError'&&request.current())body.innerHTML=`<p class="hint">${esc(error.message)} · Chiudi e riapri la partita per riprovare.</p>`}
     }));
     shown+=data.matches.length;
    }else{
     const columns=[['Data','date',(_,r)=>esc(kickoff(r).date)],['Ora italiana','kickoff_at',(_,r)=>esc(kickoff(r).time)],['Partita','home_team',(_,r)=>`<button type="button" class="match-link" data-statistics-fixture="${r.match_id}">${esc(r.home_team)} – ${esc(r.away_team)}</button>`],...(!upcoming?[['Risultato','score']]:[]),['Competizione','competition']];
     const part=document.createElement('div');part.innerHTML=table(data.rows,columns);items.append(part);
     part.querySelectorAll('[data-statistics-fixture]').forEach(b=>b.onclick=()=>upcoming?preview(Number(b.dataset.statisticsFixture)):openMatchDetail(b.dataset.statisticsFixture));shown+=data.rows.length;
    }
    status.textContent=total?`${shown} di ${total} partite · ${upcoming?'dalla più vicina':'dalla più recente'}`:'Nessuna partita disponibile con questi filtri.';
    more.hidden=!data.has_more;page++;
   }catch(error){if(error.name!=='AbortError'&&request.current()){status.textContent=error.message;more.textContent='Riprova';if(page===1)target.replaceChildren(root)}}finally{busy=false;more.disabled=false}
  }
  more.onclick=next;await next();
 }
 window.StatisticsViews={compact,legend,decorate,kickoff,fixtures};
 const get=(object,path)=>path.split('.').reduce((value,key)=>value?.[key],object);
 const display=value=>value==null?'—':esc(typeof value==='number'?value.toLocaleString('it-IT',{maximumFractionDigits:2}):value);
 function comparison(teams,season){
  const available=teams.filter(t=>t.statistics||t.standing);
  if(!available.length)return '<p class="hint">Statistiche stagionali non disponibili per queste squadre.</p>';
  const metrics=[['Posizione','standing.rank'],['Punti','standing.points'],['Partite','statistics.fixtures.played.total'],['Vittorie','statistics.fixtures.wins.total'],['Pareggi','statistics.fixtures.draws.total'],['Sconfitte','statistics.fixtures.loses.total'],['Gol fatti','statistics.goals.for.total.total'],['Gol subiti','statistics.goals.against.total.total'],['Media gol fatti','statistics.goals.for.average.total'],['Media gol subiti','statistics.goals.against.average.total'],['Gare senza subire gol','statistics.clean_sheet.total'],['Gare senza segnare','statistics.failed_to_score.total'],['Rigori calciati','statistics.penalty.total'],['Rigori segnati','statistics.penalty.scored.total'],['Rigori sbagliati','statistics.penalty.missed.total'],['Ultime cinque (V/N/P)','statistics.form']];
  const rows=metrics.filter(([,path])=>available.some(t=>get(t,path)!=null)).map(([label,path])=>[esc(label),...available.map(t=>display(path==='statistics.form'?String(get(t,path)||'').slice(-5).replace(/W/g,'V').replace(/D/g,'N').replace(/L/g,'P'):get(t,path)))]);
  const formations=available.map(t=>(t.statistics?.lineups||[]).map(r=>`${r.formation} (${r.played})`).join(' · '));
  if(formations.some(Boolean))rows.push(['Moduli utilizzati',...formations.map(display)]);
  return `<h3>Confronto stagionale · Serie A ${esc(season)}</h3>${available.length<2?'<p class="hint">Dati disponibili soltanto per '+esc(available[0].team)+'.</p>':''}<div class="table-scroll">${FootballPresentation.table(['Statistiche',...available.map(t=>t.team)],rows)}</div><p class="hint">Statistiche di campionato, anche quando la prossima gara è di coppa. Aggiornate al ${available.map(t=>esc(t.team)+': '+display(t.statistics_updated_at?new Date(t.statistics_updated_at).toLocaleDateString('it-IT'):'non disponibile')).join(' · ')}.</p>`;
 }
 function pitches(data){
  const sides=[data.fixture.home_team,data.fixture.away_team];
  const teams=sides.map(name=>(data.probable?.teams||[]).find(t=>t.team===name));
  if(!teams.some(t=>t?.starters?.length))return `<p class="hint">${data.entitlement?.locked?'Questa partita non rientra nell’anteprima Basic delle probabili formazioni.':'Probabili formazioni non ancora disponibili in archivio per questa partita.'}</p>`;
  let players='';
  teams.forEach((team,side)=>{
   if(!team?.starters?.length){players+=`<p class="fixture-pitch-empty ${side?'away':'home'}">Formazione di ${esc(sides[side])} non disponibile</p>`;return}
   let rows=[1,...String(team.formation||'').split('-').map(Number)];
   if(rows.some(v=>!Number.isInteger(v)||v<1)||rows.reduce((a,b)=>a+b,0)!==11)rows=[1,4,4,2];
   let index=0;rows.forEach((size,line)=>{for(let j=0;j<size;j++){
    const p=team.starters[index++];if(!p)continue;const x=side?94-line*38/(rows.length-1):6+line*38/(rows.length-1),y=100*(j+1)/(size+1);
    players+=`<div class="fixture-pitch-player ${side?'away':'home'}" style="left:${x}%;top:${y}%"><span aria-hidden="true">●</span><strong>${esc(p.player)}</strong>${p.probability!=null?`<small>${display(p.probability)}%</small>`:''}</div>`;
   }});
  });
  return `<h3>Probabili formazioni</h3><div class="fixture-pitch-head">${sides.map((name,i)=>`<strong>${esc(name)}${teams[i]?.formation?' · '+esc(teams[i].formation):''}</strong>`).join('')}</div><div class="fixture-pitch-scroll"><div class="fixture-duel-pitch" role="group" aria-label="Probabili formazioni delle due squadre a confronto"><i class="fixture-mid-circle"></i>${players}</div></div><p class="hint">Disposizione indicativa secondo il modulo pubblicato; percentuali dalle fonti delle probabili formazioni. Ultimo aggiornamento: ${data.lineups_generated_at?esc(new Date(data.lineups_generated_at).toLocaleString('it-IT')):'non disponibile'}.</p>`;
 }
 let previewSeq=0;
 async function preview(id){
  const token=++previewSeq,modal=$('#player-modal'),target=$('#player-content');modal.classList.add('open');target.innerHTML=`<p class="fixture-preview-loading" data-id="${id}">Caricamento partita…</p>`;
  try{
   const data=await api(`/api/statistics/fixtures/${id}/preview?`+new URLSearchParams({season:state.season}));
   if(token!==previewSeq||!target.querySelector('.fixture-preview-loading')||!modal.classList.contains('open'))return;
   const fixture=data.fixture,when=kickoff(fixture);
   target.innerHTML=`<div class="player-header"><div><p class="eyebrow">${esc(fixture.competition)} · ${esc(when.date)} · ore ${esc(when.time)}</p><h1>${esc(fixture.home_team)} – ${esc(fixture.away_team)}</h1></div></div>${data.lineups_warning?`<p class="alert stale">${esc(data.lineups_warning)}</p>`:''}${pitches(data)}${comparison(data.teams,fixture.season)}`;
  }catch(error){if(token===previewSeq&&target.querySelector('.fixture-preview-loading'))target.innerHTML=`<p class="hint">${esc(error.message)}</p>`}
 }
 StatisticsViews.preview=preview;
})();
