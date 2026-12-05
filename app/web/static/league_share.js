(() => {
 'use strict';
 const token=location.pathname.split('/').filter(Boolean).at(-1),host=document.getElementById('shared-result');
 fetch('/api/public/simulations/'+encodeURIComponent(token)).then(async response=>{
  const data=await response.json();
  if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'Condivisione non disponibile.');
  host.removeAttribute('role');host.innerHTML=window.LeagueSimulatorUI.report(data);
  const link=document.getElementById('shared-download');link.href='/api/public/simulations/'+encodeURIComponent(token)+'/card.png';link.hidden=false;
 }).catch(error=>host.textContent=error.message);
})();
