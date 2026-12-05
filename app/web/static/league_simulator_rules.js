(() => {
 'use strict';
 const esc=window.LeagueSimulatorUI.esc;
 const slots={"3-4-3": ["POR", "DC", "DC", "DC/B", "E", "M/C", "C", "E", "W/A", "A/PC", "W/A"], "3-4-1-2": ["POR", "DC", "DC", "DC/B", "E", "M/C", "C", "E", "T", "A/PC", "A/PC"], "3-4-2-1": ["POR", "DC", "DC", "DC/B", "E", "M", "M/C", "E/W", "T", "T/A", "A/PC"], "3-5-2": ["POR", "DC", "DC", "DC/B", "E", "M", "M/C", "C", "E/W", "A/PC", "A/PC"], "3-5-1-1": ["POR", "DC", "DC", "DC/B", "E/W", "M", "M", "C", "E/W", "T/A", "A/PC"], "4-3-3": ["POR", "DS", "DC", "DC", "DD", "M", "M/C", "C", "W/A", "A/PC", "W/A"], "4-3-1-2": ["POR", "DS", "DC", "DC", "DD", "M", "M/C", "C", "T", "T/A/PC", "A/PC"], "4-4-2": ["POR", "DS", "DC", "DC", "DD", "E", "M/C", "C", "E/W", "A/PC", "A/PC"], "4-1-4-1": ["POR", "DS", "DC", "DC", "DD", "M", "C/T", "T", "E/W", "W", "A/PC"], "4-4-1-1": ["POR", "DS", "DC", "DC", "DD", "E/W", "M", "C", "E/W", "T/A", "A/PC"], "4-2-3-1": ["POR", "DS", "DC", "DC", "DD", "M", "M/C", "W/T", "T", "W/A", "A/PC"]};
 const names={defense:'Modificatore difesa',goalkeeper:'Modificatore portiere',midfield:'Modificatore centrocampo',attack:'Modificatore attacco',formation:'Modificatore modulo',performance:'Fattore rendimento',d_factor:'D-Factor Mantra',captain:'Fattore capitano'};
 const classic=['3-4-3','3-5-2','4-3-3','4-4-2','4-5-1','5-3-2','5-4-1'];
 const help={
  defense:'Almeno 4 difensori con voto. Media dei migliori 3 e del portiere, oppure dei migliori 4 difensori.',
  goalkeeper:'Tabella sul voto puro del portiere. Puoi applicare i punti alla squadra avversaria.',
  midfield:'Confronto delle somme dei voti puri dei centrocampisti. Completiamo il reparto meno numeroso con il voto indicato.',
  attack:'Somma dei punti degli attaccanti con voto almeno 6, senza gol, assist o rigori sbagliati. Gli eventi mancanti richiedono verifica.',
  formation:'Bonus o malus sul modulo dopo i cambi, con 11 voti validi.',
  performance:'Tabella sul numero di calciatori con voto almeno 6. Richiede 11 voti validi.',
  d_factor:'Media dei migliori 5 tra difensori, E e M, con almeno 3 difensori. Puoi includere il portiere come sesto voto. Alternativo al rendimento.',
  captain:'Scegli capitano e vice per ogni squadra. Applichiamo la tabella al voto del primo dei due che porta voto.'
 };
 function row(kind,band={}){
  const fields=kind==='midfield'?['minimum','winner','loser']:['minimum','points'];
  return '<tr data-mod-band>'+fields.map(field=>'<td><input data-band-field="'+field+'" type="number" step="0.01" min="'+(field==='minimum'?0:-30)+'" max="'+(field==='minimum'?100:30)+'" value="'+(band[field]??0)+'" aria-label="'+esc(field==='minimum'?'Soglia minima':field==='winner'?'Punti vincitore':field==='loser'?'Punti perdente':'Punti modificatore')+'"></td>').join('')+'<td><button type="button" class="secondary" data-remove-band aria-label="Rimuovi fascia">×</button></td></tr>';
 }
 function defaults(kind){
  if(kind==='defense'||kind==='d_factor')return [{minimum:0,points:0},{minimum:6,points:1},{minimum:6.5,points:3},{minimum:7,points:6}];
  if(kind==='midfield')return [{minimum:0,winner:0,loser:0},{minimum:1,winner:.5,loser:-.5},{minimum:2,winner:1,loser:-1}];
  if(kind==='performance')return [{minimum:0,points:0},{minimum:6,points:1},{minimum:8,points:2},{minimum:10,points:3}];
  if(kind==='captain')return [{minimum:0,points:-1},{minimum:6,points:0},{minimum:7,points:1}];
  return [{minimum:0,points:0}];
 }
 function modifier(kind){
  const mode=['defense','goalkeeper','midfield','attack','formation'].includes(kind)?'classic':kind==='d_factor'?'mantra':'both';
  let html='<details class="sim-modifier" data-modifier="'+kind+'" data-game-restriction="'+mode+'"><summary>'+names[kind]+'</summary><label class="sim-check"><input type="checkbox" data-modifier-enabled>Attiva '+names[kind].toLowerCase()+'</label><p class="hint">'+help[kind]+' Le riserve d’ufficio non partecipano ai modificatori.</p>';
  if(kind==='formation'){
   html+='<div class="sim-fields">'+classic.map(f=>'<label>'+f+'<input type="number" data-formation-points="'+f+'" min="-30" max="30" step="0.01" value="0"></label>').join('')+'</div>';
  }else{
   if(kind==='midfield')html+='<label>Voto per ogni centrocampista mancante<input type="number" data-midfield-missing min="0" max="10" step=".5" value="5"></label>';
   else html+='<div class="sim-fields"><label>Punti attribuiti a<select data-modifier-target><option value="self">Questa squadra</option><option value="opponent"'+(kind==='goalkeeper'?' selected':'')+'>Avversario</option></select></label>'+(['defense','d_factor'].includes(kind)?'<label class="sim-check"><input type="checkbox" data-include-goalkeeper checked>Includi il portiere nella media</label>':'')+'</div>';
   const columns=kind==='midfield'?'<th>Punti vincitore</th><th>Punti perdente</th>':'<th>Punti</th>';
   html+='<div class="table-scroll"><table class="sim-modifier-table"><thead><tr><th>Soglia minima'+(kind==='performance'?' · calciatori sufficienti':'')+'</th>'+columns+'<th></th></tr></thead><tbody>'+defaults(kind).map(b=>row(kind,b)).join('')+'</tbody></table></div><button type="button" class="secondary" data-add-band>Aggiungi fascia</button><p class="hint">Ogni fascia include la soglia minima ed esclude quella successiva. Sotto la prima soglia: 0 punti. Valori di esempio: adattali al regolamento prima di attivare il modificatore.</p>';
  }
  if(kind==='captain')html+='<label class="sim-check"><input type="checkbox" id="sim-captain-double">Raddoppia anche i bonus/malus del capitano, esclusi i malus Mantra di posizione</label>';
  return html+'</details>';
 }
 function markup(){
  return '<div class="sim-fields"><label>Sistema di gioco<select id="sim-game"><option value="classic">Classic</option><option value="mantra">Mantra</option></select></label></div><div id="sim-mantra-settings" hidden><div class="sim-fields"><label>Sostituzioni Mantra<select id="sim-mantra-mode"><option value="basic">Basic · priorità al modulo iniziale</option><option value="easy">Easy · modulo fisso</option><option value="master">Master · priorità alla panchina</option></select></label><label>Malus fuori posizione nei FV del file<select id="sim-mantra-penalty"><option value="">Da verificare se presenti</option><option value="included">Già inclusi</option><option value="separate">Da sottrarre separatamente</option></select></label></div><p class="hint">Usiamo i ruoli Mantra del file o del listone. Controlla modulo e posizioni nei dettagli; i ruoli mancanti restano da verificare.</p></div><details id="sim-modifiers" class="sim-modifiers"><summary>Modificatori e fattori della lega · facoltativi</summary><p class="hint">Attiva solo quelli della tua lega e configura le tabelle. Li ricalcoliamo separatamente sui voti originali e sui VT90.</p>'+Object.keys(names).map(modifier).join('')+'<div class="sim-fair-play"><label class="sim-check"><input type="checkbox" id="sim-fair-play">Attiva fattore Fair Play</label><label>Punti con 11 voti validi e nessun cartellino<input id="sim-fair-play-points" type="number" min="-30" max="30" step=".5" value="1"></label></div></details><div id="sim-special-teams" class="sim-special-teams" hidden></div>';
 }
 function update(root){
  const mantra=root.querySelector('#sim-game').value==='mantra';
  root.querySelector('#sim-mantra-settings').hidden=!mantra;
  root.querySelector('#sim-substitution-mode').closest('label').hidden=mantra;
  root.querySelector('#sim-modules').hidden=mantra||root.querySelector('#sim-substitution-mode').value==='traditional';
  root.querySelectorAll('[data-game-restriction]').forEach(node=>{
   const disabled=node.dataset.gameRestriction!=='both'&&node.dataset.gameRestriction!==(mantra?'mantra':'classic');
   node.hidden=disabled;if(disabled)node.querySelector('[data-modifier-enabled]').checked=false;
  });
 }
 function setup(root){
  root.querySelector('#sim-form').insertAdjacentHTML('afterbegin',markup());
  root.querySelector('#sim-game').addEventListener('change',()=>update(root));
  root.querySelector('#sim-modifiers').addEventListener('click',event=>{
   const button=event.target.closest('[data-add-band],[data-remove-band]');if(!button)return;
   const node=button.closest('[data-modifier]');
   if(button.hasAttribute('data-add-band')){
    if(node.querySelectorAll('[data-mod-band]').length>=30)return;
    const last=node.querySelector('tbody tr:last-child [data-band-field="minimum"]');
    node.querySelector('tbody').insertAdjacentHTML('beforeend',row(node.dataset.modifier,{minimum:Number(last?.value||0)+.5}));
   }else button.closest('tr').remove();
   root.dispatchEvent(new Event('sim:rules-changed'));
  });
  update(root);
 }
 function number(input,label){
  if(!input||input.value===''||!input.checkValidity())throw new Error('Controlla '+label+'.');
  return Number(input.value);
 }
 function collect(root){
  const result={};
  root.querySelectorAll('[data-modifier]').forEach(node=>{
   const kind=node.dataset.modifier,enabled=node.querySelector('[data-modifier-enabled]').checked;
   if(kind==='formation'){
    result[kind]={enabled,values:Object.fromEntries([...node.querySelectorAll('[data-formation-points]')].map(n=>[n.dataset.formationPoints,enabled?number(n,names[kind]):0]))};return;
   }
   const bands=enabled?[...node.querySelectorAll('[data-mod-band]')].map(tr=>Object.fromEntries([...tr.querySelectorAll('[data-band-field]')].map(n=>[n.dataset.bandField,number(n,names[kind])]))):[];
   if(enabled&&(!bands.length||bands.some((b,i)=>i&&b.minimum<=bands[i-1].minimum)))throw new Error('Le soglie di '+names[kind].toLowerCase()+' devono essere crescenti e non ripetute.');
   result[kind]=kind==='midfield'?{enabled,bands,missing_vote:number(node.querySelector('[data-midfield-missing]'),names[kind])}:{enabled,bands,target:node.querySelector('[data-modifier-target]').value,include_goalkeeper:node.querySelector('[data-include-goalkeeper]')?.checked??true};
  });
  result.captain_double_bonus=root.querySelector('#sim-captain-double').checked;
  result.fair_play=root.querySelector('#sim-fair-play').checked;
  result.fair_play_points=number(root.querySelector('#sim-fair-play-points'),'i punti Fair Play');
  if(root.querySelector('#sim-game').value==='mantra'&&result.d_factor.enabled&&result.performance.enabled)throw new Error('In Mantra D-Factor e rendimento sono alternativi.');
  return result;
 }
 function teamFields(team,key,patch,mantra,needsCaptain,knownFormation){
  const selected=patch.formation??(knownFormation?team.formation:'');
  let html='<section class="sim-team-options" data-sim-team="'+esc(key)+'"><h4>'+esc(patch.name??team.name)+'</h4>';
  if(mantra)html+='<label>Modulo Mantra<select data-team-field="formation"><option value="">Scegli il modulo</option>'+Object.keys(slots).map(f=>'<option value="'+f+'"'+(f===selected?' selected':'')+'>'+f+'</option>').join('')+'</select></label>';
  if(needsCaptain)for(const [field,label] of [['captain_key','Capitano'],['vice_captain_key','Vice capitano (facoltativo)']])html+='<label>'+label+'<select data-team-field="'+field+'"><option value="">Scegli il calciatore</option>'+team.players.map(p=>'<option value="'+esc(p.key)+'"'+(patch[field]===p.key?' selected':'')+'>'+esc(p.name)+'</option>').join('')+'</select></label>';
  return html+'</section>';
 }
 function prepareTeams(root,prepared,patches,imported){
  const mantra=root.querySelector('#sim-game').value==='mantra',captain=root.querySelector('[data-modifier="captain"] [data-modifier-enabled]').checked;
  const host=root.querySelector('#sim-special-teams');host.hidden=!(mantra||captain);
  if(host.hidden){host.replaceChildren();return true;}
  let ready=true;
  const fields=['home','away'].map(side=>{
   const team=prepared.fixture[side],key=prepared.match_index+'-'+side,patch=patches[key]||{};
   if(mantra&&!patch.formation&&imported.game_hint!=='mantra')ready=false;
   if(captain&&!patch.captain_key)ready=false;
   return teamFields(team,key,patch,mantra,captain,imported.game_hint==='mantra');
  }).join('');
  host.innerHTML='<h3>Regole delle due squadre</h3><div class="sim-vote-teams">'+fields+'</div><button type="button" class="primary" data-sim-apply-game>Applica regole e confronta</button>';
  return ready;
 }
 const tri=(field,value,label)=>'<select data-edit-field="'+field+'" aria-label="'+esc(label)+'">'+[['','Da verificare'],['yes','Sì'],['no','No']].map(([v,t])=>'<option value="'+v+'"'+((value==null?'':value?'yes':'no')===v?' selected':'')+'>'+t+'</option>').join('')+'</select>';
 function rowExtras(player,formation,mantra){
  let html='';
  if(mantra)html+='<td><input data-edit-field="mantra_roles" value="'+esc(player.mantra_roles||'')+'" placeholder="Es. Dc/B oppure W/A" aria-label="Ruoli Mantra"></td><td><select data-edit-field="mantra_slot" aria-label="Posizione Mantra"><option value="">Automatica</option>'+(slots[formation]||[]).map((slot,i)=>'<option value="'+i+'"'+(player.mantra_slot===i?' selected':'')+'>'+(i+1)+' · '+slot+'</option>').join('')+'</select></td>'+'<td><select data-edit-field="mantra_source_penalty" aria-label="Malus Mantra già incluso nel fantavoto"><option value="">Da verificare</option>'+[0,1].map(n=>'<option value="'+n+'"'+(player.mantra_source_penalty===n?' selected':'')+'>'+n+'</option>').join('')+'</select></td>';
  return html+'<td>'+tri('attack_event',player.attack_event,'Gol, assist o rigore sbagliato')+'</td><td>'+tri('has_cards',player.has_cards,'Cartellini ricevuti')+'</td>';
 }
 function teamExtras(team,patch,mantra){
  return '<label>Altri bonus/malus originali<input type="number" data-team-field="original_adjustment" min="-100" max="100" step=".01" value="'+(patch.original_adjustment??team.original_adjustment??0)+'"></label><label>Altri bonus/malus con VT90<input type="number" data-team-field="simulated_adjustment" min="-100" max="100" step=".01" value="'+(patch.simulated_adjustment??team.simulated_adjustment??0)+'"></label>'+(mantra?'<label class="sim-check"><input type="checkbox" data-team-field="mantra_lineup_confirmed"'+(patch.mantra_lineup_confirmed?' checked':'')+'>Confermo le posizioni iniziali Mantra, inclusi eventuali malus</label>':'');
 }
 window.LeagueSimulatorRules={setup,update,collect,prepareTeams,rowExtras,teamExtras,slots,names};
})();
