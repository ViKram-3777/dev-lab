/* Workspace shell: loads the dataset once, then lazily initialises each tab. */
import { $, el, mount, api, toast, plural } from "./ui.js";

const TABS = ["overview", "columns", "correlations", "explore", "data"];
const modules = {};
const ctx = { id: document.body.dataset.datasetId, detail: null, go: (tab) => { window.location.hash = tab; }, openExplore: null };

const initializing = {};   // tab name -> promise, so a tab is only ever initialised once even if shown twice at the same moment

function ensureTab(name) {
  initializing[name] ??= (async () => {
    modules[name] = await import(`./${name}.js`);
    await modules[name].init($(`#tab-${name}`), ctx);
  })();
  return initializing[name];
}

async function showTab(name) {
  if (!TABS.includes(name)) name = "overview";
  document.querySelectorAll(".tabs [role=tab]").forEach((tab) => tab.setAttribute("aria-selected", String(tab.dataset.tab === name)));
  for (const tab of TABS) $(`#tab-${tab}`).hidden = tab !== name;
  if (ctx.detail) await ensureTab(name);
}

ctx.openExplore = async (spec) => {
  ctx.go("explore");
  await showTab("explore");
  modules.explore.apply(spec);
};

export async function init() {
  document.querySelectorAll(".tabs [role=tab]").forEach((tab) => tab.addEventListener("click", () => ctx.go(tab.dataset.tab)));
  window.addEventListener("hashchange", () => showTab(window.location.hash.slice(1)));
  $("#deleteBtn").addEventListener("click", async () => {
    if (!window.confirm("Delete this dataset? This cannot be undone.")) return;
    try { await api(`/api/datasets/${ctx.id}`, { method: "DELETE" }); window.location.href = "/"; } catch (err) { toast(err.message, "error"); }
  });
  try {
    ctx.detail = await api(`/api/datasets/${ctx.id}`);
    const { dataset, profile } = ctx.detail;
    $("#dsName").textContent = dataset.name;
    $("#dsMeta").textContent = `${plural(dataset.rows, "row")} × ${plural(dataset.columns, "column")} · ${dataset.size_kb} KB · ${profile.notes.encoding || "utf-8"}, ${{ ",": "comma", ";": "semicolon", "\t": "tab", "|": "pipe" }[profile.notes.delimiter] || "comma"}-delimited`;
    $("#loading").hidden = true;
    await showTab(window.location.hash.slice(1));
  } catch (err) {
    mount($("#loading"), el("p", { class: "error-text" }, err.message));
    $("#loading").className = "card";
  }
}
