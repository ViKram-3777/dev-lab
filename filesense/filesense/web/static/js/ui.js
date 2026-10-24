/* Shared helpers: DOM builder (no innerHTML), API client with CSRF, formatting, charts. */
export const $ = (selector, root = document) => root.querySelector(selector);
const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";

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

export async function api(path, { method = "GET" } = {}) {
  let response;
  try { response = await fetch(path, { method, headers: { "X-CSRF-Token": csrfToken } }); }
  catch { throw new Error("Cannot reach the FileSense server. Is it still running?"); }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "Something went wrong.");
  return data;
}

export function toast(message, kind = "ok") {
  const node = el("div", { class: `toast ${kind}`, role: "status" }, message);
  $("#toasts").append(node);
  setTimeout(() => node.classList.add("hide"), 3500);
  setTimeout(() => node.remove(), 4000);
}

export function fmtBytes(bytes) {
  let size = bytes;
  for (const unit of ["B", "KB", "MB", "GB", "TB"]) {
    if (size < 1024 || unit === "TB") return unit === "B" ? `${Math.round(size)} B` : `${size.toFixed(1)} ${unit}`;
    size /= 1024;
  }
}
export const fmtWhen = (iso) => new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
export const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
export const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

const charts = {};
export function drawChart(id, config) {
  charts[id]?.destroy();
  Chart.defaults.color = css("--muted");
  Chart.defaults.borderColor = css("--border");
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  charts[id] = new Chart(document.getElementById(id), config);
}

export function statusChip(status) {
  const tone = { done: "ok", undone: "muted", failed: "bad", undo_failed: "bad" }[status] || "muted";
  return el("span", { class: `chip ${tone}` }, status.replace("_", " "));
}

export function runsTable(runs) {
  return el("table", { class: "table" },
    el("thead", {}, el("tr", {}, ["Run", "When", "Mode", "Source", "Files", "Size", "State"].map((h) => el("th", {}, h)))),
    el("tbody", {}, runs.map((run) => el("tr", {},
      el("td", {}, el("a", { href: `/runs/${run.id}` }, `#${run.id}`)),
      el("td", {}, fmtWhen(run.started_at)), el("td", {}, el("span", { class: "chip muted" }, run.mode)),
      el("td", { class: "mono path" }, run.source), el("td", {}, String(run.done)), el("td", {}, fmtBytes(run.bytes)),
      el("td", {}, run.undone ? el("span", { class: "chip muted" }, "undone")
        : run.failed ? el("span", { class: "chip bad" }, `${run.failed} failed`) : el("span", { class: "chip ok" }, "ok"))))));
}
