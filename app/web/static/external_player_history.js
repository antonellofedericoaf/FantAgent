(function () {
  const originalOpenPlayer = openPlayer;

  openPlayer = async function (id, season = state.season, team = null) {
    await originalOpenPlayer(id, season, team);
    const content = document.querySelector("#player-content");
    const selector = document.querySelector("#player-season");
    if (!content || !selector) return;
    try {
      const payload = await api(`/api/players/${id}/external-history`);
      const rows = payload.rows || [];
      const seasons = [...new Set(rows.map(row => row.season))];
      seasons.forEach(value => {
        if ([...selector.options].some(option => option.value === value)) return;
        const option = document.createElement("option");
        option.value = value;
        option.textContent = `${value} · Altri`;
        option.selected = value === season;
        selector.appendChild(option);
      });
      const selected = rows.filter(row => row.season === season);
      if (!selected.length) return;
      const panel = document.createElement("article");
      panel.className = "panel table-scroll external-player-history";
      panel.innerHTML = `
        <p class="eyebrow">STAGIONE PRECEDENTE · ARCHIVIO ALTRI</p>
        <p class="hint">Dati storici esterni separati: non modificano presenze, assenze o statistiche della squadra Serie A.</p>
        ${table(selected, [
          ["Stagione", "season"], ["Squadra", "team_name"],
          ["Campionato", "competition_name"], ["Pres.", "appearances"],
          ["Min.", "minutes"], ["Gol", "goals"], ["Assist", "assists"],
          ["Voto", "average_rating"]
        ])}`;
      const injuryPanel = [...content.querySelectorAll("article.panel")].find(
        node => node.textContent.includes("STORICO INFORTUNI")
      );
      content.insertBefore(panel, injuryPanel || null);
    } catch (_) {
      // Il profilo standard resta pienamente utilizzabile anche se lo storico
      // esterno non è disponibile.
    }
  };
})();
