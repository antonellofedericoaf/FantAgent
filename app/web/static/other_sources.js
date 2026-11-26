const loadStatisticsBeforeOtherSources = loadStatistics;

loadStatistics = async function () {
  if (state.statsTab !== "other-sources") {
    return loadStatisticsBeforeOtherSources();
  }
  const team = $("#stats-team").value;
  const target = $("#statistics-table");
  if (!team || team === "__all__") {
    target.innerHTML = '<div class="analysis-empty">Seleziona una squadra per consultare le fonti alternative.</div>';
    return;
  }
  target.innerHTML = '<div class="analysis-empty">Caricamento fonti alternative&</div>';
  try {
    const rows = await api(
      "/api/other-sources?team=" + encodeURIComponent(team) +
      "&season=" + encodeURIComponent(state.season)
    );
    target.innerHTML = otherSourcesView(rows, team);
    bindOtherSourceActions(rows);
  } catch (error) {
    target.innerHTML = '<div class="analysis-empty">' + esc(error.message) + "</div>";
  }
};

function otherSourcesView(rows, team) {
  if (!rows.length) {
    return '<div class="analysis-empty">Nessuna amichevole trovata per ' + esc(team) + " nella stagione selezionata.</div>";
  }
  const options = rows.map(row =>
    '<option value="' + row.match_id + '">' + esc(row.date) + "  " +
    esc(row.home_team) + "  " + esc(row.away_team) + " (" + esc(row.score) + ")</option>"
  ).join("");
  const cards = rows.map(row => {
    const status = row.needs_data
      ? '<span class="badge stale">Dati incompleti</span>'
      : '<span class="badge fresh">Coperta</span>';
    const sources = row.sources.length ? row.sources.map(source =>
      '<div class="other-source-item"><div><strong>' + esc(source.source_name) +
      '</strong>  <a href="' + esc(source.source_url) + '" target="_blank" rel="noopener">apri fonte</a>' +
      '<small>' + esc(source.source_title || "") + "</small></div>" +
      '<div><span class="badge ' + esc(source.verification_status) + '">' +
      esc(source.verification_status) + "</span> " +
      (source.confidence == null ? "" : esc(source.confidence) + "%") + "</div></div>"
    ).join("") : '<small>Nessuna fonte alternativa salvata.</small>';
    return '<article class="other-match-card"><div class="other-match-head"><div><strong>' +
      esc(row.home_team) + "  " + esc(row.away_team) + "</strong><small>" +
      esc(row.date) + "  " + esc(row.score) + "  " + esc(row.competition) +
      "</small></div><div>" + status + '<span class="appearance-count">' +
      row.appearance_count + " calciatori</span></div></div>" + sources + "</article>";
  }).join("");
  return '<div class="other-source-intro"><div><p class="eyebrow">FONTI ALTERNATIVE  ARCHIVIO SEPARATO</p>' +
    '<h2>Tabellini da verificare</h2><p>Salva la pagina originale e il testo che dimostra formazione o eventi. ' +
    "Questi dati non modificano ancora presenze e aggregati.</p></div></div>" +
    '<div class="other-source-layout"><div class="other-match-list">' + cards +
    '</div><form id="other-source-form" class="other-source-form"><h3>Aggiungi o aggiorna una fonte</h3>' +
    '<label>Partita<select id="other-match-id">' + options + "</select></label>" +
    '<label>Nome fonte<input id="other-source-name" required placeholder="Sito ufficiale, giornale locale&"></label>' +
    '<label>URL<input id="other-source-url" type="url" required placeholder="https://&"></label>' +
    '<label>Titolo pagina<input id="other-source-title"></label>' +
    '<label>Testo/prova originale<textarea id="other-evidence" rows="6" placeholder="Incolla qui il passaggio con formazione, sostituzioni, minuti e marcatori."></textarea></label>' +
    '<label>Dati strutturati JSON<textarea id="other-extracted" rows="9" placeholder=\'{"starters":[],"substitutions":[],"goals":[]}\'></textarea></label>' +
    '<div class="grid two"><label>Affidabilit %<input id="other-confidence" type="number" min="0" max="100"></label>' +
    '<label>Stato<select id="other-verification"><option value="draft">Da verificare</option><option value="verified">Verificata</option><option value="rejected">Scartata</option></select></label></div>' +
    '<label>Note<textarea id="other-notes" rows="3"></textarea></label>' +
    '<button class="primary" type="submit">Salva fonte</button></form></div>';
}

function bindOtherSourceActions() {
  const form = $("#other-source-form");
  if (!form) return;
  form.onsubmit = async event => {
    event.preventDefault();
    try {
      const raw = $("#other-extracted").value.trim();
      const extracted = raw ? JSON.parse(raw) : {};
      const confidenceRaw = $("#other-confidence").value;
      await api("/api/other-sources", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          match_id: Number($("#other-match-id").value),
          source_name: $("#other-source-name").value,
          source_url: $("#other-source-url").value,
          source_title: $("#other-source-title").value || null,
          evidence_text: $("#other-evidence").value || null,
          extracted_data: extracted,
          confidence: confidenceRaw === "" ? null : Number(confidenceRaw),
          verification_status: $("#other-verification").value,
          notes: $("#other-notes").value || null,
        }),
      });
      toast("Fonte alternativa salvata");
      await loadStatistics();
    } catch (error) {
      toast(error instanceof SyntaxError ? "Il JSON strutturato non  valido" : error.message);
    }
  };
}


