/* Shared helpers: DOM builder (no innerHTML), toasts, formatting, chart helper. */
export const $ = (selector, root = document) => root.querySelector(selector);
export const boot = JSON.parse(document.getElementById("boot")?.textContent || "{}");

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== false && value != null) node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.flat().filter((child) => child != null));
  return node;
}

export function toast(message, kind = "ok") {
  const node = el("div", { class: `toast ${kind}`, role: "status" }, message);
  $("#toasts").append(node);
  setTimeout(() => node.classList.add("hide"), 3500);
  setTimeout(() => node.remove(), 4000);
}

// API times are already local to the place ("2026-12-03T14:00"), so format the text, never convert time zones.
export const fmtTime = (iso) => (iso ? new Date(2000, 0, 1, +iso.slice(11, 13), +iso.slice(14, 16))
  .toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" }) : "–");
export const fmtHour = (iso) => new Date(2000, 0, 1, +iso.slice(11, 13)).toLocaleTimeString(undefined, { hour: "numeric" });
export const dateOf = (iso) => new Date(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10));
export const fmtDay = (iso, long = false) => dateOf(iso).toLocaleDateString(undefined,
  long ? { weekday: "long", day: "numeric", month: "long" } : { weekday: "short" });

export const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

const charts = {};
export function drawChart(id, config) {
  charts[id]?.destroy();
  Chart.defaults.color = css("--muted");
  Chart.defaults.borderColor = css("--border");
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  charts[id] = new Chart(document.getElementById(id), config);
}
