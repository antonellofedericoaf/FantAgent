const baseLoadStatistics = loadStatistics;

function applyStatisticsCompetition(params) {
  const value = $("#stats-competition").value;
  if (value === "official") params.set("official_only", "true");
  else if (value === "friendly") params.set("friendlies_only", "true");
  else if (value && value !== "all") params.set("competition", value);
  return params;
}
function advancedMetric(value, row, key, suffix = "") {
  if (value === null || value === undefined) return "-";
  const coverage = row[`${key}_sample_size`] ?? 0;
  const rendered = typeof value === "number"
    ? Math.round(value * 10) / 10 : value;
  return `<strong>${rendered}${suffix}</strong><small> · ${coverage}/${row.appearances} gare</small>`;
}

function sofaMatchValue(value, suffix = "") {
  if (value == null) return "-";
  return `${typeof value === "number" ? Math.round(value * 10) / 10 : value}${suffix}`;
}
function sofaMatchPercent(successful, attempted) {
  return attempted == null || !Number(attempted) ? "-"
    : `${Math.round(Number(successful || 0) / Number(attempted) * 1000) / 10}%`;
}
function sofaSortableTable(rows, columns) {
  return `<table class="sofa-sortable"><thead><tr>${columns.map((column, index) =>
    `<th data-column-index="${index}"><button type="button" class="sofa-sort-button">${esc(column[0])}<span></span></button></th>`
  ).join("")}</tr></thead><tbody>${rows.map(row => `<tr>${columns.map(column => {
    const value = row[column[1]];
    const sortValue = column[3] ? column[3](value, row) : value;
    const rendered = column[2] ? column[2](value, row) : esc(value);
    return `<td data-sort-value="${esc(sortValue == null ? "" : String(sortValue))}">${rendered}</td>`;
  }).join("")}</tr>`).join("")}</tbody></table>`;
}

function bindSofaHeaderSorts() {
  document.querySelectorAll(".sofa-sortable th").forEach(header => {
    header.querySelector("button").onclick = () => {
      const tableElement = header.closest("table");
      const index = Number(header.dataset.columnIndex);
      const previousIndex = Number(tableElement.dataset.sortIndex);
      const direction = previousIndex === index && tableElement.dataset.sortDirection === "desc"
        ? "asc" : "desc";
      tableElement.dataset.sortIndex = String(index);
      tableElement.dataset.sortDirection = direction;
      tableElement.querySelectorAll("th").forEach(item => {
        item.querySelector("span").textContent = "";
        item.classList.remove("sorted");
      });
      header.querySelector("span").textContent = direction === "desc" ? " ↓" : " ↑";
      header.classList.add("sorted");
      const body = tableElement.tBodies[0];
      [...body.rows].sort((left, right) => {
        const a = left.cells[index].dataset.sortValue;
        const b = right.cells[index].dataset.sortValue;
        if (a === "" || b === "") return a === b ? 0 : (a === "" ? 1 : -1);
        const numericA = Number(a), numericB = Number(b);
        const comparison = !Number.isNaN(numericA) && !Number.isNaN(numericB)
          ? numericA - numericB
          : a.localeCompare(b, "it", {numeric: true, sensitivity: "base"});
        return direction === "desc" ? -comparison : comparison;
      }).forEach(row => body.appendChild(row));
    };
  });
}

function sofaMatchCards(rows, leagueWide = false) {
  if (!rows.length) return '<div class="analysis-empty">Nessuna statistica SofaScore trovata con i filtri selezionati.</div>';
  const grouped = new Map();
  rows.forEach(row => {
    const key = row.match_id ?? `${row.kickoff_at || row.date}|${row.match}`;
    if (!grouped.has(key)) grouped.set(key, []);
    grouped.get(key).push(row);
  });
  const time = row => {
    const iso = Date.parse(row.kickoff_at || "");
    if (!Number.isNaN(iso)) return iso;
    const [d, m, y] = String(row.date || "").split(/[./-]/).map(Number);
    return d && m && y ? new Date(y < 100 ? y + 2000 : y, m - 1, d).getTime() : 0;
  };
  const matches = [...grouped.values()].sort((a, b) => time(b[0]) - time(a[0]));
  const player = ["Giocatore", "player", (v, r) => r.player_id ? `<a class="player-link" data-player-id="${r.player_id}" data-team="${esc(r.team || "")}">${esc(v)}</a>` : esc(v)];
  const identity = [player, ...(leagueWide ? [["Squadra","team"]] : []), ["Ruolo","position"]];
  const main = [...identity, ["Min.","minutes"], ["Gol","goals"], ["Rigori","penalty_goals"],
    ["Assist","assists"], ["Voto","rating"], ["Passaggi","passes_completed",(v,r)=>`${val(v)}/${val(r.passes_attempted)}`],
    ["Errati","passes_failed"], ["Chiave","key_passes"], ["Tiri","shots"], ["In porta","shots_on_target"],
    ["Contrasti","tackles"], ["Intercetti","interceptions"], ["Duelli","duels_won"], ["Parate","saves"]];
  const advanced = [...identity, ["Tocchi","touches",v=>sofaMatchValue(v)],
    ["Tocchi falliti","unsuccessful_touches",v=>sofaMatchValue(v)], ["Palle perse","possession_lost",v=>sofaMatchValue(v)],
    ["Persa sotto pressione","dispossessed",v=>sofaMatchValue(v)], ["Recuperi","ball_recoveries",v=>sofaMatchValue(v)],
    ["Dribbling","dribbles_attempted",(v,r)=>`${sofaMatchValue(r.dribbles_successful)} / ${sofaMatchValue(v)}`,(v,r)=>r.dribbles_successful],
    ["% dribbling","dribbles_attempted",(v,r)=>sofaMatchPercent(r.dribbles_successful,v),(v,r)=>v ? Number(r.dribbles_successful||0)/Number(v)*100 : null],
    ["Falli fatti","fouls_committed",v=>sofaMatchValue(v)], ["Falli subiti","fouls_suffered",v=>sofaMatchValue(v)],
    ["Passaggi chiave","key_passes",v=>sofaMatchValue(v)],
    ["Cross","crosses_attempted",(v,r)=>`${sofaMatchValue(r.crosses_accurate)} / ${sofaMatchValue(v)}`,(v,r)=>r.crosses_accurate],
    ["% cross","crosses_attempted",(v,r)=>sofaMatchPercent(r.crosses_accurate,v),(v,r)=>v ? Number(r.crosses_accurate||0)/Number(v)*100 : null],
    ["Metri in conduzione","carry_distance",v=>sofaMatchValue(v," m")]];
  return `<div class="sofa-match-intro">Clicca su una partita per vedere le statistiche dei calciatori.</div><div class="sofa-match-list">${matches.map((rows,i)=>{
    const m=rows[0]; return `<details class="sofa-match-card"${!leagueWide&&!i?" open":""}><summary class="sofa-match-summary">
      <span><strong>${esc(m.match||"Partita")}</strong><small>${esc(m.date||"")}${m.competition?` · ${esc(m.competition)}`:""}</small></span>
      <span class="sofa-match-count">${rows.length} calciatori</span></summary><div class="sofa-match-body">
      <section class="sofa-detail-section"><h3>Statistiche principali</h3><div class="table-scroll">${sofaSortableTable(rows,main)}</div></section>
      <section class="sofa-detail-section"><h3>Dettagli avanzati</h3><div class="table-scroll">${sofaSortableTable(rows,advanced)}</div></section>
      </div></details>`;}).join("")}</div>`;
}


