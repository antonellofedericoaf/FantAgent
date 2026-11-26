"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "app/web/static/external_player_history_v2.js"), "utf8");
const escape = value => String(value ?? "-").replace(/[&<>"']/g, c => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));

function setup(user, handler, rows = []) {
  const calls = [];
  const panels = [];
  const selector = {value: "2026-2027", options: [], appendChild(option) { this.options.push(option); }};
  const content = {
    _html: "",
    children: [],
    get innerHTML() { return this._html; },
    set innerHTML(value) { this._html = value; this.children = []; },
    appendChild(panel) { this.children.push(panel); panels.push(panel); },
    querySelector(query) {
      if (query === ".player-header") return {querySelector: () => ({textContent: "Test Player"})};
      return null;
    },
  };
  function createElement(tag) {
    if (tag === "option") return {};
    const status = {textContent: ""};
    const button = {disabled: false};
    return {
      innerHTML: "", className: "",
      querySelector(query) {
        if (query === "#external-history-import") {
          if (!this.innerHTML.includes('id="external-history-import"')) return null;
          button.disabled = this.innerHTML.includes(" disabled");
          return button;
        }
        return query === "#external-history-status" ? status : null;
      },
    };
  }
  const document = {
    createElement,
    querySelector(query) {
      if (query === "#player-content") return content;
      if (query === "#player-season") return selector;
      for (const panel of content.children) {
        const result = panel.querySelector(query);
        if (result) return result;
      }
      return null;
    },
  };
  const context = vm.createContext({
    document,
    state: {season: "2026-2027", user},
    esc: escape,
    val: value => value == null ? "-" : value,
    table: data => "<table>" + data.map(row => escape(row.team_name)).join("") + "</table>",
    api: async (url, options = {}) => {
      calls.push({url, ...options});
      if (handler) return await handler(url, options);
      return {rows, source: "api_football", cache_only: true};
    },
    openPlayer: async () => { content.innerHTML = "<standard-profile>"; },
  });
  vm.runInContext(source, context);
  return {context, calls, document, content, panels};
}

const admin = {role: "admin", plan: "admin", status: "active"};
const cached = {
  season: "2025-2026", team_name: "Previous Club", competition_name: "La Liga",
  source: "api_football", appearances: 12, minutes: 720, goals: 0, assists: null,
  average_rating: null,
};

for (const plan of ["scout", "pro", "premium"]) {
  test(plan + " reads cache and cannot import", async () => {
    const app = setup({role: "user", plan, status: "active"}, null, [cached]);
    await app.context.openPlayer(11, "2025-2026");
    assert.equal(app.calls.length, 1);
    assert.equal(app.calls[0].url, "/api/players/11/external-history");
    assert.equal(app.calls[0].method, undefined);
    assert.equal(app.document.querySelector("#external-history-import"), null);
    assert.match(app.content.innerHTML, /API-FOOTBALL/);
  });
}

test("admin opening a profile makes no automatic import", async () => {
  const app = setup(admin);
  await app.context.openPlayer(11);
  assert.ok(app.document.querySelector("#external-history-import"));
  assert.equal(app.calls.length, 1);
  assert.equal(app.calls[0].method, undefined);
  assert.match(app.panels[0].innerHTML, /massimo di 10 giocatori/);
});

test("explicit admin click uses new POST and reports absent key without success", async () => {
  const app = setup(admin, async (url, options) => {
    if (options.method === "POST") throw new Error("Configura API_FOOTBALL_KEY sul server.");
    return {rows: [], message: "Storico non presente in cache."};
  });
  await app.context.openPlayer(11, "2025-2026");
  const button = app.document.querySelector("#external-history-import");
  await button.onclick();
  assert.equal(app.calls.length, 2);
  assert.equal(app.calls[1].url, "/api/players/external-history/import");
  assert.equal(app.calls[1].method, "POST");
  assert.deepEqual(JSON.parse(app.calls[1].body), {current_season: "2026-2027", limit: 10});
  assert.equal(app.calls[1].headers["Content-Type"], "application/json");
  const status = app.document.querySelector("#external-history-status").textContent;
  assert.match(status, /non riuscita.*API_FOOTBALL_KEY/);
  assert.doesNotMatch(status, /Importati/);
  assert.equal(button.disabled, false);
});

test("successful import refreshes cache and reports actual imported count", async () => {
  const app = setup(admin, async (url, options) => options.method === "POST"
    ? {source: "api_football", imported_count: 2, unresolved_count: 1}
    : {rows: [cached]});
  await app.context.openPlayer(11, "2025-2026");
  await app.document.querySelector("#external-history-import").onclick();
  assert.deepEqual(app.calls.map(call => call.method || "GET"), ["GET", "POST", "GET"]);
  assert.match(app.document.querySelector("#external-history-status").textContent, /Importati 2.*Non risolti: 1/);
});

test("zero imported count never claims successful imports", async () => {
  const app = setup(admin, async (url, options) => options.method === "POST"
    ? {source: "api_football", imported_count: 0, unresolved_count: 3}
    : {rows: []});
  await app.context.openPlayer(11);
  await app.document.querySelector("#external-history-import").onclick();
  assert.match(app.document.querySelector("#external-history-status").textContent, /Nessuno storico importato.*3/);
  assert.equal(app.calls.length, 2);
});

test("invalid import response cannot produce a success message", async () => {
  const app = setup(admin, async (url, options) => options.method === "POST"
    ? {imported_count: 10} : {rows: []});
  await app.context.openPlayer(11);
  await app.document.querySelector("#external-history-import").onclick();
  assert.match(app.document.querySelector("#external-history-status").textContent, /non riuscita.*non valida/);
  assert.equal(app.calls.length, 2);
});

test("pending request disables the button and ignores repeat clicks", async () => {
  let finish;
  const app = setup(admin, async (url, options) => options.method === "POST"
    ? new Promise(resolve => { finish = resolve; }) : {rows: []});
  await app.context.openPlayer(11);
  const button = app.document.querySelector("#external-history-import");
  const pending = button.onclick();
  assert.equal(button.disabled, true);
  await button.onclick();
  assert.equal(app.calls.filter(call => call.method === "POST").length, 1);
  finish({source: "api_football", imported_count: 0, unresolved_count: 0});
  await pending;
  assert.equal(button.disabled, false);
});

test("changed or suspended role cannot invoke a previously rendered import", async () => {
  const app = setup(admin);
  await app.context.openPlayer(11);
  const button = app.document.querySelector("#external-history-import");
  app.context.state.user = {role: "user", plan: "pro", status: "active"};
  await button.onclick();
  app.context.state.user = {...admin, status: "suspended"};
  await button.onclick();
  assert.equal(app.calls.length, 1);
});

test("missing metrics display unavailable while known zero remains zero", async () => {
  const app = setup({role: "user", plan: "scout", status: "active"}, null, [cached]);
  await app.context.openPlayer(11, "2025-2026");
  assert.match(app.content.innerHTML, /<strong>-<\/strong><span>Assist/);
  assert.match(app.content.innerHTML, /<strong>-<\/strong><span>Voto/);
  assert.match(app.content.innerHTML, /<strong>0<\/strong><span>Gol/);
  assert.match(app.content.innerHTML, /<strong>720<\/strong><span>Minuti/);
});

test("cache read failures retain profile and show escaped provider error", async () => {
  const app = setup({role: "user", plan: "scout", status: "active"}, async () => {
    throw new Error("<provider unavailable>");
  });
  await app.context.openPlayer(11);
  assert.equal(app.content.innerHTML, "<standard-profile>");
  assert.match(app.panels[0].innerHTML, /&lt;provider unavailable&gt;/);
  assert.equal(app.document.querySelector("#external-history-import"), null);
});
