const baseLoadStatistics = loadStatistics;

const statisticsPager = new ServerPagination(
  $("#statistics-table"), "statistics-pagination", () => loadStatistics(), "Pagine delle statistiche",
);

function statisticsSummaryRules() {
  const rules = [{field: $("#stats-sort").value, order: $("#stats-order").value},
    ...(typeof summaryExtraSorts === "undefined" ? [] : summaryExtraSorts)];
  return rules.filter((rule, index) =>
    rules.findIndex(candidate => candidate.field === rule.field) === index);
}

function statisticsQueryKey() {
  return JSON.stringify([state.season, state.statsTab,
    ...["team", "player", "from", "to", "scope", "competition", "position", "sort", "order"]
      .map(name => $("#stats-" + name).value), statisticsSummaryRules()]);
}

function bindStatisticsServerSorts(columns = null) {
  const allowed = [...$("#stats-sort").options].map(option => option.value);
  const rules = state.statsTab === "summary" ? statisticsSummaryRules()
    : [{field: $("#stats-sort").value, order: $("#stats-order").value}];
  statisticsPager.bindSorts($("#statistics-table"), columns, rules, (field, order) => {
    $("#stats-sort").value = field;
    $("#stats-order").value = order;
    statisticsPager.invalidate();
    loadStatistics();
  }, allowed);
}

