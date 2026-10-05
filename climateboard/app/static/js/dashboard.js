/* Renders a weather report into the page. All text goes through textContent (no innerHTML). */
import { $, el, css, drawChart, fmtTime, fmtHour, fmtDay } from "./ui.js";

const ICONS = { "clear-day": "☀️", "clear-night": "🌙", "partly-day": "⛅", "partly-night": "☁️", cloudy: "☁️",
  fog: "🌫️", drizzle: "🌦️", rain: "🌧️", snow: "❄️", storm: "⛈️" };
const ALERT_ICONS = { danger: "🚨", warning: "⚠️", info: "ℹ️" };
const AQI_COLORS = ["#22c55e", "#eab308", "#f97316", "#ef4444", "#a855f7", "#7f1d1d"];
const AQI_LIMITS = [50, 100, 150, 200, 300];
const aqiColor = (aqi) => AQI_COLORS[Math.max(0, AQI_LIMITS.findIndex((limit) => aqi <= limit) === -1 ? 5 : AQI_LIMITS.findIndex((limit) => aqi <= limit))];

const whole = (value) => (value == null ? "–" : Math.round(value));
const withUnit = (value, unit, digits = 0) => (value == null ? "–" : `${Number(value).toFixed(digits)} ${unit}`);

function tile(label, value, sub) {
  return el("div", { class: "tile" }, el("span", { class: "tile-label" }, label), el("strong", {}, value),
    sub ? el("span", { class: "tile-sub" }, sub) : null);
}

function alertsSection(alerts) {
  if (!alerts.length) return null;
  return el("section", { class: "alerts", "aria-label": "Weather alerts" }, alerts.map((alert) =>
    el("div", { class: `alert ${alert.level}`, role: alert.level === "danger" ? "alert" : null },
      el("span", { "aria-hidden": "true" }, ALERT_ICONS[alert.level]),
      el("div", {}, el("strong", {}, alert.title), el("p", {}, alert.detail)))));
}

function hero(report, ctx) {
  const { current: c, units: u, daily } = report;
  const today = daily[0];
  const favorite = ctx.isFavorite();
  return el("section", { class: "hero", "data-sky": c.icon, "aria-label": "Current conditions" },
    el("div", { class: "hero-main" },
      el("div", { class: "hero-top" },
        el("div", {}, el("h1", {}, report.location.name),
          el("p", { class: "hero-sub" }, `${fmtDay(c.time.slice(0, 10), true)} · ${fmtTime(c.time)} local time`)),
        el("div", { class: "hero-actions" },
          el("button", { class: "hero-btn", id: "favBtn", "aria-pressed": String(favorite), "aria-label": favorite ? "Remove from saved locations" : "Save this location",
            onclick: ctx.onToggleFavorite }, favorite ? "★" : "☆"),
          el("button", { class: "hero-btn", id: "refreshBtn", "aria-label": "Refresh", onclick: ctx.onRefresh }, "↻"))),
      el("div", { class: "hero-temp" },
        el("span", { class: "hero-icon", "aria-hidden": "true" }, ICONS[c.icon]),
        el("span", { class: "temp-big" }, whole(c.temp)), el("span", { class: "temp-unit" }, u.temp)),
      el("p", { class: "hero-cond" }, c.label),
      el("p", { class: "hero-sub" }, `Feels like ${whole(c.feels_like)}° · High ${whole(today?.tmax)}° · Low ${whole(today?.tmin)}°`)),
    el("div", { class: "tiles" },
      tile("Humidity", c.humidity == null ? "–" : `${c.humidity}%`),
      tile("Wind", withUnit(c.wind.speed, u.speed), `${c.wind.compass || ""}${c.wind.gust != null ? ` · gusts ${Math.round(c.wind.gust)}` : ""}`),
      tile("Pressure", withUnit(c.pressure, u.pressure, u.pressure === "inHg" ? 2 : 0)),
      tile("UV index", c.uv == null ? "–" : String(Math.round(c.uv)), c.uv_category),
      tile("Cloud cover", c.cloud_cover == null ? "–" : `${c.cloud_cover}%`),
      tile("Precipitation", withUnit(c.precip, u.precip, u.precip === "in" ? 2 : 1)),
      tile("Sunrise", fmtTime(today?.sunrise)), tile("Sunset", fmtTime(today?.sunset))));
}

