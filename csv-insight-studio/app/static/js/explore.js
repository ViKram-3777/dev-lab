/* Chart explorer: a form builds a chart spec; the server aggregates with pandas; Chart.js draws the result. */
import { $, el, mount, api, debounce, int, download } from "./ui.js";
import { renderChart } from "./charts.js";

const TYPES = [["bar", "Bar"], ["line", "Line"], ["scatter", "Scatter"], ["histogram", "Histogram"], ["pie", "Pie"]];
const AGGS = [["count", "Count of rows"], ["sum", "Sum"], ["mean", "Average"], ["median", "Median"], ["min", "Minimum"], ["max", "Maximum"]];
const SORTS = [["value_desc", "Largest first"], ["value_asc", "Smallest first"], ["label", "By label"]];
const RESOLUTIONS = [["auto", "Automatic"], ["day", "Day"], ["week", "Week"], ["month", "Month"], ["quarter", "Quarter"], ["year", "Year"]];
const OPS = {
  numeric: [["gt", ">"], ["ge", "≥"], ["lt", "<"], ["le", "≤"], ["eq", "="], ["ne", "≠"]],
  datetime: [["ge", "on or after"], ["le", "on or before"], ["eq", "on"]],
  text: [["eq", "is"], ["ne", "is not"], ["contains", "contains"], ["in", "is one of"]],
};
const NO_VALUE = ["is_missing", "not_missing"];
let controller = null;

export const apply = (spec) => controller?.apply(spec);

