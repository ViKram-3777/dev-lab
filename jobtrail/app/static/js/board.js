/* Kanban board: render, drag & drop (with a keyboard/touch-friendly "move to" fallback), dialog, reminders. */
import { $, el, api, boot, toast, todayISO, daysBetween, addDays, fmtShort, fmtDateTime } from "./ui.js";

const STATUSES = boot.statuses;
const LABELS = { wishlist: "Wishlist", applied: "Applied", interview: "Interview", offer: "Offer", rejected: "Rejected" };
const REMINDER_STATUSES = new Set(["wishlist", "applied", "interview"]);
const END = 100000; // "append to the end"; the server clamps it

let apps = [];
let dragId = null;
const filters = { query: "", priority: "" };
const indicator = el("div", { class: "drop-indicator" });
const board = $("#board");

const byPosition = (a, b) => a.position - b.position || a.id - b.id;
const inColumn = (status) => apps.filter((a) => a.status === status).sort(byPosition);

function isVisible(app) {
  if (filters.priority && app.priority !== filters.priority) return false;
  const q = filters.query.trim().toLowerCase();
  return !q || [app.company, app.role, app.location, app.notes].some((text) => text.toLowerCase().includes(q));
}

/** Describe the follow-up reminder for a card, or null if none applies. */
function followUp(app) {
  if (!app.follow_up_date || !REMINDER_STATUSES.has(app.status)) return null;
  const days = daysBetween(todayISO(), app.follow_up_date);
  if (days < 0) return { text: `Overdue ${-days}d`, tone: "bad" };
  if (days === 0) return { text: "Follow up today", tone: "warn" };
  if (days <= 3) return { text: `Follow up in ${days}d`, tone: "warn" };
  return { text: `Follow up ${fmtShort(app.follow_up_date)}`, tone: "muted" };
}

// ------------------------------------------------------------------ rendering
function card(app) {
  const reminder = followUp(app);
  const mover = el("select", { class: "card-move", "aria-label": `Move ${app.company} to another column` },
    STATUSES.map((s) => el("option", { value: s, selected: s === app.status }, LABELS[s])));
  mover.addEventListener("change", () => moveApp(app.id, mover.value, END));

  const node = el("article", { class: `app-card prio-${app.priority}`, "data-id": app.id, draggable: "true", tabindex: "0",
      "aria-label": `${app.company}, ${app.role}. Press Enter to edit.` },
    el("div", { class: "card-top" }, el("strong", {}, app.company), el("span", { class: `pill ${app.priority}` }, app.priority)),
    el("div", { class: "card-role" }, app.role),
    el("div", { class: "card-chips" }, app.location ? el("span", { class: "chip" }, app.location) : null,
      app.salary ? el("span", { class: "chip" }, app.salary) : null),
    el("div", { class: "card-foot" },
      reminder ? el("span", { class: `badge ${reminder.tone}` }, reminder.text)
        : el("span", { class: "muted small" }, app.applied_date ? `Applied ${fmtShort(app.applied_date)}` : "Not applied yet"),
      mover));
  node.addEventListener("click", (event) => { if (!event.target.closest("select")) openDialog(app); });
  node.addEventListener("keydown", (event) => {
    if (event.target === node && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); openDialog(app); }
  });
  return node;
}

function column(status) {
  const all = inColumn(status);
  const shown = all.filter(isVisible);
  return el("section", { class: `column col-${status}` },
    el("header", { class: "column-head" },
      el("h2", {}, LABELS[status]),
      el("span", { class: "count" }, shown.length === all.length ? String(all.length) : `${shown.length}/${all.length}`),
      el("button", { class: "icon-btn small", "aria-label": `Add application to ${LABELS[status]}`, onclick: () => openDialog(null, status) }, "+")),
    el("div", { class: "column-body", "data-status": status },
      shown.length ? shown.map(card) : el("p", { class: "empty muted" }, all.length ? "No matches" : "Drop cards here")));
}

function render() {
  board.replaceChildren(...STATUSES.map(column));
  renderReminders();
}

