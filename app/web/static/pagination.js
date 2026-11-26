// Load after app.js and before statistics_extensions.js / player_form.js.
class ServerPagination {
  constructor(target, id, reload, label) {
    this.target = target;
    this.reload = reload;
    this.page = 1;
    this.pageSize = 40;
    this.total = 0;
    this.pages = 0;
    this.generation = 0;
    this.key = null;
    this.enabled = false;
    this.busy = false;
    this.failed = false;
    this.controls = document.createElement("nav");
    this.controls.id = id;
    this.controls.className = "server-pagination";
    this.controls.setAttribute("aria-label", label);
    this.controls.hidden = true;
    target.parentElement.before(this.controls);
    this.controls.onclick = event => {
      const button = event.target.closest("[data-page-action]");
      if (!button || button.disabled) return;
      if (button.dataset.pageAction === "prev") this.page--;
      if (button.dataset.pageAction === "next") this.page++;
      this.reload();
    };
    this.controls.onchange = event => {
      if (!event.target.matches("[data-page-size]")) return;
      this.pageSize = Number(event.target.value) === 30 ? 30 : 40;
      this.page = 1;
      this.reload();
    };
  }

  invalidate() {
    this.controller?.abort();
    this.generation++;
    this.page = 1;
    this.busy = false;
    this.controls.hidden = true;
    this.target.setAttribute("aria-busy", "false");
  }

  begin(key, enabled = true, valid = () => true) {
    this.controller?.abort();
    this.controller = new AbortController();
    const generation = ++this.generation;
    if (key !== this.key) this.page = 1;
    this.key = key;
    this.enabled = enabled;
    this.busy = true;
    this.failed = false;
    const signal = this.controller.signal;
    const request = {
      options: {signal},
      current: () => generation === this.generation && !signal.aborted && valid(),
    };
    this.target.setAttribute("aria-busy", "true");
    this.render();
    return request;
  }

  params(params) {
    if (this.enabled) {
      params.set("page", String(this.page));
      params.set("page_size", String(this.pageSize));
    }
    return params;
  }

  accept(data, request) {
    if (!request.current()) return null;
    // Never silently paginate a legacy list in the browser.
    if (!data || !Array.isArray(data.rows) ||
        !Number.isInteger(data.total) || data.total < 0 ||
        !Number.isInteger(data.page) || data.page < 1 ||
        ![30, 40].includes(data.page_size) ||
        !Number.isInteger(data.pages) || data.pages < 0) {
      throw new Error("Risposta paginata non disponibile. Aggiorna il server e riprova.");
    }
    this.total = data.total;
    this.pages = data.pages;
    this.pageSize = data.page_size;
    this.page = data.total ? data.page : 1;
    if (data.total && this.page > Math.max(1, this.pages)) {
      this.page = Math.max(1, this.pages);
      this.reload();
      return null;
    }
    this.busy = false;
    this.target.setAttribute("aria-busy", "false");
    this.render();
    return data.rows;
  }

  finish(request) {
    if (!request.current()) return;
    this.busy = false;
    this.target.setAttribute("aria-busy", "false");
    this.render();
  }

  fail(error, request) {
    if (!request.current() || error.name === "AbortError") return false;
    this.busy = false;
    this.failed = true;
    this.target.setAttribute("aria-busy", "false");
    this.render();
    return true;
  }

  render() {
    this.controls.hidden = !this.enabled;
    if (!this.enabled) return;
    const first = this.total ? (this.page - 1) * this.pageSize + 1 : 0;
    const last = Math.min(this.page * this.pageSize, this.total);
    const status = this.busy ? "Caricamento…" : this.failed ? "Caricamento non riuscito."
      : `${first}–${last} di ${this.total} risultati · Pagina ${this.total ? this.page : 0} di ${this.total ? this.pages : 0}`;
    this.controls.innerHTML = `<label>Risultati per pagina<select data-page-size aria-label="Risultati per pagina"><option value="30"${this.pageSize === 30 ? " selected" : ""}>30</option><option value="40"${this.pageSize === 40 ? " selected" : ""}>40</option></select></label>
      <span class="pagination-total" role="status" aria-live="polite">${status}</span>
      <div class="pagination-actions"><button type="button" class="secondary" data-page-action="prev"${this.busy || this.failed || this.page <= 1 ? " disabled" : ""}>Precedente</button><button type="button" class="secondary" data-page-action="next"${this.busy || this.failed || this.page >= this.pages ? " disabled" : ""}>Successiva</button><button type="button" class="secondary" data-page-action="retry"${this.failed ? "" : " hidden"}>Riprova</button></div>`;
  }

  // Stop the legacy document click handler from sorting only the visible page.
  bindSorts(root, columns, rules, onSort, allowed = null) {
    root.querySelectorAll("th[data-column-index]").forEach(header => {
      const column = columns?.[Number(header.dataset.columnIndex)];
      const field = column ? column[1] : header.dataset.sortField;
      const resolved = field === "average_rating" && allowed?.includes("rating") ? "rating" : field;
      const button = header.querySelector("button");
      if (!button) return;
      if (!resolved || (allowed && !allowed.includes(resolved))) {
        button.disabled = true;
        button.title = "Ordinamento non disponibile per questa colonna.";
        return;
      }
      const rule = rules.find(item => item.field === resolved);
      if (rule) {
        header.classList.add("sorted");
        header.setAttribute("aria-sort", rule.order === "asc" ? "ascending" : "descending");
        button.querySelector("span").textContent = rule.order === "asc" ? " ↑" : " ↓";
      }
      button.onclick = event => {
        event.preventDefault();
        event.stopPropagation();
        onSort(resolved, rule?.order === "desc" ? "asc" : "desc");
      };
    });
  }
}
