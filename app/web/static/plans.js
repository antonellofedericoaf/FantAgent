/* Plan presentation only; access and preview identities are enforced by the API. */
(() => {
  "use strict";
  let visitor = false;
  let entitlement = null, latestUsage = null, accountActive = false, administrator = false;
  const previews = new Map();
  const defaults = {analysis: 3, player_form: 7, deals: 7, probable_lineups: 1};
  const features = {
    player_form: {host: "#player-form-table", title: "Forma · anteprima Basic", unit: "calciatori", benefit: "Con Premium consulti tutti i calciatori e tutte le modalità Forma.", detail: "I calciatori inclusi nell’anteprima restano gli stessi tra le modalità. Filtri e ordinamento non sbloccano altri profili."},
    deals: {host: "#fc-deals-table", title: "Affari e Plusvalenze · anteprima Basic", unit: "affari", benefit: "Con Premium consulti tutti gli Affari e le Plusvalenze.", detail: "Filtri e ordinamento si applicano agli affari inclusi nell’anteprima Basic."},
    probable_lineups: {host: "#lineups-content", title: "Probabili formazioni · anteprima Basic", unit: "partita", benefit: "Con Premium consulti tutte le partite disponibili.", detail: "Basic include una partita con le sue formazioni. I filtri non sbloccano altre partite."}
  };
  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  };
  // Preserve focused links when unrelated responses leave their content unchanged.
  function replace(node, ...children) {
    if (node.childNodes.length === children.length && children.every((child, i) => child.isEqualNode(node.childNodes[i]))) return;
    node.replaceChildren(...children);
  }
  const count = (value, fallback) => Number.isInteger(value) && value >= 0 ? value : fallback;
  const limit = feature => count(entitlement?.limits?.[feature], defaults[feature]);
  function link(text, className = "plan-upgrade") {
    const node = el("a", className, text); node.href = "/premium"; return node;
  }
  function usageLabel() {
    if (entitlement?.premium) return "Premium attivo · Analisi senza limite giornaliero";
    const usage = entitlement?.analysis || {};
    const maximum = count(usage.limit, limit("analysis"));
    const remaining = count(usage.remaining, Math.max(0, maximum - count(usage.used, 0)));
    return remaining + " di " + maximum + " analisi disponibili oggi";
  }
  function slot(id, anchor, after = false) {
    let node = document.getElementById(id);
    if (!node && anchor) {
      node = el("div"); node.id = id;
      if (after) anchor.after(node); else anchor.append(node);
    }
    return node;
  }
  function renderPreview(feature) {
    const config = features[feature], host = document.querySelector(config.host);
    // Siblings survive view renders and stay outside horizontal table scrolling.
    const node = slot("plan-preview-" + feature, host?.closest(".table-scroll") || host, true);
    if (!node) return;
    node.hidden = !accountActive || !entitlement || entitlement.premium;
    if (node.hidden) { replace(node); return; }
    node.className = "plan-preview";
    const metadata = previews.get(feature), maximum = count(metadata?.limit, limit(feature));
    const copy = el("div", "plan-copy");
    copy.append(el("strong", "plan-title", config.title));
    const visible = count(metadata?.visible, null), total = count(metadata?.total, null);
    const unit = feature === "probable_lineups" ? (total === 1 ? "partita disponibile" : "partite disponibili") : config.unit;
    const summary = visible !== null && total !== null
      ? visible + " di " + total + " " + unit + " nell’anteprima. Limite Basic: " + maximum + "."
      : "Basic include fino a " + maximum + " " + config.unit + ".";
    copy.append(el("p", "", summary), el("p", "", config.detail));
    if (total === 0) copy.append(el("p", "", "Nessun dato disponibile con i filtri attuali. Premium amplia l’accesso ai risultati disponibili; non aggiunge dati mancanti."));
    else copy.append(el("p", "", config.benefit));
    if (metadata?.locked === true) copy.append(el("span", "plan-lock", "Altri risultati richiedono Premium"));
    replace(node, copy, link("Scopri Premium →"));
  }
  function render() {
    if (!accountActive || !entitlement) return;
    if(visitor){const badge=document.getElementById("account-plan");if(badge)badge.textContent="Ospite";document.querySelectorAll('[id^="plan-"]').forEach(node=>node.hidden=true);return;}
    if(administrator){const badge=document.getElementById("account-plan");if(badge)badge.textContent="Admin";document.querySelectorAll('[id^="plan-"]').forEach(node=>node.hidden=true);return;}
    document.querySelectorAll('[id^="plan-"]').forEach(node => { node.hidden = false; });
    const premium = entitlement.premium === true, badge = document.getElementById("account-plan");
    if (badge) { badge.textContent = premium ? (entitlement.trial?.active ? "Premium in prova" : "Premium") : "Basic"; badge.classList.add("plan-badge"); badge.dataset.plan = premium ? "premium" : "basic"; }
    const header = slot("plan-header-action", document.querySelector(".header-actions"));
    const side = slot("plan-sidebar-card", document.querySelector(".sidebar"));
    const banner = slot("plan-banner", document.querySelector("main > header"), true);
    if (header) {
      const action = link(premium ? (entitlement.trial?.active ? "Continua con Premium" : "Gestisci abbonamento") : "Passa a Premium", premium ? "plan-manage" : "plan-upgrade");
      if (premium) action.href = "/premium#subscription";
      replace(header, action);
    }
    if (side) {
      side.className = "plan-sidebar-card";
      const children = [el("span", "plan-kicker", "IL TUO PIANO"), el("strong", "plan-title", premium ? "Premium attivo" : "Basic · entra in partita"), el("p", "", usageLabel())];
      if (!premium) children.push(el("p", "", limit("player_form") + " calciatori Forma · " + limit("deals") + " affari · " + limit("probable_lineups") + " partita nelle Probabili"));
      const action = link(premium ? (entitlement.trial?.active ? "Continua con Premium" : "Gestisci abbonamento") : "Scopri Premium →", premium ? "plan-manage" : "plan-upgrade");
      if (premium) action.href = "/premium#subscription";
      children.push(action); replace(side, ...children);
    }
    if (banner) {
      banner.className = "plan-banner"; banner.hidden = premium;
      const copy = el("div", "plan-copy");
      copy.append(el("strong", "plan-title", "Stai esplorando Tattica 90 con Basic"), el("p", "", usageLabel() + " · " + limit("player_form") + " calciatori Forma · " + limit("deals") + " affari · " + limit("probable_lineups") + " partita nelle Probabili."));
      replace(banner, copy, link("Sblocca Premium →"));
    }
    const usage = slot("plan-analysis-usage", document.querySelector("#analysis .analysis-controls"), true);
    if (usage) {
      usage.className = "plan-analysis-usage"; usage.setAttribute("role", "status");
      const children = [el("strong", "", usageLabel())];
      if (!premium) children.push(el("span", "", "Il limite si rinnova a mezzanotte, ora italiana (Europe/Rome)."), link("Analisi senza limite con Premium →", "plan-text-link"));
      replace(usage, ...children);
    }
    Object.keys(features).forEach(renderPreview);
    if (premium) document.getElementById("plan-paywall")?.remove();
  }
  function acceptAccount(account, initial = false) {
    accountActive = !!account?.user && account.user.status !== "suspended";
    administrator = account?.user?.role === "admin";
    visitor = account?.user?.role === "guest";
    entitlement = accountActive ? account.entitlements || null : null;
    if (initial && entitlement && latestUsage) entitlement = {...entitlement, analysis: latestUsage};
    if (!accountActive || !entitlement) {
      const badge = document.getElementById("account-plan");
      if (badge) badge.textContent = "Piano non disponibile";
      document.querySelectorAll('[id^="plan-"]').forEach(node => { node.hidden = true; });
      return;
    }
    render();
  }
  window.addEventListener("api:response", event => {
    const {url = "", data} = event.detail || {};
    if (!data || typeof data !== "object") return;
    let path;
    try { path = new URL(url, window.location.origin).pathname; } catch (_) { return; }
    if (path === "/api/account") { acceptAccount(data); return; }
    if (data.entitlement_usage) {
      latestUsage = data.entitlement_usage;
      if (entitlement) entitlement = {...entitlement, analysis: latestUsage};
    }
    const preview = data.entitlement;
    if (preview && features[preview.feature]) previews.set(preview.feature, preview);
    if (data.entitlement_usage || preview) render();
  });
  window.addEventListener("premium-required", event => {
    if (!accountActive || !entitlement || entitlement.premium) return;
    const payload = event.detail || {}, feature = payload.feature;
    if (feature === "analysis") {
      latestUsage = {remaining: 0, used: limit("analysis"), limit: limit("analysis")};
      entitlement = {...entitlement, analysis: latestUsage};
    }
    render();
    const host = document.querySelector(".view.active") || document.querySelector("main");
    let notice = document.getElementById("plan-paywall");
    if (!notice) { notice = el("div", "plan-preview plan-paywall"); notice.id = "plan-paywall"; notice.setAttribute("role", "status"); }
    const copy = el("div", "plan-copy");
    copy.append(el("strong", "plan-title", feature === "analysis" ? "Hai usato le analisi Basic di oggi" : "Questa funzione richiede Premium"));
    copy.append(el("p", "", feature === "analysis" ? "Puoi generare nuove analisi da mezzanotte, ora italiana, oppure passare a Premium per continuare senza limite giornaliero." : typeof payload.message === "string" ? payload.message : "Scopri il piano Premium per accedere a questa funzione."));
    replace(notice, copy, link("Scopri Premium →"));
    host?.append(notice);
  });
  if (typeof accountReady !== "undefined") accountReady.then(account => acceptAccount(account, true)).catch(() => {});
})();
