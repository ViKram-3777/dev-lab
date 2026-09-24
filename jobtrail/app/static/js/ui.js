/* Shared helpers: DOM builder (no innerHTML), API client with CSRF, toasts, dates, theme. */
export const $ = (selector, root = document) => root.querySelector(selector);
export const boot = JSON.parse(document.getElementById("boot")?.textContent || "{}");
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

export async function api(path, { method = "GET", body } = {}) {
  const response = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfToken },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (response.status === 401) { window.location.href = "/login"; return null; }
  const data = response.status === 204 ? {} : await response.json().catch(() => ({}));
  if (!response.ok) throw Object.assign(new Error(data.error || "Something went wrong."), { fields: data.fields || {} });
  return data;
}

export function toast(message, kind = "ok") {
  const node = el("div", { class: `toast ${kind}`, role: "status" }, message);
  $("#toasts").append(node);
  setTimeout(() => node.classList.add("hide"), 3000);
  setTimeout(() => node.remove(), 3500);
}

// ------------------------------------------------------------------ dates (local time)
const pad = (n) => String(n).padStart(2, "0");
export const toISO = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
export const todayISO = () => toISO(new Date());
const parse = (iso) => new Date(`${iso}T00:00:00`);
export const daysBetween = (fromISO, toISOStr) => Math.round((parse(toISOStr) - parse(fromISO)) / 86400000);
export const addDays = (iso, n) => { const d = parse(iso); d.setDate(d.getDate() + n); return toISO(d); };
export const fmtDate = (iso) => parse(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
export const fmtShort = (iso) => parse(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
export const fmtDateTime = (sqlUtc) => new Date(`${sqlUtc.replace(" ", "T")}Z`)
  .toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });

export function initChrome() {
  $("#themeBtn")?.addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch { /* storage blocked */ }
    document.dispatchEvent(new Event("theme:changed"));
  });
}