function configureStatisticsSort(tab) {
  let choices;
  if (tab === "sofa-details") {
    choices = [
      ["touches", "Tocchi"], ["unsuccessful_touches", "Tocchi falliti"],
      ["possession_lost", "Palle perse"], ["dispossessed", "Palle perse sotto pressione"],
      ["ball_recoveries", "Palle recuperate"], ["dribbles_attempted", "Dribbling tentati"],
      ["dribbles_successful", "Dribbling riusciti"], ["dribble_accuracy", "% dribbling"],
      ["fouls_committed", "Falli fatti"], ["fouls_suffered", "Falli subiti"],
      ["key_passes", "Passaggi chiave"], ["crosses_attempted", "Cross tentati"],
      ["crosses_accurate", "Cross riusciti"], ["cross_accuracy", "% cross"],
      ["carry_distance", "Metri in conduzione"],
    ];
  } else if (["sofa", "sofa-aggregate"].includes(tab)) {
    choices = [
      ...(tab === "sofa-aggregate" ? [["appearances", "Presenze"]] : [["date", "Data"]]),
      ["player", "Giocatore"], ["position", "Ruolo"],
      ["minutes", "Minuti"], ["goals", "Gol"], ["penalty_goals", "Gol su rigore"], ["assists", "Assist"],
      ["rating", tab === "sofa-aggregate" ? "Voto medio" : "Voto"],
      ...(tab === "sofa-aggregate" ? [["rating_sample_size", "Partite con voto"]] : []),
      ["passes_attempted", "Passaggi tentati"],
      ["passes_completed", "Passaggi completati"],
      ["passes_failed", "Passaggi errati"],
      ...(tab === "sofa-aggregate" ? [["pass_accuracy", "Precisione passaggi"]] : []),
      ["key_passes", "Passaggi chiave"], ["shots", "Tiri"],
      ...(tab === "sofa" ? [
        ["touches", "Tocchi"], ["unsuccessful_touches", "Tocchi falliti"],
        ["possession_lost", "Palle perse"], ["dispossessed", "Palle perse sotto pressione"],
        ["ball_recoveries", "Palle recuperate"], ["dribbles_attempted", "Dribbling tentati"],
        ["dribbles_successful", "Dribbling riusciti"], ["fouls_committed", "Falli fatti"],
        ["fouls_suffered", "Falli subiti"], ["crosses_attempted", "Cross tentati"],
        ["crosses_accurate", "Cross riusciti"], ["carry_distance", "Metri in conduzione"],
      ] : []),
      ["shots_on_target", "Tiri in porta"], ["tackles", "Contrasti"],
      ["interceptions", "Intercetti"], ["duels_won", "Duelli vinti"],
      ["saves", "Parate"],
      ...(tab === "sofa-aggregate" ? [
        ["shot_accuracy", "Precisione tiri"],
        ["shot_conversion", "Realizzazione"],
      ] : []),
    ];
  } else {
    choices = [
      ["minutes", "Minuti"], ["appearances", "Presenze"],
      ["starts", "Titolarità"], ["position", "Ruolo"],
      ["goals", "Gol"], ["penalty_goals", "Gol su rigore"], ["rating", "Voto"], ["saves", "Parate"],
    ];
  }
  const select = $("#stats-sort");
  const previous = select.value;
  select.innerHTML = choices.map(([value, label]) =>
    `<option value="${value}">${label}</option>`
  ).join("");
  select.value = choices.some(([value]) => value === previous)
    ? previous : (
      tab === "sofa-details" ? "touches"
        : (["sofa", "sofa-aggregate"].includes(tab) ? "rating" : "minutes")
    );
}

