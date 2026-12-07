/* Synthetic, browser-local leagues. Real league APIs are never used here. */
(() => {
 'use strict';
 const e=esc,t=k=>T90I18n.t(k),host=()=>document.getElementById('game-workspace');
 const limits={P:3,D:8,C:8,A:6},formations=['3-4-3','3-5-2','4-3-3','4-4-2','4-5-1','5-3-2','5-4-1'];
 let model=null,key='',competition='',selected=null,dragged=null,scoreMode='pitch',query='',marketRole='P',dialogKind=null,selectedPair=null;
 const defaults=()=>({roster_mode:'listone',game_mode:'classic',goal:3,assist:1,yellow:-.5,red:-1,own_goal:-2,penalty_saved:3,penalty_missed:-3,goal_conceded:-1,clean_sheet:0,clean_sheet_minutes:60,first_goal:66,goal_interval:4,home_advantage:0,max_substitutions:3,weekly_change_limit:25,allowed_formations:formations,modifiers:{}});
 const byId=id=>model.players.find(p=>p.player_id===Number(id));
 const mine=()=>model.teams.find(x=>x.assigned)||model.teams[0];
 function samplePlayers(kind,teamIndex,count=25,start=1){
  const surnames=kind==='la-liga'?['Vega','Rojas','Soto','Gil','Torres','Ruiz','Molina','Castro','Cano','Vidal','Soler','Ramos','Blanco','Santos','Romero','Calvo','Vargas','Iglesias','Cruz','Medina','Lozano','Navarro','Sierra','Ortega','Alonso']:
   ['Walker','Parker','Bennett','Reed','Hayes','Turner','Brooks','Mason','Taylor','Clarke','Wright','Carter','Bailey','Morris','Hughes','Reynolds','Wells','Palmer','Foster','Ellis','Morgan','Harris','Powell','Ross','Gray'];
  return Array.from({length:count},(_,i)=>{
   const role=i%25<3?'P':i%25<11?'D':i%25<19?'C':'A',inputs=Object.fromEntries(['gol_totali','assist_totali','ammonizioni','espulsioni_totali','autogol','rigori_sbagliati','rigori_parati','gol_subiti'].map(k=>[k,0]));
   if(i%25===20)inputs.gol_totali=1;if(i%25===15)inputs.assist_totali=1;if(i%8===0)inputs.ammonizioni=1;
   return {player_id:start+i,name:String.fromCharCode(65+(teamIndex*5+i)%26)+'. '+surnames[i%25],role,
    mantra_roles:role==='P'?'Por':role==='D'?'Dc;Dd;Ds;E':role==='C'?'M;C;T;W;E':'A;Pc;W',
    price:10+i%22,purchase_price:1,vt90:i%25===19?null:Math.round((6+(i*3%15)/10)*10)/10,minutes:i%25===19?0:90,inputs};
  });
 }
 function autoLineup(roster,formation='3-4-3'){
  const picked=ManagedLeaguePitch.assign(roster.map(p=>p.player_id),roster,formation,'classic');
  return {formation,starters:picked,bench:roster.filter(p=>!picked.includes(p.player_id)).map(p=>p.player_id),captain_id:null,vice_captain_id:null,revision:0};
 }
 function seed(kind,name,budget=1000,mode='listone'){
  const names=kind==='la-liga'?['Atlético Sol','Deportivo Barrio','Club del Mar','Real Sierra']:['Northside FC','Sunday United','East End FC','River Town'];
  const players=[],teams=names.map((teamName,i)=>{
   const roster=samplePlayers(kind,i,25,i*100+1);players.push(...roster);
   return {id:'demo-'+i,team_name:teamName,assigned:i===0,roster:roster.map(p=>p.player_id),credits:budget-25,lineup:autoLineup(roster),prices:Object.fromEntries(roster.map(p=>[p.player_id,p.purchase_price])),changes:0};
  });
  const result={version:2,competition:kind,name:name||(kind==='la-liga'?'Liga de amigos':'Sunday League'),settings:{...defaults(),roster_mode:mode},budget,players,teams,calendar:[],scores:null,roundResults:{}};
  const pool=samplePlayers(kind,7,50,10001);pool.forEach((p,i)=>{p.name=(kind==='la-liga'?'N. ':'R. ')+p.name.slice(3)+' '+(i+1);p.purchase_price=p.price});result.players.push(...pool);
  return result;
 }
 function currentKey(kind){return 't90leagues.demo.v2.'+(state.user?.id||'guest')+'.'+kind+'.'+state.season}
 function open(kind){
  competition=kind;key=currentKey(kind);selected=null;query='';marketRole='P';scoreMode='pitch';selectedPair=null;
  try{const saved=JSON.parse(localStorage.getItem(key));model=saved?.version===2&&saved.competition===kind&&Array.isArray(saved.teams)&&saved.teams.length>=2?saved:null}catch{model=null}
  if(!model){model=seed(kind);save(false)}
 }
 function save(notify=true){
  try{localStorage.setItem(key,JSON.stringify(model))}catch{toast('Memoria locale non disponibile: la prova resta aperta fino al ricaricamento.')}
  if(notify)toast(t('saved'));
 }
 function button(label,action,id='',primary=false){return '<button type="button" class="'+(primary?'primary':'')+'" data-demo-action="'+action+'" data-id="'+e(id)+'">'+e(label)+'</button>'}
 function head(title,actions=''){return '<div class="game-page-head"><div><p class="eyebrow">'+e(model.name)+'</p><h2>'+e(t(title))+'</h2><p>'+e(T90Game.competitions[competition].name)+' · '+e(state.season)+'</p></div><div class="game-actions">'+actions+'</div></div>'}
 function defaultPair(){
  if(!model.calendar.length)generateCalendar();
  return model.calendar[0].find(pair=>pair.includes(mine().id))||model.calendar[0][0];
 }
 function pairKey(pair){return pair.join('/')}
 function overview(){
  selectedPair=defaultPair();model.scores=model.roundResults[pairKey(selectedPair)]||null;
  const team=model.teams.find(p=>p.id===selectedPair[0]),other=model.teams.find(p=>p.id===selectedPair[1]),s=model.scores?.results;
  return head('overview',button(t('lineup'),'view','lineup',true))+
   '<div class="game-card"><div class="game-card-head"><h3>'+e(t('lastMatch'))+'</h3><span class="mode-badge">'+e(t('sampleVotes'))+'</span></div><div class="game-duel"><div><span class="team-initial">'+e(team.team_name.slice(0,2).toUpperCase())+'</span>'+e(team.team_name)+'</div><strong class="game-score">'+(s?num(s.home.points)+' – '+num(s.away.points):'— : —')+'</strong><div><span class="team-initial">'+e(other.team_name.slice(0,2).toUpperCase())+'</span>'+e(other.team_name)+'</div></div><div class="game-meta"><span>'+e(t('position'))+': 3 / '+model.teams.length+'</span><span>25 '+e(t('rosterCount'))+'</span><span>'+num(team.credits)+' '+e(t('credits'))+'</span></div><div class="game-actions">'+button(t('calculate'),'calculate','',true)+button(t('openScore'),'view','score')+'</div><p class="small">'+e(t('calculationHint'))+'</p></div><div class="game-grid" style="margin-top:20px"><div class="game-card"><h3>'+e(t('standings'))+'</h3>'+standingsTable()+'</div><div class="game-card"><h3>'+e(t('pool'))+'</h3>'+playersTable(team.roster.slice(0,5))+'</div></div>';
 }
 function num(v){return v==null?'—':Number(v).toLocaleString(T90I18n.locale,{maximumFractionDigits:2})}
 function playersTable(ids){return '<div class="game-scroll"><table><thead><tr><th>'+e(t('player'))+'</th><th>'+e(t('role'))+'</th><th>VT90</th></tr></thead><tbody>'+ids.map(id=>{const p=byId(id);return '<tr><td>'+e(p.name)+'</td><td>'+p.role+'</td><td>'+num(p.vt90)+'</td></tr>'}).join('')+'</tbody></table></div>'}
 function standingsTable(){
  const ordered=[...model.teams];if(ordered.length>2)[ordered[0],ordered[2]]=[ordered[2],ordered[0]];
  const points=new Map(ordered.map((team,i)=>[team.id,Math.max(0,28-i*2)]));
  for(const [key,match] of Object.entries(model.roundResults)){
   const [h,a]=key.split('/'),x=match.results.home.goals,y=match.results.away.goals;
   points.set(h,(points.get(h)||0)+(x>y?3:x===y?1:0));
   points.set(a,(points.get(a)||0)+(y>x?3:x===y?1:0));
  }
  ordered.sort((a,b)=>points.get(b.id)-points.get(a.id));
  return '<table><thead><tr><th>#</th><th>'+e(t('team'))+'</th><th>'+e(t('points'))+'</th></tr></thead><tbody>'+ordered.map((p,i)=>'<tr><td>'+(i+1)+'</td><td>'+e(p.team_name)+'</td><td>'+points.get(p.id)+'</td></tr>').join('')+'</tbody></table>';
 }
 function leagues(){
  return head('leagues',button(t('reset'),'reset'))+'<div class="game-grid"><div class="game-card"><h3>'+e(model.name)+'</h3><p>'+model.teams.length+' '+e(t('teams'))+' · '+e(t(model.settings.roster_mode==='listone'?'listone':'exclusive'))+'</p>'+button(t('open'),'view','overview',true)+'</div><form id="demo-create" class="game-card"><h3>'+e(t('newDemo'))+'</h3><div class="game-fields"><label>'+e(t('name'))+'<input name="name" required maxlength="100" value="'+e(t('demoName'))+'"></label><label>'+e(t('budget'))+'<input name="budget" type="number" min="25" max="1000000" value="1000" required></label><label>'+e(t('mode'))+'<select name="mode"><option value="listone">'+e(t('listone'))+'</option><option value="exclusive">'+e(t('exclusive'))+'</option></select></label></div><button class="primary">'+e(t('create'))+'</button></form></div>';
 }
 function rosters(){
  return head('rosters')+'<section class="game-card" style="margin-bottom:20px"><h3>'+e(t('importRosters'))+'</h3><p>'+e(t('importHint'))+'</p><input type="file" id="demo-roster-file" accept=".xlsx,.csv"><div class="game-actions">'+button(t('readFile'),'import')+'</div></section><div class="game-grid">'+model.teams.map(team=>'<article class="game-card"><div class="game-card-head"><h3>'+e(team.team_name)+'</h3><span class="mode-badge">'+e(t(team.assigned?'yourTeam':'unassigned'))+'</span></div><p>'+num(team.credits)+' '+e(t('credits'))+'</p>'+button(t(team.assigned?'unassign':'assign'),team.assigned?'unassign':'assign',team.id)+'<details style="margin-top:18px"><summary>'+e(t('rosters'))+' · 25</summary>'+playersTable(team.roster)+'</details></article>').join('')+'</div>';
 }
 function pitch(lineup,interactive=false,scored=null,roster=null){
  const tiles=(index)=>{const id=lineup.starters[index],p=byId(id)||roster?.find(x=>x.player_id===id),label=ManagedLeaguePitch.slots(lineup.formation,'classic')[index];
   const content=p?'<span class="ml-avatar">'+e(p.name.split(' ').map(s=>s[0]).join('').slice(0,2))+'</span><strong>'+e(p.name)+'</strong><small>'+p.role+(scored?' · '+num(scored.find(x=>x.player_id===id)?.fantasy_vote):'')+'</small>':'<span class="ml-avatar">+</span><span>'+e(t('empty'))+'</span><small>'+e(label)+'</small>';
   return '<div class="ml-slot"><button type="button"'+(interactive?' data-demo-action="slot" data-id="'+index+'" data-kind="starters" draggable="'+!!p+'" data-demo-drag="'+(id||'')+'" data-demo-drop="starters" data-index="'+index+'"':' disabled')+'>'+content+'</button></div>'};
  return '<div class="demo-pitch">'+ManagedLeaguePitch.pitch(lineup.formation,tiles)+'</div>';
 }
 function lineups(){
  const team=mine(),lineup=team.lineup;
  return head('lineup',button(t('saveLineup'),'save-lineup','',true))+'<div class="game-grid"><div class="game-card"><div class="game-card-head"><h3>'+e(team.team_name)+'</h3><label>'+e(t('formation'))+' <select id="demo-formation">'+formations.map(f=>'<option'+(f===lineup.formation?' selected':'')+'>'+f+'</option>').join('')+'</select></label></div>'+pitch(lineup,true)+'<h3 style="margin-top:20px">'+e(t('bench'))+'</h3><div class="demo-bench">'+lineup.bench.map((id,i)=>{const p=byId(id);return '<button type="button" data-demo-action="slot" data-kind="bench" data-id="'+i+'" data-demo-drop="bench" data-index="'+i+'" draggable="'+!!p+'" data-demo-drag="'+(id||'')+'"><span>'+(i+1)+'. '+e(p?.name||t('empty'))+'<small>'+e(p?.role||'—')+'</small></span></button>'}).join('')+'</div></div><div class="game-card"><div class="game-card-head"><h3>'+e(t('pool'))+'</h3>'+button(t('recommend'),'recommend')+'</div><label>'+e(t('search'))+'<input id="demo-search" value="'+e(query)+'" type="search"></label><div class="demo-pool" style="margin-top:18px">'+team.roster.map(id=>{const p=byId(id),used=lineup.starters.concat(lineup.bench).includes(id);return '<div class="demo-player" data-search="'+e(p.name.toLowerCase())+'"><span>'+e(p.name)+'<small class="role"> '+p.role+' · VT90 '+num(p.vt90)+'</small></span><button type="button" data-demo-action="choose-player" data-id="'+id+'"'+(used?' disabled':'')+'>'+e(t(used?'used':'select'))+'</button></div>'}).join('')+'</div></div></div>';
 }
 function generateCalendar(){
  const ring=model.teams.map(p=>p.id);if(ring.length%2)ring.push(null);
  const rounds=[];for(let r=0;r<ring.length-1;r++){const matches=[];for(let i=0;i<ring.length/2;i++){const a=ring[i],b=ring[ring.length-1-i];if(a&&b)matches.push([a,b])}rounds.push(matches);ring.splice(1,0,ring.pop())}
  model.calendar=rounds;save(false);
 }
 function calendar(){
  if(!model.calendar.length)generateCalendar();
  return head('calendar',button(t('generateCalendar'),'calendar'))+model.calendar.map((matches,index)=>'<section class="game-card" style="margin-bottom:18px"><div class="game-card-head"><h3>'+e(t('round'))+' '+(14+index)+'</h3><span class="mode-badge">'+e(t('demo'))+'</span></div><table><thead><tr><th>'+e(t('team'))+'</th><th>'+e(t('team'))+'</th><th></th></tr></thead><tbody>'+matches.map(pair=>'<tr><td>'+e(model.teams.find(p=>p.id===pair[0]).team_name)+'</td><td>'+e(model.teams.find(p=>p.id===pair[1]).team_name)+'</td><td>'+button(t('openScore'),'open-score',pairKey(pair))+'</td></tr>').join('')+'</tbody></table></section>').join('');
 }
 function standings(){return head('standings')+'<div class="game-card">'+standingsTable()+'</div>'}
 function market(){
  if(model.settings.roster_mode!=='listone')return head('market')+'<div class="game-card">'+e(t('marketExclusive'))+'</div>';
  const team=mine(),pool=model.players.filter(p=>!team.roster.includes(p.player_id));
  return head('market')+'<div class="game-notice">'+e(t('marketHint'))+'</div><div class="game-meta" style="margin-bottom:20px"><span>'+e(t('balance'))+': '+num(team.credits)+'</span><span>'+e(t('usedChanges'))+': '+team.changes+' / '+model.settings.weekly_change_limit+'</span></div><div class="game-grid"><div class="game-card"><h3>'+e(t('outgoing'))+'</h3><div class="demo-pool">'+team.roster.map(id=>{const p=byId(id);return '<label class="demo-player"><span>'+e(p.name)+' <small>'+p.role+' · '+num(team.prices[p.player_id]??p.purchase_price)+' cr.</small></span><input type="radio" name="demo-outgoing" value="'+id+'"></label>'}).join('')+'</div></div><div class="game-card"><div class="game-card-head"><h3>'+e(t('incoming'))+'</h3><select id="demo-market-role">'+Object.keys(limits).map(r=>'<option'+(r===marketRole?' selected':'')+'>'+r+'</option>').join('')+'</select></div><div class="demo-pool">'+pool.filter(p=>p.role===marketRole).map(p=>'<div class="demo-player"><span>'+e(p.name)+' <small>'+p.role+' · '+num(p.price)+' cr.</small></span>'+button(t('replace'),'replace',p.player_id)+'</div>').join('')+'</div></div></div>';
 }
 function settings(){
  const fields=[['goal','goal'],['assist','assist'],['yellow','yellow'],['red','red'],['clean_sheet','clean'],['max_substitutions','maxSubs'],['first_goal','goalThreshold'],['goal_interval','interval'],['weekly_change_limit','weeklyLimit']];
  return head('settings',button(t('reset'),'reset'))+'<form id="demo-settings" class="game-card"><div class="game-fields"><label>'+e(t('name'))+'<input name="name" value="'+e(model.name)+'" maxlength="100" required></label><label>'+e(t('budget'))+'<input name="budget" type="number" min="25" max="1000000" value="'+model.budget+'" required></label><label>'+e(t('mode'))+'<select name="mode">'+['listone','exclusive'].map(r=>'<option value="'+r+'"'+(model.settings.roster_mode===r?' selected':'')+'>'+e(t(r))+'</option>').join('')+'</select></label>'+fields.map(([k,label])=>'<label>'+e(t(label))+'<input name="'+k+'" type="number" step="'+(['max_substitutions','weekly_change_limit'].includes(k)?'1':'.1')+'" min="'+(['yellow','red'].includes(k)?'-10':'0')+'" max="'+(k==='weekly_change_limit'?250:k==='first_goal'?100:k==='max_substitutions'?11:20)+'" value="'+model.settings[k]+'" required></label>').join('')+'</div><button class="primary">'+e(t('save'))+'</button></form>';
 }
 function score(){
  selectedPair=selectedPair||defaultPair();model.scores=model.roundResults[pairKey(selectedPair)]||null;
  const data=model.scores?.results;
  return head('lastMatch',button(t('calculate'),'calculate','',true))+'<div class="game-actions" style="margin-bottom:20px">'+button(t('list'),'score-mode','list')+button(t('pitch'),'score-mode','pitch')+'</div>'+
   (data?'<div class="game-grid">'+['home','away'].map(side=>{const info=data[side],team=model.teams.find(x=>x.id===selectedPair[side==='home'?0:1]);return '<section class="game-card"><div class="game-card-head"><h3>'+e(team.team_name)+'</h3><strong class="game-score">'+num(info.points)+'</strong></div>'+(scoreMode==='pitch'?pitch({formation:info.formation,starters:ManagedLeaguePitch.assign(info.players.map(p=>p.player_id),info.players,info.formation,'classic')},false,info.players,info.players):'<h3>'+e(t('starter'))+'</h3>'+scoreRows(info.lineup_review.filter(p=>!p.bench)))+'<h3 style="margin-top:18px">'+e(t('bench'))+'</h3>'+scoreRows(info.lineup_review.filter(p=>p.bench))+(info.substitutions?.length?'<p style="margin-top:15px">'+e(t('substitutions'))+': '+info.substitutions.length+'</p>':'')+'</section>'}).join('')+'</div>':'<div class="game-card">'+e(t('calculateFirst'))+'</div>');
 }
 function scoreRows(players){return '<table><thead><tr><th>'+e(t('player'))+'</th><th>'+e(t('role'))+'</th><th>VT90</th><th>'+e(t('fv'))+'</th></tr></thead><tbody>'+players.map(p=>'<tr><td>'+e(p.name)+'</td><td>'+e(p.role)+'</td><td>'+num(p.vote)+'</td><td>'+num(p.fantasy_vote)+'</td></tr>').join('')+'</tbody></table>'}
 function render(view){
  const pages={overview,leagues,rosters,lineup:lineups,calendar,standings,market,settings,score};
  host().innerHTML=(pages[view]||overview)();bindForms(view);
 }
 function validLineup(team){
  const l=team.lineup,ids=l.starters.concat(l.bench),roles=ManagedLeaguePitch.slots(l.formation,'classic');
  if(ids.length!==25||ids.some(id=>!id)||new Set(ids).size!==25||l.starters.some((id,i)=>byId(id)?.role!==roles[i]))throw Error(t('validLineup'));
 }
 async function calculate(){
  if(!state.user?.id||state.user.plan==='guest')throw Error(t('signInForCalculation'));
  selectedPair=selectedPair||defaultPair();const pair=[...selectedPair];
  const current=model,kind=competition,team=model.teams.find(p=>p.id===pair[0]),other=model.teams.find(p=>p.id===pair[1]);
  validLineup(team);validLineup(other);
  const payloadTeam=team=>({lineup:team.lineup,players:team.roster.map(id=>{const p=byId(id);return {player_id:p.player_id,name:p.name,role:p.role,mantra_roles:p.mantra_roles,vt90:p.vt90,minutes:p.minutes,inputs:p.inputs}})});
  const rules={...model.settings};delete rules.modifiers;
  const response=await api('/api/leagues/preview/calculate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({home:payloadTeam(team),away:payloadTeam(other),settings:rules})});
  if(competition!==kind||model!==current)return;
  model.roundResults[pairKey(pair)]=response;model.scores=response;save(false);T90Game.navigate('score');
 }
 function place(id,kind,index){
  const team=mine(),l=team.lineup,p=byId(id);if(!team.roster.includes(id))throw Error(t('validLineup'));
  const needed=kind==='starters'?ManagedLeaguePitch.slots(l.formation,'classic')[index]:null;
  if(needed&&p.role!==needed)throw Error(t('sameRole'));
  const sourceKind=l.starters.includes(id)?'starters':l.bench.includes(id)?'bench':null;
  const sourceIndex=sourceKind?l[sourceKind].indexOf(id):-1,old=l[kind][index];
  if(sourceKind===kind&&sourceIndex===index)return;
  if(sourceKind==='starters'&&old&&byId(old).role!==ManagedLeaguePitch.slots(l.formation,'classic')[sourceIndex])throw Error(t('sameRole'));
  if(sourceKind)l[sourceKind][sourceIndex]=old||null;
  l[kind][index]=id;model.scores=null;model.roundResults={};selected=null;save(false);T90Game.refresh();
 }
 function chooseSlot(kind,index){
  if(selected){place(selected,kind,index);return}
  const l=mine().lineup,current=l[kind][index],used=new Set(l.starters.concat(l.bench).filter(Boolean));
  const needed=kind==='starters'?ManagedLeaguePitch.slots(l.formation,'classic')[index]:null;
  const dialog=document.getElementById('game-dialog');dialogKind={kind,index};
  dialog.innerHTML='<div class="game-dialog-head"><h3>'+e(t('select'))+(needed?' · '+needed:'')+'</h3><button data-demo-dialog="close">'+e(t('close'))+'</button></div><div class="demo-pool">'+mine().roster.map(byId).filter(p=>!needed||p.role===needed).map(p=>'<button data-demo-dialog="pick" data-id="'+p.player_id+'"'+(used.has(p.player_id)&&p.player_id!==current?' disabled':'')+'>'+e(p.name)+' · '+p.role+(used.has(p.player_id)?' · '+e(t('used')):'')+'</button>').join('')+'</div>'+(current?'<div class="game-actions"><button data-demo-dialog="remove">'+e(t('remove'))+'</button></div>':'');
  dialog.querySelectorAll('[data-demo-dialog]').forEach(b=>b.onclick=()=>{
   if(b.dataset.demoDialog==='close'){dialog.close();return}
   if(b.dataset.demoDialog==='remove'){l[kind][index]=null;model.scores=null;model.roundResults={};save(false);T90Game.refresh()}
   else place(Number(b.dataset.id),kind,index);
   dialog.close();
  });dialog.showModal();
 }
 async function importRosters(){
  if(!state.user?.id||state.user.plan==='guest')throw Error(t('authRequired'));
  const file=document.getElementById('demo-roster-file').files[0];if(!file)throw Error(t('readFile'));
  const target=model,kind=competition;
  const doc=await api('/api/leagues/preview/roster-file?filename='+encodeURIComponent(file.name),{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:file});
  if(target!==model||kind!==competition)return;
  const players=[],teams=doc.teams.map((team,i)=>{
   const defaults=samplePlayers(competition,i,25,1+i*100);
   const roster=team.players.map((p,j)=>({...defaults[j],name:p.name,role:p.role,purchase_price:p.price}));
   const spent=roster.reduce((s,p)=>s+p.purchase_price,0);if(spent>model.budget)throw Error(t('badBudget'));
   players.push(...roster);return {id:'demo-'+i,team_name:team.name,assigned:i===0,roster:roster.map(p=>p.player_id),credits:model.budget-spent,lineup:autoLineup(roster),prices:Object.fromEntries(roster.map(p=>[p.player_id,p.purchase_price])),changes:0};
  });
  if(teams.length<2)throw Error(t('teams')+': min 2');
  model.teams=teams;model.players=players.concat(samplePlayers(competition,7,50,10001));model.calendar=[];model.scores=null;model.roundResults={};save();T90Game.refresh();
 }
 function bindForms(view){
  const create=document.getElementById('demo-create');if(create)create.onsubmit=event=>{event.preventDefault();T90Game.run(async()=>{const f=new FormData(create);model=seed(competition,String(f.get('name')).trim().slice(0,100),Number(f.get('budget')),f.get('mode'));save();T90Game.navigate('overview')})};
  const form=document.getElementById('demo-settings');if(form)form.onsubmit=event=>{event.preventDefault();T90Game.run(async()=>{const f=new FormData(form),budget=Number(f.get('budget')),spent=Math.max(...model.teams.map(team=>team.roster.reduce((s,id)=>s+(team.prices[id]??byId(id).purchase_price),0)));if(budget<spent)throw Error(t('badBudget'));model.name=String(f.get('name')).trim();model.teams.forEach(team=>team.credits+=budget-model.budget);model.budget=budget;model.settings.roster_mode=f.get('mode');for(const k of ['goal','assist','yellow','red','clean_sheet','max_substitutions','first_goal','goal_interval','weekly_change_limit'])model.settings[k]=Number(f.get(k));model.scores=null;model.roundResults={};save();T90Game.refresh()})};
  const formation=document.getElementById('demo-formation');if(formation)formation.onchange=()=>{
   const l=mine().lineup;l.formation=formation.value;l.starters=ManagedLeaguePitch.assign(l.starters.filter(Boolean),mine().roster.map(byId),l.formation,'classic');l.bench=l.bench.map(id=>l.starters.includes(id)?null:id);save(false);T90Game.refresh();
  };
  const search=document.getElementById('demo-search');if(search)search.oninput=()=>{query=search.value.toLowerCase();host().querySelectorAll('[data-search]').forEach(n=>n.hidden=!n.dataset.search.includes(query))};
  const role=document.getElementById('demo-market-role');if(role)role.onchange=()=>{marketRole=role.value;T90Game.refresh()};
 }
 async function action(b){
  const id=b.dataset.id;
  switch(b.dataset.demoAction){
   case 'view':T90Game.navigate(id);break;
   case 'reset':if(confirm(t('resetConfirm'))){model=seed(competition);save(false);T90Game.navigate('overview')}break;
   case 'assign':model.teams.forEach(team=>team.assigned=team.id===id);save();T90Game.refresh();break;
   case 'unassign':model.teams.find(p=>p.id===id).assigned=false;save();T90Game.refresh();break;
   case 'calendar':generateCalendar();T90Game.refresh();break;
   case 'calculate':await calculate();break;
   case 'open-score':selectedPair=id.split('/');T90Game.navigate('score');break;
   case 'score-mode':scoreMode=id;T90Game.refresh();break;
   case 'slot':chooseSlot(b.dataset.kind,Number(id));break;
   case 'choose-player':selected=Number(id);toast(t('select'));break;
   case 'save-lineup':validLineup(mine());save();break;
   case 'recommend':mine().lineup=autoLineup(mine().roster.map(byId),mine().lineup.formation);model.scores=null;model.roundResults={};save(false);T90Game.refresh();break;
   case 'import':await importRosters();break;
   case 'replace':{
    const outgoing=document.querySelector('[name="demo-outgoing"]:checked');if(!outgoing)throw Error(t('outgoing'));
    const team=mine(),old=byId(Number(outgoing.value)),next=byId(Number(id));if(old.role!==next.role)throw Error(t('sameRole'));
    if(team.changes>=model.settings.weekly_change_limit)throw Error(t('changesExhausted'));
    const refund=team.prices[old.player_id]??old.purchase_price;
    if(team.credits+refund<next.price)throw Error(t('badBudget'));
    if(team.roster.includes(next.player_id))throw Error(t('used'));
    team.roster=team.roster.map(x=>x===old.player_id?next.player_id:x);
    for(const k of ['starters','bench'])team.lineup[k]=team.lineup[k].map(x=>x===old.player_id?next.player_id:x);
    team.credits+=refund-next.price;delete team.prices[old.player_id];team.prices[next.player_id]=next.price;team.changes++;model.scores=null;model.roundResults={};save();T90Game.refresh();break;
   }
  }
 }
 document.getElementById('game-workspace').addEventListener('click',event=>{const b=event.target.closest('[data-demo-action]');if(b)T90Game.run(()=>action(b))});
 document.getElementById('game-workspace').addEventListener('dragstart',event=>{
  const n=event.target.closest('[data-demo-drag]');if(!n||!n.dataset.demoDrag)return;
  dragged={competition,id:Number(n.dataset.demoDrag)};event.dataTransfer.setData('application/x-t90-demo-player',JSON.stringify(dragged));event.dataTransfer.effectAllowed='move';
 });
 document.getElementById('game-workspace').addEventListener('dragover',event=>{if(event.target.closest('[data-demo-drop]'))event.preventDefault()});
 document.getElementById('game-workspace').addEventListener('drop',event=>{
  const n=event.target.closest('[data-demo-drop]');if(!n)return;event.preventDefault();
  T90Game.run(async()=>{let data;try{data=JSON.parse(event.dataTransfer.getData('application/x-t90-demo-player'))}catch{return}if(data.competition!==competition)return;place(Number(data.id),n.dataset.demoDrop,Number(n.dataset.index))});
 });
 window.T90Demo={open,render,get model(){return model},get competition(){return competition}};
})();
