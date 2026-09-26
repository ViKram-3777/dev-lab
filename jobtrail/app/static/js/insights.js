import { $, el, api, toast } from "./ui.js";

const STATUS_COLORS = { wishlist: "#64748b", applied: "#6366f1", interview: "#f59e0b", offer: "#22c55e", rejected: "#ef4444" };
const charts = {};
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

function draw(id, config) {
  charts[id]?.destroy();
  Chart.defaults.color = css("--muted");
  Chart.defaults.borderColor = css("--border");
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  charts[id] = new Chart($(`#${id}`), config);
}

function render(stats) {
  const percent = (value) => (value == null ? "–" : `${value}%`);
  $("#statCards").replaceChildren(...[
    ["Total applications", stats.total], ["In progress", stats.active],
    ["Interview rate", percent(stats.interview_rate)], ["Offer rate", percent(stats.offer_rate)],
  ].map(([label, value]) => el("article", { class: "card stat" }, el("span", { class: "muted" }, label), el("strong", {}, String(value)))));

  const plain = { responsive: true, maintainAspectRatio: false };
  draw("funnelChart", {
    type: "bar",
    data: { labels: ["Applied", "Interview", "Offer"], datasets: [{ data: Object.values(stats.funnel),
      backgroundColor: [STATUS_COLORS.applied, STATUS_COLORS.interview, STATUS_COLORS.offer], borderRadius: 8 }] },
    options: { ...plain, indexAxis: "y", plugins: { legend: { display: false } },
      scales: { x: { beginAtZero: true, ticks: { precision: 0 } }, y: { grid: { display: false } } } },
  });
  const statuses = Object.keys(stats.counts);
  draw("statusChart", {
    type: "doughnut",
    data: { labels: statuses.map((s) => s[0].toUpperCase() + s.slice(1)),
      datasets: [{ data: statuses.map((s) => stats.counts[s]), backgroundColor: statuses.map((s) => STATUS_COLORS[s]),
        borderColor: css("--surface"), borderWidth: 3 }] },
    options: { ...plain, cutout: "62%", plugins: { legend: { position: "bottom" } } },
  });
  draw("weeklyChart", {
    type: "bar",
    data: { labels: stats.weekly.map((w) => new Date(`${w.week_start}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" })),
      datasets: [{ label: "Applications", data: stats.weekly.map((w) => w.count), backgroundColor: css("--accent"), borderRadius: 6 }] },
    options: { ...plain, plugins: { legend: { display: false } },
      scales: { y: { beginAtZero: true, ticks: { precision: 0 } }, x: { grid: { display: false } } } },
  });
}

export async function init() {
  let stats;
  try { stats = await api("/api/stats"); } catch (err) { toast(err.message, "error"); return; }
  $("#empty").hidden = stats.total > 0;
  $("#content").hidden = stats.total === 0;
  if (!stats.total) return;
  render(stats);
  document.addEventListener("theme:changed", () => render(stats));
}