loadStatistics = async function () {
  configureStatisticsSort(state.statsTab);
  if (!["summary", "season-matches", "calendar", "sofa", "sofa-aggregate", "sofa-details"].includes(
    state.statsTab
  )) {
    return baseLoadStatistics();
  }
  const team = $("#stats-team").value;
  const scope = $("#stats-scope").value;
  $("#statistics-table").parentElement.classList.toggle("sofa-card-container", state.statsTab === "sofa");
  $("#statistics-table").innerHTML =
    '<div class="analysis-empty">Caricamento statistiche…</div>';
  try {
    if (state.statsTab === "sofa") {
      const leagueWide = team === "__all__";
      $("#statistics-table").parentElement.classList.add("sofa-card-container");
      if (!leagueWide) {
        const detail = await api(
          `/api/teams/${encodeURIComponent(team)}?season=${state.season}`
        );
        detail.roster.forEach(player => state.playerMap[player.name] = player.id);
      }
      const params = new URLSearchParams({
        season: state.season, sort_by: $("#stats-sort").value,
        order: $("#stats-order").value, limit: "5000",
      });
      if (!leagueWide) params.set("team", team);
      applyStatisticsCompetition(params);

      if ($("#stats-player").value) params.set("player_name", $("#stats-player").value);
      const statsUrl = leagueWide
        ? "/api/leagues/serie-a/sofascore/stats"
        : "/api/sofascore/stats";
      let rows = (await api(`${statsUrl}?${params}`))
        .filter(row => Number(row.minutes || 0) > 0);
      const position = $("#stats-position").value;
      if (position) rows = rows.filter(row => matchPositionGroup(row.position) === position);
      $("#statistics-table").innerHTML = sofaMatchCards(rows, leagueWide);
      bindPlayerLinks();
      bindSofaHeaderSorts();
      return;
    }

    if (["sofa-aggregate", "sofa-details"].includes(state.statsTab)) {
      const leagueWide = team === "__all__";
      const sortBy = $("#stats-sort").value;
      const params = new URLSearchParams({
        season: state.season, sort_by: sortBy,
        order: $("#stats-order").value,
      });
      if (!leagueWide) params.set("team", team);
      applyStatisticsCompetition(params);

      if ($("#stats-player").value) {
        params.set("player_name", $("#stats-player").value);
      }
      const aggregateUrl = leagueWide
        ? "/api/leagues/serie-a/sofascore/aggregate"
        : "/api/sofascore/stats/aggregate";
      let rows = await api(`${aggregateUrl}?${params}`);
      const position = $("#stats-position").value;
      if (position) {
        rows = rows.filter(row => matchPositionGroup(row.position) === position);
      }
      const identityColumns = [
        ["Giocatore", "player", (value, row) => row.player_id
          ? `<a class="player-link" data-player-id="${row.player_id}" data-team="${esc(row.team || team)}">${esc(value)}</a>`
          : playerCell(value)],
        ["Ruolo", "position"],
        ["PG", "appearances"],
        ["Minuti", "minutes"],
        ...(leagueWide ? [["Squadra", "team"]] : []),
      ];
      const standardColumns = [
        ...identityColumns, ["Gol", "goals"],
        ["Rigori", "penalty_goals"],
        ["Assist", "assists"],
        ["Voto medio", "rating"],
        ["Partite con voto", "rating_sample_size"],
        ["Passaggi", "passes_completed", (value, row) => `${val(value)}/${val(row.passes_attempted)}`],
        ["Precisione", "pass_accuracy", value => value == null ? "-" : `${value}%`],
        ["Errati", "passes_failed"],
        ["Chiave", "key_passes"],
        ["Tiri", "shots"],
        ["In porta", "shots_on_target"],
        ["Precisione tiri", "shot_accuracy", value => value == null ? "-" : `${value}%`],
        ["Realizzazione", "shot_conversion", value => value == null ? "-" : `${value}%`],
        ["Contrasti", "tackles"],
        ["Intercetti", "interceptions"],
        ["Duelli", "duels_won"],
        ["Parate", "saves"],
      ];
      const detailColumns = [
        ...identityColumns,
        ["Tocchi", "touches", (value, row) => advancedMetric(value, row, "touches")],
        ["Tocchi falliti", "unsuccessful_touches", (value, row) => advancedMetric(value, row, "unsuccessful_touches")],
        ["Palle perse", "possession_lost", (value, row) => advancedMetric(value, row, "possession_lost")],
        ["Persa sotto pressione", "dispossessed", (value, row) => advancedMetric(value, row, "dispossessed")],
        ["Recuperi", "ball_recoveries", (value, row) => advancedMetric(value, row, "ball_recoveries")],
        ["Dribbling", "dribbles_attempted", (value, row) => `${advancedMetric(row.dribbles_successful, row, "dribbles_attempted")} / ${val(value)}`],
        ["% dribbling", "dribble_accuracy", value => value == null ? "-" : `${value}%`],
        ["Falli fatti", "fouls_committed", (value, row) => advancedMetric(value, row, "fouls_committed")],
        ["Falli subiti", "fouls_suffered", (value, row) => advancedMetric(value, row, "fouls_suffered")],
        ["Passaggi chiave", "key_passes", (value, row) => advancedMetric(value, row, "key_passes")],
        ["Cross", "crosses_attempted", (value, row) => `${advancedMetric(row.crosses_accurate, row, "crosses_attempted")} / ${val(value)}`],
        ["% cross", "cross_accuracy", value => value == null ? "-" : `${value}%`],
        ["Metri in conduzione", "carry_distance", (value, row) => advancedMetric(value, row, "carry_distance", " m")],
      ];
      $("#statistics-table").innerHTML = table(
        rows,
        state.statsTab === "sofa-details" ? detailColumns : standardColumns,
      );
      bindPlayerLinks();
      return;
    }

    if (state.statsTab === "summary") {
      const {p} = statsParams();
      p.set("sort_by", $("#stats-sort").value);
      if ($("#stats-position").value) {
        p.set("position", $("#stats-position").value);
      }
      if (team !== "__all__") {
        const detail = await api(
          `/api/teams/${encodeURIComponent(team)}?season=${state.season}`
        );
        detail.roster.forEach(
          player => state.playerMap[player.name] = player.id
        );
      }
      const summaryUrl = team === "__all__"
        ? `/api/leagues/${encodeURIComponent("Serie A")}/summary?${p}`
        : `/api/teams/${encodeURIComponent(team)}/summary?${p}`;
      let rows = await api(
        summaryUrl
      );
      rows = sortSummaryRows(rows);
      const columns = [
        ["Giocatore", "player", (value, row) => row.player_id
          ? `<a class="player-link" data-player-id="${row.player_id}">${esc(value)}</a>`
          : playerCell(value)],
        ...(team === "__all__" ? [["Squadra", "team"]] : []),
        ["Ruolo", "position"],
        ["Nuovo", "is_new_signing", value => value ? "Sì" : "No"],
        ["Provenienza", "from_team"],
        ["Partite squadra", "team_matches"],
        ["PG", "appearances"],
        ["Tit.", "starts"],
        ["Sub.", "substitute_appearances"],
        ["Minuti", "minutes"],
        ["Partite con min.", "minutes_sample_size"],
        ["Copertura min.", "minutes_coverage",
          value => value == null ? "-" : `${value}%`],
        ["Media min.", "average_minutes"],
        ["% tit.", "starter_percentage"],
        ["Gol", "goals"],
        ["Rigori", "penalty_goals"],
        ["Assist", "assists"],
        ["Voto", "average_rating"],
        ["Parate", "saves"],
        ["Stato", "current_status"],
        ["Saltate", "missed_matches"],
        ["Scelta tecnica", "missed_technical_choice"],
        ["Infortunio", "missed_injured"],
        ["Squalifica", "missed_suspended"],
        ["Non convocato", "missed_not_called"],
        ["Panchina n.e.", "missed_unused_bench"],
      ];
      $("#statistics-table").innerHTML = table(rows, columns);
      bindPlayerLinks();
      return;
    }

    if (team === "__all__") {
      $("#statistics-table").innerHTML =
        '<div class="analysis-empty">Seleziona una squadra per consultare partite e calendario. “Tutta Serie A” è disponibile nel Riepilogo stagione.</div>';
      return;
    }

    if (state.statsTab === "season-matches") {
      const params = new URLSearchParams({
        season: state.season,
        scope,
      });
      applyStatisticsCompetition(params);

      const rows = await api(
        `/api/teams/${encodeURIComponent(team)}/season-matches?${params}`
      );
      $("#statistics-table").innerHTML = table(rows, [
        ["Data", "date"],
        ["Partita", "home_team",
          (value, row) =>
            `<button class="match-link" data-match-id="${row.match_id}">` +
            `${esc(row.home_team)} – ${esc(row.away_team)}</button>`],
        ["Risultato", "score"],
        ["Campo", "match_id", value => `<button class="pitch-link" data-match-id="${value}" title="Disposizione in campo">⚽</button>`],
        ["Competizione", "competition"],
        ["Giocatori", "players"],
        ["Stats avanzate", "players_with_advanced_stats"],
        ["Fonte", "source"],
      ]);
      document.querySelectorAll(".match-link").forEach(
        button => button.onclick = () => openMatchDetail(button.dataset.matchId)
      );
      document.querySelectorAll(".pitch-link").forEach(
        button => button.onclick = () => openMatchPitch(button.dataset.matchId)
      );
      return;
    }

    const params = new URLSearchParams({
      season: state.season,
      scope,
    });
    applyStatisticsCompetition(params);
    const rows = await api(
      `/api/teams/${encodeURIComponent(team)}/fixtures?${params}`
    );
    $("#statistics-table").innerHTML = table(rows, [
      ["Data", "date"],
      ["Orario", "kickoff_at"],
      ["Partita", "home_team",
        (value, row) =>
          `${esc(row.home_team)} – ${esc(row.away_team)}`],
      ["Competizione", "competition"],
      ["Tipo", "is_friendly",
        value => value ? "Amichevole" : "Ufficiale"],
      ["Fonte", "source"],
    ]);
  } catch (error) {
    $("#statistics-table").innerHTML =
      `<div class="analysis-empty">${esc(error.message)}</div>`;
  }
};

