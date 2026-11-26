(() => {
  "use strict";
  const get = id => document.getElementById(id);
  const message = get("message"), checkout = get("checkout"), portal = get("portal");
  const refresh = get("refresh-status"), login = get("login");
  let billing = null, loading = false, redirecting = false, plans = null;
  const state = new URLSearchParams(window.location.search).get("checkout");
  const number = (value, fallback) => Number.isInteger(value) && value >= 0 ? value : fallback;
  const configured = result => (result.enabled ?? result.configured) === true;
  function say(text) { message.textContent = text; }
  function signedOut() {
    billing = null; checkout.disabled = true; portal.hidden = true; login.hidden = false;
    get("current-plan").textContent = "Accedi al tuo account per verificare il piano.";
    get("purchase-info").textContent = "Accedi per verificare la disponibilità e gestire il tuo piano.";
    get("usage").textContent = "";
    get("subscription-info").textContent = "";
    get("basic-current").hidden = true; get("premium-current").hidden = true;
  }
  async function api(path, method = "GET", body = undefined) {
    const response = await fetch(path, {method, credentials: "same-origin", headers: {"Accept": "application/json",...(body?{"Content-Type":"application/json"}:{})},...(body?{body:JSON.stringify(body)}:{})});
    let payload;
    try { payload = await response.json(); } catch (_) { throw new Error("Risposta del servizio non valida. Riprova tra poco."); }
    if (response.status === 401) {
      signedOut();
      throw new Error("Accedi per gestire il tuo piano.");
    }
    if (!response.ok) throw new Error(typeof payload.detail === "string" ? payload.detail : "Operazione non disponibile. Riprova tra poco.");
    return payload;
  }
  const money=cents=>new Intl.NumberFormat('it-IT',{style:'currency',currency:'EUR'}).format(cents/100);
  const selectedOffer=()=>plans?.offers?.find(row=>row.code===document.querySelector('input[name="billing-offer"]:checked')?.value);
  function renderOffer() {
    const offer=selectedOffer();
    if(!offer)return;
    document.querySelectorAll('[data-premium-price]').forEach(node=>node.textContent=money(offer.price_cents));
    get('premium-price-interval').textContent=offer.months===1?'/ mese':offer.months===6?'/ 6 mesi':'/ anno';
    get('billing-period-notice').textContent='Addebito anticipato di '+money(offer.price_cents)+(offer.months===1?' ogni mese.':' ogni '+offer.months+' mesi (circa '+money(offer.price_cents/offer.months)+'/mese).')+' Rinnovo automatico; puoi disdire dal portale abbonamenti.';
  }
  function renderPublicPlans(config) {
    plans={...config,offers:config.offers||[{code:'monthly',months:1,price_cents:config.price_cents,discount_percent:0}]};
    document.querySelectorAll('[data-limit]').forEach(node => { if (config.limits[node.dataset.limit] != null) node.textContent = config.limits[node.dataset.limit]; });
    document.querySelectorAll('input[name="billing-offer"]').forEach(input=>{
      const offer=plans.offers.find(row=>row.code===input.value);input.disabled=!offer;
      if(!offer)return;
      document.querySelector('[data-offer-price="'+input.value+'"]').textContent=money(offer.price_cents);
      document.querySelector('[data-offer-discount="'+input.value+'"]').textContent=offer.discount_percent?'Risparmi il '+offer.discount_percent+'% sul mensile':'Pagamento ogni mese';
    });
    renderOffer();
  }
  get('billing-offers').addEventListener('change',renderOffer);
  api('/api/plans').then(renderPublicPlans).catch(()=>{});
  function render(result) {
    const ent = result.entitlements;
    if (!ent || typeof ent.premium !== "boolean") throw new Error("Stato del piano non disponibile. Riprova tra poco.");
    billing = result;
    if (result.plans) renderPublicPlans(result.plans);
    const premium = ent.premium, enabled = configured(result), subscription = result.subscription;
    login.hidden = true;
    checkout.textContent = enabled && result.mode === "test" ? "Prova Premium (test)" : "Passa a Premium";
    checkout.hidden = premium; checkout.disabled = !enabled || premium || redirecting;
    portal.hidden = !subscription; portal.disabled = !enabled || redirecting;
    get("basic-current").hidden = premium; get("premium-current").hidden = !premium;
    get("current-plan").textContent = premium ? "Il tuo piano: Premium attivo" : "Il tuo piano: Basic";
    document.querySelectorAll("[data-limit]").forEach(node => {
      const fallback = {analysis: 3, player_form: 7, deals: 7, probable_lineups: 1,squad_create:1,squad_save:1,squad_evaluate:1,squad_advice:1};
      node.textContent = number(ent.limits?.[node.dataset.limit], fallback[node.dataset.limit]);
    });
    const usage = ent.analysis || {}, maximum = number(usage.limit, number(ent.limits?.analysis, 3));
    get("usage").textContent = premium ? "Premium attivo · Analisi senza limite giornaliero"
      : number(usage.remaining, Math.max(0, maximum - number(usage.used, 0))) + " analisi su " + maximum + " disponibili oggi · Rinnovo a mezzanotte, ora italiana.";
    get("purchase-info").textContent = !enabled
      ? "Gli abbonamenti non sono ancora disponibili. Al momento non è possibile acquistare Premium da questa pagina."
      : premium ? "Il tuo account ha già accesso alle funzionalità Premium."
      : result.mode === "test" ? "Ambiente di test: usa soltanto carte di prova Stripe. Nessun addebito reale."
      : "Prezzo, periodicità e condizioni sono mostrati nel checkout sicuro Stripe prima della conferma.";
    get("subscription-info").textContent = subscription
      ? enabled ? "Gestisci pagamenti e abbonamento nel portale sicuro Stripe." : "La gestione dell’abbonamento è temporaneamente non disponibile."
      : premium ? "Premium è abilitato sul tuo account. Non risulta un abbonamento Stripe da gestire."
      : "Non risulta un abbonamento da gestire.";
    say(state === "success" && !premium
      ? "Checkout completato. In attesa della conferma del servizio pagamenti: il piano resta Basic finché il server non conferma l’attivazione. Usa “Aggiorna stato del piano” tra qualche istante."
      : state === "cancel" ? "Checkout annullato. Il piano attuale resta quello mostrato qui."
      : !enabled ? "Puoi confrontare i piani e continuare a usare le funzionalità disponibili sul tuo account." : "");
  }
  async function loadStatus() {
    if (loading || redirecting) return;
    loading = true; refresh.disabled = true; refresh.setAttribute("aria-busy", "true");
    checkout.disabled = true; portal.disabled = true;
    try { render(await api("/api/billing/status")); }
    catch (error) {
      // A failed refresh must not leave a previous purchase state actionable.
      billing = null; checkout.disabled = true; portal.disabled = true;
      if (!login.hidden) say(error.message);
      else {
        get("purchase-info").textContent = "Disponibilità degli abbonamenti non verificata. Aggiorna lo stato per riprovare.";
        say(error.message);
      }
    } finally { loading = false; refresh.disabled = false; refresh.removeAttribute("aria-busy"); }
  }
  async function redirect(path) {
    if (loading || redirecting || !billing || !configured(billing)) return;
    if (path.endsWith("/checkout") && billing.entitlements.premium) return;
    if (path.endsWith("/portal") && !billing.subscription) return;
    redirecting = true; checkout.disabled = true; portal.disabled = true; refresh.disabled = true;
    say("Apertura del servizio sicuro Stripe…");
    try {
      const result = await api(path, "POST",path.endsWith("/checkout")?{offer_code:selectedOffer()?.code||"monthly"}:undefined), target = new URL(result.url);
      if (target.protocol !== "https:" || target.username || target.password || target.port
          || !["checkout.stripe.com", "billing.stripe.com"].includes(target.hostname))
        throw new Error("Destinazione pagamento non valida.");
      window.location.assign(target.href);
    } catch (error) {
      redirecting = false; refresh.disabled = false;
      checkout.disabled = !billing || !configured(billing) || billing.entitlements.premium;
      portal.disabled = !billing || !configured(billing) || !billing.subscription;
      say(error.message);
    }
  }
  checkout.addEventListener("click", () => redirect("/api/billing/checkout"));
  portal.addEventListener("click", () => redirect("/api/billing/portal"));
  refresh.addEventListener("click", loadStatus);
  loadStatus();
})();
