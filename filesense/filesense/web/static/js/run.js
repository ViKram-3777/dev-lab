import { $, el, api, toast, fmtBytes, fmtWhen, plural, statusChip } from "./ui.js";

const runId = Number(document.body.dataset.runId);
let operations = [];

function renderOps() {
  const query = $("#filter").value.trim().toLowerCase();
  const rows = operations.filter((o) => !query || `${o.src} ${o.dst} ${o.rule}`.toLowerCase().includes(query));
  $("#ops").replaceChildren(rows.length ? el("table", { class: "table" },
    el("thead", {}, el("tr", {}, ["Status", "Rule", "From", "To", "Size"].map((h) => el("th", {}, h)))),
    el("tbody", {}, rows.map((o) => el("tr", {},
      el("td", {}, statusChip(o.status), o.message ? el("div", { class: "small muted" }, o.message) : null),
      el("td", {}, o.rule || "–"), el("td", { class: "mono path" }, o.src), el("td", { class: "mono path" }, o.dst), el("td", {}, fmtBytes(o.size)))))
  ) : el("p", { class: "empty muted" }, "No files match."));
}

async function load() {
  const { run, operations: ops } = await api(`/api/runs/${runId}`);
  operations = ops;
  const canUndo = !run.undone && ops.some((o) => o.status === "done");
  $("#summary").replaceChildren(
    el("div", { class: "summary" },
      el("div", {}, el("p", { class: "muted small" }, `${run.mode} · started ${fmtWhen(run.started_at)}`),
        el("p", { class: "mono path" }, `${run.source}${run.target !== run.source ? `  ->  ${run.target}` : ""}`),
        el("p", {}, plural(run.done, "file"), ` · ${fmtBytes(run.bytes)} `,
          run.failed ? el("span", { class: "chip bad" }, `${run.failed} failed`) : null,
          run.undone ? el("span", { class: "chip muted" }, "undone") : null)),
      el("button", { class: "btn danger", id: "undoBtn", disabled: !canUndo, onclick: undo }, "Undo this run")));
  renderOps();
}

async function undo() {
  if (!window.confirm("Move every file from this run back to where it came from?")) return;
  $("#undoBtn").disabled = true;
  try {
    const result = await api(`/api/runs/${runId}/undo`, { method: "POST" });
    toast(result.failed ? `Restored ${result.undone}; ${result.failed} could not be restored.` : `Restored ${plural(result.undone, "file")}.`, result.failed ? "error" : "ok");
    await load();
  } catch (err) { toast(err.message, "error"); await load(); }
}

export async function init() {
  $("#filter").addEventListener("input", renderOps);
  try { await load(); } catch (err) { toast(err.message, "error"); }
}
