/* Shared helpers: DOM builder (no innerHTML), API client, formatting, toasts. */
export const $ = (selector, root = document) => root.querySelector(selector);
const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== false && value != null) node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.flat().filter((child) => child != null && child !== false));
  return node;
}

/** Replace a node's children. Unlike replaceChildren(null) this never prints the text "null". */
export function mount(node, ...children) {
  node.replaceChildren(...children.flat().filter((child) => child != null && child !== false));
  return node;
}

export async function api(path, { method = "GET", body } = {}) {
  const headers = { "X-CSRF-Token": csrfToken };
  if (body && !(body instanceof FormData)) headers["Content-Type"] = "application/json";
  let response;
  try { response = await fetch(path, { method, headers, body: body && !(body instanceof FormData) ? JSON.stringify(body) : body }); }
  catch { throw new Error("Cannot reach the server. Check your connection."); }
  const data = response.status === 204 ? {} : await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "Something went wrong.");
  return data;
}

export function toast(message, kind = "ok") {
  const node = el("div", { class: `toast ${kind}`, role: "status" }, message);
  $("#toasts").append(node);
  setTimeout(() => node.classList.add("hide"), 3500);
  setTimeout(() => node.remove(), 4000);
}

export const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const compactFmt = new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 2 });
const fullFmt = new Intl.NumberFormat(undefined, { maximumFractionDigits: 6 });
export const compact = (n) => (n == null ? "–" : compactFmt.format(n));
export const full = (n) => (n == null ? "–" : fullFmt.format(n));
export const int = (n) => (n == null ? "–" : Math.round(n).toLocaleString());
export const plural = (n, word) => `${n.toLocaleString()} ${word}${n === 1 ? "" : "s"}`;
export const pct = (n) => `${n >= 10 || n === 0 ? Math.round(n) : n.toFixed(1)}%`;
export const debounce = (fn, ms) => { let timer; return (...args) => { clearTimeout(timer); timer = setTimeout(() => fn(...args), ms); }; };
export const ago = (iso) => {
  const seconds = Math.max(0, (Date.now() - new Date(iso)) / 1000);
  for (const [limit, unit, label] of [[60, 1, "s"], [3600, 60, "min"], [86400, 3600, "h"], [Infinity, 86400, "d"]]) {
    if (seconds < limit) return seconds < 45 ? "just now" : `${Math.round(seconds / unit)} ${label} ago`;
  }
};
export function download(blobOrText, filename, type = "text/csv") {
  const url = URL.createObjectURL(blobOrText instanceof Blob ? blobOrText : new Blob([blobOrText], { type }));
  const link = el("a", { href: url, download: filename });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