// Keep the existing Apply workflow, while invalidating in-flight results immediately.
document.addEventListener("input", event => {
  if (event.target.matches("#statistics .filters input, #statistics .filters select")) {
    statisticsPager.invalidate();
  }
});
document.addEventListener("change", event => {
  if (event.target.matches("#season, #statistics .filters input, #statistics .filters select")) {
    statisticsPager.invalidate();
  }
}, true);
document.addEventListener("click", event => {
  if (event.target.closest("#statistics [data-tab], #summary-multisort button")) {
    statisticsPager.invalidate();
  }
}, true);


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
  return successful == null || attempted == null || !Number(attempted) ? "-"
    : `${Math.round(Number(successful || 0) / Number(attempted) * 1000) / 10}%`;
}
function sofaSortableTable(rows, columns) {
  return `<table class="sofa-sortable"><thead><tr>${columns.map((column, index) =>
    `<th data-column-index="${index}" data-sort-field="${esc(column[4] || column[1])}"><button type="button" class="sofa-sort-button">${esc(column[0])}<span></span></button></th>`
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

function footballStatsColumns(rows,identity){
  const pair=(success,total)=>(v,r)=>`${sofaMatchValue(r[success])} / ${sofaMatchValue(r[total])}`;
  const columns=[identity[0],
    ['Voto API-Football','rating',v=>sofaMatchValue(v)],['Voto Diretta','diretta_rating',v=>v==null?'<span class="rating-unavailable" title="Voto Diretta non presente in archivio per le gare selezionate">Non disponibile</span>':sofaMatchValue(v)],['VT90 puro','vt90',(v,r)=>window.VT90UI?.value(v,r)??sofaMatchValue(v)],['VT90 calibrato','vt90_calibrated',(v,r)=>window.VT90UI?.value(v,r)??sofaMatchValue(v)],
    ...identity.slice(1),['Minuti','minutes'],['Gol','goals'],['Assist','assists'],
    ['Passaggi precisi / totali','passes_attempted',pair('passes_completed','passes_attempted')],['Passaggi errati','passes_failed'],['% precisione passaggi','pass_accuracy',v=>sofaMatchValue(v,'%')],['Passaggi chiave','key_passes'],
    ['Tiri in porta / totali','shots',pair('shots_on_target','shots')],['% tiri nello specchio','shot_accuracy',v=>sofaMatchValue(v,'%')],
    ['Dribbling riusciti / tentati','dribbles_attempted',pair('dribbles_successful','dribbles_attempted')],['% dribbling','dribble_accuracy',v=>sofaMatchValue(v,'%')],
    ['Duelli vinti / totali','duels_total',pair('duels_won','duels_total')],['Duelli persi','duels_lost'],['% duelli vinti','duels_won_percentage',v=>sofaMatchValue(v,'%')],
    ['Interventi difensivi','tackles'],['Intercetti','interceptions'],['Tiri respinti','blocks'],['Respinte / spazzate','clearances'],['Dribbling subiti','dribbled_past'],
    ['Falli commessi / subiti','fouls_committed',pair('fouls_committed','fouls_suffered')],['Fuorigioco','offsides'],['Parate','saves'],['Gol subiti','goals_conceded'],['Ammonizioni','yellow_cards'],['Espulsioni','red_cards']];
  const required=new Set([...identity.map(c=>c[1]),'rating','diretta_rating','vt90','vt90_calibrated']);
  const paired={passes_attempted:'passes_completed',shots:'shots_on_target',dribbles_attempted:'dribbles_successful',duels_total:'duels_won',fouls_committed:'fouls_suffered'};
  const visible=columns.filter((c,i)=>columns.findIndex(other=>other[1]===c[1])===i&&(required.has(c[1])||rows.some(r=>r[c[1]]!=null||paired[c[1]]&&r[paired[c[1]]]!=null)));
  const advanced=window.AdvancedStats?.column(rows);return advanced?[...visible,advanced]:visible;
}

function sofaMatchCards(rows, leagueWide = false, preserveOrder = false, lazy = false) {
  if (!rows.length) return '<div class="analysis-empty">Nessuna statistica API-Football trovata con i filtri selezionati.</div>';
  const grouped = new Map();
  let previousMatch, run = 0;
  rows.forEach(row => {
    const matchKey = row.match_id ?? `${row.kickoff_at || row.date}|${row.match}`;
    // Consecutive groups preserve the server's global row order, even across matches.
    if (preserveOrder && matchKey !== previousMatch) run++;
    previousMatch = matchKey;
    const key = preserveOrder ? run : matchKey;
    if (!grouped.has(key)) grouped.set(key, []);
    grouped.get(key).push(row);
  });
  const time = row => {
    const iso = Date.parse(row.kickoff_at || "");
    if (!Number.isNaN(iso)) return iso;
    const [d, m, y] = String(row.date || "").split(/[./-]/).map(Number);
    return d && m && y ? new Date(y < 100 ? y + 2000 : y, m - 1, d).getTime() : 0;
  };
  const matches = [...grouped.values()];
  if (!preserveOrder) matches.sort((a, b) => time(b[0]) - time(a[0]));
  const player = ["Giocatore", "player", (v, r) => r.player_id ? `<a class="player-link" data-player-id="${r.player_id}" data-team="${esc(r.team || "")}">${esc(v)}</a>` : esc(v)];
  const identity = [player, ...(leagueWide ? [["Squadra","team"]] : []), ["Ruolo","position"]];
  const main=footballStatsColumns(rows,identity);
  return `<div class="sofa-match-intro">Clicca su una partita per vedere le statistiche dei calciatori.</div><div class="sofa-match-list">${matches.map((rows,i)=>{
    const m=rows[0]; return `<details class="sofa-match-card"${!leagueWide&&!i?" open":""}><summary class="sofa-match-summary">
      <span><strong>${esc(m.match||"Partita")}</strong><small>${esc(m.date||"")}${m.competition?` · ${esc(m.competition)}`:""}</small></span>
      <span class="sofa-match-count">${rows.length} calciatori</span></summary><div class="sofa-match-body">
      <section class="sofa-detail-section"><h3>Statistiche principali</h3><div class="table-scroll">${lazy?'<p class="hint">Apri per vedere le statistiche.</p>':StatisticsViews.legend(main)+sofaSortableTable(rows,StatisticsViews.compact(main))}</div></section>

      </div></details>`;}).join("")}</div>`;
}


function configureStatisticsSort(tab) {
  let choices;
  if (["sofa","sofa-aggregate","sofa-details"].includes(tab)) {
    choices=[["vt90","VT90 puro"],["vt90_calibrated","VT90 calibrato"],["player","Calciatore"],["minutes","Minuti"],["goals","Gol"],["assists","Assist"],["rating","Voto API-Football"],["diretta_rating","Voto Diretta"],["passes_attempted","Passaggi totali"],["passes_completed","Passaggi precisi"],["passes_failed","Passaggi errati"],["pass_accuracy","% precisione passaggi"],["key_passes","Passaggi chiave"],["shots","Tiri"],["shots_on_target","Tiri in porta"],["shot_accuracy","% tiri nello specchio"],["dribbles_successful","Dribbling riusciti"],["dribbles_attempted","Dribbling tentati"],["dribble_accuracy","% dribbling"],["duels_won","Duelli vinti"],["duels_total","Duelli totali"],["duels_lost","Duelli persi"],["duels_won_percentage","% duelli vinti"],["tackles","Interventi difensivi"],["interceptions","Intercetti"],["blocks","Tiri respinti"],["dribbled_past","Dribbling subiti"],["fouls_committed","Falli commessi"],["fouls_suffered","Falli subiti"],["saves","Parate"],["goals_conceded","Gol subiti"],["yellow_cards","Ammonizioni"],["red_cards","Espulsioni"]];
    choices.unshift(tab==='sofa'?["date","Data"]:["appearances","Presenze"]);
  } else {
    choices = [
      ["minutes", "Minuti"], ["appearances", "Presenze"],
      ["starts", "Titolarità"], ["position", "Ruolo"],
      ["goals", "Gol"], ["penalty_goals", "Gol su rigore"], ["rating", "Voto"], ["vt90", "VT90 puro"], ["vt90_calibrated", "VT90 calibrato"], ["saves", "Parate"],
    ];
  }
  const select = $("#stats-sort");
  const previous = select.value;
  select.innerHTML = choices.map(([value, label]) =>
    `<option value="${value}">${label}</option>`
  ).join("");
  select.value = choices.some(([value]) => value === previous)
    ? previous : (
      tab === "sofa-details" ? "rating"
        : (["sofa", "sofa-aggregate"].includes(tab) ? "rating" : "minutes")
    );
}

loadStatistics = async function () {
  if(state.statsTab==='sofa-details')state.statsTab='sofa-aggregate';
  if(state.statsTab==='matches')state.statsTab='summary';
  configureStatisticsSort(state.statsTab);
  for(const id of ['stats-sort','stats-order'])$('#'+id).closest('label').hidden=['sofa','season-matches','calendar'].includes(state.statsTab);
  const team = $("#stats-team").value;
  const key = statisticsQueryKey();
  const paginated = team === "__all__" &&
    ["summary", "sofa-aggregate", "sofa-details"].includes(state.statsTab);
  const request = statisticsPager.begin(key, paginated, () => statisticsQueryKey() === key);
  const statsApi = async url => {
    const data = await api(url, request.options);
    if (!request.current()) throw new DOMException("Richiesta superata", "AbortError");
    return data;
  };
  const pageRows = data => {
    if (paginated) return statisticsPager.accept(data, request);
    statisticsPager.finish(request);
    return data;
  };
  if (!["summary", "season-matches", "calendar", "sofa", "sofa-aggregate", "sofa-details"].includes(
    state.statsTab
  )) {
    statisticsPager.finish(request);
    return baseLoadStatistics();
  }
  const scope = $("#stats-scope").value;
  const advancedContext=()=>{const competition=$("#stats-competition").value;return {season:state.season,team,competition:competition&&!['all','official','friendly'].includes(competition)?competition:null,friendlies_only:competition==='friendly'}};
  $("#statistics-table").parentElement.classList.toggle("sofa-card-container", state.statsTab === "sofa");
  $("#statistics-table").innerHTML =
    '<div class="analysis-empty">Caricamento statistiche…</div>';
  try {
    if(['sofa','season-matches','calendar'].includes(state.statsTab)){
      const params=new URLSearchParams({season:state.season,scope});applyStatisticsCompetition(params);
      for(const field of ['from','to'])if($('#stats-'+field).value)params.set(field+'_date',$('#stats-'+field).value);
      if(state.statsTab==='sofa'){
        if($('#stats-player').value)params.set('player_name',$('#stats-player').value);
        if($('#stats-position').value)params.set('position',$('#stats-position').value);
      }
      await StatisticsViews.fixtures({team,params,request,upcoming:state.statsTab==='calendar',advanced:state.statsTab==='sofa'});
      statisticsPager.finish(request);return;
    }
    if (["sofa-aggregate", "sofa-details"].includes(state.statsTab)) {
      const leagueWide = team === "__all__";
      const sortBy = $("#stats-sort").value;
      const params = new URLSearchParams({
        season: state.season, sort_by: sortBy,
        order: $("#stats-order").value,
      });
      if (!leagueWide) params.set("team", team);
      statisticsPager.params(params);
      if (paginated && $("#stats-position").value) params.set("position", $("#stats-position").value);
      applyStatisticsCompetition(params);

      if ($("#stats-player").value) {
        params.set("player_name", $("#stats-player").value);
      }
      const aggregateUrl = leagueWide
        ? "/api/leagues/serie-a/api-football/aggregate"
        : "/api/api-football/stats/aggregate";
      let rows = pageRows(await statsApi(`${aggregateUrl}?${params}`));
      if (rows === null) return;
      const position = $("#stats-position").value;
      if (!paginated && position) {
        rows = rows.filter(row => matchPositionGroup(row.position) === position);
      }
      if(window.AdvancedStats)rows=await AdvancedStats.attach(rows,'aggregate',advancedContext(),request.options);
      if(!request.current())return;
      const identityColumns = [
        ["Giocatore", "player", (value, row) => row.player_id
          ? `<a class="player-link" data-player-id="${row.player_id}" data-team="${esc(row.team || team)}">${esc(value)}</a>`
          : playerCell(value)],
        ["Ruolo", "position"],
        ["PG", "appearances"],
        ["Minuti", "minutes"],
        ...(leagueWide ? [["Squadra", "team"]] : []),
      ];
      const standardColumns=footballStatsColumns(rows,identityColumns);
      const detailColumns=standardColumns;
      $("#statistics-table").innerHTML=StatisticsViews.legend(standardColumns)+table(rows,StatisticsViews.compact(standardColumns));
      StatisticsViews.decorate($("#statistics-table"),standardColumns);
      bindPlayerLinks();
      if (paginated) bindStatisticsServerSorts(
        state.statsTab === "sofa-details" ? detailColumns : standardColumns,
      );
      return;
    }

    if (state.statsTab === "summary") {
      const {p} = statsParams();
      p.set("sort_by", $("#stats-sort").value);
      p.set("order", $("#stats-order").value);
      statisticsPager.params(p);
      if (paginated) p.set("sort_rules", JSON.stringify(statisticsSummaryRules()));
      if ($("#stats-position").value) {
        p.set("position", $("#stats-position").value);
      }
      if (team !== "__all__") {
        const detail = await statsApi(
          `/api/teams/${encodeURIComponent(team)}?season=${state.season}`
        );
        detail.roster.forEach(
          player => state.playerMap[player.name] = player.id
        );
      }
      const summaryUrl = team === "__all__"
        ? `/api/leagues/${encodeURIComponent("Serie A")}/summary?${p}`
        : `/api/teams/${encodeURIComponent(team)}/summary?${p}`;
      let rows = pageRows(await statsApi(summaryUrl));
      if (rows === null) return;
      if (!paginated) rows = sortSummaryRows(rows);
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
        ["Voto", "average_rating"], ["VT90 puro", "vt90"], ["VT90 calibrato", "vt90_calibrated"],
        ["Parate", "saves"],
        ["Stato", "current_status"],
        ["Saltate", "missed_matches"],
        ["Scelta tecnica", "missed_technical_choice"],
        ["Infortunio", "missed_injured"],
        ["Squalifica", "missed_suspended"],
        ["Non convocato", "missed_not_called"],
        ["Panchina n.e.", "missed_unused_bench"],
      ];
      $("#statistics-table").innerHTML = StatisticsViews.legend(columns)+table(rows,StatisticsViews.compact(columns));
      StatisticsViews.decorate($("#statistics-table"),columns);
      bindPlayerLinks();
      if (paginated) bindStatisticsServerSorts(columns);
      return;
    }

  } catch (error) {
    if (!statisticsPager.fail(error, request)) return;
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
          <label>Squadra<select id="match-team-filter"><option value="">Tutte</option>${[...new Set(match.players.map(row => row.team).filter(team=>team&&isSerieASelectionTeam(team)))].sort().map(team => `<option>${esc(team)}</option>`).join("")}</select></label>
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
      state.user?.role==="admin"?api("/api/tactical-roles").catch(() => []):Promise.resolve([]),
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
  const key=String(formation||'').trim().replace(/[–—]/g,'-').replace(/\s/g,'');
  if(known[key])return known[key];
  if(!/^[1-5](?:-[1-5]){1,4}$/.test(key))return null;
  const counts=key.split('-').map(Number);if(counts.reduce((a,b)=>a+b,0)!==10)return null;
  const backs={1:['centre_back'],2:['left_centre_back','right_centre_back'],3:['left_centre_back','centre_back','right_centre_back'],4:['left_back','left_centre_back','right_centre_back','right_back'],5:['left_back','left_centre_back','centre_back','right_centre_back','right_back']};
  const attack={1:['centre_forward'],2:['left_forward','right_forward'],3:['left_winger','centre_forward','right_winger']};
  return [['goalkeeper'],...counts.map((count,index)=>{
    if(index===0)return backs[count];
    if(index===counts.length-1&&attack[count])return attack[count];
    if(count===1)return ['attacking_midfield'];
    if(count===2)return ['central_midfield','central_midfield'];
    return ['left_midfield',...Array(count-2).fill('central_midfield'),'right_midfield'];
  })];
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
  if (!slotLines || starters.length !== 11) return null;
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
  const key=leagueTeamKey(value);
  return {'ferencvarosi tc':'ferencvaros','ferencvarosi':'ferencvaros','ferencvaros tc':'ferencvaros'}[key]||key;
}

function renderHistoricalPitch(match) {
  if (!match.lineups?.length) {
    return '<article class="panel historical-lineup"><p class="eyebrow">DISPOSIZIONE IN CAMPO</p><div class="analysis-empty">Modulo non disponibile nelle fonti salvate.</div></article>';
  }
  const canonicalLineups=new Map();
  for(const lineup of match.lineups){const key=historicalTeamKey(lineup.team),old=canonicalLineups.get(key);if(!old||lineup.source==='api_football'&&old.source!=='api_football')canonicalLineups.set(key,lineup)}
  const visibleLineups = [...canonicalLineups.values()].filter(lineup => match.players.some(player =>
    player.starter && historicalTeamKey(player.team) === historicalTeamKey(lineup.team)
  ));
  const boards = visibleLineups.map(lineup => {
    const sameTeam = player => historicalTeamKey(player.team) === historicalTeamKey(lineup.team);
    const teamPlayers=match.players.filter(sameTeam);
    const apiPlayers=teamPlayers.filter(player=>String(player.source||'').split('+').includes('api_football'));
    const roster=apiPlayers.filter(player=>player.starter).length===11?apiPlayers:teamPlayers;
    const starters = roster.filter(player => player.starter);
    const substitutes = roster.filter(player => !player.starter);
    const lines = starters.length >= 11 ? historicalArrange(starters, lineup.formation) : null;
    if (!lines) {
      return `<div><h3>${esc(lineup.team)} · ${esc(lineup.formation || "modulo non disponibile")}</h3><div class="analysis-empty">${starters.length===11?'Modulo non interpretabile: undici titolari disponibili.':starters.length>11?'Titolari non univoci: '+starters.length:'Formazione incompleta: '+starters.length+'/11 titolari.'}</div></div>`;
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
    ["Voto", "rating"], ["VT90 puro", "vt90"], ["VT90 calibrato", "vt90_calibrated"],
    ["Gol", "goals"],
    ["Assist", "assists"],
    ["Gialli", "yellow_cards"],
    ["Rossi", "red_cards"],
    ["Parate", "saves"],
    ["Passaggi totali", "passes_attempted"],
    ["Chiave", "key_passes"],
    ["Tiri", "shots"],
    ["In porta", "shots_on_target"],
    ["Contrasti", "tackles"],
    ["Intercetti", "interceptions"],
    ["Duelli vinti", "duels_won"], ["Duelli totali", "duels_total"], ["Duelli persi", "duels_lost"], ["% duelli vinti", "duels_won_percentage",v=>sofaMatchValue(v,"%")],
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
          ["Min.", "minutes"], ["Voto", "rating"], ["VT90 puro", "vt90"], ["VT90 calibrato", "vt90_calibrated"], ["G", "goals"], ["A", "assists"],
        ])}</article>      <article class="panel table-scroll"><p class="eyebrow">API-FOOTBALL</p>${table(p.api_football, [
          ["Data", "date"], ["Partita", "match"], ["Voto", "rating"], ["VT90 puro", "vt90"], ["VT90 calibrato", "vt90_calibrated"],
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