async function openMatchDetail(matchId) {
  const modal = $("#player-modal");
  modal.classList.add("open");
  $("#player-content").innerHTML = '<div class="analysis-empty">Caricamento partita…</div>';
  try {
    const match = await api(`/api/matches/${matchId}`);
    const formations = match.lineups.length
      ? match.lineups.map(row => `${esc(row.team)}: <strong>${esc(row.formation)}</strong>${row.inferred ? " (ultimo modulo noto)" : ""}`).join(" · ")
      : "Formazioni non disponibili";
    $("#player-content").innerHTML = `
      <div class="player-header"><div><p class="eyebrow">${esc(match.competition)} · ${esc(match.date)}</p><h1>${esc(match.home_team)} ${esc(match.score)} ${esc(match.away_team)}</h1><p>${formations}</p></div>${match.data_quality?.warning ? '<p class="alert stale">'+esc(match.data_quality.warning)+' Sono disponibili '+val(match.data_quality.player_count)+' giocatori.</p>' : ""}</div>
      <article class="panel table-scroll"><p class="eyebrow">GIOCATORI E STATISTICHE</p>
        <div class="filters match-filters">
          <label>Giocatore<input id="match-player-filter" placeholder="Tutti"></label>
          <label>Squadra<select id="match-team-filter"><option value="">Tutte</option>${[...new Set(match.players.map(row => row.team).filter(Boolean))].sort().map(team => `<option>${esc(team)}</option>`).join("")}</select></label>
          <label>Ruolo<select id="match-position-filter"><option value="">Tutti</option><option value="goalkeeper">Portieri</option><option value="defender">Difensori</option><option value="midfielder">Centrocampisti</option><option value="forward">Attaccanti</option></select></label>
          <label>Impiego<select id="match-starter-filter"><option value="">Tutti</option><option value="starter">Titolari</option><option value="bench">Panchina</option></select></label>
          <label>Ordina<select id="match-sort"><option value="position">Ruolo</option><option value="player">Nome</option><option value="minutes">Minuti</option><option value="rating">Voto</option><option value="goals">Gol</option><option value="assists">Assist</option><option value="passes_completed">Passaggi</option><option value="shots">Tiri</option><option value="tackles">Contrasti</option><option value="saves">Parate</option></select></label>
          <label>Direzione<select id="match-order"><option value="asc">Crescente</option><option value="desc">Decrescente</option></select></label>
        </div><div id="match-player-table"></div>
      </article>`;
    const refresh = () => renderMatchPlayers(match.players);
    ["match-player-filter", "match-team-filter", "match-position-filter", "match-starter-filter", "match-sort", "match-order"].forEach(id => document.querySelector(`#${id}`).oninput = refresh);
    refresh();
  } catch (error) {
    $("#player-content").innerHTML = `<div class="analysis-empty">${esc(error.message)}</div>`;
  }
}

