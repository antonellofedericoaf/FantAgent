(() => {
  const labels={managed_leagues:"Leghe amministrabili",league_simulation:'Simulazioni VT90 distinte per account',analysis:'Analisi al giorno',player_form:'Calciatori in anteprima Forma',deals:'Affari in anteprima',probable_lineups:'Partite nelle probabili formazioni',squad_create:'Creazioni rosa per account',squad_save:'Salvataggi nuove rose per account',squad_evaluate:'Valutazioni rosa per account',squad_advice:'Consigli di scambio per account'};
  accountReady.then(async account=>{
    if(account.user.role!=='admin')return;
    const host=document.querySelector('#account-settings');
    const panel=document.createElement('article');panel.className='panel';panel.id='admin-plan-settings';
    panel.innerHTML='<h2>Piani, prezzo e limiti Basic</h2><p>Il prezzo mensile e gli sconti valgono per i nuovi acquisti. I piani lunghi prevedono il pagamento anticipato del periodo. Le soglie rosa e simulatore sono prove per account; impostando 0 disabiliti la prova.</p><form id="admin-plans-form"><div class="filters"><label>Premium · euro al mese<input id="admin-premium-price" type="number" min="0.01" max="1000" step="0.01" required></label><label>Sconto semestrale · %<input id="admin-semiannual-discount" type="number" min="0" max="99" step="1" required></label><label>Sconto annuale · %<input id="admin-annual-discount" type="number" min="0" max="99" step="1" required></label></div><p id="admin-billing-preview" role="status"></p><div class="filters">'+Object.entries(labels).map(([key,label])=>`<label>${label}<input data-plan-limit="${key}" type="number" min="0" max="10000" step="1" required></label>`).join('')+'</div><button class="primary" type="submit">Salva prezzo, sconti e limiti</button><p role="status" id="admin-plans-status"></p></form>';
    host.append(panel);
    let config=await api('/api/admin/plan-settings');
    const price=panel.querySelector('#admin-premium-price'),semi=panel.querySelector('#admin-semiannual-discount'),annual=panel.querySelector('#admin-annual-discount');
    const format=cents=>new Intl.NumberFormat('it-IT',{style:'currency',currency:'EUR'}).format(cents/100);
    const preview=()=>{
      const base=Math.round(Number(price.value)*100),six=Number(semi.value),year=Number(annual.value);
      panel.querySelector('#admin-billing-preview').textContent=price.validity.valid&&semi.validity.valid&&annual.validity.valid
        ?'Anteprima: '+format(Math.floor((base*6*(100-six)+50)/100))+' ogni 6 mesi · '+format(Math.floor((base*12*(100-year)+50)/100))+' ogni anno. Gli importi definitivi sono calcolati dal server.'
        :'Inserisci prezzo e percentuali validi.';
    };
    const render=()=>{price.value=(config.price_cents/100).toFixed(2);semi.value=config.semiannual_discount_percent??30;annual.value=config.annual_discount_percent??60;panel.querySelectorAll('[data-plan-limit]').forEach(input=>input.value=config.limits[input.dataset.planLimit]);preview();};render();
    [price,semi,annual].forEach(input=>input.addEventListener('input',preview));
    panel.querySelector('form').onsubmit=async event=>{
      event.preventDefault();const button=event.submitter;button.disabled=true;
      try{config=await api('/api/admin/plan-settings',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({price_cents:Math.round(Number(price.value)*100),semiannual_discount_percent:Number(semi.value),annual_discount_percent:Number(annual.value),limits:Object.fromEntries([...panel.querySelectorAll('[data-plan-limit]')].map(input=>[input.dataset.planLimit,Number(input.value)])),revision:config.revision})});render();panel.querySelector('#admin-plans-status').textContent='Prezzo, sconti e limiti aggiornati.';}
      catch(error){panel.querySelector('#admin-plans-status').textContent=error.message;}
      finally{button.disabled=false;}
    };
  }).catch(error=>toast(error.message));
})();
