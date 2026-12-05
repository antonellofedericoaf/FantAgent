(() => {
 'use strict';
 const esc=value=>String(value??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const num=value=>value==null?'—':new Intl.NumberFormat('it-IT',{maximumFractionDigits:2}).format(value);
 const roleLabel=p=>p.mantra_position||p.mantra_roles||p.role;

 function lineupReview(result){
  return '<section class="sim-lineup-review"><h3>Panchine e subentri</h3><p class="hint">Ordine recuperato dal file. Con VT90 tutti gli S.V. confermati fanno scattare le sostituzioni secondo le regole selezionate. Un dato mancante o provvisorio richiede invece verifica. Il risultato originale usa i voti del file.</p><div class="sim-lineup-teams">'+['home','away'].map(side=>{
   const team=result[side],rows=team.lineup_review||[],bench=rows.filter(p=>p.bench);
   const statuses={starter:'Titolare con voto',unused_reserve:'Non utilizzato',reserve_without_vote:'Senza voto nell’import',unknown:'Lettura da verificare',without_replacement:'Senza voto · posto scoperto',reserve_without_vt90:'S.V. VT90 · non utilizzabile'};
   const table=(players,isBench)=>'<div class="table-scroll"><table class="sim-bench-table"><thead><tr><th title="'+(isBench?'Ordine in panchina':'Ordine dei titolari')+'">N.</th><th>Calciatore</th><th>V</th><th>FV</th><th>VT90</th><th>Impiego con VT90</th></tr></thead><tbody>'+players.map(p=>{
    const use=p.lineup_status==='substitute'?'Entra per '+p.entered_for:p.replaced_by?'Sostituito da '+p.replaced_by:statuses[p.lineup_status]||'Da verificare';
    return '<tr class="'+(p.lineup_status==='substitute'?'sim-bench-incoming':'')+'"><td>'+num(p.order)+'</td><td>'+esc(p.name)+'<small>'+esc(roleLabel(p))+(p.matched_name&&p.matched_name!==p.name?' · '+esc(p.matched_name):'')+'</small></td><td>'+num(p.vote)+'</td><td>'+num(p.fantasy_vote)+'</td><td>'+(p.vt90_sv_reason?'S.V.':num(p.vt90))+'</td><td><strong>'+esc(p.vt90_sv_reason&&!p.replaced_by&&!p.counted?'S.V. VT90 · '+use:use)+'</strong>'+(p.original_counted!==undefined?'<small>Originale: '+esc(p.original_entered_for?'entra per '+p.original_entered_for:p.original_counted?'con voto':p.original_replaced_by?'sostituito da '+p.original_replaced_by:'non utilizzato')+'</small>':'')+'</td></tr>';
   }).join('')+'</tbody></table></div>';
   const changes=team.substitutions||[];
   let text=changes.length?changes.map(s=>esc(s.in)+' entra per '+esc(s.out)+(s.reason==='vt90_sv'?' (S.V. VT90)':' (senza voto nel file)')).join(' · '):rows.some(p=>!p.bench&&p.appearance==='unknown')?'Subentri in attesa della verifica dei titolari.':'Nessun subentro dalla panchina.';
   return '<section><h4>'+esc(team.name)+'</h4><p class="sim-subentry-summary">'+text+'</p><h5>Panchina · '+bench.length+' riserve</h5>'+(bench.length?table(bench,true):'<p class="hint">Nessuna riserva presente nel file.</p>')+'<details><summary>Titolari originali e sostituiti</summary>'+table(rows.filter(p=>!p.bench),false)+'</details></section>';
  }).join('')+'</div></section>';
 }
 function originalLineup(team){
  if(!team.original_players)return '';
  return '<details class="sim-original-lineup"><summary>Formazione originale · '+esc(team.original_formation)+' · '+num(team.original_total)+' punti</summary><p class="hint">Questi calciatori ricostruiscono il totale del file. La formazione VT90 può avere sostituzioni diverse.</p><div class="table-scroll"><table><thead><tr><th>Calciatore</th><th>V</th><th>FV originale</th></tr></thead><tbody>'+team.original_players.map(p=>'<tr><td>'+esc(p.matched_name||p.name)+'<small>'+esc(roleLabel(p))+'</small></td><td>'+num(p.vote)+'</td><td>'+num(p.fantasy_vote)+'</td></tr>').join('')+'</tbody></table></div>'+(team.original_substitutions?.length?'<p class="hint">Subentri originali: '+team.original_substitutions.map(v=>esc(v.out)+' → '+esc(v.in)).join(' · ')+'</p>':'')+'</details>';
 }
 function modifierSummary(team,result){
  const detail=team.modifier_details;if(!detail)return '';
  const active=Object.values(result.rules.modifiers||{}).some(v=>v&&typeof v==='object'&&v.enabled)||(result.rules.modifiers||{}).fair_play;
  if(!active&&!detail.original_manual&&!detail.simulated_manual)return '';
  const labels={defense:'Difesa',goalkeeper:'Portiere',midfield:'Centrocampo',attack:'Attacco',formation:'Modulo',performance:'Rendimento',d_factor:'D-Factor',captain:'Capitano',fair_play:'Fair Play'};
  const rows=new Map();
  for(const period of ['original','simulated'])for(const item of detail[period]||[]){
   const key=item.kind+'|'+item.from_side;
   if(!rows.has(key))rows.set(key,{label:(labels[item.kind]||item.kind)+(item.from_side&&result[item.from_side]?.name!==team.name?' · da '+result[item.from_side].name:''),original:0,simulated:0});
   rows.get(key)[period]+=item.points;
  }
  if(detail.original_manual||detail.simulated_manual)rows.set('manual',{label:'Altri bonus/malus confermati',original:detail.original_manual,simulated:detail.simulated_manual});
  return '<details class="sim-modifier-summary"><summary>Modificatori · originale '+num(team.original_modifier_total)+' · con VT90 '+num(team.simulated_modifier_total)+'</summary>'+(rows.size?'<div class="table-scroll"><table><thead><tr><th>Voce</th><th>Originale</th><th>Con VT90</th></tr></thead><tbody>'+[...rows.values()].map(row=>'<tr><td>'+esc(row.label)+'</td><td>'+num(row.original)+'</td><td>'+num(row.simulated)+'</td></tr>').join('')+'</tbody></table></div>':'<p class="hint">Nessun modificatore applicabile con questi ruoli e voti validi.</p>')+'<p class="hint">Calcoli distinti sui voti puri originali e VT90. Le riserve d’ufficio sono escluse.</p></details>';
 }
 function report(result,actions=false){
  const home=result.home,away=result.away;
  let markup='<article class="panel sim-result"><p class="eyebrow">'+esc(result.season)+' · Serie A, giornata '+esc(result.round)+(result.league_round&&result.league_round!==result.round?' · Giornata della lega '+esc(result.league_round):'')+'</p><h2>'+esc(home.name)+' <span class="hint">vs</span> '+esc(away.name)+'</h2>';
  markup+='<p class="sim-badge '+(result.complete?'sim-complete':'sim-incomplete')+'">'+esc(result.badge)+'</p>';
  markup+='<div class="table-scroll"><table class="sim-score"><thead><tr><th></th><th>'+esc(home.name)+'</th><th>'+esc(away.name)+'</th></tr></thead><tbody><tr><th>Originale</th><td><strong>'+num(home.original_goals)+'</strong><small>'+num(home.original_total)+' punti</small></td><td><strong>'+num(away.original_goals)+'</strong><small>'+num(away.original_total)+' punti</small></td></tr><tr><th>Con VT90</th><td><strong>'+num(home.simulated_goals)+'</strong><small>'+num(home.simulated_total)+' punti</small></td><td><strong>'+num(away.simulated_goals)+'</strong><small>'+num(away.simulated_total)+' punti</small></td></tr></tbody></table></div>';
  markup+='<p class="hint">'+esc(result.mode_label||'Bonus della lega applicati ai calciatori utilizzati.')+' '+'VT90'+' · Primo gol '+num(result.rules.first_goal)+' · Intervallo '+num(result.rules.goal_interval)+' · Fattore campo '+num(result.rules.home_advantage)+' · Modello '+esc(result.model_version)+'.</p>';
  const modeNames={traditional:'Solo pari ruolo',hybrid:'Hybrid · prima pari ruolo',dynamic:'Dynamic · ordine panchina'};
  const officeNames={off:'Disattivata',standard:'Standard',unlimited:'Unlimited',unique:'Unica',unique_extra:'Unica Extra'};
  markup+='<p class="hint">'+(result.rules.game_mode==='mantra'?'Mantra · Sostituzioni: '+esc({basic:'Basic',easy:'Easy',master:'Master'}[result.rules.mantra_substitution_mode||'basic']):'Classic · Sostituzioni: '+esc(modeNames[result.rules.substitution_mode||'traditional']))+' · massimo '+num(result.rules.max_substitutions)+' · Riserva d’ufficio: '+esc(officeNames[result.rules.office_reserve_mode||'off'])+((result.rules.office_reserve_mode||'off')!=='off'?' · Portiere '+num(result.rules.office_goalkeeper_vote)+' / movimento '+num(result.rules.office_outfield_vote):'')+'.</p>';
  if(result.rules.vote_type&&result.rules.vote_type!=='pure')markup+='<p class="hint">Risultato archiviato con le impostazioni precedenti. I nuovi confronti usano il VT90 statistico.</p>';
  if(result.availability_notice)markup+='<p class="sim-issues">'+esc(result.availability_notice)+'</p>';
  for(const team of [home,away]){
   if(team.declared_formation&&team.declared_formation!==team.initial_formation)markup+='<p class="sim-issues">'+esc(team.name)+': il file indica '+esc(team.declared_formation)+', ma i ruoli degli 11 titolari formano un '+esc(team.initial_formation)+'. Le sostituzioni partono dai titolari elencati; verifica le regole se il totale originale non coincide.</p>';
  }
  if(result.inferred_bonus_count)markup+='<p class="hint">'+result.inferred_bonus_count+' fantavoti ricostruiti con bonus standard VT90. Le regole della tua lega possono essere diverse: puoi correggere i bonus nei dettagli facoltativi.</p>';
  if(result.automatic){
   markup+='<div class="sim-vote-teams">'+['home','away'].map(side=>{
    const team=result[side];
    const changes=(team.substitutions||[]).map(s=>esc(s.out)+(s.reason==='vt90_sv'?' (S.V. VT90)':' (senza voto nel file)')+' → '+esc(s.in)).join(' · ');
    return '<section><h3>'+esc(team.name)+'</h3><p class="hint">Formazione dopo le sostituzioni con VT90 · '+esc(team.initial_formation&&team.initial_formation!==team.formation?team.initial_formation+' → '+team.formation:team.formation)+' · '+num(team.real_player_count??team.players.length)+' calciatori'+(team.office_reserve_count?' + '+num(team.office_reserve_count)+' riserve d’ufficio':'')+'</p>'+(changes?'<p class="sim-subentry-summary">'+changes+'</p>':'')+'<div class="table-scroll"><table class="sim-vote-table"><thead><tr><th>Calciatore</th><th>V</th><th>VT90</th><th>FV VT90</th></tr></thead><tbody>'+team.players.map(p=>'<tr><td>'+esc(p.matched_name||p.name)+'<small>'+esc(roleLabel(p))+(p.matched_name&&p.matched_name!==p.name?' · nel file: '+esc(p.name):'')+(p.office_reserve?' · voto politico':p.bonus_points!=null?' · bonus '+num(p.bonus_points):'')+'</small></td><td>'+num(p.vote)+'</td><td><strong>'+(p.office_reserve?'R.U.':num(p.vt90))+'</strong></td><td>'+num(p.simulated_fantasy)+'</td></tr>').join('')+'</tbody></table></div>'+modifierSummary(team,result)+originalLineup(team)+(team.short_team?.length?'<p class="sim-issues">Con VT90 '+num(team.real_player_count)+' calciatori: '+team.short_team.map(esc).join(' ')+'</p>':'')+'</section>';
   }).join('')+'</div>';
  }
  if(actions&&result.automatic&&result.home.lineup_review)markup+=lineupReview(result);
  const reviewMessages=['Associa ','VT90 non disponibile','Conferma voto base','Ruolo non coerente','Presenza del voto'];
  const visibleIssues=result.automatic?result.issues?.filter(issue=>{
   if(result.availability_notice&&(issue.includes('VT90 non disponibile')||issue.includes('Conferma voto base')))return false;
   return !(reviewMessages.some(message=>issue.includes(message))&&result.doubts?.some(d=>issue.includes(d.name)));
  }):result.issues;
  if(visibleIssues?.length)markup+='<div class="sim-issues" role="status"><strong>Da verificare prima della condivisione</strong><ul>'+visibleIssues.map(issue=>'<li>'+esc(issue)+'</li>').join('')+'</ul></div>';
  for(const side of ['home','away']){
   const team=result[side];
   markup+='<details class="sim-breakdown"><summary>'+esc(team.name)+' · '+team.rated+'/'+(team.real_player_count??team.players.length)+' voti VT90 disponibili</summary>';
   if(team.short_team?.length)markup+='<p class="sim-issues">La squadra gioca in '+team.players.length+': il punteggio comprende soltanto le posizioni coperte.</p>';
   if(team.office_reserve_count)markup+='<p class="hint">'+num(team.office_reserve_count)+' riserve d’ufficio incluse nel punteggio con voto politico, indicate come R.U.</p>';
   if(team.substitutions.length)markup+='<p class="hint">Subentri con VT90: '+team.substitutions.map(s=>esc(s.in)+' per '+esc(s.out)).join(' · ')+'</p>';
   markup+='<div class="table-scroll"><table><thead><tr><th>Calciatore</th><th>Voto originale</th><th>Bonus lega</th><th>VT90</th><th>Fantavoto originale</th><th>Fantavoto VT90</th><th>Differenza</th></tr></thead><tbody>'+team.players.map(p=>'<tr><td>'+esc(p.name)+(p.matched_name?'<small class="sim-matched">'+esc(p.matched_name)+'</small>':'')+'</td><td>'+num(p.vote)+'</td><td>'+num(p.bonus_points)+'</td><td>'+(p.office_reserve?'R.U.':num(p.vt90))+'</td><td>'+num(p.fantasy_vote)+'</td><td>'+num(p.simulated_fantasy)+'</td><td>'+num(p.delta)+'</td></tr>').join('')+'</tbody></table></div></details>';
  }
  if(actions&&result.complete)markup+='<div class="access-actions sim-result-actions"><button type="button" class="primary" data-sim-download="'+result.index+'">Scarica PNG</button><button type="button" class="secondary" data-sim-publish="'+result.index+'">Crea link e prepara condivisione</button></div><p class="hint">Scaricare il PNG mantiene il risultato privato. Creando il link pubblichi questa partita per 30 giorni: chiunque abbia il link può vederla. Il file completo resta privato e scade dopo 24 ore.</p><div data-sim-share="'+result.index+'"></div>';
  return markup+'</article>';
 }
 window.LeagueSimulatorUI={esc,num,report};
})();