function renderReminders() {
  const due = apps.filter((a) => { const f = followUp(a); return f && (f.tone === "bad" || f.text === "Follow up today"); })
    .sort((a, b) => a.follow_up_date.localeCompare(b.follow_up_date));
  const box = $("#reminders");
  box.hidden = due.length === 0;
  if (!due.length) return;
  $("#reminderSummary").textContent = `🔔 ${due.length} follow-up${due.length > 1 ? "s" : ""} due or overdue`;
  $("#reminderList").replaceChildren(...due.map((app) => el("li", {},
    el("button", { class: "linklike", onclick: () => openDialog(app) }, `${app.company} — ${app.role}`),
    el("span", { class: "muted" }, ` · ${followUp(app).text}`),
    el("button", { class: "btn ghost small", onclick: () => snooze(app) }, "Snooze 3 days"))));
}

// ----------------------------------------------------------------- data changes
function mergeRows(rows) {
  for (const row of rows) {
    const index = apps.findIndex((a) => a.id === row.id);
    if (index >= 0) apps[index] = row; else apps.push(row);
  }
}

async function moveApp(id, status, index) {
  const app = apps.find((a) => a.id === id);
  if (!app) return;
  const snapshot = apps.map((a) => ({ ...a }));
  // Optimistic update: same ordering rule as the server.
  const ids = inColumn(status).filter((a) => a.id !== id).map((a) => a.id);
  ids.splice(Math.max(0, Math.min(index, ids.length)), 0, id);
  app.status = status;
  ids.forEach((appId, position) => { apps.find((a) => a.id === appId).position = position; });
  render();
  try {
    mergeRows((await api(`/api/applications/${id}/move`, { method: "POST", body: { status, index } })).applications);
    render();
  } catch (err) {
    apps = snapshot;
    render();
    toast(err.message, "error");
  }
}

async function snooze(app) {
  try {
    mergeRows([await api(`/api/applications/${app.id}`, { method: "PUT", body: { ...app, follow_up_date: addDays(todayISO(), 3) } })]);
    render();
    toast("Reminder snoozed for 3 days");
  } catch (err) { toast(err.message, "error"); }
}

// ------------------------------------------------------------------ drag & drop
function dropTarget(body, y) {
  const cards = [...body.querySelectorAll(".app-card:not(.dragging)")];
  return { before: cards.find((c) => { const r = c.getBoundingClientRect(); return y < r.top + r.height / 2; }) || null };
}

function clearDrag() {
  dragId = null;
  indicator.remove();
  board.querySelectorAll(".dragging, .drag-over").forEach((n) => n.classList.remove("dragging", "drag-over"));
}

board.addEventListener("dragstart", (event) => {
  const node = event.target instanceof Element && event.target.closest(".app-card");
  if (!node) return;
  dragId = Number(node.dataset.id);
  event.dataTransfer.effectAllowed = "move";
  event.dataTransfer.setData("text/plain", String(dragId));
  requestAnimationFrame(() => node.classList.add("dragging"));
});
board.addEventListener("dragend", clearDrag);
board.addEventListener("dragover", (event) => {
  const body = dragId != null && event.target instanceof Element && event.target.closest(".column-body");
  if (!body) return;
  event.preventDefault();
  event.dataTransfer.dropEffect = "move";
  board.querySelectorAll(".drag-over").forEach((n) => n !== body && n.classList.remove("drag-over"));
  body.classList.add("drag-over");
  body.insertBefore(indicator, dropTarget(body, event.clientY).before);
});
board.addEventListener("drop", (event) => {
  const body = dragId != null && event.target instanceof Element && event.target.closest(".column-body");
  if (!body) return;
  event.preventDefault();
  const id = dragId;
  const status = body.dataset.status;
  const { before } = dropTarget(body, event.clientY);
  // Translate the position among *visible* cards into an index among all cards of the column.
  const full = inColumn(status).filter((a) => a.id !== id);
  const index = before ? full.findIndex((a) => a.id === Number(before.dataset.id)) : full.length;
  clearDrag();
  moveApp(id, status, index < 0 ? full.length : index);
});