async function openMatchPitch(matchId) {
  const modal = $("#player-modal");
  modal.classList.add("open");
  $("#player-content").innerHTML = '<div class="analysis-empty">Caricamento disposizione…</div>';
  try {
    const [match, tacticalRoles] = await Promise.all([
      api(`/api/matches/${matchId}`),
      api("/api/tactical-roles").catch(() => []),
    ]);
    const tacticalById = new Map(tacticalRoles.map(role => [String(role.player_id), role]));
    match.players = match.players.map(player => {
      const tactical = tacticalById.get(String(player.player_id));
      return tactical ? {
        ...player,
        tactical_primary: tactical.primary_position || tactical.fotmob_primary,
        tactical_positions: tactical.positions || [tactical.fotmob_primary, ...(tactical.fotmob_alternatives || [])].filter(Boolean),
        general_role: tactical.position || player.general_role,
      } : player;
    });
    $("#player-content").innerHTML = `<div class="player-header"><div><p class="eyebrow">DISPOSIZIONE IN CAMPO · ${esc(match.date)}</p><h1>${esc(match.home_team)} ${esc(match.score)} ${esc(match.away_team)}</h1></div></div>${renderHistoricalPitch(match)}`;
    bindPlayerLinks();
  } catch (error) {
    $("#player-content").innerHTML = `<div class="analysis-empty">${esc(error.message)}</div>`;
  }
}

function historicalRoleText(player) {
  return [player.tactical_primary, ...(player.tactical_positions || []), player.position, player.general_role]
    .map(value => typeof value === "object" ? JSON.stringify(value) : String(value || ""))
    .join(" ").toLowerCase();
}

function historicalRoleGroup(player) {
  const role = historicalRoleText(player);
  if (/goalkeeper|portier/.test(role) || /^[gp]$/.test(String(player.position || "").toLowerCase())) return "goalkeeper";
  if (/defender|difens|terzino|centre[_-]back|full[_-]back|left[_-]back|right[_-]back|wing[_-]back/.test(role) || String(player.position || "").toLowerCase() === "d") return "defender";
  if (/forward|attacc|punta|ala|striker/.test(role) || /^[af]$/.test(String(player.position || "").toLowerCase())) return "forward";
  if (/midfield|centrocamp|mediano|trequart/.test(role) || /^[cm]$/.test(String(player.position || "").toLowerCase())) return "midfielder";
  return "unknown";
}

function historicalSideRank(player) {
  const role = historicalRoleText(player);
  if (/sinistr|left/.test(role)) return 0;
  if (/destr|right/.test(role)) return 2;
  return 1;
}

function historicalSlotLines(formation) {
  const known = {
    "3-4-3": [["goalkeeper"], ["left_centre_back", "centre_back", "right_centre_back"], ["left_midfield", "central_midfield", "central_midfield", "right_midfield"], ["left_winger", "centre_forward", "right_winger"]],
    "3-4-2-1": [["goalkeeper"], ["left_centre_back", "centre_back", "right_centre_back"], ["left_midfield", "central_midfield", "central_midfield", "right_midfield"], ["left_attacking", "right_attacking"], ["centre_forward"]],
    "3-4-1-2": [["goalkeeper"], ["left_centre_back", "centre_back", "right_centre_back"], ["left_midfield", "central_midfield", "central_midfield", "right_midfield"], ["attacking_midfield"], ["left_forward", "right_forward"]],
    "3-5-2": [["goalkeeper"], ["left_centre_back", "centre_back", "right_centre_back"], ["left_midfield", "central_midfield", "central_midfield", "central_midfield", "right_midfield"], ["left_forward", "right_forward"]],
    "4-2-3-1": [["goalkeeper"], ["left_back", "left_centre_back", "right_centre_back", "right_back"], ["central_midfield", "central_midfield"], ["left_attacking", "attacking_midfield", "right_attacking"], ["centre_forward"]],
    "4-3-1-2": [["goalkeeper"], ["left_back", "left_centre_back", "right_centre_back", "right_back"], ["left_central_midfield", "central_midfield", "right_central_midfield"], ["attacking_midfield"], ["left_forward", "right_forward"]],
    "4-3-2-1": [["goalkeeper"], ["left_back", "left_centre_back", "right_centre_back", "right_back"], ["left_central_midfield", "central_midfield", "right_central_midfield"], ["left_attacking", "right_attacking"], ["centre_forward"]],
    "4-3-3": [["goalkeeper"], ["left_back", "left_centre_back", "right_centre_back", "right_back"], ["left_central_midfield", "central_midfield", "right_central_midfield"], ["left_winger", "centre_forward", "right_winger"]],
    "5-3-2": [["goalkeeper"], ["left_back", "left_centre_back", "centre_back", "right_centre_back", "right_back"], ["left_central_midfield", "central_midfield", "right_central_midfield"], ["left_forward", "right_forward"]],
    "4-1-4-1": [["goalkeeper"], ["left_back", "left_centre_back", "right_centre_back", "right_back"], ["defensive_midfield"], ["left_midfield", "central_midfield", "central_midfield", "right_midfield"], ["centre_forward"]],
    "4-4-2": [["goalkeeper"], ["left_back", "left_centre_back", "right_centre_back", "right_back"], ["left_midfield", "central_midfield", "central_midfield", "right_midfield"], ["left_forward", "right_forward"]],
  };
  return known[String(formation || "")] || null;
}

