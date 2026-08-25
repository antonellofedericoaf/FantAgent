(function () {
  const standardOpenPlayer = openPlayer;
  const profileCache = new Map();

  function aggregate(rows) {
    const appearances = rows.reduce((sum, row) => sum + (row.appearances || 0), 0);
    const minutes = rows.reduce((sum, row) => sum + (row.minutes || 0), 0);
    const goals = rows.reduce((sum, row) => sum + (row.goals || 0), 0);
    const assists = rows.reduce((sum, row) => sum + (row.assists || 0), 0);
    const ratingWeight = rows.reduce(
      (sum, row) => sum + ((row.average_rating || 0) * (row.appearances || 0)), 0
    );
    return {
      appearances, minutes, goals, assists,
      average_rating: appearances ? (ratingWeight / appearances).toFixed(2) : "-",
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
        <p class="eyebrow">${esc(teams)} · ARCHIVIO ALTRI</p>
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
        <p class="eyebrow">STAGIONE PRECEDENTE · ARCHIVIO ALTRI</p>
        <p class="hint">Dati storici esterni separati: non modificano presenze, assenze o statistiche della squadra Serie A.</p>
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
    let payload = {rows: []};
    try {
      payload = await api(`/api/players/${id}/external-history`);
    } catch (_) {}
    const externalRows = (payload.rows || []).filter(row => row.season === season);
    if (externalRows.length) {
      renderExternal(id, season, externalRows, payload.rows || []);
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
  };
})();
