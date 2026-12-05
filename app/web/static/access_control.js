/* Page controls mirror server policy; API checks remain authoritative. */
(() => {
  'use strict';
  const adminNodes=[...document.querySelectorAll('[data-admin-only]')], premiumNodes=[...document.querySelectorAll('[data-premium-only]')];
  let account = null, expiryTimer = null, refreshing = false;
  const guest = () => account?.access?.audience === 'guest';
  const allowed = id => account?.user?.role === 'admin' ||
    (id === 'account-settings' ? !guest() : account?.access?.allowed_pages?.includes(id));
  const date = value => new Date(value).toLocaleString('it-IT', {dateStyle:'medium', timeStyle:'short'});
  const make = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };
  function link(text, href, cls='plan-upgrade') {
    const node = make('a', text, cls); node.href = href; return node;
  }
  function notice(detail = {}) {
    const panel = make('article', null, 'panel access-notice');
    panel.append(make('p', 'CONTINUA A ESPLORARE', 'eyebrow'),
      make('h2', guest() ? 'Entra in Tattica 90' : 'Accesso alla pagina'),
      make('p', detail.message || (guest()
        ? 'Crea un account gratuito per continuare con Basic e scoprire tutte le sezioni disponibili.'
        : 'Questa pagina non è inclusa nel tuo piano attuale.')));
    const actions = make('div', null, 'access-actions');
    if (guest()) actions.append(link('Crea account gratuito', '/?signup=1'), link('Ho già un account', '/?login=1', 'plan-manage'));
    else {
      actions.append(link('Piani e prova Premium', '/premium'));
      panel.append(make('p', 'Puoi tornare a una delle pagine disponibili nel menu. Se hai già Premium, chiedi all’amministratore di verificare i permessi.'));
    }
    panel.append(actions); return panel;
  }
  function gate(detail = {}) {
    let section = document.getElementById('page-access-gate');
    if (!section) { section = make('section', null, 'view'); section.id = 'page-access-gate'; document.querySelector('main').append(section); }
    section.replaceChildren(notice(detail));
    document.querySelectorAll('.view').forEach(node => node.classList.toggle('active', node === section));
    document.querySelectorAll('.nav').forEach(node => node.classList.remove('active'));
    document.getElementById('page-title').textContent = guest() ? 'Esplora Tattica 90' : 'Accesso alla pagina';
    return false;
  }
  window.FantagentAccess = {allowed, gate, notice};
  const baseShowView = showView;
  showView = function(id) {
    if (!account) { accountReady.then(() => showView(id)).catch(() => {}); return false; }
    if (!allowed(id)) return gate();
    baseShowView(id); return true;
  };
  function navigation() {
    if (!account) return;
    const admin=account.user.role==='admin', premium=account.entitlements?.premium===true;
    adminNodes.forEach(node=>{node.toggleAttribute('data-admin-only',!admin);node.hidden=!admin;});
    premiumNodes.forEach(node=>node.toggleAttribute('data-premium-only',!premium));
    document.querySelectorAll('.sidebar .nav[data-view]').forEach(node => {
      const id = node.dataset.view, adminView = ['overview','imports','tools','tactical-roles','admin-users','admin-analytics','vt90-review','vt90-publication','football-data'].includes(id);
      if (adminView) { node.hidden = account.user.role !== 'admin'; return; }
      node.dataset.access = allowed(id) ? 'open' : 'locked';
      node.title = allowed(id) ? '' : guest() ? 'Registrati per aprire questa pagina' : 'Pagina non inclusa nel piano';
    });
    document.querySelectorAll('.sidebar details').forEach(group => {
      const nodes = [...group.querySelectorAll('.nav')];
      if (nodes.length) group.hidden = nodes.every(node => node.hidden);
    });
    document.querySelectorAll('[data-fc-tab]').forEach(node=>{node.hidden=!fcAllowed(node.dataset.fcTab);});
    document.querySelectorAll('[data-form-mode]').forEach(node=>{node.hidden=node.dataset.formMode==='serie-a'&&!allowed('player-form-season');});
    const logout = document.getElementById('logout');
    if (logout) logout.textContent = guest() ? 'Accedi / Registrati' : 'Esci';
    const workspace = document.getElementById('account-workspace');
    if(workspace)workspace.hidden=guest();
    const badge = document.getElementById('account-plan');
    if (badge && guest()) badge.textContent = 'Ospite';
  }
  async function refreshAccount() {
    if (refreshing) return;
    refreshing = true;
    try { return await api('/api/account'); }
    catch (error) {
      if ([401,403].includes(error.status)) {
        document.querySelectorAll('.view').forEach(node => node.classList.remove('active'));
        document.getElementById('player-modal')?.classList.remove('open');
        document.body.classList.remove('profile-open');
        location.assign('/?login=1');
      }
    } finally { refreshing = false; }
  }
  async function activate(button, status) {
    button.disabled = true; status.textContent = 'Attivazione della prova…';
    try {
      await api('/api/account/trial', {method:'POST'});
      await refreshAccount();
      toast('Prova Premium attivata.');
    } catch (error) { status.textContent = error.message; button.disabled = false; }
  }
  function renderAccount() {
    if (!account) return;
    navigation();
    let panel = document.getElementById('access-account-banner');
    if (!panel) {
      panel = make('article', null, 'plan-banner access-account-banner'); panel.id = 'access-account-banner';
      const header = document.querySelector('main > header'); header.after(panel);
    }
    const trial = account.entitlements?.trial;
    panel.hidden = !guest() && !trial?.active && !trial?.eligible && !trial?.claimed;
    panel.replaceChildren();
    if (guest()) {
      const quota = account.guest_profiles || {};
      const copy = make('div', null, 'plan-copy');
      copy.append(make('strong', 'Esplora la stagione senza registrarti', 'plan-title'),
        make('p', (quota.remaining ?? 0) + ' di ' + (quota.limit ?? 0) + ' profili gratuiti ancora disponibili in questo browser. Riaprire lo stesso calciatore non consuma altri accessi.'));
      panel.append(copy, link('Crea account gratuito', '/?signup=1'));
    } else if (trial?.active && account.entitlements.premium) {
      panel.append(make('div', 'Premium in prova fino al ' + date(trial.expires_at) +
        '. Alla scadenza torni Basic, salvo abbonamento attivo. Nessun addebito automatico.'),
        link('Continua con Premium', '/premium'));
    } else if (trial?.eligible) {
      const copy = make('div', null, 'plan-copy');
      copy.append(make('strong', 'Prova Premium per ' + trial.days + ' giorni', 'plan-title'),
        make('p', 'Tutte le funzioni del piano Premium, una sola volta per account. Senza carta né rinnovo automatico.'));
      const button = make('button', 'Attiva ' + trial.days + ' giorni gratis', 'plan-upgrade'); button.type = 'button';
      const status = make('span'); status.setAttribute('role', 'status');
      button.onclick = () => activate(button, status);
      panel.append(copy, button, status);
    } else if (trial?.claimed && !account.entitlements.premium) {
      panel.append(make('p', 'La prova Premium è terminata. Il tuo account ora usa i limiti Basic.'),
        link('Scegli Premium', '/premium'));
    } else panel.hidden = true;
  }
  function accept(next) {
    const previous = account;
    account = next; state.user = next.user; state.access = next.access;
    renderAccount();
    clearTimeout(expiryTimer);
    const end = Date.parse(next.entitlements?.trial?.expires_at);
    if (next.entitlements?.trial?.active && Number.isFinite(end))
      expiryTimer = setTimeout(refreshAccount, Math.min(2147483647, Math.max(500, end-Date.now()+300)));
    if (previous && (previous.user.plan !== next.user.plan || previous.access?.revision !== next.access?.revision)) {
      const modal = document.getElementById('player-modal');
      modal?.classList.remove('open'); document.body.classList.remove('profile-open');
      fcState.loaded=false;fcState.deals=[];
      const active = document.querySelector('.view.active')?.id;
      if (active && active !== 'page-access-gate') showView(active);
    }
    const active = document.querySelector('.view.active')?.id;
    if (active && active !== 'page-access-gate' && !allowed(active)) gate();
  }
  window.addEventListener('api:response', event => {
    const {url='',data} = event.detail || {};
    if (url.split('?')[0] === '/api/account') accept(data);
    else if (guest() && /\/players\/\d+(?:\/profile)?(?:\?|$)/.test(url)) refreshAccount();
  });
  window.addEventListener('access-required', event => {
    if (!document.getElementById('player-modal')?.classList.contains('open') && event.detail?.page === document.querySelector('.view.active')?.id) gate(event.detail);
  });
  accountReady.then(accept).catch(() => {});
  document.addEventListener('DOMContentLoaded', navigation);
  window.addEventListener('auth:ready', refreshAccount);
  document.addEventListener('visibilitychange', () => { if (!document.hidden && account && !guest()) refreshAccount(); });
  setInterval(() => { if (account && !guest() && !document.hidden) refreshAccount(); }, 60000);
})();
