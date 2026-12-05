(() => {
  'use strict';
  accountReady.then(async account => {
    if (account.user.role !== 'admin') return;
    const panel = document.createElement('article'); panel.className = 'panel'; panel.id = 'admin-access-settings';
    panel.innerHTML = '<p class="eyebrow">ACCESSO ALL’APP</p><h2>Pagine pubbliche, Basic e Premium</h2><p>Scegli quali pagine può aprire ciascun pubblico. Per Basic e ospiti restano le anteprime previste dalle singole funzioni. L’amministratore mantiene sempre accesso; importazioni, revisioni e gestione utenti restano riservate.</p><form><div class="table-scroll"><table class="access-matrix"><thead><tr><th>Pagina</th><th>Ospite<br><small>Senza account</small></th><th>Basic</th><th>Premium</th></tr></thead><tbody></tbody></table></div><div class="access-settings-grid"><label>Profili calciatore gratuiti per browser<input name="guest_profile_limit" type="number" min="0" max="20" step="1" required></label><label>Durata della prova Premium · giorni<input name="trial_days" type="number" min="1" max="90" step="1" required></label><label class="access-check"><input name="trial_enabled" type="checkbox">Consenti nuove prove Premium</label></div><p class="hint">Gli ospiti consultano solo la stagione in corso. Il limite conta calciatori distinti e si basa su un cookie del browser. Le analisi e le operazioni personali richiedono un account. La prova si attiva su richiesta, una volta per account, senza carta: alla scadenza torna Basic salvo un abbonamento o Premium assegnato dall’amministratore. Durata e interruttore valgono per le nuove attivazioni; le prove già avviate mantengono la scadenza.</p><div class="access-actions"><button type="submit" class="primary">Salva accessi e prova Premium</button><button type="button" class="secondary" data-reload>Ricarica impostazioni</button><a class="plan-text-link" href="/app" target="_blank" rel="noopener">Apri l’app ↗</a></div><p role="status" class="access-status"></p></form>';
    document.querySelector('#account-settings').append(panel);
    const form = panel.querySelector('form'), status = panel.querySelector('.access-status');
    let config;
    function render() {
      const body = panel.querySelector('tbody'); body.replaceChildren();
      for (const page of config.catalogue) {
        const row = document.createElement('tr'), title = document.createElement('th');
        title.scope = 'row'; title.textContent = page.label; row.append(title);
        for (const audience of ['guest','basic','premium']) {
          const cell = document.createElement('td'), input = document.createElement('input');
          input.type = 'checkbox'; input.dataset.page = page.key; input.dataset.audience = audience;
          input.checked = !page.admin_only && config.pages[page.key][audience];
          input.disabled = page.admin_only || audience === 'guest' && !page.guest_available;
          if(page.admin_only){delete input.dataset.page;title.textContent=page.label+' · solo Admin';}
          input.setAttribute('aria-label', page.label + ' · ' + ({guest:'Ospite',basic:'Basic',premium:'Premium'})[audience]);
          if (input.disabled) input.title = page.admin_only ? 'Riservata agli amministratori' : 'Questa funzione richiede un account';
          cell.append(input); row.append(cell);
        }
        body.append(row);
      }
      for (const key of ['guest_profile_limit','trial_days']) form.elements[key].value = config[key];
      form.elements.trial_enabled.checked = config.trial_enabled;
    }
    async function load() { config = await api('/api/admin/access-settings'); render(); }
    panel.querySelector('[data-reload]').onclick = () => load().then(() => status.textContent='Impostazioni aggiornate.').catch(error => status.textContent=error.message);
    form.onsubmit = async event => {
      event.preventDefault();
      const button = event.submitter; button.disabled = true;
      try {
        const pages = Object.fromEntries(config.catalogue.filter(page=>!page.admin_only).map(page => [page.key,{}]));
        panel.querySelectorAll('input[data-page]').forEach(input => pages[input.dataset.page][input.dataset.audience] = input.checked);
        config = await api('/api/admin/access-settings', {method:'PUT', headers:{'Content-Type':'application/json'},
          body:JSON.stringify({revision:config.revision,pages,guest_profile_limit:Number(form.elements.guest_profile_limit.value),
            trial_days:Number(form.elements.trial_days.value),trial_enabled:form.elements.trial_enabled.checked})});
        render(); status.textContent = 'Accessi e prova Premium salvati. I nuovi permessi sono già attivi sulle API.';
        await api('/api/account');
      } catch (error) { status.textContent = error.message; }
      finally { button.disabled = false; }
    };
    await load();
  }).catch(error => toast(error.message));
})();