function insightsCard(insights, units) {
  const { outdoor, best_time: best, clothing } = insights;
  const ring = el("div", { class: "ring", role: "img", "aria-label": `Outdoor score ${outdoor.score} out of 100, ${outdoor.label}` },
    el("div", { class: "ring-inner" }, el("strong", {}, String(outdoor.score)), el("span", { class: "muted" }, outdoor.label)));
  ring.style.setProperty("--pct", outdoor.score);
  return el("section", { class: "card insights" },
    el("div", { class: "insight" }, ring, el("div", {}, el("h2", {}, "Outdoor score"), el("p", { class: "muted" }, "How pleasant it is outside right now: comfort, rain, wind and air quality."))),
    el("div", { class: "insight" }, el("span", { class: "insight-icon", "aria-hidden": "true" }, "🕒"),
      el("div", {}, el("h2", {}, "Best time to go out"),
        best ? el("p", {}, el("strong", {}, fmtTime(best.time)), ` · ${whole(best.temp)}${units.temp}${best.precip_prob ? ` · ${best.precip_prob}% rain` : ""}`)
          : el("p", { class: "muted" }, "No daylight hours in the next 24 hours."))),
    el("div", { class: "insight" }, el("span", { class: "insight-icon", "aria-hidden": "true" }, "🧥"),
      el("div", {}, el("h2", {}, "What to wear"), el("p", {}, clothing))));
}

function hourlySection(report) {
  const { hourly, units } = report;
  const strip = el("ol", { class: "hours", "aria-label": "Next 24 hours" }, hourly.map((hour, i) => el("li", { class: "hour" },
    el("span", { class: "muted" }, i === 0 ? "Now" : fmtHour(hour.time)), el("span", { class: "hour-icon", "aria-hidden": "true" }, ICONS[hour.icon]),
    el("strong", {}, `${whole(hour.temp)}°`), el("span", { class: "rain" }, hour.precip_prob >= 20 ? `💧${hour.precip_prob}%` : "\u00a0"))));
  return el("section", { class: "card" }, el("h2", {}, "Next 24 hours"), strip,
    el("div", { class: "chart-wrap" }, el("canvas", { id: "hourlyChart", role: "img", "aria-label": `Hourly temperature in ${units.temp} and chance of rain` })));
}

function dailySection(report) {
  const { daily, units } = report;
  const lows = daily.map((d) => d.tmin).filter((v) => v != null), highs = daily.map((d) => d.tmax).filter((v) => v != null);
  const min = Math.min(...lows), span = Math.max(1, Math.max(...highs) - min);
  return el("section", { class: "card" }, el("h2", {}, "7-day forecast"),
    el("ul", { class: "days" }, daily.map((day, i) => {
      const fill = el("span", { class: "range-fill" });
      fill.style.left = `${((day.tmin - min) / span) * 100}%`;
      fill.style.width = `${Math.max(4, ((day.tmax - day.tmin) / span) * 100)}%`;
      return el("li", { class: "day" },
        el("span", { class: "day-name" }, i === 0 ? "Today" : fmtDay(day.date)),
        el("span", { class: "day-icon", "aria-hidden": "true", title: day.label }, ICONS[day.icon]),
        el("span", { class: "day-rain" }, day.precip_prob >= 20 ? `💧${day.precip_prob}%` : ""),
        el("span", { class: "day-low" }, `${whole(day.tmin)}°`),
        el("span", { class: "range", "aria-hidden": "true" }, fill),
        el("span", { class: "day-high" }, `${whole(day.tmax)}°`),
        el("span", { class: "sr-only" }, `${day.label}, low ${whole(day.tmin)}, high ${whole(day.tmax)} ${units.temp}`));
    })));
}