export function init(panel, ctx) {
  const columns = ctx.detail.profile.column_profiles.map((c) => ({
    name: c.name, role: c.role, family: c.role === "datetime" ? "datetime" : /^(int|float)/.test(c.dtype) ? "numeric" : "text" }));
  const byName = Object.fromEntries(columns.map((c) => [c.name, c]));
  const numeric = columns.filter((c) => c.role === "numeric");
  const categories = columns.filter((c) => ["categorical", "boolean", "text", "identifier"].includes(c.role));
  const groupable = columns.filter((c) => ["categorical", "boolean", "text"].includes(c.role));

  const optionsFor = {
    x: (type) => ({ bar: [...columns.filter((c) => ["categorical", "boolean"].includes(c.role)), ...columns.filter((c) => c.role === "datetime"), ...columns.filter((c) => !["categorical", "boolean", "datetime"].includes(c.role))],
      line: [...columns.filter((c) => c.role === "datetime"), ...numeric, ...columns.filter((c) => ["categorical", "boolean"].includes(c.role))],
      scatter: numeric, histogram: numeric, pie: categories })[type],
  };

  function defaults(type) {
    const firstCategory = columns.find((c) => ["categorical", "boolean"].includes(c.role)) ?? categories[0];
    const date = columns.find((c) => c.role === "datetime");
    const measure = numeric.find((c) => /revenue|sales|amount|total|profit|price/i.test(c.name)) ?? numeric[0];
    return ({
      bar: { x: firstCategory?.name ?? columns[0].name, y: measure?.name, agg: measure ? "sum" : "count" },
      line: { x: date?.name ?? numeric[0]?.name ?? columns[0].name, y: measure?.name, agg: measure ? "sum" : "count" },
      scatter: { x: numeric[0]?.name, y: (numeric[1] ?? numeric[0])?.name },
      histogram: { x: numeric[0]?.name },
      pie: { x: firstCategory?.name, agg: "count" },
    })[type];
  }

  const blank = { type: "bar", x: null, y: null, agg: "sum", group_by: "", top_n: 12, sort: "value_desc", resolution: "auto", bins: "", filters: [] };
  let state = { ...blank, ...defaults("bar") };
  let sequence = 0, lastPayload = null;

  const canvas = el("canvas", { role: "img", "aria-label": "Chart" });
  const message = el("div", { class: "chart-message", role: "status" });
  const titleBox = el("div", { class: "chart-title" });
  const form = el("div", { class: "builder" });
  const actions = el("div", { class: "btn-row" });

  // ------------------------------------------------------------------ form helpers
  const select = (options, value, onChange, { blankLabel } = {}) => {
    const node = el("select", {}, blankLabel != null ? el("option", { value: "" }, blankLabel) : null,
      options.map(([val, label]) => el("option", { value: val, selected: val === value }, label)));
    node.addEventListener("change", () => onChange(node.value));
    return node;
  };
  const colOptions = (list) => list.map((c) => [c.name, c.name]);
  const field = (label, control) => el("label", { class: "field" }, el("span", {}, label), control);
  const update = (patch, { rebuild = false } = {}) => { Object.assign(state, patch); if (rebuild) renderForm(); schedule(); };

  function renderForm() {
    const t = state.type;
    const xList = optionsFor.x(t) ?? [];
    const needsY = t === "scatter" || (["bar", "line"].includes(t) && state.agg !== "count");
    const xRole = byName[state.x]?.role;
    const xLabel = { bar: "Category (X axis)", line: "X axis", scatter: "X axis (number)", histogram: "Column to bin", pie: "Categories" }[t];
    const rows = [
      el("div", { class: "segmented", role: "radiogroup", "aria-label": "Chart type" }, TYPES.map(([value, label]) =>
        el("button", { type: "button", role: "radio", "aria-checked": String(t === value), class: t === value ? "on" : "", onclick: () => switchType(value) }, label))),
      field(xLabel, select(colOptions(xList), state.x, (v) => update({ x: v }, { rebuild: true }))),
      needsY ? field(t === "scatter" ? "Y axis (number)" : "Value (Y axis)", select(colOptions(numeric), state.y, (v) => update({ y: v }))) : null,
      ["bar", "line", "pie"].includes(t) ? field("Aggregation", select(t === "pie" ? AGGS.slice(0, 2) : AGGS, state.agg, (v) => update({ agg: v }, { rebuild: true }))) : null,
      ["bar", "line", "scatter"].includes(t) ? field(t === "scatter" ? "Colour by" : "Split by", select(colOptions(groupable.filter((c) => c.name !== state.x)), state.group_by, (v) => update({ group_by: v }), { blankLabel: "None" })) : null,
      ["bar", "pie"].includes(t) ? field("Show top", el("input", { type: "number", min: "1", max: "50", value: state.top_n, oninput: (e) => update({ top_n: e.target.value }) })) : null,
      t === "bar" ? field("Sort", select(SORTS, state.sort, (v) => update({ sort: v }))) : null,
      ["bar", "line"].includes(t) && xRole === "datetime" ? field("Group dates by", select(RESOLUTIONS, state.resolution, (v) => update({ resolution: v }))) : null,
      t === "histogram" ? field("Bins", el("input", { type: "number", min: "2", max: "100", placeholder: "automatic", value: state.bins, oninput: (e) => update({ bins: e.target.value }) })) : null,
      filtersBlock(),
    ];
    mount(form, rows);
    mount(actions,
      el("button", { class: "btn ghost small", onclick: downloadPng }, "Download PNG"),
      el("button", { class: "btn ghost small", onclick: downloadData }, "Download data (CSV)"));
  }

  function filtersBlock() {
    const rows = state.filters.map((flt, index) => {
      const family = byName[flt.column]?.family ?? "text";
      const ops = [...OPS[family], ["is_missing", "is empty"], ["not_missing", "is not empty"]];
      const valueInput = NO_VALUE.includes(flt.op) ? el("span", { class: "muted small value-spacer" })
        : el("input", { type: family === "numeric" ? "number" : family === "datetime" ? "date" : "text", step: "any", value: flt.value, placeholder: flt.op === "in" ? "a, b, c" : "value", "aria-label": "Filter value",
            oninput: (e) => update({ filters: state.filters.map((f, i) => (i === index ? { ...f, value: e.target.value } : f)) }) });
      return el("div", { class: "filter-row" },
        select(colOptions(columns), flt.column, (v) => { const fam = byName[v].family; patchFilter(index, { column: v, op: OPS[fam][0][0], value: "" }); renderForm(); }),
        select(ops, flt.op, (v) => { patchFilter(index, { op: v }); renderForm(); }), valueInput,
        el("button", { type: "button", class: "icon-btn small", "aria-label": "Remove filter", onclick: () => { update({ filters: state.filters.filter((_, i) => i !== index) }, { rebuild: true }); } }, "✕"));
    });
    return el("div", { class: "filters" }, el("span", { class: "filters-title" }, "Filters"), rows,
      state.filters.length < 5 ? el("button", { type: "button", class: "btn ghost small", onclick: addFilter }, "+ Add filter") : null);
  }
  const patchFilter = (index, patch) => { state.filters = state.filters.map((f, i) => (i === index ? { ...f, ...patch } : f)); schedule(); };
  const addFilter = () => {
    const first = columns[0];
    update({ filters: [...state.filters, { column: first.name, op: OPS[first.family][0][0], value: "" }] }, { rebuild: true });
  };

  function switchType(type) {
    const keep = { filters: state.filters, group_by: state.group_by };
    const next = { ...blank, ...keep, type, ...defaults(type) };
    // keep the earlier X column when it still makes sense; Y falls back to the default measure
    // (carrying over e.g. "unit_price" from a histogram would give a meaningless "sum of unit_price")
    // a line chart is almost always about time, so it re-picks the date column instead of keeping a category
    if (state.x && type !== "pie" && type !== "line" && optionsFor.x(type).some((c) => c.name === state.x)) next.x = state.x;
    state = next;
    renderForm();
    schedule();
  }

  // ----------------------------------------------------------------------- running
  function cleanSpec() {
    const t = state.type, spec = { type: t, x: state.x };
    if (t === "scatter" || (["bar", "line"].includes(t) && state.agg !== "count")) spec.y = state.y;
    if (["bar", "line", "pie"].includes(t)) spec.agg = state.agg;
    if (["bar", "line", "scatter"].includes(t) && state.group_by) spec.group_by = state.group_by;
    if (["bar", "pie"].includes(t)) spec.top_n = Number(state.top_n) || 12;
    if (t === "bar") spec.sort = state.sort;
    if (["bar", "line"].includes(t) && byName[state.x]?.role === "datetime") spec.resolution = state.resolution;
    if (t === "histogram" && state.bins) spec.bins = Number(state.bins);
    spec.filters = state.filters.filter((f) => f.column && (NO_VALUE.includes(f.op) || f.value !== ""))
      .map((f) => ({ column: f.column, op: f.op, value: f.op === "in" ? f.value.split(",").map((v) => v.trim()).filter(Boolean) : f.value }));
    return spec;
  }

  function showMessage(text, tone = "") {
    message.textContent = text;
    message.className = `chart-message ${tone}`;
    message.hidden = false;
    canvas.parentElement.classList.add("dim");
  }

  async function run() {
    const mine = ++sequence, spec = cleanSpec();
    if (!spec.x) { showMessage("Choose a column for the X axis."); return; }
    if (["scatter"].includes(spec.type) && !spec.y) { showMessage("This dataset needs at least one numeric column for this chart."); return; }
    if (["bar", "line"].includes(spec.type) && spec.agg !== "count" && !spec.y) { showMessage("Choose a numeric column for the value axis, or switch the aggregation to “Count of rows”."); return; }
    canvas.parentElement.classList.add("busy");
    try {
      const payload = await api(`/api/datasets/${ctx.id}/chart`, { method: "POST", body: spec });
      if (mine !== sequence) return;
      lastPayload = payload;
      message.hidden = true;
      canvas.parentElement.classList.remove("dim");
      renderChart(canvas, payload);
      const bits = [`${int(payload.rows_used)} of ${int(payload.rows_total)} rows`, ...payload.notes, payload.correlation != null ? `correlation r = ${payload.correlation}` : null].filter(Boolean);
      mount(titleBox, el("h2", {}, payload.title), el("p", { class: "muted small" }, bits.join(" · ")));
    } catch (err) {
      if (mine !== sequence) return;
      lastPayload = null;
      showMessage(err.message, "error");
    } finally { if (mine === sequence) canvas.parentElement.classList.remove("busy"); }
  }
  const schedule = debounce(run, 250);

  // ---------------------------------------------------------------------- downloads
  const slug = (text) => text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "chart";
  const csvCell = (v) => { let s = String(v ?? ""); if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`; return `"${s.replaceAll('"', '""')}"`; };
  function downloadPng() { if (lastPayload) canvas.toBlob((blob) => download(blob, `${slug(lastPayload.title)}.png`, "image/png")); }
  function downloadData() {
    const p = lastPayload;
    if (!p) return;
    let rows;
    if (p.type === "scatter") rows = [["series", p.x_label, p.y_label], ...p.datasets.flatMap((d) => d.points.map((pt) => [d.label, pt.x, pt.y]))];
    else if (p.type === "pie") rows = [[p.x_label, p.y_label], ...p.labels.map((l, i) => [l, p.datasets[0].data[i]])];
    else rows = [[p.x_label, ...p.datasets.map((d) => d.label)], ...p.labels.map((l, i) => [l, ...p.datasets.map((d) => d.data[i])])];
    download(rows.map((r) => r.map(csvCell).join(",")).join("\n"), `${slug(p.title)}.csv`);
  }

  controller = {
    apply(spec) {
      const type = spec.type in Object.fromEntries(TYPES) ? spec.type : "bar";
      state = { ...blank, ...defaults(type), ...spec, type, filters: spec.filters ?? [] };
      renderForm();
      run();
    },
  };

  mount(panel, el("div", { class: "explore" }, el("aside", { class: "card builder-card" }, el("h2", {}, "Build a chart"), form),
    el("section", { class: "card chart-card" }, titleBox, el("div", { class: "chart-wrap tall" }, canvas, message), actions)));
  document.addEventListener("theme:changed", () => lastPayload && renderChart(canvas, lastPayload));
  renderForm();
  run();
}
