import { el, mount } from "./ui.js";

function cellStyle(r) {
  const alpha = Math.min(1, Math.abs(r)) * 0.85;
  return { background: r >= 0 ? `hsl(24 90% 52% / ${alpha})` : `hsl(217 90% 55% / ${alpha})`, color: Math.abs(r) > 0.6 ? "#fff" : "" };
}

export function init(panel, ctx) {
  const { columns, matrix, pairs } = ctx.detail.profile.correlations;
  if (columns.length < 2) {
    mount(panel, el("section", { class: "card" }, el("h2", {}, "Correlations"),
      el("p", { class: "muted" }, "Correlations need at least two numeric columns with enough distinct values. This dataset doesn't have them.")));
    return;
  }
  const open = (a, b) => ctx.openExplore({ type: "scatter", x: a, y: b });
  const table = el("table", { class: "heatmap" },
    el("thead", {}, el("tr", {}, el("th", {}), columns.map((c) => el("th", { scope: "col", title: c }, c)))),
    el("tbody", {}, columns.map((rowName, i) => el("tr", {}, el("th", { scope: "row", title: rowName }, rowName), columns.map((colName, j) => {
      const r = matrix[i][j];
      if (r == null) return el("td", { class: "na" }, "–");
      const cell = el(i === j ? "td" : "td", { class: i === j ? "diag" : "clickable", title: i === j ? rowName : `${rowName} vs ${colName}: r = ${r}`,
        tabindex: i === j ? null : "0", role: i === j ? null : "button" }, r.toFixed(2));
      if (i !== j) {
        Object.assign(cell.style, cellStyle(r));
        cell.addEventListener("click", () => open(rowName, colName));
        cell.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); open(rowName, colName); } });
      }
      return cell;
    })))));

  const strength = (r) => { const a = Math.abs(r); return a >= 0.7 ? "strong" : a >= 0.4 ? "moderate" : "weak"; };
  mount(panel,
    el("section", { class: "card" }, el("h2", {}, "Correlation matrix"),
      el("p", { class: "muted small" }, "Pearson correlation between numeric columns. Orange = move together, blue = move in opposite directions. Click a cell to see the scatter plot."),
      el("div", { class: "table-wrap" }, table)),
    el("section", { class: "card" }, el("h2", {}, "Strongest relationships"),
      el("ul", { class: "pairs" }, pairs.map((pair) => {
        const fill = el("span", { class: `pair-fill ${pair.r < 0 ? "neg" : ""}` });
        fill.style.width = `${Math.abs(pair.r) * 100}%`;
        return el("li", {}, el("button", { class: "linklike", onclick: () => open(pair.a, pair.b) }, `${pair.a} ↔ ${pair.b}`),
          el("span", { class: "pair-bar" }, fill), el("span", { class: "small" }, `r = ${pair.r.toFixed(2)} (${strength(pair.r)}${pair.r < 0 ? ", negative" : ""})`));
      })), el("p", { class: "muted small" }, "Correlation shows that two columns move together, not that one causes the other.")));
}
