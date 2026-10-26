import { $, el, api, toast, fmtBytes, plural, runsTable, drawChart, css } from "./ui.js";

const PALETTE = ["#10b981", "#6366f1", "#f59e0b", "#ef4444", "#06b6d4", "#a855f7", "#ec4899", "#84cc16", "#64748b"];

function render(stats) {
  $("#stats").replaceChildren(...[
    ["Files organized", stats.files.toLocaleString(), "ok"], ["Space organized", fmtBytes(stats.bytes), ""],
    ["Runs", String(stats.runs), ""], ["Failures", String(stats.failed), stats.failed ? "bad" : ""],
  ].map(([label, value, tone]) => el("article", { class: "card stat" }, el("span", { class: "muted" }, label), el("strong", { class: tone }, value))));

  const hasRuns = stats.runs > 0;
  $("#welcome").hidden = hasRuns;
  $("#charts").hidden = !hasRuns;
  $("#recentCard").hidden = !hasRuns;
  if (!hasRuns) return;

  const top = stats.by_rule.slice(0, 8);
  const rest = stats.by_rule.slice(8).reduce((sum, r) => sum + r.files, 0);
  const slices = rest ? [...top, { rule: "Remaining rules", files: rest }] : top;
  drawChart("ruleChart", {
    type: "doughnut",
    data: { labels: slices.map((s) => s.rule), datasets: [{ data: slices.map((s) => s.files), backgroundColor: PALETTE, borderColor: css("--surface"), borderWidth: 3 }] },
    options: { responsive: true, maintainAspectRatio: false, cutout: "60%", plugins: { legend: { position: "right" } } },
  });
  drawChart("dayChart", {
    type: "bar",
    data: { labels: stats.per_day.map((d) => new Date(`${d.day}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" })),
      datasets: [{ label: "Files", data: stats.per_day.map((d) => d.files), backgroundColor: css("--accent"), borderRadius: 5 }] },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } },
      scales: { y: { beginAtZero: true, ticks: { precision: 0 } }, x: { grid: { display: false }, ticks: { maxTicksLimit: 7, maxRotation: 0 } } } },
  });
  $("#recent").replaceChildren(runsTable(stats.recent));
}

export async function init() {
  try {
    let stats = await api("/api/stats");
    render(stats);
    document.addEventListener("theme:changed", () => render(stats));
  } catch (err) { toast(err.message, "error"); }
}
