(() => {
  const tabs = document.querySelector(".fc-tabs");
  const forecastPanel = document.querySelector('[data-fc-panel="forecast"]');
  if (!tabs || !forecastPanel) return;

  const roleLabel = value => ({p: "Portieri", d: "Difensori", c: "Centrocampisti", a: "Attaccanti"}[value] || value);
  const roleShort = value => ({p: "P", d: "D", c: "C", a: "A"}[value] || value);
  const limits = {p: 3, d: 8, c: 8, a: 6};
  const squadState = {players: [], selected: new Set(), season: null, saved: [], activeSavedId: null};

  const builderTab = document.createElement("button");
  builderTab.className = "tab";
  builderTab.dataset.fcTab = "squad-builder";
  builderTab.textContent = "Crea rosa";
  tabs.appendChild(builderTab);

  const reviewTab = document.createElement("button");
  reviewTab.className = "tab";
  reviewTab.dataset.fcTab = "squad-review";
  reviewTab.textContent = "Valuta rosa";
  tabs.appendChild(reviewTab);

  const builder = document.createElement("section");
  builder.className = "fc-tab-panel";
  builder.dataset.fcPanel = "squad-builder";
  builder.innerHTML = `
    <article class="panel">
      <p class="eyebrow">OTTIMIZZATORE · QA CLASSIC</p>
      <h2>Crea la miglior rosa possibile</h2>
      <p class="hint">Il modello combina forma, titolarità, bonus, voti e fantamedia. La rosa contiene sempre 3 portieri, 8 difensori, 8 centrocampisti e 6 attaccanti.</p>
      <div class="fc-squad-command">
        <label>Milioni disponibili<input id="fc-squad-budget" type="number" min="25" step="1" value="500"></label>
        <button class="primary" id="fc-build-squad">Crea rosa</button>
      </div>
      <div class="fc-budget-grid">
        <label>Portieri %<input class="fc-budget-share" data-role="p" type="number" min="1" max="97" step="0.5" value="8"></label>
        <label>Difensori %<input class="fc-budget-share" data-role="d" type="number" min="1" max="97" step="0.5" value="17"></label>
        <label>Centrocampisti %<input class="fc-budget-share" data-role="c" type="number" min="1" max="97" step="0.5" value="35"></label>
        <label>Attaccanti %<input class="fc-budget-share" data-role="a" type="number" min="1" max="97" step="0.5" value="40"></label>
      </div>
      <div id="fc-budget-preview" class="fc-budget-preview"></div>
    </article>
    <div id="fc-squad-result"></div>`;
  forecastPanel.after(builder);

  const review = document.createElement("section");
  review.className = "fc-tab-panel";
  review.dataset.fcPanel = "squad-review";
  review.innerHTML = `
    <article class="panel">
      <p class="eyebrow">ANALISI DELLA TUA ROSA</p>
      <h2>Seleziona i tuoi 25 calciatori</h2>
      <p class="hint">Il confronto usa sempre l’ultima QA Classic importata. Salva una rosa per lega e aggiornala durante la stagione mantenendo invariato il budget iniziale.</p>
      <div class="fc-saved-grid">
        <label>Rosa salvata<select id="fc-saved-squad"><option value="">Nuova rosa</option></select></label>
        <label>Nome lega<input id="fc-league-name" placeholder="Es. Lega amici"></label>
        <label>Nome squadra<input id="fc-team-name" placeholder="Es. Atletico Antonello"></label>
        <label>Budget iniziale<input id="fc-review-budget" type="number" min="25" step="1" placeholder="Crediti lega"></label>
      </div>
      <div class="fc-saved-actions">
        <button class="primary" id="fc-save-squad">Salva nuova rosa</button>
        <button class="secondary" id="fc-update-squad" disabled>Salva i cambi</button>
        <button class="secondary" id="fc-delete-squad" disabled>Elimina rosa</button>
        <span id="fc-saved-status" class="hint"></span>
      </div>
      <div class="fc-target-box">
        <h3>Calciatori che vuoi acquistare</h3>
        <p class="hint">Scegli uno o due obiettivi: ogni proposta conterrà da 2 a 4 cambi e userà il budget di mercato attuale.</p>
        <div class="fc-target-grid">
          <label>Primo obiettivo<select id="fc-target-player-1"><option value="">Seleziona…</option></select></label>
          <label>Secondo obiettivo (facoltativo)<select id="fc-target-player-2"><option value="">Nessuno</option></select></label>
          <button class="secondary" id="fc-target-suggestions">Trova le combinazioni</button>
        </div>
      </div>
      <div class="filters">
        <label>Cerca<input id="fc-review-search" placeholder="Nome calciatore"></label>
        <label>Ruolo<select id="fc-review-role"><option value="">Tutti</option><option value="p">Portieri</option><option value="d">Difensori</option><option value="c">Centrocampisti</option><option value="a">Attaccanti</option></select></label>
        <button class="primary" id="fc-evaluate-squad">Valuta rosa</button>
        <button class="secondary" id="fc-clear-squad">Azzera</button>
      </div>
      <div id="fc-review-counts" class="fc-review-counts"></div>
    </article>
    <article class="panel table-scroll"><div id="fc-review-players" class="analysis-empty">Apri il tab per caricare i calciatori.</div></article>
    <div id="fc-review-result"></div>`;
  builder.after(review);

  const style = document.createElement("style");
  style.textContent = `
    .fc-saved-grid{display:grid;grid-template-columns:repeat(4,minmax(150px,1fr));gap:10px;margin:14px 0}.fc-saved-actions{display:flex;align-items:center;gap:9px;flex-wrap:wrap;margin-bottom:14px}.fc-target-box{margin:16px 0;padding:14px;border:1px solid var(--line);border-radius:10px;background:#fafcfb}.fc-target-box h3{margin:0}.fc-target-grid{display:grid;grid-template-columns:1fr 1fr auto;gap:10px;align-items:end}.fc-change-pack{padding:14px;margin:10px 0;border:1px solid var(--line);border-radius:10px}.fc-change-pack header{display:flex;justify-content:space-between;gap:10px;margin-bottom:8px}.fc-change-pack-grid{display:grid;grid-template-columns:1fr auto 1fr;gap:12px}.fc-change-pack ul{margin:0;padding-left:18px}.fc-squad-command{display:flex;align-items:end;gap:12px;max-width:520px}.fc-squad-command label{flex:1}.fc-budget-grid{display:grid;grid-template-columns:repeat(4,minmax(120px,1fr));gap:10px;margin-top:16px}.fc-budget-preview{display:flex;gap:9px;flex-wrap:wrap;margin-top:10px}.fc-budget-preview span{padding:8px 11px;border:1px solid var(--line);border-radius:8px;background:#f8faf8;font-size:12px}.fc-budget-preview .invalid{color:#a6372e;border-color:#d9a6a1}
    .fc-squad-kpis,.fc-review-counts{display:flex;gap:9px;flex-wrap:wrap;margin:14px 0}.fc-squad-kpis span,.fc-review-counts span{display:flex;flex-direction:column;min-width:115px;padding:10px 12px;border:1px solid var(--line);border-radius:9px;background:#f8faf8;color:var(--muted);font-size:10px}.fc-squad-kpis strong,.fc-review-counts strong{font-size:18px;color:var(--ink)}
    .fc-role-block{margin-top:14px}.fc-role-block h3{display:flex;justify-content:space-between}.fc-score-good{color:#176b45}.fc-score-mid{color:#94600c}.fc-score-low{color:#a6372e}.fc-review-check{width:18px;height:18px}.fc-suggestion{display:grid;grid-template-columns:1fr auto 1fr;gap:12px;align-items:center;padding:11px 0;border-bottom:1px solid var(--line)}.fc-suggestion>span{text-align:center;color:var(--green);font-weight:850}.fc-opinion{padding:14px;border-left:4px solid var(--green);background:#eef6f1;font-weight:750}
    @media(max-width:700px){.fc-saved-grid{grid-template-columns:1fr}.fc-target-grid{grid-template-columns:1fr}.fc-change-pack-grid{grid-template-columns:1fr}.fc-squad-command{display:grid}.fc-suggestion{grid-template-columns:1fr}.fc-suggestion>span{text-align:left}}
  `;
  document.head.appendChild(style);

  function scoreClass(value) {
    return value >= 65 ? "fc-score-good" : value >= 45 ? "fc-score-mid" : "fc-score-low";
  }

  function shortSeason(value) {
    const parts = String(value || "").split("-");
    return parts.length === 2 ? `${parts[0].slice(-2)}/${parts[1].slice(-2)}` : value;
  }

  function seasonAtOffset(value, offset) {
    const start = Number(String(value || "").split("-")[0]);
    return Number.isFinite(start) ? `${start - offset}-${start - offset + 1}` : "Storico";
  }

  function historyValue(row, field, offset = 0) {
    const history = (row.season_history || [])[offset];
    const value = history && history[field];
    return value === null || value === undefined ? "-" : value;
  }

  function playerColumns(selectable = false) {
    const columns = [];
    if (selectable) columns.push(["", "external_player_id", (value, row) => `<input class="fc-review-check" type="checkbox" data-id="${value}" ${squadState.selected.has(Number(value)) ? "checked" : ""}>`]);
    return columns.concat([
      ["Calciatore", "player_name"], ["Squadra", "team_code"],
      ["Slot", "squad_slot", value => value === "starter" ? "Titolare" : value === "reserve" ? "Riserva" : "-"],
      ["R", "classic_role", roleShort], ["QA", "classic_current", value => `<strong>${value}</strong>`],
      ["Score", "quality_score", value => `<strong class="${scoreClass(value)}">${value}</strong>`],
      ["Storico", "previous_season_score", value => value || "-"],
      ["Forma", "components", value => `${value.form}%`],
      ["Titolarità", "components", value => `${value.starter}%`],
      ["Bonus", "components", value => `${value.bonuses}%`],
      [`Voto ${shortSeason(state.season)}`, "components", value => value.average_rating ?? "-"],
      [`Gol ${shortSeason(state.season)}`, "components", value => value.goals],
      [`Assist ${shortSeason(state.season)}`, "components", value => value.assists],
      [`Voto ${shortSeason(seasonAtOffset(state.season, 1))}`, "season_history", (value, row) => historyValue(row, "average_rating", 0)],
      [`Gol ${shortSeason(seasonAtOffset(state.season, 1))}`, "season_history", (value, row) => historyValue(row, "goals", 0)],
      [`Assist ${shortSeason(seasonAtOffset(state.season, 1))}`, "season_history", (value, row) => historyValue(row, "assists", 0)],
      [`Voto ${shortSeason(seasonAtOffset(state.season, 2))}`, "season_history", (value, row) => historyValue(row, "average_rating", 1)],
      [`Gol ${shortSeason(seasonAtOffset(state.season, 2))}`, "season_history", (value, row) => historyValue(row, "goals", 1)],
      [`Assist ${shortSeason(seasonAtOffset(state.season, 2))}`, "season_history", (value, row) => historyValue(row, "assists", 1)],
    ]);
  }

  function squadMarkup(result, includeOpinion = true) {
    const blocks = Object.entries(result.by_role || {}).map(([role, players]) => `
      <article class="panel fc-role-block"><h3>${roleLabel(role)} <span>${players.length}/${limits[role]}</span></h3>
      <div class="table-scroll">${table(players, playerColumns())}</div></article>`).join("");
    return `<article class="panel">
      ${includeOpinion ? `<p class="fc-opinion">${esc(result.opinion || "")}</p>` : ""}
      <div class="fc-squad-kpis">
        <span><strong>${result.cost}</strong>Milioni spesi</span><span><strong>${result.remaining_budget}</strong>Residui</span>
        <span><strong>${result.average_quality}</strong>Qualità media</span><span><strong>${(result.players || []).length}</strong>Calciatori</span>
      </div><p class="hint">Modello ${esc(result.model_version || "-")}. Score orientativo, non garanzia di rendimento futuro.</p>
    </article>${blocks}`;
  }

  async function loadPool() {
    if (squadState.season === state.season && squadState.players.length) return;
    const result = await api(`/api/fantacalcio/squad/players?season=${encodeURIComponent(state.season)}`);
    squadState.players = result.rows || [];
    squadState.season = state.season;
    squadState.selected.clear();
    await loadSavedSquads();
    renderTargetOptions();
    renderReviewPlayers();
  }

  async function loadSavedSquads(selectId = null) {
    const result = await api("/api/fantacalcio/squad/saved");
    squadState.saved = result.rows || [];
    const select = $("#fc-saved-squad");
    select.innerHTML = '<option value="">Nuova rosa</option>' + squadState.saved.map(row =>
      `<option value="${row.id}">${esc(row.league_name)} · ${esc(row.team_name)} · ${esc(row.season)} (${row.player_count}/25)</option>`
    ).join("");
    if (selectId) select.value = String(selectId);
  }

  async function selectSavedSquad() {
    const id = Number($("#fc-saved-squad").value) || null;
    squadState.activeSavedId = id;
    $("#fc-update-squad").disabled = !id;
    $("#fc-delete-squad").disabled = !id;
    $("#fc-save-squad").disabled = !!id;
    if (!id) {
      $("#fc-league-name").value = ""; $("#fc-team-name").value = "";
      $("#fc-review-budget").value = ""; $("#fc-saved-status").textContent = "";
      squadState.selected.clear(); renderTargetOptions(); renderReviewPlayers(); return;
    }
    const row = await api(`/api/fantacalcio/squad/saved/${id}`);
    $("#fc-league-name").value = row.league_name;
    $("#fc-team-name").value = row.team_name;
    $("#fc-review-budget").value = row.initial_budget;
    squadState.selected = new Set(row.external_player_ids || []);
    $("#fc-saved-status").textContent = `Valore rosa ${row.current_cost} · crediti liberi ${row.cash_credits} · budget mercato ${row.market_budget}`;
    renderTargetOptions(); renderReviewPlayers(); $("#fc-review-result").innerHTML = "";
  }

  function savedPayload() {
    return {league_name: $("#fc-league-name").value.trim(), team_name: $("#fc-team-name").value.trim(),
      season: state.season, initial_budget: Number($("#fc-review-budget").value),
      external_player_ids: [...squadState.selected]};
  }

  async function saveSquad() {
    try {
      const row = await api("/api/fantacalcio/squad/saved", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(savedPayload())});
      squadState.activeSavedId = row.id; await loadSavedSquads(row.id); await selectSavedSquad(); toast("Rosa salvata");
    } catch (error) { toast(error.message); }
  }

  async function updateSavedSquad() {
    if (!squadState.activeSavedId) return;
    const payload = savedPayload();
    try {
      await api(`/api/fantacalcio/squad/saved/${squadState.activeSavedId}`, {method:"PUT", headers:{"Content-Type":"application/json"}, body:JSON.stringify({league_name:payload.league_name, team_name:payload.team_name, external_player_ids:payload.external_player_ids})});
      await loadSavedSquads(squadState.activeSavedId); await selectSavedSquad(); toast("Cambi salvati: budget iniziale rispettato");
    } catch (error) { toast(error.message); }
  }

  async function deleteSavedSquad() {
    if (!squadState.activeSavedId || !confirm("Eliminare questa rosa salvata e il suo storico cambi?")) return;
    try {
      await api(`/api/fantacalcio/squad/saved/${squadState.activeSavedId}`, {method:"DELETE"});
      squadState.activeSavedId=null; await loadSavedSquads(); await selectSavedSquad(); toast("Rosa eliminata");
    } catch (error) { toast(error.message); }
  }

  function renderTargetOptions() {
    const owned = squadState.selected;
    const rows = squadState.players
      .filter(row => !owned.has(row.external_player_id))
      .sort((a, b) => a.player_name.localeCompare(b.player_name));
    const options = rows.map(row =>
      `<option value="${row.external_player_id}">${esc(row.player_name)} · ${row.classic_role.toUpperCase()} · ${esc(row.team_code || "-")} · QA ${row.classic_current}</option>`
    ).join("");
    $("#fc-target-player-1").innerHTML = '<option value="">Seleziona…</option>' + options;
    $("#fc-target-player-2").innerHTML = '<option value="">Nessuno</option>' + options;
  }

  function changePackagesMarkup(proposals) {
    return (proposals || []).map(item => `
      <div class="fc-change-pack">
        <header><strong>Proposta da ${item.changes} cambi · ${item.score_gain >= 0 ? "+" : ""}${item.score_gain} qualità</strong><span>Costo finale ${item.final_cost}</span></header>
        <div class="fc-change-pack-grid">
          <div><strong>Fuori</strong><ul>${item.out.map(row => `<li>${esc(row.player_name)} (${row.classic_role.toUpperCase()}) · QA ${row.classic_current}</li>`).join("")}</ul></div>
          <span>→</span>
          <div><strong>Dentro</strong><ul>${item.in.map(row => `<li>${esc(row.player_name)} (${row.classic_role.toUpperCase()}) · QA ${row.classic_current}</li>`).join("")}</ul></div>
        </div>
      </div>`).join("");
  }

  async function targetSuggestions() {
    if (!squadState.activeSavedId) {
      toast("Seleziona prima una rosa salvata.");
      return;
    }
    const targets = [
      Number($("#fc-target-player-1").value),
      Number($("#fc-target-player-2").value),
    ].filter(Boolean);
    if (!targets.length || new Set(targets).size !== targets.length) {
      toast("Seleziona uno o due calciatori diversi.");
      return;
    }
    const target = $("#fc-review-result");
    target.innerHTML = '<article class="panel analysis-empty">Ricerca delle combinazioni in corso…</article>';
    try {
      const result = await api(
        `/api/fantacalcio/squad/saved/${squadState.activeSavedId}/target-suggestions`,
        {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({external_player_ids:targets})}
      );
      const packages = changePackagesMarkup(result.proposals);
      const names = result.targets.map(row => esc(row.player_name)).join(" + ");
      const changeRange = targets.length === 1 ? "1–4" : "2–4";
      target.innerHTML = `<article class="panel"><p class="fc-opinion">Obiettivo: ${names}. Budget di mercato ${result.budget}, valore rosa attuale ${result.current_cost}.</p><h2>Proposte alternative da ${changeRange} cambi</h2>${packages || '<div class="analysis-empty">Non ho trovato una combinazione sostenibile entro il budget attuale.</div>'}</article>`;
    } catch (error) {
      target.innerHTML = `<article class="panel analysis-empty">${esc(error.message)}</article>`;
    }
  }

  function budgetShares() {
    return Object.fromEntries([...document.querySelectorAll(".fc-budget-share")].map(input => [input.dataset.role, Number(input.value)]));
  }

  function bankRound(value) {
    const floor = Math.floor(value), fraction = value - floor;
    if (Math.abs(fraction - 0.5) < 1e-9) return floor % 2 === 0 ? floor : floor + 1;
    return Math.round(value);
  }

  function previewAllocations(budget, shares) {
    const values = Object.fromEntries(Object.entries(shares).map(([role, share]) => [role, bankRound(budget * share / 100)]));
    let difference = budget - Object.values(values).reduce((sum, value) => sum + value, 0);
    while (difference < 0) {
      const role = Object.keys(values).sort((a, b) => values[b] - values[a])[0];
      values[role] -= 1; difference += 1;
    }
    const order = ["a", "c", "d", "p"];
    for (let index = 0; index < difference; index += 1) values[order[index % order.length]] += 1;
    return values;
  }

  function updateBudgetPreview() {
    const budget = Number($("#fc-squad-budget").value) || 0;
    const shares = budgetShares();
    const total = Object.values(shares).reduce((sum, value) => sum + value, 0);
    const allocations = previewAllocations(budget, shares);
    const labels = {p: "Portieri", d: "Difensori", c: "Centrocampisti", a: "Attaccanti"};
    $("#fc-budget-preview").innerHTML = Object.entries(shares).map(([role]) =>
      `<span><strong>${labels[role]}:</strong> ${allocations[role]} crediti</span>`
    ).join("") + `<span class="${Math.abs(total - 100) > 0.01 ? "invalid" : ""}"><strong>Totale:</strong> ${total}%</span>`;
  }
  async function buildSquad() {
    const budget = Number($("#fc-squad-budget").value);
    const target = $("#fc-squad-result");
    if (!Number.isInteger(budget) || budget <= 0) { toast("Inserisci un budget valido"); return; }
    const shareTotal = Object.values(budgetShares()).reduce((sum, value) => sum + value, 0);
    if (Math.abs(shareTotal - 100) > 0.01) { toast(`Le percentuali devono totalizzare 100%: ora ${shareTotal}%`); return; }
    target.innerHTML = '<article class="panel analysis-empty">Ottimizzazione in corso…</article>';
    try {
      const result = await api("/api/fantacalcio/squad/optimize", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({season: state.season, budget, budget_shares: budgetShares()}),
      });
      target.innerHTML = squadMarkup(result, true);
    } catch (error) { target.innerHTML = `<article class="panel analysis-empty">${esc(error.message)}</article>`; }
  }

  function selectedCounts() {
    const selected = squadState.players.filter(row => squadState.selected.has(row.external_player_id));
    return Object.fromEntries(Object.keys(limits).map(role => [role, selected.filter(row => row.classic_role === role).length]));
  }

  function renderReviewCounts() {
    const counts = selectedCounts();
    const selected = squadState.players.filter(row => squadState.selected.has(row.external_player_id));
    const cost = selected.reduce((sum, row) => sum + row.classic_current, 0);
    $("#fc-review-counts").innerHTML = Object.keys(limits).map(role => `<span><strong>${counts[role]}/${limits[role]}</strong>${roleLabel(role)}</span>`).join("") + `<span><strong>${selected.length}/25</strong>Totale</span><span><strong>${cost}</strong>QA totale</span>`;
  }

  function renderReviewPlayers() {
    if (!squadState.players.length) return;
    const search = $("#fc-review-search").value.trim().toLowerCase();
    const role = $("#fc-review-role").value;
    const rows = squadState.players.filter(row =>
      (!search || row.player_name.toLowerCase().includes(search)) && (!role || row.classic_role === role)
    ).sort((a, b) => (squadState.selected.has(b.external_player_id) - squadState.selected.has(a.external_player_id)) || b.quality_score - a.quality_score);
    $("#fc-review-players").innerHTML = table(rows, playerColumns(true));
    document.querySelectorAll(".fc-review-check").forEach(input => input.onchange = () => {
      const id = Number(input.dataset.id);
      const player = squadState.players.find(row => row.external_player_id === id);
      const counts = selectedCounts();
      if (input.checked && player && counts[player.classic_role] >= limits[player.classic_role]) {
        input.checked = false; toast(`Hai già selezionato ${limits[player.classic_role]} ${roleLabel(player.classic_role).toLowerCase()}`); return;
      }
      if (input.checked) squadState.selected.add(id); else squadState.selected.delete(id);
      renderReviewCounts();
    });
    renderReviewCounts();
  }

  async function evaluateSquad() {
    const target = $("#fc-review-result");
    const rawBudget = $("#fc-review-budget").value;
    const budget = rawBudget === "" ? null : Number(rawBudget);
    if (!squadState.selected.size) { toast("Seleziona almeno un calciatore"); return; }
    target.innerHTML = '<article class="panel analysis-empty">Valutazione in corso…</article>';
    try {
      const result = squadState.activeSavedId
        ? await api(`/api/fantacalcio/squad/saved/${squadState.activeSavedId}/evaluate`, {method: "POST"})
        : await api("/api/fantacalcio/squad/evaluate", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({season:state.season, external_player_ids:[...squadState.selected], budget})});
      const suggestions = (result.suggestions || []).map(item => `<div class="fc-suggestion"><div><strong>Fuori: ${esc(item.out.player_name)}</strong><small> · ${item.out.team_code} · QA ${item.out.classic_current} · score ${item.out.quality_score}</small></div><span>→ +${item.quality_gain} qualità · ${item.cost_change >= 0 ? "+" : ""}${item.cost_change} QA</span><div><strong>Dentro: ${esc(item.in.player_name)}</strong><small> · ${item.in.team_code} · QA ${item.in.classic_current} · score ${item.in.quality_score}</small></div></div>`).join("");
      const packages = changePackagesMarkup(result.multi_change_suggestions);
      target.innerHTML = squadMarkup(result, true) + `<article class="panel"><h2>Proposte alternative da 2–4 cambi</h2>${packages || '<div class="analysis-empty">Nessuna combinazione migliorativa entro budget.</div>'}</article>`;
    } catch (error) { target.innerHTML = `<article class="panel analysis-empty">${esc(error.message)}</article>`; }
  }

  [builderTab, reviewTab].forEach(button => button.onclick = async () => {
    showFantacalcioTab(button.dataset.fcTab);
    try { await loadPool(); } catch (error) { toast(error.message); }
  });
  // Il tab può essere ripristinato già attivo dopo un refresh: in quel
  // caso non riceve alcun click, quindi carichiamo subito l'elenco salvato.
  loadSavedSquads().catch(error => toast(error.message));
  $("#fc-build-squad").onclick = buildSquad;
  $("#fc-squad-budget").oninput = updateBudgetPreview;
  document.querySelectorAll(".fc-budget-share").forEach(input => input.oninput = updateBudgetPreview);
  updateBudgetPreview();
  $("#fc-review-search").oninput = renderReviewPlayers;
  $("#fc-review-role").onchange = renderReviewPlayers;
  $("#fc-saved-squad").onchange = () => selectSavedSquad().catch(error => toast(error.message));
  $("#fc-save-squad").onclick = saveSquad;
  $("#fc-update-squad").onclick = updateSavedSquad;
  $("#fc-delete-squad").onclick = deleteSavedSquad;
  $("#fc-target-suggestions").onclick = targetSuggestions;
  $("#fc-evaluate-squad").onclick = evaluateSquad;
  $("#fc-clear-squad").onclick = () => { squadState.selected.clear(); renderReviewPlayers(); $("#fc-review-result").innerHTML = ""; };
})();
