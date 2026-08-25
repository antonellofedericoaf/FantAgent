const summarySortChoices = [
  ["minutes_coverage", "Copertura min."],
  ["average_minutes", "Media min."],
  ["starter_percentage", "% tit."],
  ["rating", "Voto"], ["minutes", "Minuti"],
  ["appearances", "Presenze"], ["starts", "Titolarità"],
  ["position", "Ruolo"], ["goals", "Gol"],
  ["penalty_goals", "Gol su rigore"], ["saves", "Parate"],
  ["missed_matches", "Saltate"],
];
const summarySortFields = {rating: "average_rating"};
const summaryPositionRanks = {goalkeeper: 0, portiere: 0, defender: 1, difensore: 1, midfielder: 2, centrocampista: 2, forward: 3, attaccante: 3};
let summaryExtraSorts = [];

function summarySortOptions(selected) {
  return summarySortChoices.map(function (choice) {
    return '<option value="' + choice[0] + '"' + (choice[0] === selected ? " selected" : "") + '>' + choice[1] + '</option>';
  }).join("");
}
function renderSummarySortRules() {
  const container = document.querySelector("#summary-sort-rules");
  if (!container) return;
  container.innerHTML = summaryExtraSorts.map(function (rule, index) {
    return '<div class="summary-sort-rule"><label>Quindi<select data-summary-sort-field="' + index + '">' + summarySortOptions(rule.field) + '</select></label><label>Direzione<select data-summary-sort-order="' + index + '"><option value="desc"' + (rule.order === "desc" ? " selected" : "") + '>Decrescente</option><option value="asc"' + (rule.order === "asc" ? " selected" : "") + '>Crescente</option></select></label><button type="button" class="secondary" data-summary-sort-remove="' + index + '">Rimuovi</button></div>';
  }).join("");
  container.querySelectorAll("[data-summary-sort-field]").forEach(function (select) { select.onchange = function () { summaryExtraSorts[Number(select.dataset.summarySortField)].field = select.value; }; });
  container.querySelectorAll("[data-summary-sort-order]").forEach(function (select) { select.onchange = function () { summaryExtraSorts[Number(select.dataset.summarySortOrder)].order = select.value; }; });
  container.querySelectorAll("[data-summary-sort-remove]").forEach(function (button) { button.onclick = function () { summaryExtraSorts.splice(Number(button.dataset.summarySortRemove), 1); renderSummarySortRules(); }; });
}
function summarySortValue(row, field) {
  const resolved = summarySortFields[field] || field;
  if (resolved === "position") return summaryPositionRanks[String(row.position || "").toLowerCase()] ?? 99;
  return row[resolved];
}
function sortSummaryRows(rows) {
  const rules = [{field: document.querySelector("#stats-sort").value, order: document.querySelector("#stats-order").value}].concat(summaryExtraSorts);
  const uniqueRules = rules.filter(function (rule, index) { return rules.findIndex(function (candidate) { return candidate.field === rule.field; }) === index; });
  return rows.slice().sort(function (left, right) {
    for (const rule of uniqueRules) {
      const leftValue = summarySortValue(left, rule.field), rightValue = summarySortValue(right, rule.field);
      const leftMissing = leftValue === null || leftValue === undefined, rightMissing = rightValue === null || rightValue === undefined;
      if (leftMissing !== rightMissing) return leftMissing ? 1 : -1;
      if (leftMissing) continue;
      let difference = typeof leftValue === "number" && typeof rightValue === "number" ? leftValue - rightValue : String(leftValue).localeCompare(String(rightValue), "it", {numeric: true, sensitivity: "base"});
      if (difference) return rule.order === "asc" ? difference : -difference;
    }
    return String(left.player || "").localeCompare(String(right.player || ""), "it");
  });
}
const configureStatisticsSortBeforeMulti = configureStatisticsSort;
configureStatisticsSort = function (tab) {
  const previous = document.querySelector("#stats-sort").value;
  configureStatisticsSortBeforeMulti(tab);
  const panel = document.querySelector("#summary-multisort");
  if (panel) panel.hidden = tab !== "summary";
  if (tab !== "summary") return;
  const select = document.querySelector("#stats-sort");
  summarySortChoices.forEach(function (choice) { if (!select.querySelector('option[value="' + choice[0] + '"]')) select.add(new Option(choice[1], choice[0])); });
  if ([...select.options].some(function (option) { return option.value === previous; })) select.value = previous;
};
document.querySelector("#add-summary-sort").onclick = function () {
  const primary = document.querySelector("#stats-sort").value;
  summaryExtraSorts.push({field: primary === "rating" ? "minutes_coverage" : "rating", order: "desc"});
  renderSummarySortRules();
};
renderSummarySortRules();
document.querySelector("#load-stats").onclick = loadStatistics;