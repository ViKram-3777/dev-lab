import { el, mount, api, toast, int, pct, plural } from "./ui.js";
import { renderChart } from "./charts.js";

const LEVEL_ICON = { warning: "⚠️", info: "ℹ️" };

function stat(label, value, sub, tone = "") {
  return el("article", { class: "card stat" }, el("span", { class: "muted" }, label), el("strong", { class: tone }, value), sub ? el("span", { class: "muted small" }, sub) : null);
}

function qualityCard(quality) {
  const ring = el("div", { class: "ring", role: "img", "aria-label": `Data quality ${quality.score} out of 100` }, el("div", { class: "ring-inner" }, el("strong", {}, String(quality.score))));
  ring.style.setProperty("--pct", quality.score);
  const { completeness, uniqueness, consistency } = quality.parts;
  return el("article", { class: "card stat quality" }, ring, el("div", {}, el("span", { class: "muted" }, "Data quality"),
    el("p", { class: "small muted" }, `Completeness ${Math.round(completeness)}% · Uniqueness ${Math.round(uniqueness)}% · Consistency ${Math.round(consistency)}%`)));
}

export async function init(panel, ctx) {
  const { profile: p, dataset } = ctx.detail;
  const suggestionCharts = [];

  const findings = p.findings.length
    ? el("ul", { class: "findings" }, p.findings.map((f) => el("li", { class: `finding ${f.level}` }, el("span", { class: "finding-icon", "aria-hidden": "true" }, LEVEL_ICON[f.level]),
        el("div", {}, el("strong", {}, f.title), el("p", {}, f.detail),
          f.columns.length ? el("div", { class: "chips" }, f.columns.slice(0, 6).map((c) => el("button", { class: "chip link", onclick: () => ctx.go("columns") }, c))) : null))))
    : el("p", { class: "ok-note" }, "No data-quality issues found. This dataset looks clean.");

  const suggestions = p.suggestions.map((spec) => {
    const canvas = el("canvas", { role: "img", "aria-label": spec.title });
    const status = el("p", { class: "muted small chart-status" }, "Loading…");
    const card = el("article", { class: "card suggestion" }, el("div", { class: "card-head" }, el("h3", {}, spec.title),
      el("button", { class: "btn ghost small", onclick: () => ctx.openExplore(spec) }, "Open in Explore")), el("div", { class: "chart-wrap mini" }, canvas), status);
    suggestionCharts.push({ spec, canvas, status });
    return card;
  });

  const roleChips = Object.entries(p.role_counts).map(([role, count]) => el("span", { class: "chip" }, `${count} ${role}`));
  mount(panel,
    el("section", { class: "stats" }, stat("Rows", int(p.rows)), stat("Columns", int(p.columns), roleChips.length ? null : null),
      stat("Missing cells", pct(p.missing_pct), `${int(p.missing_cells)} empty`, p.missing_pct > 20 ? "warn" : ""),
      stat("Duplicate rows", int(p.duplicates), p.duplicates ? pct((p.duplicates / p.rows) * 100) + " of rows" : "none", p.duplicates ? "warn" : ""), qualityCard(p.quality)),
    el("div", { class: "chips role-chips" }, el("span", { class: "muted small" }, "Column types:"), roleChips),
    el("section", { class: "card" }, el("div", { class: "card-head" }, el("h2", {}, `Findings (${p.findings.length})`),
      el("div", { class: "btn-row" },
        el("a", { class: "btn ghost small", href: `/api/datasets/${ctx.id}/download` }, "Cleaned CSV"),
        p.duplicates ? el("a", { class: "btn ghost small", href: `/api/datasets/${ctx.id}/download?drop_duplicates=1` }, "CSV without duplicates") : null,
        el("a", { class: "btn ghost small", href: `/api/datasets/${ctx.id}/profile.json` }, "Profile (JSON)"))), findings),
    el("h2", { class: "section-title" }, "Suggested charts"), el("section", { class: "grid-3" }, suggestions));

  const draw = (item, payload) => renderChart(item.canvas, payload, { mini: true });
  const payloads = new Map();
  await Promise.all(suggestionCharts.map(async (item) => {
    try {
      const payload = await api(`/api/datasets/${ctx.id}/chart`, { method: "POST", body: item.spec });
      payloads.set(item, payload);
      item.status.textContent = `${int(payload.rows_used)} rows${payload.notes.length ? " · " + payload.notes.join(" · ") : ""}`;
      draw(item, payload);
    } catch (err) { item.status.textContent = err.message; }
  }));
  document.addEventListener("theme:changed", () => payloads.forEach((payload, item) => draw(item, payload)));
}
