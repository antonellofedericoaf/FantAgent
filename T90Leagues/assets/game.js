/* Dedicated game shell. /app and its league frontend are left untouched. */
(() => {
 'use strict';
 const I=T90I18n,t=k=>I.t(k),e=esc;
 const competitions={
  'serie-a':{name:'Serie A',country:'countryIt',color:'#21bed0',mode:'real',locale:'it'},
  'premier-league':{name:'Premier League',country:'countryEn',color:'#b296ff',mode:'demo',locale:'en'},
  'la-liga':{name:'La Liga',country:'countryEs',color:'#f4a378',mode:'demo',locale:'es'}
 };
 const menu=[['overview','overview'],['leagues','leagues'],['rosters','rosters'],['lineup','lineup'],['calendar','calendar'],['standings','standings'],['market','market'],['settings','settings']];
 const demoOverride=new URLSearchParams(location.search).get('mode')==='demo';
 const connected=()=>active==='premier-league'&&!demoOverride;
 let active=null,view='overview',account=null,pending=false,rendering=false,latestError='';
 const landing=document.getElementById('game-landing'),workspace=document.getElementById('game-workspace'),sidebar=document.getElementById('game-sidebar'),M=ManagedLeagues;
 const coreTab={'league-calendar':'calendar','league-standings':'standings',rosters:'rosters',lineup:'lineup',calendar:'calendar',standings:'standings',market:'market',settings:'settings'};
 const real=()=>active==='serie-a';
 function status(message,error=false){
  const n=document.getElementById('game-status');n.hidden=!message;n.textContent=message;n.dataset.error=error;
 }
 function syncMenu(){
  if(connected()){
   const entries=['overview','leagues',...(M.S.data?['rosters','lineup','league-calendar','league-standings',...(M.S.data.season.settings.roster_mode==='listone'?['market']:[]),...(M.S.data.commissioner?['settings']:[])]:[]),'players','calendar','standings','quotations',...(state.user?.is_superuser?['admin-quotes']:[])];
   document.getElementById('game-menu').innerHTML=entries.map(id=>'<button type="button" data-game-nav="'+id+'"'+(id===view?' aria-current="page"':'')+'>'+e((['leagues','rosters','lineup','market','settings'].includes(id)?t(id):T90Connected.label(id==='calendar'?'ratings':id==='quotations'?'quotes':id==='admin-quotes'?'admin':id)))+'</button>').join('');return;
  }
  const data=M.S.data,isReal=real(),commissioner=isReal?data?.commissioner:true;
  const listone=isReal?data?.season.settings.roster_mode==='listone':T90Demo.model?.settings.roster_mode==='listone';
  document.getElementById('game-menu').innerHTML=menu.filter(([id])=>{
   if(id==='market')return listone;
   if(id==='settings')return commissioner;
   return true;
  }).map(([id,label])=>'<button type="button" data-game-nav="'+id+'"'+(id===view?' aria-current="page"':'')+'>'+e(t(label))+'</button>').join('');
  if(isReal)document.getElementById('game-menu').insertAdjacentHTML('beforeend',['quotations',...(state.user?.is_superuser?['admin-quotes']:[])].map(id=>'<button type="button" data-game-nav="'+id+'"'+(id===view?' aria-current="page"':'')+'>'+e(T90Connected.label(id==='quotations'?'quotes':'admin'))+'</button>').join(''));
 }
 function shell(){
  I.static();document.getElementById('game-locale').value=I.locale;
  const user=state.user;
  document.getElementById('game-account').textContent=user?.id?(user.display_name||t('account')):t('login');
  sidebar.hidden=!active;landing.hidden=!!active;
  document.documentElement.style.setProperty('--game-accent',active?competitions[active].color:'#21bed0');
  if(!active)return;
  const c=competitions[active];
  document.getElementById('game-context-country').textContent=t(c.country);
  document.getElementById('game-context-name').textContent=c.name;
  document.getElementById('game-context-mode').textContent=connected()?T90Connected.label('real'):t(c.mode==='real'?'real':'demo');
  syncMenu();
 }
 function cards(){
  document.getElementById('game-competition-cards').innerHTML=Object.entries(competitions).map(([id,c])=>
   '<article class="competition-card" style="--competition-color:'+c.color+'"><span class="country">'+e(t(c.country))+'</span><h2>'+c.name+'</h2><span class="mode-badge">'+e(id==='premier-league'&&!demoOverride?T90Connected.label('real'):t(c.mode==='real'?'real':'demo'))+'</span><p>'+e(id==='premier-league'&&!demoOverride?T90Connected.label('intro'):t(c.mode==='real'?'realDescription':'demoDescription'))+'</p><button class="button" data-game-enter="'+id+'">'+e(t(c.mode==='real'||id==='premier-league'&&!demoOverride?'enter':'demoEnter'))+'</button></article>'
  ).join('');
 }
 function url(push=true){
  const u=new URL(location.href);u.searchParams.delete('competition');u.searchParams.delete('view');u.searchParams.delete('league');u.searchParams.delete('season_id');
  if(active){u.searchParams.set('competition',active);u.searchParams.set('view',view)}
  if((real()||connected())&&M.S.data){u.searchParams.set('league',M.S.data.league.id);u.searchParams.set('season_id',M.S.data.season.id)}
  u.searchParams.set('lang',I.locale);
  history[push?'pushState':'replaceState']({},'',u.pathname+u.search);
 }
 function notice(){
  return '<div class="game-notice"><strong>'+e(competitions[active].name)+'</strong> · '+e(connected()?T90Connected.label('intro'):t(real()?'realNotice':'demoNotice'))+'</div>';
 }
 function hideCore(){
  M.root.hidden=true;M.root.classList.remove('active');
  document.querySelectorAll('dialog[open]').forEach(n=>n.close());
 }
 function authPanel(){
  workspace.hidden=false;workspace.innerHTML=notice()+'<section class="game-card game-empty"><h2>'+e(t('login'))+'</h2><p>'+e(t('authRequired'))+'</p><div class="game-actions"><button class="primary" data-game-signin>'+e(t('login'))+'</button><button data-game-retry>'+e(t('retry'))+'</button></div></section>';
 }
 async function realLeagues(){
  hideCore();
  if(!state.user?.id||state.user.plan==='guest'){authPanel();return}
  workspace.hidden=false;workspace.innerHTML=notice();
  M.root.hidden=false;M.root.classList.add('active');
  await M.run(async()=>{await M.home()});
  view='leagues';shell();I.real(M.root);url(false);
 }
 async function navigate(next,push=true){
  if(!active)return;
  const available=connected()?['overview','leagues','rosters','lineup','league-calendar','league-standings','market','settings','players','calendar','standings','quotations','admin-quotes']:[...menu.map(([id])=>id),'quotations','admin-quotes'];
  if(!available.includes(next)&&next!=='score')next='overview';
  view=next;latestError='';status('');
  const gamePage=connected()&&['leagues','rosters','lineup','league-calendar','league-standings','market','settings'].includes(next);
  if(connected()&&!gamePage||real()&&['quotations','admin-quotes'].includes(next)){
   hideCore();workspace.hidden=false;workspace.innerHTML=notice()+'<section id="game-connected"></section>';
   await T90Connected.render(next,workspace.querySelector('#game-connected'));shell();
  }else if(real()||gamePage){
   if(!state.user?.id||state.user.plan==='guest'){hideCore();authPanel();shell();url(push);return}
   if(next==='overview'){
    hideCore();workspace.hidden=false;workspace.innerHTML=notice()+'<section id="game-real-overview"></section>';
    await T90RealOverview.start(workspace.querySelector('#game-real-overview'));shell();
   }else if(next==='leagues'||!M.S.data){
    if(next!=='leagues')toast(t('chooseLeague'));
    await realLeagues();
   }else{
    workspace.hidden=false;workspace.innerHTML=notice();M.root.hidden=false;M.root.classList.add('active');
    const tab=coreTab[next]||'rosters',button=M.root.querySelector('[data-ml="tab"][data-id="'+tab+'"]');
    if(button)button.click();else toast(t('chooseLeague'));
    I.real(M.root);shell();
   }
  }else{
   hideCore();workspace.hidden=false;
   T90Demo.render(next);workspace.insertAdjacentHTML('afterbegin',notice());shell();
  }
  url(push);
 }
 async function choose(id,push=true){
  if(!Object.hasOwn(competitions,id))return;
  if(active!==id){M.S.data=null;T90Connected.reset()}
  T90Context.competition=id;T90Context.league_mode=id==='premier-league'&&!demoOverride?'real':'demo';T90Context.version++;active=id;
  hideCore();document.getElementById('game-toast').hidden=true;shell();status('');
  if(!real()&&!connected()){T90Demo.open(id);await navigate('overview',false)}
  else await navigate('overview',false);
  url(push);
 }
 function home(push=true){
  active=null;T90Context.competition=null;T90Context.version++;hideCore();
  workspace.hidden=true;workspace.replaceChildren();shell();cards();status('');url(push);
 }
 async function run(work){
  if(pending)return;
  pending=true;workspace.setAttribute('aria-busy','true');
  try{await work()}catch(error){latestError=error.message;toast(error.message)}
  finally{pending=false;workspace.removeAttribute('aria-busy')}
 }
 async function signin(){
  try{
   const provider=await fantagentAuthReady;
   if(provider.clerk){
    provider.clerk.openSignIn({forceRedirectUrl:location.href,signUpForceRedirectUrl:location.href});
   }else location.assign('/?next='+encodeURIComponent(location.pathname+location.search));
  }catch{location.assign('/?next='+encodeURIComponent(location.pathname+location.search))}
 }
 async function refreshAccount(){
  try{
   const previous=state.user?.id||null;
   account=await api('/api/account');state.user=account.user;
   if(previous!==(state.user?.id||null)){T90Context.version++;M.S.data=null;M.root.replaceChildren();if(active&&!real()&&!connected())T90Demo.open(active)}
   shell();if(active)await navigate(view,false);
  }
  catch(error){status(error.message,true)}
 }
 document.addEventListener('click',event=>{
  const enter=event.target.closest('[data-game-enter]');if(enter){run(()=>choose(enter.dataset.gameEnter));return}
  const nav=event.target.closest('[data-game-nav]');if(nav){run(()=>navigate(nav.dataset.gameNav));return}
  if(event.target.closest('[data-game-signin]'))run(signin);
  if(event.target.closest('[data-game-retry]'))run(refreshAccount);
 });
 document.getElementById('game-back').onclick=()=>home();
 document.getElementById('game-locale').onchange=event=>{
  I.set(event.target.value);try{localStorage.setItem('t90leagues.locale',I.locale)}catch{}
  shell();cards();if(active&&!real()&&!connected()){T90Demo.render(view);workspace.insertAdjacentHTML('afterbegin',notice())}
  else if(connected()){run(()=>navigate(view,false))}
  else if(active&&['quotations','admin-quotes'].includes(view)){run(()=>navigate(view,false))}
  else if(active&&view==='overview'){run(()=>navigate('overview',false))}
  else if(active){workspace.innerHTML=notice();I.real(M.root);if(!state.user?.id)authPanel()}
  url(false);
 };
 document.getElementById('game-season').onchange=event=>run(async()=>{
  const value=event.target.value;
  if(!/^20\d{2}-20\d{2}$/.test(value)||Number(value.slice(5))!==Number(value.slice(0,4))+1){event.target.value=state.season;throw Error('Stagione non valida.')}
  state.season=value;if(connected()){T90Connected.reset();await navigate(view,false)}else if(real()){M.S.data=null;T90RealOverview.reset();await navigate(view==='overview'?'overview':'leagues',false)}else{T90Demo.open(active);T90Demo.render(view);workspace.insertAdjacentHTML('afterbegin',notice())}
 });
 document.getElementById('game-account').onclick=()=>run(async()=>{
  if(!state.user?.id||state.user.plan==='guest')return signin();
  const dialog=document.getElementById('game-dialog');
  dialog.innerHTML='<div class="game-dialog-head"><h2>'+e(t('account'))+'</h2><button data-account-close>'+e(t('close'))+'</button></div><p>'+e(state.user.display_name||'')+'</p><div class="game-actions"><a class="button" href="/app">'+e(t('statisticsSite'))+'</a><button data-account-logout>'+e(t('logout'))+'</button></div>';
  dialog.querySelector('[data-account-close]').onclick=()=>dialog.close();
  dialog.querySelector('[data-account-logout]').onclick=async()=>{try{await fantagentSignOut();state.user=null;location.assign('/T90Leagues')}catch(error){toast(error.message)}};
  dialog.showModal();
 });
 let observerTimer;
 new MutationObserver(()=>{
  if((!real()&&!connected())||M.root.hidden)return;
  clearTimeout(observerTimer);observerTimer=setTimeout(()=>{
   if((!real()&&!connected())||M.root.hidden)return;
   if(M.S.data){view=connected()?Object.keys(coreTab).find(k=>coreTab[k]===M.S.tab)||'rosters':M.S.tab;}
   else view='leagues';
   I.real(M.root);if(connected()){
    const walker=document.createTreeWalker(M.root,NodeFilter.SHOW_TEXT);while(walker.nextNode()){const n=walker.currentNode;if(n.nodeValue.includes('Serie A'))n.nodeValue=n.nodeValue.replaceAll('Serie A','Premier League')}
    M.root.querySelector('#ml-create [name="game"] option[value="mantra"]')?.remove();
   }syncMenu();url(false);
  },30);
 }).observe(M.root,{childList:true,subtree:true});
 window.addEventListener('popstate',()=>run(async()=>{
  const p=new URLSearchParams(location.search),id=p.get('competition');I.set(p.get('lang')||I.locale);
  if(!Object.hasOwn(competitions,id)){home(false);return}
  await choose(id,false);await navigate(p.get('view')||'overview',false);
 }));
 window.T90Game={competitions,navigate,refresh:()=>navigate(view,false),run,signin,get active(){return active},get view(){return view}};
 (async()=>{
  let locale='it';try{locale=localStorage.getItem('t90leagues.locale')||'it'}catch{}
  const initial=new URLSearchParams(location.search);I.set(initial.get('lang')||locale);shell();cards();hideCore();
  account=await accountReady;state.user=account.user;shell();
  if(active&&!real()&&!connected()){T90Demo.open(active);await navigate(view,false)}
  if(account.error)status(t('sessionError'),true);
  try{
   const provider=await fantagentAuthReady;
   if(provider.clerk){
    let sessionId=provider.clerk.session?.id||null;
    provider.clerk.addListener(async({session})=>{
     const next=session?.id||null;if(next===sessionId)return;sessionId=next;
     T90Context.version++;state.user=null;M.S.data=null;T90RealOverview.reset();hideCore();M.root.replaceChildren();shell();
     if(!next){if(real())authPanel();else if(active){T90Demo.open(active);await navigate(view,false)}}
     else await refreshAccount();
    });
   }
  }catch{}
  const requested=initial.get('competition');
  if(Object.hasOwn(competitions,requested)){
   await choose(requested,false);
   const lid=initial.get('league'),sid=initial.get('season_id');
   if((real()||connected())&&state.user?.id&&lid&&sid){
    M.root.hidden=false;M.root.classList.add('active');
    await M.run(()=>M.open(lid,sid));
   }
   if(initial.get('view')||lid&&sid)await navigate(initial.get('view')||'overview',false);
  }
 })().catch(error=>{status(error.message,true);shell();cards()});
})();
