(() => {
 'use strict';
 const M=window.ManagedLeagues,{e}=M,neutral='/static/player_avatars/neutral.png?v=illustrated-v1';
 function avatar(p,cls=''){
  const source=p?.avatar?.url||p?.photo,url=typeof source==='string'&&source.startsWith('/static/player_avatars/')?source:neutral;
  return '<img class="ml-avatar '+cls+'" src="'+e(url)+'" alt="" width="68" height="68" loading="lazy">';
 }
 function slots(formation,mode){
  if(mode==='mantra')return window.LeagueSimulatorRules.slots[formation]||[];
  const counts=formation.split('-').map(Number);return ['P',...counts.flatMap((n,i)=>Array(n).fill(['D','C','A'][i]))];
 }
 function rows(formation,opponent=false){
  let index=0;const groups=[1,...formation.split('-').map(Number)].map(n=>Array.from({length:n},()=>index++));
  return opponent?groups:groups.reverse();
 }
 function pitch(formation,tile,opponent=false){
  return '<div class="ml-pitch'+(opponent?' ml-pitch-opponent':'')+'">'+rows(formation,opponent).map(group=>'<div class="ml-pitch-line">'+group.map(tile).join('')+'</div>').join('')+'</div>';
 }
 function assign(ids,players,formation,mode){
  const available=ids.map(id=>players.find(p=>p.player_id===id)).filter(Boolean),out=Array(11).fill(null),labels=slots(formation,mode),fixed=new Set();
  const byId=new Map(available.map(p=>[p.player_id,p]));
  for(const p of available)if(Number.isInteger(p.mantra_slot)&&p.mantra_slot>=0&&p.mantra_slot<11){out[p.mantra_slot]=p.player_id;fixed.add(p.mantra_slot)}
  const eligible=(p,r)=>mode==='mantra'?String(p.mantra_roles||'').toUpperCase().split(/[^A-Z]+/).some(x=>r.split('/').includes(x)):p.role===r;
  function fit(p,seen){
   const order=labels.map((_,i)=>i).sort((a,b)=>(out[a]!=null)-(out[b]!=null));
   for(const i of order){
    if(fixed.has(i)||seen.has(i)||!eligible(p,labels[i]))continue;
    seen.add(i);
    if(out[i]==null||fit(byId.get(out[i]),seen)){out[i]=p.player_id;return true}
   }
   return false;
  }
  for(const p of available)if(!out.includes(p.player_id))fit(p,new Set());
  return out;
 }
 window.ManagedLeaguePitch={avatar,slots,rows,pitch,assign};
})();
