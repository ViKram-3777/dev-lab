import { $, el, api, toast, fmtBytes, plural } from "./ui.js";

const dialog = $("#confirm");
const confirmAction = (text) => new Promise((resolve) => {
  $("#confirmText").textContent = text;
  const finish = (value) => { dialog.close(); resolve(value); };
  $("#confirmYes").onclick = () => finish(true);
  $("#confirmNo").onclick = () => finish(false);
  dialog.addEventListener("cancel", () => resolve(false), { once: true });
  dialog.showModal();
});

function planTable(plan) {
  if (!plan.items.length) return el("p", { class: "empty muted" }, "Nothing to organize right now.");
  return el("div", { class: "table-wrap" }, el("table", { class: "table" },
    el("thead", {}, el("tr", {}, ["Rule", "File", "Destination", "Size"].map((h) => el("th", {}, h)))),
    el("tbody", {}, plan.items.map((i) => el("tr", {},
      el("td", {}, el("span", { class: "chip muted" }, i.rule)), el("td", { class: "mono path" }, i.file),
      el("td", { class: "mono path" }, i.destination, i.note ? el("span", { class: "small muted" }, " (renamed)") : null), el("td", {}, fmtBytes(i.size)))))));
}

function folderCard(folder) {
  const output = el("div", { class: "plan" });
  const previewBtn = el("button", { class: "btn ghost", disabled: !folder.exists }, "Preview");

  async function preview() {
    previewBtn.disabled = true;
    try {
      const plan = await api(`/api/folders/${encodeURIComponent(folder.name)}/plan`);
      const { files, bytes, skipped, skip_reasons: reasons } = plan.summary;
      const skippedText = skipped ? ` · ${skipped} skipped (${Object.entries(reasons).map(([r, n]) => `${n} ${r}`).join(", ")})` : "";
      const run = el("button", { class: "btn primary", disabled: files === 0, onclick: () => organize(plan) }, `Organize ${plural(files, "file")}`);
      output.replaceChildren(...[el("p", { class: "muted" }, `${plural(files, "file")}, ${fmtBytes(bytes)} to organize${skippedText}`),
        planTable(plan), plan.truncated ? el("p", { class: "muted small" }, "Showing the first 500 files.") : null,
        el("div", { class: "actions" }, run)].filter(Boolean));  // replaceChildren(null) would print the text "null"
    } catch (err) { output.replaceChildren(el("p", { class: "error-text" }, err.message)); }
    previewBtn.disabled = false;
  }

  async function organize(plan) {
    const ok = await confirmAction(`This moves ${plural(plan.summary.files, "file")} inside ${folder.target}. Nothing is overwritten, and you can undo the whole run afterwards.`);
    if (!ok) return;
    try {
      const result = await api(`/api/folders/${encodeURIComponent(folder.name)}/organize`, { method: "POST" });
      toast(`Organized ${plural(result.done, "file")}${result.failed ? `, ${result.failed} failed` : ""}.`, result.failed ? "error" : "ok");
      output.replaceChildren(el("p", {}, `Done. `, result.run_id ? el("a", { href: `/runs/${result.run_id}` }, `View run #${result.run_id}`) : "Nothing needed organizing."));
    } catch (err) { toast(err.message, "error"); }
  }
  previewBtn.addEventListener("click", preview);
  return el("article", { class: "card" },
    el("div", { class: "card-head" }, el("div", {}, el("h2", {}, folder.name),
      el("p", { class: "mono path muted small" }, `${folder.source}${folder.target !== folder.source ? `  ->  ${folder.target}` : ""}${folder.recursive ? "  (includes sub-folders)" : ""}`),
      folder.exists ? null : el("p", { class: "error-text small" }, "This folder does not exist.")), previewBtn), output);
}

export async function init() {
  try {
    const { folders } = await api("/api/folders");
    $("#noFolders").hidden = folders.length > 0;
    $("#folders").replaceChildren(...folders.map(folderCard));
  } catch (err) { toast(err.message, "error"); }
}