function historicalAcceptedRoles(slot) {
  const map = {
    goalkeeper: ["goalkeeper"],
    left_centre_back: ["centre_back", "left_back"],
    centre_back: ["centre_back"],
    right_centre_back: ["centre_back", "right_back"],
    left_back: ["left_back", "left_wing_back"],
    right_back: ["right_back", "right_wing_back"],
    left_midfield: ["left_midfield", "left_wing_back", "left_winger"],
    right_midfield: ["right_midfield", "right_wing_back", "right_winger"],
    central_midfield: ["central_midfield", "defensive_midfield", "attacking_midfield"],
    defensive_midfield: ["defensive_midfield", "central_midfield"],
    left_central_midfield: ["central_midfield", "left_midfield", "defensive_midfield"],
    right_central_midfield: ["central_midfield", "right_midfield", "defensive_midfield"],
    attacking_midfield: ["attacking_midfield", "second_striker", "central_midfield"],
    left_attacking: ["attacking_midfield", "left_winger", "second_striker"],
    right_attacking: ["attacking_midfield", "right_winger", "second_striker"],
    left_winger: ["left_winger", "attacking_midfield", "second_striker"],
    right_winger: ["right_winger", "attacking_midfield", "second_striker"],
    centre_forward: ["centre_forward", "second_striker"],
    left_forward: ["centre_forward", "second_striker", "left_winger"],
    right_forward: ["centre_forward", "second_striker", "right_winger"],
  };
  return map[slot] || [];
}

function historicalRoleValues(player) {
  const primary = String(player.tactical_primary || "").toLowerCase();
  const alternatives = [...new Set((player.tactical_positions || []).map(value => String(value || "").toLowerCase()).filter(value => value && value !== primary))];
  return {primary, alternatives};
}

function historicalSlotGroup(slot) {
  if (slot === "goalkeeper") return "goalkeeper";
  if (/back/.test(slot)) return "defender";
  if (/forward|winger|attacking/.test(slot)) return "forward";
  return "midfielder";
}

function historicalSlotCost(player, slot) {
  const accepted = historicalAcceptedRoles(slot);
  const {primary, alternatives} = historicalRoleValues(player);
  let cost;
  const primaryIndex = accepted.indexOf(primary);
  if (primary && primaryIndex >= 0) cost = primaryIndex * 3;
  else {
    const alternativeIndex = alternatives.findIndex(role => accepted.includes(role));
    const acceptedAlternativeIndex = alternativeIndex >= 0
      ? accepted.indexOf(alternatives[alternativeIndex]) : -1;
    if (alternativeIndex >= 0) cost = 6 + alternativeIndex + Math.max(0, acceptedAlternativeIndex);
    else if (historicalRoleGroup(player) === historicalSlotGroup(slot)) cost = 12;
    else if (historicalRoleGroup(player) === "unknown") cost = 22;
    else cost = 45;
  }
  const roleText = [primary, ...alternatives].join(" ");
  if (/left|sinistr/.test(slot) && /right|destr/.test(roleText) && !/left|sinistr/.test(roleText)) cost += 30;
  if (/right|destr/.test(slot) && /left|sinistr/.test(roleText) && !/right|destr/.test(roleText)) cost += 30;
  if (!/left|right|sinistr|destr/.test(slot) && /left|right|sinistr|destr/.test(primary)) cost += 5;
  return cost;
}

function historicalArrange(starters, formation) {
  const slotLines = historicalSlotLines(formation);
  if (!slotLines || starters.length < 11) return null;
  const slots = slotLines.flat();
  const memo = new Map();
  const solve = (index, mask) => {
    if (index === slots.length) return {cost: 0, choices: []};
    const key = `${index}:${mask}`;
    if (memo.has(key)) return memo.get(key);
    let best = {cost: Infinity, choices: []};
    starters.forEach((player, playerIndex) => {
      if (mask & (1 << playerIndex)) return;
      const tail = solve(index + 1, mask | (1 << playerIndex));
      const cost = historicalSlotCost(player, slots[index]) + tail.cost;
      if (cost < best.cost) best = {cost, choices: [playerIndex, ...tail.choices]};
    });
    memo.set(key, best);
    return best;
  };
  const assignment = solve(0, 0).choices.map(index => starters[index]);
  let offset = 0;
  return slotLines.map(line => {
    const players = assignment.slice(offset, offset + line.length);
    offset += line.length;
    return players.reverse();
  });
}

function historicalReplacementMap(starters, substitutes) {
  const unique = [...new Map(substitutes.map(player => [player.player_id || String(player.player || "").toLowerCase(), player])).values()];
  const assigned = new Set();
  const result = new Map();
  unique.forEach(substitute => {
    const entryMinute = substitute.substituted_in_minute ?? (
      substitute.minutes != null && substitute.minutes > 0
        ? Math.max(0, 90 - Number(substitute.minutes))
        : null
    );
    if (entryMinute == null) return;
    const candidates = starters.filter(starter => {
      const key = starter.player_id || starter.player;
      const out = starter.substituted_out_minute ?? starter.minutes;
      return !assigned.has(key) && Number(out) === Number(entryMinute);
    }).sort((left, right) => {
      const leftSame = historicalRoleGroup(left) === historicalRoleGroup(substitute) ? 0 : 1;
      const rightSame = historicalRoleGroup(right) === historicalRoleGroup(substitute) ? 0 : 1;
      return leftSame - rightSame;
    });
    if (!candidates.length) return;
    const starter = candidates[0];
    const key = starter.player_id || starter.player;
    assigned.add(key);
    result.set(key, {...substitute, display_entry_minute: entryMinute});
  });
  return result;
}

