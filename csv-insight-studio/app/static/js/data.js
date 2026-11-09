import { el, mount, api, toast, debounce, int, full } from "./ui.js";

const state = { page: 1, page_size: 25, sort: "", dir: "asc", q: "" };

function cell(value, role) {
  if (value == null) return el("td", { class: "null" }, "–");
  const numeric = typeof value === "number";
  return el("td", { class: numeric ? "num" : "", title: numeric ? null : String(value) }, numeric ? full(value) : String(value));
}

export function init(panel, ctx) {
  const tableBox = el("div", { class: "table-wrap data-table" });
  const pager = el("div", { class: "pager" });
  const search = el("input", { type: "search", placeholder: "Search text columns…", "aria-label": "Search rows" });
  const sizeSelect = el("select", { "aria-label": "Rows per page" }, [10, 25, 50, 100].map((n) => el("option", { value: n, selected: n === state.page_size }, `${n} rows`)));
  let seq = 0;

  async function load() {
    const mine = ++seq;
    const params = new URLSearchParams({ page: state.page, page_size: state.page_size, dir: state.dir, q: state.q });
    if (state.sort) params.set("sort", state.sort);
    try {
      const data = await api(`/api/datasets/${ctx.id}/rows?${params}`);
      if (mine !== seq) return;
      state.page = data.page;
      mount(tableBox, data.rows.length ? el("table", { class: "table" },
        el("thead", {}, el("tr", {}, data.columns.map((c) => el("th", { scope: "col", "aria-sort": state.sort === c.name ? (state.dir === "asc" ? "ascending" : "descending") : "none" },
          el("button", { class: "th-btn", onclick: () => { state.dir = state.sort === c.name && state.dir === "asc" ? "desc" : "asc"; state.sort = c.name; state.page = 1; load(); } },
            c.name, state.sort === c.name ? el("span", { "aria-hidden": "true" }, state.dir === "asc" ? " ▲" : " ▼") : null))))),
        el("tbody", {}, data.rows.map((row) => el("tr", {}, row.map((value, i) => cell(value, data.columns[i].role))))))
        : el("p", { class: "empty muted" }, "No rows match your search."));
      const go = (page) => () => { state.page = page; load(); };
      mount(pager, el("span", { class: "muted small" }, `${int(data.total)} rows · page ${data.page} of ${int(data.pages)}`),
        el("div", { class: "btn-row" },
          el("button", { class: "btn ghost small", disabled: data.page <= 1, onclick: go(1) }, "« First"),
          el("button", { class: "btn ghost small", disabled: data.page <= 1, onclick: go(data.page - 1) }, "‹ Prev"),
          el("button", { class: "btn ghost small", disabled: data.page >= data.pages, onclick: go(data.page + 1) }, "Next ›"),
          el("button", { class: "btn ghost small", disabled: data.page >= data.pages, onclick: go(data.pages) }, "Last »")));
    } catch (err) { toast(err.message, "error"); }
  }

  search.addEventListener("input", debounce(() => { state.q = search.value; state.page = 1; load(); }, 250));
  sizeSelect.addEventListener("change", () => { state.page_size = Number(sizeSelect.value); state.page = 1; load(); });
  mount(panel, el("section", { class: "card flush" }, el("div", { class: "toolbar pad" }, search, sizeSelect), tableBox, el("div", { class: "pad" }, pager)));
  load();
}