function airSection(air) {
  if (!air) {
    return el("section", { class: "card" }, el("h2", {}, "Air quality"),
      el("p", { class: "muted" }, "Air-quality data is not available for this location right now."));
  }
  const marker = el("span", { class: "scale-marker" });
  marker.style.left = `${Math.min(100, ((air.aqi ?? 0) / 300) * 100)}%`;
  const pollutants = [["PM2.5", air.pm2_5], ["PM10", air.pm10], ["NO₂", air.no2], ["O₃", air.o3], ["SO₂", air.so2], ["CO", air.co]];
  return el("section", { class: "card" }, el("h2", {}, "Air quality"), el("p", { class: "muted small" }, "US AQI"),
    el("div", { class: "aqi-head" }, el("strong", { class: "aqi-num" }, air.aqi == null ? "–" : String(air.aqi)),
      air.category ? el("span", { class: `pill ${air.category.level}` }, air.category.label) : null),
    el("div", { class: "scale", "aria-hidden": "true" }, marker),
    air.category ? el("p", { class: "muted" }, air.category.advice) : null,
    el("div", { class: "pollutants" }, pollutants.map(([name, value]) => el("div", { class: "pollutant" },
      el("span", { class: "muted" }, name), el("strong", {}, value == null ? "–" : String(value)), el("span", { class: "tile-sub" }, "µg/m³")))),
    air.hourly.length ? el("div", { class: "chart-wrap short" }, el("canvas", { id: "aqiChart", role: "img", "aria-label": "Air quality index over the next 24 hours" })) : null);
}

function drawCharts(report) {
  const accent = css("--accent"), rain = css("--rain");
  const hours = report.hourly;
  drawChart("hourlyChart", {
    type: "bar",
    data: { labels: hours.map((h) => fmtHour(h.time)), datasets: [
      { type: "line", label: `Temperature (${report.units.temp})`, data: hours.map((h) => h.temp), borderColor: accent, backgroundColor: `${accent}33`,
        tension: 0.35, pointRadius: 0, fill: true, yAxisID: "y", order: 1 },
      { type: "bar", label: "Chance of rain (%)", data: hours.map((h) => h.precip_prob), backgroundColor: `${rain}77`, borderRadius: 4, yAxisID: "y1", order: 2 }] },
    options: { responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
      scales: { y: { position: "left", ticks: { callback: (v) => `${v}°` } },
        y1: { position: "right", min: 0, max: 100, grid: { drawOnChartArea: false }, ticks: { callback: (v) => `${v}%` } },
        x: { grid: { display: false }, ticks: { maxTicksLimit: 8, maxRotation: 0 } } } },
  });
  if (report.air?.hourly.length) {
    const points = report.air.hourly;
    drawChart("aqiChart", {
      type: "line",
      data: { labels: points.map((p) => fmtHour(p.time)), datasets: [{ label: "US AQI", data: points.map((p) => p.aqi), borderColor: accent, tension: 0.3,
        pointBackgroundColor: points.map((p) => aqiColor(p.aqi ?? 0)), pointRadius: 3 }] },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true }, x: { grid: { display: false }, ticks: { maxTicksLimit: 6, maxRotation: 0 } } } },
    });
  }
}

/** ctx = { isFavorite(): boolean, onToggleFavorite(), onRefresh() } */
export function renderReport(report, ctx) {
  // replaceChildren() would print a literal "null", so drop empty sections first.
  $("#dashboard").replaceChildren(...[
    alertsSection(report.insights.alerts), hero(report, ctx), insightsCard(report.insights, report.units),
    hourlySection(report), el("div", { class: "grid-2" }, dailySection(report), airSection(report.air)),
    report.meta.stale ? el("p", { class: "notice" }, "Showing saved data because the weather service is unavailable right now.") : null,
  ].filter(Boolean));
  drawCharts(report);
}
