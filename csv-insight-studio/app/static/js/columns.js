import { el, mount, int, compact, full, pct, debounce } from "./ui.js";

const friendlyType = (dtype) => (/^(int|uint)/.test(dtype) ? "whole numbers" : /^float/.test(dtype) ? "decimal numbers" : /^datetime/.test(dtype) ? "date/time" : /^bool/.test(dtype) ? "true/false" : "text");
const num = (n) => (n == null ? "–" : Math.abs(n) >= 10000 ? compact(n) : full(+Number(n).toPrecision(5)));

function miniHistogram(hist) {
  const max = Math.max(...hist.counts, 1);
  return el("div", { class: "minihist", "aria-hidden": "true" }, hist.counts.map((count) => {
    const bar = el("span", { class: "minihist-bar" });
    bar.style.height = `${Math.max(4, (count / max) * 100)}%`;
    return bar;
  }));
}

function topValues(top) {
  const max = Math.max(...top.map((t) => t.count), 1);
  return el("ul", { class: "topvalues" }, top.slice(0, 6).map((t) => {
    const fill = el("span", { class: "topvalue-fill" });
    fill.style.width = `${(t.count / max) * 100}%`;
    return el("li", {}, el("span", { class: "topvalue-label", title: t.value }, t.value), el("span", { class: "topvalue-bar" }, fill), el("span", { class: "muted small" }, pct(t.pct)));
  }));
}

function card(col, ctx) {
  const n = col.numeric, d = col.datetime;
  const missing = el("span", { class: "missing-fill" });
  missing.style.width = `${Math.min(100, col.missing_pct)}%`;
  let body;
  if (n && col.role === "numeric") {
    body = [el("div", { class: "kv" }, [["min", n.min], ["median", n.median], ["mean", n.mean], ["max", n.max]].map(([k, v]) => el("div", {}, el("span", { class: "muted small" }, k), el("strong", {}, num(v))))),
      miniHistogram(n.histogram), n.outliers ? el("p", { class: "muted small" }, `${int(n.outliers)} possible outliers`) : null];
  } else if (d) {
    body = [el("div", { class: "kv" }, [["from", d.min], ["to", d.max], ["span", `${int(d.span_days)} days`]].map(([k, v]) => el("div", {}, el("span", { class: "muted small" }, k), el("strong", {}, String(v)))))];
  } else if (col.role === "identifier") {
    body = [el("p", { class: "muted small" }, "Unique for (almost) every row, so it identifies rows rather than describing them."),
      el("div", { class: "chips" }, (col.sample || []).slice(0, 3).map((v) => el("span", { class: "chip" }, v)))];
  } else if (col.top) {
    body = [topValues(col.top)];
  } else {
    body = [el("p", { class: "muted small" }, "No values")];
  }
  const spec = col.role === "numeric" ? { type: "histogram", x: col.name } : ["categorical", "boolean"].includes(col.role) ? { type: "bar", x: col.name, agg: "count" } : null;
  return el("article", { class: "card col-card" },
    el("div", { class: "col-head" }, el("strong", { class: "col-name", title: col.name }, col.name), el("span", { class: `chip role-${col.role}` }, col.role)),
    el("p", { class: "muted small" }, `${friendlyType(col.dtype)} · ${int(col.unique)} unique · ${col.missing ? `${int(col.missing)} missing (${pct(col.missing_pct)})` : "no missing values"}`),
    el("div", { class: "missing-bar", title: `${pct(col.missing_pct)} missing` }, missing), ...body,
    spec ? el("button", { class: "btn ghost small", onclick: () => ctx.openExplore(spec) }, "Chart this column") : null);
}

export function init(panel, ctx) {
  const columns = ctx.detail.profile.column_profiles;
  const list = el("div", { class: "grid-3 cols" });
  const search = el("input", { type: "search", placeholder: "Search columns…", "aria-label": "Search columns" });
  const role = el("select", { "aria-label": "Filter by type" }, el("option", { value: "" }, "All types"), [...new Set(columns.map((c) => c.role))].map((r) => el("option", { value: r }, r)));
  const count = el("span", { class: "muted small" });

  const render = () => {
    const query = search.value.trim().toLowerCase();
    const shown = columns.filter((c) => (!role.value || c.role === role.value) && (!query || c.name.toLowerCase().includes(query)));
    count.textContent = `${shown.length} of ${columns.length} columns`;
    mount(list, shown.length ? shown.map((c) => card(c, ctx)) : el("p", { class: "empty muted" }, "No columns match."));
  };
  search.addEventListener("input", debounce(render, 150));
  role.addEventListener("change", render);
  mount(panel, el("div", { class: "toolbar" }, search, role, count), list);
  render();
}
