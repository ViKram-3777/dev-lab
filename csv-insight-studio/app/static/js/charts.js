/* Turns a chart payload from the API into a Chart.js chart. */
import { css, compact, full } from "./ui.js";

export const PALETTE = ["#ea580c", "#2563eb", "#16a34a", "#9333ea", "#e11d48", "#0891b2", "#ca8a04", "#64748b"];
const instances = new Map();

// Charts are transparent by default, which makes downloaded PNGs unreadable; paint the card colour behind them.
const background = { id: "background", beforeDraw(chart) {
  const { ctx, width, height } = chart;
  ctx.save(); ctx.fillStyle = css("--surface"); ctx.fillRect(0, 0, width, height); ctx.restore();
} };

export function destroyChart(canvas) { instances.get(canvas)?.destroy(); instances.delete(canvas); }

export function renderChart(canvas, p, { mini = false } = {}) {
  destroyChart(canvas);
  Chart.defaults.color = css("--muted");
  Chart.defaults.borderColor = css("--border");
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  const color = (i) => PALETTE[i % PALETTE.length];
  const axisTitle = (text) => (mini ? { display: false } : { display: true, text });
  const tooltip = { callbacks: { label: (ctx) => `${ctx.dataset.label || ""}: ${full(ctx.parsed.y ?? ctx.parsed.x ?? ctx.parsed)}` } };
  const base = { responsive: true, maintainAspectRatio: false, animation: mini ? false : undefined, plugins: { tooltip } };
  let config;

  if (p.type === "bar" || p.type === "histogram") {
    const stacked = p.datasets.length > 1 && ["sum", "count"].includes(p.agg);
    const horizontal = p.type === "bar" && p.labels.length > 5 && p.labels.some((l) => String(l).length > 12);
    const valueScale = { beginAtZero: true, stacked, title: axisTitle(p.y_label), ticks: { callback: (v) => compact(v), maxTicksLimit: mini ? 4 : 8 } };
    const labelScale = { stacked, grid: { display: false }, title: axisTitle(p.x_label), ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: mini ? 6 : 14 } };
    config = { type: "bar", data: { labels: p.labels, datasets: p.datasets.map((d, i) => ({ label: d.label, data: d.data, backgroundColor: color(i),
        borderRadius: p.type === "histogram" ? 0 : 4, ...(p.type === "histogram" ? { barPercentage: 1, categoryPercentage: 0.98 } : {}) })) },
      options: { ...base, indexAxis: horizontal ? "y" : "x", scales: horizontal ? { x: valueScale, y: labelScale } : { x: labelScale, y: valueScale },
        plugins: { ...base.plugins, legend: { display: p.datasets.length > 1, position: "bottom" } } } };
  } else if (p.type === "line") {
    const single = p.datasets.length === 1;
    config = { type: "line", data: { labels: p.labels, datasets: p.datasets.map((d, i) => ({ label: d.label, data: d.data, borderColor: color(i), backgroundColor: `${color(i)}22`,
        fill: single, tension: 0.25, pointRadius: p.labels.length > 60 || mini ? 0 : 3, borderWidth: 2, spanGaps: false })) },
      options: { ...base, interaction: { mode: "index", intersect: false }, scales: { y: { beginAtZero: false, title: axisTitle(p.y_label), ticks: { callback: (v) => compact(v), maxTicksLimit: mini ? 4 : 8 } },
        x: { grid: { display: false }, title: axisTitle(p.x_label), ticks: { maxRotation: 0, autoSkip: true, maxTicksLimit: mini ? 5 : 12 } } },
        plugins: { ...base.plugins, legend: { display: !single, position: "bottom" } } } };
  } else if (p.type === "scatter") {
    config = { type: "scatter", data: { datasets: p.datasets.map((d, i) => ({ label: d.label, data: d.points, backgroundColor: `${color(i)}99`, borderColor: color(i), pointRadius: mini ? 2 : 3.5 })) },
      options: { ...base, scales: { x: { title: axisTitle(p.x_label), ticks: { callback: (v) => compact(v), maxTicksLimit: mini ? 4 : 8 } }, y: { title: axisTitle(p.y_label), ticks: { callback: (v) => compact(v), maxTicksLimit: mini ? 4 : 8 } } },
        plugins: { ...base.plugins, legend: { display: p.datasets.length > 1, position: "bottom" },
          tooltip: { callbacks: { label: (ctx) => `${p.x_label}: ${full(ctx.parsed.x)}, ${p.y_label}: ${full(ctx.parsed.y)}` } } } } };
  } else {
    config = { type: "doughnut", data: { labels: p.labels, datasets: [{ data: p.datasets[0].data, backgroundColor: p.labels.map((_, i) => color(i)), borderColor: css("--surface"), borderWidth: 2 }] },
      options: { ...base, cutout: "55%", plugins: { ...base.plugins, legend: { position: mini ? "right" : "bottom", labels: { boxWidth: 12 } },
        tooltip: { callbacks: { label: (ctx) => `${ctx.label}: ${full(ctx.parsed)} (${((ctx.parsed / ctx.dataset.data.reduce((a, b) => a + b, 0)) * 100).toFixed(1)}%)` } } } } };
  }
  config.plugins = [background];
  const chart = new Chart(canvas, config);
  instances.set(canvas, chart);
  return chart;
}