function historicalEventIcons(player) {
  const goals = Number(player.goals || 0);
  const penaltyGoals = Math.min(goals, Number(player.penalty_goals || 0));
  const openPlayGoals = Math.max(0, goals - penaltyGoals);
  const assists = Number(player.assists || 0);
  const goalIcon = openPlayGoals > 0 ? `<span class="match-event-icon goal-icon" title="${openPlayGoals === 1 ? "1 gol" : `${openPlayGoals} gol`}">⚽${openPlayGoals > 1 ? `×${openPlayGoals}` : ""}</span>` : "";
  const penaltyIcon = penaltyGoals > 0 ? `<span class="match-event-icon penalty-goal-icon" title="${penaltyGoals === 1 ? "1 gol su rigore" : `${penaltyGoals} gol su rigore`}">🥅${penaltyGoals > 1 ? `×${penaltyGoals}` : ""}</span>` : "";
  const assistIcon = assists > 0 ? `<span class="match-event-icon assist-icon" title="${assists === 1 ? "1 assist" : `${assists} assist`}">A${assists > 1 ? `×${assists}` : ""}</span>` : "";
  return goalIcon + penaltyIcon + assistIcon;
}
function historicalTeamKey(value) {
  return String(value || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/\((ita|eng|esp|fra|ger)\)/g, "").replace(/\s+/g, " ").trim();
}

function renderHistoricalPitch(match) {
  if (!match.lineups?.length) {
    return '<article class="panel historical-lineup"><p class="eyebrow">DISPOSIZIONE IN CAMPO</p><div class="analysis-empty">Modulo non disponibile nelle fonti salvate.</div></article>';
  }
  const visibleLineups = match.lineups.filter(lineup => match.players.some(player =>
    player.starter && historicalTeamKey(player.team) === historicalTeamKey(lineup.team)
  ));
  const boards = visibleLineups.map(lineup => {
    const sameTeam = player => historicalTeamKey(player.team) === historicalTeamKey(lineup.team);
    const starters = match.players.filter(player => player.starter && sameTeam(player));
    const substitutes = match.players.filter(player => !player.starter && sameTeam(player));
    const lines = starters.length >= 11 ? historicalArrange(starters, lineup.formation) : null;
    if (!lines) {
      return `<div><h3>${esc(lineup.team)} · ${esc(lineup.formation || "modulo non disponibile")}</h3><div class="analysis-empty">Formazione incompleta: ${starters.length}/11 titolari.</div></div>`;
    }
    const replacements = historicalReplacementMap(starters, substitutes);
    const pitch = lines.map(players => `<div class="pitch-line"><div class="pitch-players">${players.map(player => {
      const key = player.player_id || player.player;
      const replacement = replacements.get(key);
      const out = player.substituted_out_minute ?? (replacement ? player.minutes : null);
      const minute = player.minutes == null ? "minuti n.d." : `${player.minutes} min`;
      const classes = `pitch-player historical-player${player.player_id ? " player-link" : ""}`;
      return `<div class="${classes}" data-player-id="${player.player_id || ""}" data-team="${esc(player.team || "")}"><strong>${esc(player.player)}<span class="match-event-icons">${historicalEventIcons(player)}</span></strong><span>${esc(minute)}${out != null ? " ↓" : ""}</span>${replacement ? `<small class="pitch-substitute">↑ ${esc(replacement.player)}<span class="match-event-icons substitute-event-icons">${historicalEventIcons(replacement)}</span> · ${replacement.minutes == null ? "minuti n.d." : `${replacement.minutes} min`} (IN ${replacement.display_entry_minute}')</small>` : ""}</div>`;
    }).join("")}</div></div>`).join("");
    return `<div class="historical-team"><h3>${esc(lineup.team)} · ${esc(lineup.formation)}${lineup.inferred ? " · ultimo modulo noto" : ""}</h3><div class="football-pitch historical-pitch">${pitch}</div></div>`;
  }).join("");
  return `<article class="panel historical-lineup"><p class="eyebrow">DISPOSIZIONE IN CAMPO</p><div class="historical-boards">${boards}</div></article>`;
}
function matchPositionGroup(value) {
  const normalized = String(value || "").toLowerCase();
  if (["g", "p"].includes(normalized) || /port|goalkeeper/.test(normalized)) return "goalkeeper";
  if (normalized === "d" || /dif|defender|back/.test(normalized)) return "defender";
  if (["c", "m"].includes(normalized) || /centr|midfield/.test(normalized)) return "midfielder";
  if (["a", "f"].includes(normalized) || /att|forward|striker/.test(normalized)) return "forward";
  return "other";
}