const loadStatisticsBeforeOtherAggregate = loadStatistics;
loadStatistics = async function () {
  if (state.statsTab !== "other-sources-aggregate") {
    return loadStatisticsBeforeOtherAggregate();
  }
  const team = $("#stats-team").value;
  const target = $("#statistics-table");
  if (!team || team === "__all__") {
    target.innerHTML = '<div class="analysis-empty">Seleziona una squadra per gli aggregati da altre fonti.</div>';
    return;
  }
  target.innerHTML = '<div class="analysis-empty">Caricamento aggregati verificati...</div>';
  try {
    const rows = await api(
      "/api/other-sources/aggregate?team=" + encodeURIComponent(team) +
      "&season=" + encodeURIComponent(state.season)
    );
    target.innerHTML =
      '<div class="other-source-intro"><p class="eyebrow">SOLO DATI VERIFICATI E PROMOSSI</p>' +
      '<h2>Altre Fonti aggregate</h2><p>Questa vista resta separata dagli aggregati Diretta e API-Football.</p></div>' +
      table(rows, [
        ["Giocatore", "player", playerCell],
        ["Ruolo", "position"],
        ["PG", "appearances"],
        ["Tit.", "starts"],
        ["Minuti", "minutes"],
        ["Gol", "goals"],
        ["Assist", "assists"],
      ]);
    bindPlayerLinks();
  } catch (error) {
    target.innerHTML = '<div class="analysis-empty">' + esc(error.message) + "</div>";
  }
};

bindOtherSourceActions = function (rows) {
  const form = $("#other-source-form");
  if (!form) return;

  const cards = document.querySelectorAll(".other-match-card");
  cards.forEach((card, index) => {
    const row = rows[index];
    const button = document.createElement("button");
    button.type = "button";
    button.className = "other-search";
    button.textContent = "Cerca automaticamente";
    button.onclick = () => startOtherSourceSearch(row.match_id);
    card.querySelector(".other-match-head").appendChild(button);
  });

  const sources = rows.flatMap(row => row.sources);
  document.querySelectorAll(".other-source-item").forEach((item, index) => {
    const source = sources[index];
    const actions = document.createElement("div");
    actions.className = "other-source-actions";
    const edit = document.createElement("button");
    edit.type = "button";
    edit.textContent = "Rivedi";
    edit.onclick = () => fillOtherSourceForm(source);
    actions.appendChild(edit);
    if (source.verification_status === "verified" && !source.promoted_at) {
      const promote = document.createElement("button");
      promote.type = "button";
      promote.textContent = "Promuovi";
      promote.onclick = () => promoteOtherSource(source.id);
      actions.appendChild(promote);
    }
    item.appendChild(actions);
  });

  form.onsubmit = async event => {
    event.preventDefault();
    try {
      const raw = $("#other-extracted").value.trim();
      const extracted = raw ? JSON.parse(raw) : {};
      const confidenceRaw = $("#other-confidence").value;
      await api("/api/other-sources", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          match_id: Number($("#other-match-id").value),
          source_name: $("#other-source-name").value,
          source_url: $("#other-source-url").value,
          source_title: $("#other-source-title").value || null,
          evidence_text: $("#other-evidence").value || null,
          extracted_data: extracted,
          confidence: confidenceRaw === "" ? null : Number(confidenceRaw),
          verification_status: $("#other-verification").value,
          notes: $("#other-notes").value || null,
        }),
      });
      toast("Fonte alternativa salvata");
      await loadStatistics();
    } catch (error) {
      toast(error instanceof SyntaxError
        ? "Il JSON strutturato non e valido" : error.message);
    }
  };
};

function fillOtherSourceForm(source) {
  $("#other-match-id").value = source.match_id;
  $("#other-source-name").value = source.source_name || "";
  $("#other-source-url").value = source.source_url || "";
  $("#other-source-title").value = source.source_title || "";
  $("#other-evidence").value = source.evidence_text || "";
  $("#other-extracted").value = JSON.stringify(
    source.extracted_data || {}, null, 2
  );
  $("#other-confidence").value = source.confidence == null
    ? "" : source.confidence;
  $("#other-verification").value = source.verification_status || "draft";
  $("#other-notes").value = source.notes || "";
  $("#other-source-form").scrollIntoView({behavior: "smooth"});
}

async function startOtherSourceSearch(matchId) {
  try {
    const job = await api("/api/commands", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        command: "other-sources-search",
        arguments: String(matchId),
      }),
    });
    state.activeJob = job.id;
    toast("Ricerca multi-fonte avviata");
    showView("imports");
    await loadJobs();
    pollJob();
  } catch (error) {
    toast(error.message);
  }
}

async function promoteOtherSource(sourceId) {
  if (!confirm("Promuovere i dati verificati nelle presenze? I dati primari esistenti non saranno sovrascritti.")) {
    return;
  }
  try {
    const result = await api(
      "/api/other-sources/" + sourceId + "/promote",
      {method: "POST"}
    );
    toast(result.appearances_saved + " presenze promosse");
    await loadStatistics();
  } catch (error) {
    toast(error.message);
  }
}