// ----------------------------------------------------------------------- dialog
const dialog = $("#appDialog");
const form = $("#appForm");
const field = (name) => form.elements[name];
const showErrors = (errors = {}) =>
  form.querySelectorAll("[data-error]").forEach((n) => { n.textContent = errors[n.dataset.error] || ""; });

field("status").replaceChildren(...STATUSES.map((s) => el("option", { value: s }, LABELS[s])));
field("priority").replaceChildren(...boot.priorities.map((p) => el("option", { value: p }, p[0].toUpperCase() + p.slice(1))));

async function openDialog(app = null, presetStatus = "wishlist") {
  form.reset();
  showErrors();
  form.dataset.id = app ? app.id : "";
  $("#dlgTitle").textContent = app ? "Edit application" : "Add application";
  $("#deleteBtn").hidden = !app;
  $("#timelineWrap").hidden = true;
  for (const name of ["company", "role", "location", "salary", "job_url", "applied_date", "follow_up_date", "notes"]) {
    field(name).value = app?.[name] ?? "";
  }
  field("status").value = app ? app.status : presetStatus;
  field("priority").value = app ? app.priority : "medium";
  dialog.showModal();
  field("company").focus();
  if (app) loadHistory(app.id);
}

async function loadHistory(id) {
  try {
    const { history } = await api(`/api/applications/${id}`);
    if (form.dataset.id !== String(id) || !history.length) return;
    $("#timeline").replaceChildren(...history.map((h) => el("li", {},
      el("strong", {}, h.from_status ? `${LABELS[h.from_status]} → ${LABELS[h.to_status]}` : `Added to ${LABELS[h.to_status]}`),
      el("span", { class: "muted" }, ` · ${fmtDateTime(h.changed_at)}`))));
    $("#timelineWrap").hidden = false;
  } catch { /* history is a nicety; ignore */ }
}

dialog.querySelectorAll("[data-close]").forEach((btn) => btn.addEventListener("click", () => dialog.close()));

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const payload = Object.fromEntries(
    ["company", "role", "status", "priority", "location", "salary", "job_url", "applied_date", "follow_up_date", "notes"]
      .map((name) => [name, field(name).value.trim()]));
  const errors = {};
  if (!payload.company) errors.company = "Company is required.";
  if (!payload.role) errors.role = "Role is required.";
  if (payload.job_url && !/^https?:\/\/\S+$/i.test(payload.job_url)) errors.job_url = "Enter a valid http(s) link.";
  showErrors(errors);
  if (Object.keys(errors).length) return;

  const id = form.dataset.id;
  const saveBtn = $("#saveBtn");
  saveBtn.disabled = true;
  try {
    mergeRows([await api(id ? `/api/applications/${id}` : "/api/applications", { method: id ? "PUT" : "POST", body: payload })]);
    dialog.close();
    render();
    toast(id ? "Application updated" : "Application added");
  } catch (err) {
    showErrors({ ...err.fields, form: Object.keys(err.fields).length ? "" : err.message });
  } finally { saveBtn.disabled = false; }
});

$("#deleteBtn").addEventListener("click", async () => {
  const app = apps.find((a) => a.id === Number(form.dataset.id));
  if (!app || !window.confirm(`Delete the ${app.company} application? This cannot be undone.`)) return;
  try {
    await api(`/api/applications/${app.id}`, { method: "DELETE" });
    apps = apps.filter((a) => a.id !== app.id);
    dialog.close();
    render();
    toast("Application deleted");
  } catch (err) { toast(err.message, "error"); }
});

// ------------------------------------------------------------------------ init
export async function init() {
  $("#addBtn").addEventListener("click", () => openDialog());
  $("#search").addEventListener("input", (event) => { filters.query = event.target.value; render(); });
  $("#priorityFilter").addEventListener("change", (event) => { filters.priority = event.target.value; render(); });
  try { apps = (await api("/api/applications")).applications; } catch (err) { toast(err.message, "error"); }
  render();
}
