/* Shared authentication and helpers for the game frontend only. */
'use strict';
var state={user:null,season:'2026-2027'};
var T90Context={competition:null,version:0};
function esc(value){return String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function toast(message){
 const node=document.getElementById('game-toast');node.textContent=message;node.hidden=false;
 clearTimeout(toast.timer);toast.timer=setTimeout(()=>node.hidden=true,5500);
}
function showView(id){
 document.querySelectorAll('main>.view').forEach(n=>n.classList.toggle('active',n.id===id));
}
async function api(path,options={}){
 const url=new URL(path,location.origin);
 if(url.origin!==location.origin||!url.pathname.startsWith('/api/'))throw Error('Richiesta non consentita.');
 const legacyLeague=url.pathname==='/api/leagues'||url.pathname.startsWith('/api/leagues/')&&!url.pathname.startsWith('/api/leagues/competitions/')&&!url.pathname.startsWith('/api/leagues/preview/');
 if(legacyLeague&&T90Context.competition==='premier-league'&&T90Context.league_mode==='real')url.pathname='/api/leagues/competitions/premier-league/fantasy'+url.pathname.slice('/api/leagues'.length);
 const leagueApi=url.pathname.startsWith('/api/leagues')||url.pathname.startsWith('/api/official-vt90/');
 const foreign=url.pathname.match(/^\/api\/(?:leagues\/competitions|admin\/t90-leagues)\/([^/]+)(?:\/|$)/);
 if(foreign&&foreign[1]!==T90Context.competition)throw Error('Campionato diverso da quello selezionato.');
 const preview=['/api/leagues/preview/roster-file','/api/leagues/preview/calculate'].includes(url.pathname);
 if(leagueApi&&!preview&&!foreign&&T90Context.competition!=='serie-a')throw Error('Le prove demo non modificano le leghe reali.');
 const version=T90Context.version;
 const response=await fetch(url,{credentials:'same-origin',...options});
 const body=await response.json().catch(()=>({detail:'Risposta non disponibile.'}));
 if(!response.ok){
  const detail=body.detail;const error=Error(typeof detail==='string'?detail:detail?.message||'Operazione non riuscita.');
  error.status=response.status;error.detail=detail;throw error;
 }
 if((leagueApi||foreign)&&!preview&&version!==T90Context.version)throw Error('Campionato cambiato: caricamento precedente annullato.');
 return body;
}
window.LeagueSimulatorUI={esc};
var accountReady=(async()=>{
 try{
  await window.fantagentAuthReady;
  const account=await api('/api/account');state.user=account.user;return account;
 }catch(error){return {user:null,error:error.message};}
})();
