(() => {
  const tabs = document.querySelector(".fc-tabs");
  const forecastPanel = document.querySelector('[data-fc-panel="forecast"]');
  if (!tabs || !forecastPanel) return;

  const roleLabel = value => ({p: "Portieri", d: "Difensori", c: "Centrocampisti", a: "Attaccanti"}[value] || value);
  const roleShort = value => ({p: "P", d: "D", c: "C", a: "A"}[value] || value);
  const limits = {p: 3, d: 8, c: 8, a: 6};
  const squadState = {players: [], selected: new Set(), season: null, saved: [], activeSavedId: null, savedRow: null, generated: null, poolPromise: null, selectionVersion: 0, editing: false, saving: false, proposals: [], proposalVersion: null};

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
      <p class="hint">Il modello combina forma, titolarità, bonus, voti e fantamedia. Ogni creazione propone una variante tra calciatori di qualità vicina. La rosa contiene sempre 3 portieri, 8 difensori, 8 centrocampisti e 6 attaccanti.</p>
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
    <div id="fc-squad-result" aria-live="polite"></div>
    <article id="fc-builder-save" class="panel" hidden>
      <h2>Salva questa rosa</h2><p class="hint">La ritroverai in Valuta rosa, pronta da consultare.</p>
      <div class="fc-saved-grid"><label>Nome lega<input id="fc-builder-league" maxlength="120" placeholder="Es. Lega amici"></label>
      <label>Nome squadra<input id="fc-builder-team" maxlength="120" placeholder="Nome della rosa"></label></div>
      <button id="fc-builder-save-button" class="primary">Salva rosa</button>
    </article>`;
  forecastPanel.after(builder);

  const review = document.createElement("section");
  review.className = "fc-tab-panel";
  review.dataset.fcPanel = "squad-review";
  review.innerHTML = `
    <article class="panel">
      <p class="eyebrow">ANALISI DELLA TUA ROSA</p>
      <h2 id="fc-review-title">Crea una nuova rosa</h2>
      <p class="hint">Il confronto usa sempre l’ultima QA Classic importata. Salva una rosa per lega e aggiornala durante la stagione mantenendo invariato il budget iniziale.</p>
      <div class="fc-saved-grid">
        <label>Rosa salvata<select id="fc-saved-squad"><option value="">Nuova rosa</option></select></label>
        <label>Nome lega<input id="fc-league-name" placeholder="Es. Lega amici"></label>
        <label>Nome squadra<input id="fc-team-name" placeholder="Es. Atletico Antonello"></label>
        <label>Budget iniziale<input id="fc-review-budget" type="number" min="25" step="1" placeholder="Crediti lega"></label>
      </div>
      <div class="fc-saved-actions">
        <button class="primary" id="fc-save-squad">Salva nuova rosa</button>
        <button class="secondary" id="fc-edit-squad" hidden>Modifica rosa</button>
        <button class="primary" id="fc-update-squad" hidden>Salva modifiche</button>
        <button class="secondary" id="fc-cancel-edit" hidden>Annulla</button>
        <button class="secondary" id="fc-delete-squad" disabled>Elimina rosa</button>
        <span id="fc-saved-status" class="hint"></span>
      </div>
      <div id="fc-edit-tools" class="fc-target-box" hidden>
        <p>Puoi togliere calciatori dalla rosa e aggiungerne dal listone. Premi <strong>Salva modifiche</strong> per aggiornare la rosa salvata oppure <strong>Annulla</strong> per ripristinarla.</p>
        <label class="fc-edit-list-toggle"><input type="checkbox" id="fc-edit-show-pool"> Mostra il listone per aggiungere calciatori</label>
        <p class="hint">Completa i reparti prima di salvare: 3 portieri, 8 difensori, 8 centrocampisti e 6 attaccanti. Valutazione e proposte saranno disponibili dopo il salvataggio.</p>
      </div>
      <div class="fc-target-box" id="fc-target-box" hidden>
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
    <div id="fc-review-result" aria-live="polite"></div>`;
  builder.after(review);

  const style = document.createElement("style");
  style.textContent = `
    .fc-saved-grid{display:grid;grid-template-columns:repeat(4,minmax(150px,1fr));gap:10px;margin:14px 0}.fc-saved-actions{display:flex;align-items:center;gap:9px;flex-wrap:wrap;margin-bottom:14px}.fc-target-box{margin:16px 0;padding:14px;border:1px solid var(--line);border-radius:10px;background:#102a47}.fc-target-box h3{margin:0}.fc-target-grid{display:grid;grid-template-columns:1fr 1fr auto;gap:10px;align-items:end}.fc-change-pack{padding:14px;margin:10px 0;border:1px solid var(--line);border-radius:10px}.fc-change-pack header{display:flex;justify-content:space-between;gap:10px;margin-bottom:8px}.fc-change-pack-grid{display:grid;grid-template-columns:1fr auto 1fr;gap:12px}.fc-change-pack ul{margin:0;padding-left:18px}.fc-squad-command{display:flex;align-items:end;gap:12px;max-width:520px}.fc-squad-command label{flex:1}.fc-budget-grid{display:grid;grid-template-columns:repeat(4,minmax(120px,1fr));gap:10px;margin-top:16px}.fc-budget-preview{display:flex;gap:9px;flex-wrap:wrap;margin-top:10px}.fc-budget-preview span{padding:8px 11px;border:1px solid var(--line);border-radius:8px;background:#102a47;font-size:12px}.fc-budget-preview .invalid{color:#ffb2aa;border-color:#d9a6a1}
    .fc-squad-kpis,.fc-review-counts{display:flex;gap:9px;flex-wrap:wrap;margin:14px 0}.fc-squad-kpis span,.fc-review-counts span{display:flex;flex-direction:column;min-width:115px;padding:10px 12px;border:1px solid var(--line);border-radius:9px;background:#102a47;color:var(--muted);font-size:10px}.fc-squad-kpis strong,.fc-review-counts strong{font-size:18px;color:var(--ink)}
    .fc-role-block{margin-top:14px}.fc-role-block h3{display:flex;justify-content:space-between}.fc-score-good{color:#8ce9bb}.fc-score-mid{color:#ffda86}.fc-score-low{color:#ffb2aa}.fc-review-check{width:18px;min-width:18px;height:18px;padding:0;margin:0}.fc-suggestion{display:grid;grid-template-columns:1fr auto 1fr;gap:12px;align-items:center;padding:11px 0;border-bottom:1px solid var(--line)}.fc-suggestion>span{text-align:center;color:var(--green);font-weight:850}.fc-opinion{padding:14px;border-left:4px solid var(--green);background:#143d45;color:#eaf3ff;font-weight:750}
    [data-fc-panel="squad-builder"] [hidden],[data-fc-panel="squad-review"] [hidden]{display:none!important}.fc-loading{padding:18px;color:var(--ink)}.fc-edit-list-toggle{display:flex;align-items:center;gap:10px}.fc-edit-list-toggle input{width:18px;min-width:18px;height:18px;flex:0 0 18px;padding:0;margin:0}.fc-quality-review{margin-bottom:18px}.fc-quality-review h3{margin:8px 0}.fc-quality-stars{display:flex;align-items:center;gap:3px}.fc-quality-stars>strong{font-size:16px;margin-left:10px;color:var(--ink)}.fc-star{display:inline-block;position:relative;color:#6c849e;font-size:28px;line-height:1.2}.fc-star>span{position:absolute;left:0;top:0;overflow:hidden;color:#ffd36a;white-space:nowrap}.fc-change-pack button{margin-top:14px}.fc-apply-status{color:var(--green)}.fc-squad-busy{cursor:wait;opacity:.75}.fc-budget-preview span{color:var(--ink)}.fc-review-page{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:12px 0}.fc-review-page button{min-width:90px}
    @media(max-width:700px){.fc-budget-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.fc-saved-grid{grid-template-columns:1fr}.fc-target-grid{grid-template-columns:1fr}.fc-change-pack-grid{grid-template-columns:1fr}.fc-squad-command{display:grid}.fc-suggestion{grid-template-columns:1fr}.fc-suggestion>span{text-align:left}}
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
    if (selectable) columns.push(["", "external_player_id", (value, row) => `<input class="fc-review-check" type="checkbox" data-id="${value}" aria-label="Seleziona ${esc(row.player_name)}" ${squadState.selected.has(Number(value)) ? "checked" : ""}>`]);
    return columns.concat([
      ["Calciatore", "player_name", (value,row) => `${esc(value)}${row.serie_a_eligible === false ? `<small class="fc-score-low"> · Fuori rosa Serie A</small>` : ""}`], ["Squadra", "team_code"],
      ["Slot", "squad_slot", value => value === "starter" ? "Titolare" : value === "reserve" ? "Riserva" : "-"],
      ["R", "classic_role", roleShort], ["QA", "classic_current", value => `<strong>${value}</strong>`],
      ["Score", "quality_score", value => `<strong class="${scoreClass(value)}">${value ?? "—"}</strong>`],
      ["Storico", "previous_season_score", value => value || "-"],
      ["Forma", "components", value => value.form == null ? "—" : `${value.form}%`],
      ["Titolarità", "components", value => value.starter == null ? "—" : `${value.starter}%`],
      ["Bonus", "components", value => value.bonuses == null ? "—" : `${value.bonuses}%`],
      [`Voto ${shortSeason(state.season)}`, "components", value => value.average_rating ?? "-"],
      [`VT90 ${shortSeason(state.season)}`, "components", value => value.vt90 ?? "—"],
      [`VT90 calibrato ${shortSeason(state.season)}`, "components", value => value.vt90_calibrated ?? "—"],
      [`Gol ${shortSeason(state.season)}`, "components", value => value.goals],
      [`Assist ${shortSeason(state.season)}`, "components", value => value.assists],
      [`Voto ${shortSeason(seasonAtOffset(state.season, 1))}`, "season_history", (value, row) => historyValue(row, "average_rating", 0)],
      [`VT90 ${shortSeason(seasonAtOffset(state.season, 1))}`, "season_history", (value, row) => historyValue(row, "vt90", 0)],
      [`VT90 calibrato ${shortSeason(seasonAtOffset(state.season, 1))}`, "season_history", (value, row) => historyValue(row, "vt90_calibrated", 0)],
      [`Gol ${shortSeason(seasonAtOffset(state.season, 1))}`, "season_history", (value, row) => historyValue(row, "goals", 0)],
      [`Assist ${shortSeason(seasonAtOffset(state.season, 1))}`, "season_history", (value, row) => historyValue(row, "assists", 0)],
      [`Voto ${shortSeason(seasonAtOffset(state.season, 2))}`, "season_history", (value, row) => historyValue(row, "average_rating", 1)],
      [`VT90 ${shortSeason(seasonAtOffset(state.season, 2))}`, "season_history", (value, row) => historyValue(row, "vt90", 1)],
      [`VT90 calibrato ${shortSeason(seasonAtOffset(state.season, 2))}`, "season_history", (value, row) => historyValue(row, "vt90_calibrated", 1)],
      [`Gol ${shortSeason(seasonAtOffset(state.season, 2))}`, "season_history", (value, row) => historyValue(row, "goals", 1)],
      [`Assist ${shortSeason(seasonAtOffset(state.season, 2))}`, "season_history", (value, row) => historyValue(row, "assists", 1)],
    ]);
  }

  function qualityMarkup(review) {
    if (!review) return "";
    const value = Number(review.stars), label = String(value).replace(".", ",");
    const stars = Array.from({length:5}, (_, index) => {
      const width = Math.max(0, Math.min(1, value - index)) * 100;
      return `<span class="fc-star" aria-hidden="true">★<span style="width:${width}%">★</span></span>`;
    }).join("");
    return `<div class="fc-quality-review"><div class="fc-quality-stars" role="img" aria-label="Valutazione ${label} stelle su 5" data-stars="${value}">${stars}<strong>${label}/5</strong></div><h3>${esc(review.label)}</h3><p>${esc(review.description)}</p><p class="hint">${esc(review.basis)}</p></div>`;
  }

  function squadMarkup(result, includeOpinion = true) {
    const blocks = Object.entries(result.by_role || {}).map(([role, players]) => `
      <article class="panel fc-role-block"><h3>${roleLabel(role)} <span>${players.length}/${limits[role]}</span></h3>
      <div class="table-scroll">${table(players, playerColumns())}</div></article>`).join("");
    return `<article class="panel">
      ${qualityMarkup(result.quality_review)}
      ${includeOpinion && (!result.quality_review || result.over_budget) ? `<p class="fc-opinion">${esc(result.opinion || "")}</p>` : ""}
      <div class="fc-squad-kpis">
        <span><strong>${result.cost}</strong>Milioni spesi</span><span><strong>${result.remaining_budget}</strong>Residui</span>
        <span><strong>${result.average_quality}</strong>Qualità media</span><span><strong>${(result.players || []).length}</strong>Calciatori</span>
      </div><p class="hint">Modello ${esc(result.model_version || "-")}. Score orientativo, non garanzia di rendimento futuro.</p>
    </article>${blocks}`;
  }

  async function fetchPool() {
    if (squadState.season === state.season) return;
    const season = state.season;
    const result = await api(`/api/fantacalcio/squad/players?season=${encodeURIComponent(season)}`);
    if (season !== state.season) return;
    squadState.players = result.rows || [];
    squadState.season = season;
    if (!squadState.activeSavedId) squadState.selected.clear();
    await loadSavedSquads(squadState.activeSavedId);
    renderTargetOptions();
    renderReviewPlayers();
  }

  async function loadPool() {
    if (squadState.season === state.season) return;
    if (squadState.poolPromise) { await squadState.poolPromise; if (squadState.season !== state.season) return loadPool(); return; }
    $("#fc-review-players").innerHTML = '<p class="fc-loading" role="status">Caricamento del listone in corso…</p>';
    squadState.poolPromise = fetchPool().finally(() => { squadState.poolPromise = null; });
    return squadState.poolPromise;
  }

  async function withBusy(id, label, action) {
    const button = $(id);
    if (button.disabled) return;
    const original = button.textContent;
    button.disabled = true; button.textContent = label;
    button.classList.add("fc-squad-busy"); button.setAttribute("aria-busy", "true");
    try { return await action(); }
    finally { button.disabled = false; button.textContent = original; button.classList.remove("fc-squad-busy"); button.removeAttribute("aria-busy"); }
  }

  async function loadSavedSquads(selectId = null) {
    const season = state.season;
    selectId = selectId ?? squadState.activeSavedId;
    const result = await api(`/api/fantacalcio/squad/saved?season=${encodeURIComponent(season)}`);
    if (season !== state.season) return;
    squadState.saved = result.rows || [];
    const select = $("#fc-saved-squad");
    select.innerHTML = '<option value="">Nuova rosa</option>' + squadState.saved.map(row =>
      `<option value="${row.id}">${esc(row.league_name)} · ${esc(row.team_name)} · ${esc(row.season)} (${row.player_count}/25)</option>`
    ).join("");
    if (selectId) select.value = String(selectId);
  }

  async function selectSavedSquad() {
    const version = ++squadState.selectionVersion;
    const id = Number($("#fc-saved-squad").value) || null;
    squadState.activeSavedId = id; squadState.savedRow = null; squadState.editing = false;
    squadState.proposals = []; squadState.proposalVersion = null;
    squadState.selected.clear(); squadState.page = 0;
    $("#fc-review-search").value = ""; $("#fc-review-role").value = "";
    $("#fc-review-title").textContent = id ? "La tua rosa salvata" : "Crea una nuova rosa";
    syncEditorControls();
    $("#fc-delete-squad").disabled = !id;
    $("#fc-save-squad").hidden = Boolean(id);
    $("#fc-clear-squad").hidden = Boolean(id);
    $("#fc-target-box").hidden = !id;
    $("#fc-review-budget").readOnly = Boolean(id);
    $("#fc-review-result").innerHTML = "";
    if (!id) {
      $("#fc-league-name").value = ""; $("#fc-team-name").value = "";
      $("#fc-review-budget").value = ""; $("#fc-saved-status").textContent = "";
      await loadPool();
      if (version !== squadState.selectionVersion) return;
      renderTargetOptions(); renderReviewPlayers(); return;
    }
    $("#fc-review-players").innerHTML = '<p class="fc-loading" role="status">Caricamento della rosa…</p>';
    const row = await api(`/api/fantacalcio/squad/saved/${id}`);
    if (version !== squadState.selectionVersion) return;
    squadState.savedRow = row;
    $("#fc-league-name").value = row.league_name;
    $("#fc-team-name").value = row.team_name;
    $("#fc-review-budget").value = row.initial_budget;
    squadState.selected = new Set((row.external_player_ids || []).map(Number));
    $("#fc-saved-status").textContent = `Valore rosa ${row.current_cost} · crediti liberi ${row.cash_credits} · budget mercato ${row.market_budget}`;
    syncEditorControls(); renderTargetOptions(); renderReviewPlayers();
  }

  function savedPlayers() {
    return (squadState.savedRow?.players || []).map(member => member.player || {
      ...member, team_code: "—", classic_current: member.current_price ?? 0,
      quality_score: null, components: {}, season_history: [],
    });
  }

  function reviewPlayers() {
    if (!squadState.activeSavedId) return squadState.players;
    if (!squadState.editing) return savedPlayers();
    return [...new Map([...savedPlayers(), ...squadState.players].map(row => [row.external_player_id, row])).values()];
  }

  function syncEditorControls() {
    const saved = Boolean(squadState.activeSavedId), editing = squadState.editing;
    $("#fc-edit-squad").hidden = !saved || editing;
    $("#fc-update-squad").hidden = !saved || !editing;
    $("#fc-cancel-edit").hidden = !editing;
    $("#fc-edit-tools").hidden = !editing;
    $("#fc-delete-squad").hidden = editing;
    $("#fc-target-box").hidden = !saved || editing;
    $("#fc-saved-squad").disabled = editing || squadState.saving;
    ["#fc-edit-squad", "#fc-cancel-edit", "#fc-delete-squad", "#fc-update-squad"].forEach(id => { $(id).disabled = squadState.saving || !saved; });
    ["#fc-evaluate-squad", "#fc-target-suggestions"].forEach(id => { $(id).disabled = editing || squadState.saving; });
    ["#fc-league-name", "#fc-team-name"].forEach(id => { $(id).readOnly = squadState.saving || (saved && !editing); });
    $("#fc-review-players").inert = squadState.saving;
    $("#season").disabled = squadState.saving;
    $("#fc-review-title").textContent = editing ? "Modifica la tua rosa" : saved ? "La tua rosa salvata" : "Crea una nuova rosa";
  }

  async function setEditing(editing) {
    if (squadState.saving || !squadState.savedRow) return;
    if (editing) await loadPool();
    squadState.editing = editing;
    squadState.selectionVersion++;
    squadState.proposals = []; squadState.proposalVersion = null;
    squadState.selected = new Set(squadState.savedRow.external_player_ids.map(Number));
    $("#fc-league-name").value = squadState.savedRow.league_name;
    $("#fc-team-name").value = squadState.savedRow.team_name;
    $("#fc-review-search").value = ""; $("#fc-review-role").value = "";
    $("#fc-edit-show-pool").checked = false; squadState.page = 0;
    $("#fc-review-result").innerHTML = "";
    syncEditorControls(); renderReviewPlayers();
  }

  function savedPayload() {
    return {league_name: $("#fc-league-name").value.trim(), team_name: $("#fc-team-name").value.trim(),
      season: state.season, initial_budget: Number($("#fc-review-budget").value),
      external_player_ids: [...squadState.selected]};
  }

  async function saveSquad() {
    const payload = savedPayload();
    if (!payload.league_name || !payload.team_name) { toast("Inserisci il nome della lega e della squadra."); return; }
    if (!Number.isInteger(payload.initial_budget) || payload.initial_budget < 25) { toast("Inserisci un budget iniziale di almeno 25 crediti."); return; }
    if (squadState.selected.size !== 25) { toast("Completa la rosa con 3 portieri, 8 difensori, 8 centrocampisti e 6 attaccanti."); return; }
    try {
      const row = await api("/api/fantacalcio/squad/saved", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(payload)});
      squadState.activeSavedId = row.id; await loadSavedSquads(row.id); await selectSavedSquad(); toast("Rosa salvata");
    } catch (error) { toast(error.message); }
  }

  async function updateSavedSquad() {
    if (!squadState.activeSavedId || !squadState.editing || squadState.saving) return;
    const payload = savedPayload(), counts = selectedCounts();
    if (!payload.league_name || !payload.team_name) { toast("Inserisci il nome della lega e della squadra."); return; }
    if (Object.keys(limits).some(role => counts[role] !== limits[role])) { toast("Completa i reparti prima di salvare: 3 P, 8 D, 8 C, 6 A."); return; }
    squadState.saving = true; syncEditorControls();
    try {
      await api(`/api/fantacalcio/squad/saved/${squadState.activeSavedId}`, {method:"PUT", headers:{"Content-Type":"application/json"}, body:JSON.stringify({league_name:payload.league_name, team_name:payload.team_name, external_player_ids:payload.external_player_ids, expected_updated_at:squadState.savedRow.updated_at})});
      await loadSavedSquads(squadState.activeSavedId); await selectSavedSquad();
      toast("Modifiche salvate. Puoi valutare di nuovo la rosa e cercare altri cambi.");
    } catch (error) { toast(error.message); }
    finally { squadState.saving = false; syncEditorControls(); }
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

  function changePackagesMarkup(proposals, saved = null) {
    squadState.proposals = proposals || [];
    squadState.proposalVersion = saved ? {id:saved.id, updated_at:saved.updated_at} : null;
    return (proposals || []).map((item, index) => `
      <div class="fc-change-pack">
        <header><strong>Proposta da ${item.changes} cambi · ${item.score_gain >= 0 ? "+" : ""}${item.score_gain} qualità</strong><span>Costo finale ${item.final_cost}</span></header>
        <div class="fc-change-pack-grid">
          <div><strong>Fuori</strong><ul>${item.out.map(row => `<li>${esc(row.player_name)} (${row.classic_role.toUpperCase()}) · QA ${row.classic_current}</li>`).join("")}</ul></div>
          <span>→</span>
          <div><strong>Dentro</strong><ul>${item.in.map(row => `<li>${esc(row.player_name)} (${row.classic_role.toUpperCase()}) · QA ${row.classic_current}</li>`).join("")}</ul></div>
        </div>
        ${saved ? `<button class="primary fc-apply-proposal" data-proposal-index="${index}">Applica e salva questi cambi</button>` : '<p class="hint">Salva la rosa per applicare una proposta.</p>'}
      </div>`).join("");
  }

  async function applyProposal(index, button) {
    const proposal = squadState.proposals[index], context = squadState.proposalVersion;
    if (squadState.saving || squadState.editing || !proposal || !context || context.id !== squadState.activeSavedId) return;
    squadState.saving = true; squadState.selectionVersion++; syncEditorControls();
    document.querySelectorAll(".fc-apply-proposal").forEach(item => { item.disabled = true; });
    button.textContent = "Salvataggio dei cambi…";
    try {
      await api(`/api/fantacalcio/squad/saved/${context.id}/apply-changes`, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({
        outgoing_player_ids:proposal.out.map(row => row.external_player_id),
        incoming_player_ids:proposal.in.map(row => row.external_player_id),
        expected_updated_at:context.updated_at,
      })});
      await loadSavedSquads(context.id); await selectSavedSquad();
      toast("Cambi applicati e salvati nella tua rosa.");
      if (state.user.role === "admin" || ["pro", "premium"].includes(state.user.plan)) await evaluateSquad();
      else await api("/api/account");
    } catch (error) {
      toast(error.message);
      if (error.status === 409) {
        await selectSavedSquad();
        $("#fc-review-result").innerHTML = `<article class="panel"><p class="hint">${esc(error.message)} Premi Valuta rosa o cerca nuovamente le combinazioni.</p></article>`;
      }
    } finally {
      squadState.saving = false; syncEditorControls();
      document.querySelectorAll(".fc-apply-proposal").forEach(item => { item.disabled = false; item.textContent = "Applica e salva questi cambi"; });
    }
  }

  async function targetSuggestions() {
    if (squadState.editing) { toast("Salva o annulla le modifiche prima di cercare proposte."); return; }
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
    const version = squadState.selectionVersion;
    target.innerHTML = '<article class="panel analysis-empty">Ricerca delle combinazioni in corso…</article>';
    try {
      const result = await api(
        `/api/fantacalcio/squad/saved/${squadState.activeSavedId}/target-suggestions`,
        {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({external_player_ids:targets})}
      );
      if (version !== squadState.selectionVersion) return;
      const packages = changePackagesMarkup(result.proposals, result.saved_squad);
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
    const previousGenerated = squadState.generated;
    squadState.generated = null; $("#fc-builder-save").hidden = true;
    target.innerHTML = '<article class="panel analysis-empty" role="status">Ottimizzazione in corso…</article>';
    try {
      const result = await api("/api/fantacalcio/squad/optimize", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({season: state.season, budget, budget_shares: budgetShares()}),
      });
      squadState.generated = result;
      target.innerHTML = squadMarkup(result, true);
      $("#fc-builder-save").hidden = false;
    } catch (error) {
      squadState.generated = previousGenerated;
      $("#fc-builder-save").hidden = !previousGenerated;
      target.innerHTML = `<article class="panel analysis-empty">${esc(error.message)}</article>` + (previousGenerated ? squadMarkup(previousGenerated, true) : "");
    }
  }

  async function saveGeneratedSquad() {
    const result = squadState.generated;
    if (!result) return;
    const league = $("#fc-builder-league").value.trim(), name = $("#fc-builder-team").value.trim();
    if (!league || !name) { toast("Inserisci il nome della lega e della squadra."); return; }
    try {
      const row = await api("/api/fantacalcio/squad/saved", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({
        league_name: league, team_name: name, season: result.season, initial_budget: result.budget,
        external_player_ids: result.players.map(player => player.external_player_id),
      })});
      squadState.activeSavedId = row.id;
      await loadSavedSquads(row.id);
      showFantacalcioTab("squad-review");
      await selectSavedSquad();
      $("#fc-builder-save").hidden = true;
      toast("Rosa salvata: puoi ritrovarla in Valuta rosa.");
    } catch (error) { toast(error.message); }
  }

  function selectedCounts() {
    const selected = reviewPlayers().filter(row => squadState.selected.has(row.external_player_id));
    return Object.fromEntries(Object.keys(limits).map(role => [role, selected.filter(row => row.classic_role === role).length]));
  }

  function renderReviewCounts() {
    const counts = selectedCounts();
    const selected = reviewPlayers().filter(row => squadState.selected.has(row.external_player_id));
    const cost = selected.reduce((sum, row) => sum + row.classic_current, 0);
    const cash = squadState.editing ? squadState.savedRow.market_budget - cost : null;
    $("#fc-review-counts").innerHTML = Object.keys(limits).map(role => `<span><strong>${counts[role]}/${limits[role]}</strong>${roleLabel(role)}</span>`).join("") + `<span><strong>${selected.length}/25</strong>Totale</span><span><strong>${cost}</strong>QA totale</span>` + (cash === null ? "" : `<span><strong class="${cash < 0 ? "fc-score-low" : "fc-score-good"}">${cash}</strong>Crediti dopo i cambi</span>`);
  }

  function renderReviewPlayers() {
    const search = $("#fc-review-search").value.trim().toLowerCase();
    const role = $("#fc-review-role").value;
    const saved = Boolean(squadState.activeSavedId) && !squadState.editing;
    const onlySelected = squadState.editing && !$("#fc-edit-show-pool").checked;
    const order = {p: 0, d: 1, c: 2, a: 3};
    const rows = reviewPlayers().filter(row =>
      (!onlySelected || squadState.selected.has(row.external_player_id)) &&
      (!search || row.player_name.toLowerCase().includes(search)) && (!role || row.classic_role === role)
    ).sort((a, b) => saved || onlySelected
      ? order[a.classic_role] - order[b.classic_role] || a.player_name.localeCompare(b.player_name, "it")
      : (squadState.selected.has(b.external_player_id) - squadState.selected.has(a.external_player_id)) || b.quality_score - a.quality_score);
    const size = 40, pages = Math.max(1, Math.ceil(rows.length / size));
    squadState.page = Math.min(squadState.page || 0, pages - 1);
    const page = squadState.page;
    const navigation = !saved && pages > 1 ? `<div class="fc-review-page"><button class="secondary" id="fc-review-prev" ${page === 0 ? "disabled" : ""}>Precedenti</button><span>Pagina ${page + 1} di ${pages} · ${rows.length} calciatori</span><button class="secondary" id="fc-review-next" ${page + 1 === pages ? "disabled" : ""}>Successivi</button></div>` : "";
    $("#fc-review-players").innerHTML = navigation + (rows.length ? table(saved ? rows : rows.slice(page * size, (page + 1) * size), playerColumns(!saved)) : '<p class="hint">Nessun calciatore da mostrare.</p>');
    if ($("#fc-review-prev")) $("#fc-review-prev").onclick = () => { squadState.page--; renderReviewPlayers(); };
    if ($("#fc-review-next")) $("#fc-review-next").onclick = () => { squadState.page++; renderReviewPlayers(); };
    document.querySelectorAll(".fc-review-check").forEach(input => input.onchange = () => {
      const id = Number(input.dataset.id);
      const player = squadState.players.find(row => row.external_player_id === id);
      const counts = selectedCounts();
      if (input.checked && player && counts[player.classic_role] >= limits[player.classic_role]) {
        input.checked = false; toast(`Hai già selezionato ${limits[player.classic_role]} ${roleLabel(player.classic_role).toLowerCase()}`); return;
      }
      if (input.checked) squadState.selected.add(id); else squadState.selected.delete(id);
      renderReviewCounts(); renderTargetOptions();
      if (squadState.editing) renderReviewPlayers();
    });
    renderReviewCounts();
  }

  async function evaluateSquad() {
    const target = $("#fc-review-result");
    const version = squadState.selectionVersion;
    if (squadState.editing) { toast("Salva o annulla le modifiche prima di valutare la rosa."); return; }
    const rawBudget = $("#fc-review-budget").value;
    const budget = rawBudget === "" ? null : Number(rawBudget);
    if (!squadState.selected.size) { toast("Seleziona almeno un calciatore"); return; }
    target.innerHTML = '<article class="panel analysis-empty">Valutazione in corso…</article>';
    try {
      const result = squadState.activeSavedId
        ? await api(`/api/fantacalcio/squad/saved/${squadState.activeSavedId}/evaluate`, {method: "POST"})
        : await api("/api/fantacalcio/squad/evaluate", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({season:state.season, external_player_ids:[...squadState.selected], budget})});
      if (version !== squadState.selectionVersion) return;

      const packages = changePackagesMarkup(result.multi_change_suggestions, result.saved_squad);
      target.innerHTML = squadMarkup(result, true) + `<article class="panel"><h2>Proposte alternative da 2–4 cambi</h2>${packages || '<div class="analysis-empty">Nessuna combinazione migliorativa entro budget.</div>'}</article>`;
    } catch (error) { target.innerHTML = `<article class="panel analysis-empty">${esc(error.message)}</article>`; }
  }

  $("#fc-review-result").addEventListener("click", event => {
    const button = event.target.closest(".fc-apply-proposal");
    if (button) applyProposal(Number(button.dataset.proposalIndex), button).catch(error => toast(error.message));
  });

  function trialBanner(entitlements) {
    if (!entitlements) return;
    for (const [panel, keys] of [[builder,["squad_create"]],[review,["squad_save","squad_evaluate","squad_advice"]]]) {
      let banner=panel.querySelector(".fc-trial-banner");
      if (!banner) {banner=document.createElement("div");banner.className="plan-preview fc-trial-banner";panel.prepend(banner);}
      banner.hidden=entitlements.premium;
      if(entitlements.premium)continue;
      const labels={squad_create:"Creazioni",squad_save:"Nuove rose salvate",squad_evaluate:"Valutazioni",squad_advice:"Consigli di scambio"};
      banner.innerHTML=`<div><strong>La tua prova Basic</strong><p>${keys.map(key=>`${labels[key]}: ${entitlements.squad_trials?.[key]?.remaining ?? 0} disponibili su ${entitlements.limits[key]}`).join(" · ")}</p><p>Prove una tantum per account. Il consiglio è condiviso fra valutazione e obiettivi.</p></div><a class="plan-upgrade" href="/premium">Tutto illimitato con Premium →</a>`;
    }
  }
  accountReady.then(account=>trialBanner(account.entitlements)).catch(()=>{});
  window.addEventListener("api:response",event=>{
    const {url,data}=event.detail||{};
    if(data?.squad_entitlements)trialBanner(data.squad_entitlements);
    else if(url==="/api/account")trialBanner(data?.entitlements);
  });

  [builderTab, reviewTab].forEach(button => button.onclick = async () => {
    showFantacalcioTab(button.dataset.fcTab);
    try { await loadPool(); } catch (error) { toast(error.message); }
  });
  const tabObserver = new MutationObserver(() => { if (review.classList.contains("active") || builder.classList.contains("active")) loadPool().catch(error => toast(error.message)); });
  [review, builder].forEach(panel => tabObserver.observe(panel, {attributes:true, attributeFilter:["class"]}));
  // Il tab può essere ripristinato già attivo dopo un refresh: in quel
  // caso non riceve alcun click, quindi carichiamo subito l'elenco salvato.
  accountReady.then(account=>{if(account.user)return loadSavedSquads().then(() => {if (review.classList.contains("active") || builder.classList.contains("active")) return loadPool();})}).catch(error => toast(error.message));
  $("#season").addEventListener("change", async () => {
    if (!state.user) return;
    squadState.activeSavedId = null; squadState.savedRow = null; squadState.generated = null;
    $("#fc-builder-save").hidden = true; $("#fc-squad-result").innerHTML = "";
    $("#fc-saved-squad").value = "";
    try { await loadSavedSquads(); await selectSavedSquad(); } catch (error) { toast(error.message); }
  });
  $("#fc-build-squad").onclick = () => withBusy("#fc-build-squad", "Creazione in corso…", buildSquad);
  $("#fc-builder-save-button").onclick = () => withBusy("#fc-builder-save-button", "Salvataggio…", saveGeneratedSquad);
  $("#fc-squad-budget").oninput = updateBudgetPreview;
  document.querySelectorAll(".fc-budget-share").forEach(input => input.oninput = updateBudgetPreview);
  updateBudgetPreview();
  $("#fc-review-search").oninput = () => { squadState.page = 0; renderReviewPlayers(); };
  $("#fc-review-role").onchange = () => { squadState.page = 0; renderReviewPlayers(); };
  $("#fc-saved-squad").onchange = () => selectSavedSquad().catch(error => toast(error.message));
  $("#fc-save-squad").onclick = () => withBusy("#fc-save-squad", "Salvataggio…", saveSquad);
  $("#fc-edit-squad").onclick = () => withBusy("#fc-edit-squad", "Caricamento…", () => setEditing(true));
  $("#fc-cancel-edit").onclick = () => setEditing(false);
  $("#fc-edit-show-pool").onchange = () => { squadState.page = 0; renderReviewPlayers(); };
  $("#fc-update-squad").onclick = () => withBusy("#fc-update-squad", "Salvataggio…", updateSavedSquad);
  $("#fc-delete-squad").onclick = () => withBusy("#fc-delete-squad", "Eliminazione…", deleteSavedSquad);
  $("#fc-target-suggestions").onclick = () => withBusy("#fc-target-suggestions", "Ricerca in corso…", targetSuggestions);
  $("#fc-evaluate-squad").onclick = () => withBusy("#fc-evaluate-squad", "Valutazione in corso…", evaluateSquad);
  $("#fc-clear-squad").onclick = () => { squadState.selected.clear(); renderReviewPlayers(); $("#fc-review-result").innerHTML = ""; };
})();