function renderMatchPlayers(players) {
  const search = $("#match-player-filter").value.trim().toLowerCase();
  const team = $("#match-team-filter").value;
  const position = $("#match-position-filter").value;
  const employment = $("#match-starter-filter").value;
  const sortBy = $("#match-sort").value;
  const direction = $("#match-order").value === "desc" ? -1 : 1;
  const positionRank = {
    goalkeeper: 0, defender: 1, midfielder: 2, forward: 3, other: 4,
  };
  const teamRank = new Map();
  players.forEach(row => {
    if (!teamRank.has(row.team)) teamRank.set(row.team, teamRank.size);
  });
  const rows = players.filter(row => (
    (!search || row.player.toLowerCase().includes(search))
    && (!team || row.team === team)
    && (!position || matchPositionGroup(row.position) === position)
    && (!employment
      || (employment === "starter" && row.starter)
      || (employment === "bench" && !row.starter))
  )).sort((left, right) => {
    const teamDifference = (
      (teamRank.get(left.team) ?? 99)
      - (teamRank.get(right.team) ?? 99)
    );
    if (teamDifference) return teamDifference;
    let a = sortBy === "position"
      ? positionRank[matchPositionGroup(left.position)]
      : left[sortBy];
    let b = sortBy === "position"
      ? positionRank[matchPositionGroup(right.position)]
      : right[sortBy];
    if (a == null && b == null) return left.player.localeCompare(right.player);
    if (a == null) return 1;
    if (b == null) return -1;
    if (typeof a === "string") {
      return a.localeCompare(b, "it", {sensitivity: "base"}) * direction;
    }
    const difference = (a - b) * direction;
    if (difference) return difference;
    if (sortBy === "position") {
      return (
        (left.lineup_order ?? 999)
        - (right.lineup_order ?? 999)
      );
    }
    return left.player.localeCompare(right.player);
  });
  $("#match-player-table").innerHTML = table(rows, [
    ["Giocatore", "player", (value, row) => row.player_id
      ? `<a class="player-link" data-player-id="${row.player_id}" data-team="${esc(row.team || "")}">${esc(value)}</a>` : esc(value)],
    ["Squadra", "team"],
    ["Ruolo", "position"],
    ["Tit.", "starter", value => value ? "Sì" : "No"],
    ["Min.", "minutes"],
    ["Voto", "rating"],
    ["Gol", "goals"],
    ["Assist", "assists"],
    ["Gialli", "yellow_cards"],
    ["Rossi", "red_cards"],
    ["Parate", "saves"],
    ["Passaggi", "passes_completed",
      (value, row) => `${val(value)}/${val(row.passes_attempted)}`],
    ["Chiave", "key_passes"],
    ["Tiri", "shots"],
    ["In porta", "shots_on_target"],
    ["Contrasti", "tackles"],
    ["Intercetti", "interceptions"],
    ["Duelli", "duels_won"],
    ["Fonte", "source"],
  ]);
  bindPlayerLinks();
}

$("#load-stats").onclick = loadStatistics;

openPlayer = async function (id, season = state.season) {
  const modal = $("#player-modal");
  modal.classList.add("open");
  $("#player-content").innerHTML =
    '<div class="analysis-empty">Caricamento profilo giocatore…</div>';
  try {
    const p = await api(`/api/players/${id}?season=${season}`);
    const s = p.summary || {};
    const kpiRow = values => `<div class="player-kpis">${values.map(
      ([label, value]) =>
        `<div class="player-kpi"><strong>${val(value)}</strong><span>${label}</span></div>`
    ).join("")}</div>`;
    $("#player-content").innerHTML = `
      <div class="player-header">
        <div><p class="eyebrow">${esc(p.team)} · ${esc(p.position)}</p><h1>${esc(p.name)}</h1></div>
        <label>Stagione<select id="player-season">${p.seasons.map(
          value => `<option ${value === p.season ? "selected" : ""}>${esc(value)}</option>`
        ).join("")}</select></label>
      </div>
      ${kpiRow([
        ["Presenze", s.appearances], ["Titolare", s.starts],
        ["Minuti", s.minutes], ["Gol", s.goals],
        ["Assist", s.assists], ["Voto", s.average_rating],
      ])}
      ${kpiRow([
        ["Partite saltate", s.missed_matches],
        ["Scelta tecnica", s.missed_technical_choice],
        ["Infortunio", s.missed_injured],
        ["Squalifica", s.missed_suspended],
        ["Non convocato", s.missed_not_called],
        ["Panchina n.e.", s.missed_unused_bench],
      ])}
      <div class="grid two">      <article class="panel table-scroll"><p class="eyebrow">DETTAGLIO PARTITE</p>${table(p.appearances, [
          ["Data", "date"], ["Partita", "home_team", (value, row) => `${esc(row.home_team)} – ${esc(row.away_team)}`],
          ["Ris.", "score"], ["Tit.", "starter", value => value ? "Sì" : "No"],
          ["Min.", "minutes"], ["Voto", "rating"], ["G", "goals"], ["A", "assists"],
        ])}</article>      <article class="panel table-scroll"><p class="eyebrow">SOFASCORE</p>${table(p.sofascore, [
          ["Data", "date"], ["Partita", "match"], ["Voto", "rating"],
          ["Pass.", "passes_completed", (value, row) => `${val(value)}/${val(row.passes_attempted)}`],
          ["Tiri", "shots"], ["Contr.", "tackles"], ["Parate", "saves"],
        ])}</article>
      </div>
      <article class="panel"><p class="eyebrow">FANTACALCIO.IT</p><h2>Ruolo e quotazione</h2>${p.fantacalcio ? kpiRow([["Ruolo Classic", fcRole(p.fantacalcio.classic_role)], ["QA Classic attuale", p.fantacalcio.classic_current]]) : `<div class="analysis-empty">Quotazione Fantacalcio.it non disponibile per questo calciatore.</div>`}</article>
      <article class="panel"><p class="eyebrow">STORICO INFORTUNI</p>${table(p.injuries, [
        ["Dal", "start_date"], ["Al", "end_date"], ["Tipo", "injury_type"],
        ["Giorni", "days"], ["Attivo", "active", value => value ? badge("stale") : "No"],
        ["Fonte", "source"],
      ])}</article>`;
    $("#player-season").onchange = event => openPlayer(id, event.target.value);
  } catch (error) {
    $("#player-content").innerHTML =
      `<div class="analysis-empty">${esc(error.message)}</div>`;
  }
};

document.addEventListener("click", event => {
  const nav = event.target.closest('[data-view="probable-lineups"]');
  if (!nav) return;
  setTimeout(() => {
    $("#page-title").textContent = "Probabili formazioni";
    if (typeof loadProbableLineups === "function") loadProbableLineups();
  }, 0);
});
