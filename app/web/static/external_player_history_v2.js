(function () {
  const standardOpenPlayer = openPlayer;
  const profileCache = new Map();
  let importPending = false;

  function isAdmin() {
    return state.user?.role === "admin" && state.user?.status === "active";
  }

  function aggregate(rows) {
    const known = value => value !== null && value !== undefined &&
      value !== "" && Number.isFinite(Number(value));
    const total = key => rows.every(row => known(row[key]))
      ? rows.reduce((sum, row) => sum + Number(row[key]), 0) : null;
    const appearances = total("appearances");
    const ratingKnown = rows.every(row => known(row.average_rating));
    const ratingWeight = ratingKnown && appearances !== null ? rows.reduce(
      (sum, row) => sum + Number(row.average_rating) * Number(row.appearances), 0
    ) : null;
    return {
      appearances, minutes: total("minutes"), goals: total("goals"), assists: total("assists"),
      average_rating: appearances > 0 && ratingWeight !== null
        ? (ratingWeight / appearances).toFixed(2) : null,
    };
  }

  function historyControls(id, season, team, payload, error) {
    const content = document.querySelector("#player-content");
    if (!content) return;
    const panel = document.createElement("article");
    panel.className = "panel external-history-controls";
    const message = error ? `Storico API-Football non disponibile: ${error.message}`
      : payload.message || "Storico API-Football in cache. Le metriche non disponibili sono indicate con -.";
    panel.innerHTML = `
      <p class="eyebrow">STORICO API-FOOTBALL</p>
      <p class="hint" id="external-history-status" role="status" aria-live="polite">${esc(message)}</p>
      ${isAdmin() ? `<p class="hint">Importa la stagione precedente alla ${esc(state.season)} per un massimo di 10 giocatori senza storico interno.</p>
        <button type="button" class="secondary" id="external-history-import" ${importPending ? "disabled" : ""}>Importa storico precedente API-Football</button>` : ""}`;
    content.appendChild(panel);
    const button = panel.querySelector("#external-history-import");
    if (!button) return;
    button.onclick = async function () {
      if (!isAdmin() || importPending) return;
      importPending = true;
      button.disabled = true;
      const status = panel.querySelector("#external-history-status");
      status.textContent = "Importazione API-Football in corso...";
      let message;
      let imported = false;
      try {
        const result = await api("/api/players/external-history/import", {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({current_season: state.season, limit: 10}),
        });
        if (result.source !== "api_football" ||
            !Number.isInteger(result.imported_count) || result.imported_count < 0 ||
            !Number.isInteger(result.unresolved_count) || result.unresolved_count < 0) {
          throw new Error("Risposta importazione API-Football non valida.");
        }
        imported = result.imported_count > 0;
        message = imported
          ? `Importati ${result.imported_count} giocatori da API-Football. Non risolti: ${result.unresolved_count}.`
          : `Nessuno storico importato da API-Football. Giocatori non risolti: ${result.unresolved_count}.`;
        status.textContent = message;
      } catch (error) {
        status.textContent = `Importazione API-Football non riuscita: ${error.message}`;
      } finally {
        importPending = false;
        button.disabled = false;
      }
      if (imported) {
        // Refresh only the profile that launched this batch, if it is still open.
        if (document.querySelector("#external-history-status") !== status) return;
        try {
          await openPlayer(id, season, team);
          const refreshedStatus = document.querySelector("#external-history-status");
          if (refreshedStatus) refreshedStatus.textContent = message;
        } catch (error) {
          status.textContent = `${message} Aggiornamento profilo non riuscito: ${error.message}`;
        }
      }
    };
  }

  function renderExternal(id, season, rows, allRows) {
    const content = document.querySelector("#player-content");
    const cached = profileCache.get(id) || {};
    const seasons = [...new Set(allRows.map(row => row.season))].sort().reverse();
    const current = cached.currentSeason || state.season;
    const options = [current, ...seasons.filter(value => value !== current)];
    const totals = aggregate(rows);
    const teams = [...new Set(rows.map(row => row.team_name))].join(" · ");
    content.innerHTML = `
      <div class="player-header"><div>
        <p class="eyebrow">${esc(teams)} · ARCHIVIO ALTRI · API-FOOTBALL</p>
        <h1>${esc(cached.name || "Storico calciatore")}</h1>
      </div><label>Stagione<select id="player-season">${options.map(value =>
        `<option value="${esc(value)}" ${value === season ? "selected" : ""}>${esc(value)}${value === current ? "" : " · Altri"}</option>`
      ).join("")}</select></label></div>
      <div class="player-kpis">
        ${[["Presenze", totals.appearances], ["Minuti", totals.minutes],
          ["Gol", totals.goals], ["Assist", totals.assists],
          ["Voto", totals.average_rating]].map(item =>
          `<div class="player-kpi"><strong>${val(item[1])}</strong><span>${item[0]}</span></div>`
        ).join("")}
      </div>
      <article class="panel table-scroll external-player-history">
        <p class="eyebrow">STAGIONE PRECEDENTE · ARCHIVIO ALTRI · API-FOOTBALL</p>
        <p class="hint">Dati storici esterni separati: non modificano presenze, assenze o statistiche della squadra Serie A. Metriche non disponibili: -.</p>
        ${table(rows, [
          ["Stagione", "season"], ["Squadra", "team_name"],
          ["Campionato", "competition_name"], ["Pres.", "appearances"],
          ["Min.", "minutes"], ["Gol", "goals"], ["Assist", "assists"],
          ["Voto", "average_rating"]
        ])}
      </article>`;
    document.querySelector("#player-season").onchange = event =>
      openPlayer(id, event.target.value, cached.team || null);
  }

  openPlayer = async function (id, season = state.season, team = null) {
    document.querySelector("#player-modal")?.classList?.add("open");
    let payload = {rows: []};
    let historyError = null;
    try {
      payload = await api(`/api/players/${id}/external-history`);
    } catch (error) {
      historyError = error;
    }
    const externalRows = (payload.rows || []).filter(row => row.season === season);
    if (externalRows.length) {
      renderExternal(id, season, externalRows, payload.rows || []);
      historyControls(id, season, team, payload, historyError);
      return;
    }

    await standardOpenPlayer(id, season, team);
    const content = document.querySelector("#player-content");
    const selector = document.querySelector("#player-season");
    if (!content || !selector) return;
    const header = content.querySelector(".player-header");
    profileCache.set(id, {
      name: header?.querySelector("h1")?.textContent || "",
      team,
      currentSeason: selector.value || season,
    });
    [...new Set((payload.rows || []).map(row => row.season))].forEach(value => {
      if ([...selector.options].some(option => option.value === value)) return;
      const option = document.createElement("option");
      option.value = value;
      option.textContent = `${value} · Altri`;
      selector.appendChild(option);
    });
    historyControls(id, season, team, payload, historyError);
  };
})();
