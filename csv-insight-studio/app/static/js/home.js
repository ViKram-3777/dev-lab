import { $, el, mount, api, toast, ago, plural } from "./ui.js";

const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";

function upload(file) {
  const error = $("#uploadError");
  error.textContent = "";
  const bar = $("#progressBar");
  $("#progress").hidden = false;
  bar.style.width = "0%";
  const request = new XMLHttpRequest();   // fetch() cannot report upload progress
  request.open("POST", "/api/datasets");
  request.setRequestHeader("X-CSRF-Token", csrfToken);
  request.upload.onprogress = (event) => { if (event.lengthComputable) bar.style.width = `${Math.round((event.loaded / event.total) * 90)}%`; };
  request.onload = () => {
    let data = {};
    try { data = JSON.parse(request.responseText); } catch { /* not JSON */ }
    if (request.status === 201) { bar.style.width = "100%"; window.location.href = `/d/${data.dataset.id}`; return; }
    $("#progress").hidden = true;
    error.textContent = data.error || `Upload failed (${request.status}).`;
  };
  request.onerror = () => { $("#progress").hidden = true; error.textContent = "Network error. Check your connection and try again."; };
  const form = new FormData();
  form.append("file", file);
  request.send(form);
}

function datasetCard(dataset, onDelete) {
  const tone = dataset.quality >= 85 ? "ok" : dataset.quality >= 65 ? "warn" : "bad";
  return el("article", { class: "card dataset" },
    el("div", { class: "dataset-top" }, el("a", { class: "dataset-name", href: `/d/${dataset.id}` }, dataset.name),
      el("span", { class: `chip ${tone}`, title: "Data quality score" }, `${dataset.quality}/100`)),
    el("p", { class: "muted small" }, `${plural(dataset.rows, "row")} × ${plural(dataset.columns, "column")} · ${dataset.size_kb} KB · ${ago(dataset.created_at)}`),
    el("div", { class: "dataset-actions" }, el("a", { class: "btn primary small", href: `/d/${dataset.id}` }, "Open"),
      el("button", { class: "btn ghost small", onclick: () => onDelete(dataset) }, "Delete")));
}

async function refresh() {
  const { datasets } = await api("/api/datasets");
  $("#mine").hidden = datasets.length === 0;
  mount($("#datasets"), datasets.map((d) => datasetCard(d, async (dataset) => {
    if (!window.confirm(`Delete “${dataset.name}”?`)) return;
    try { await api(`/api/datasets/${dataset.id}`, { method: "DELETE" }); toast("Dataset deleted"); refresh(); } catch (err) { toast(err.message, "error"); }
  })));
}

export async function init() {
  const zone = $("#dropzone"), input = $("#fileInput");
  zone.addEventListener("click", () => input.click());
  zone.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); input.click(); } });
  input.addEventListener("change", () => { if (input.files[0]) upload(input.files[0]); });
  for (const type of ["dragenter", "dragover"]) zone.addEventListener(type, (event) => { event.preventDefault(); zone.classList.add("over"); });
  for (const type of ["dragleave", "drop"]) zone.addEventListener(type, (event) => { event.preventDefault(); zone.classList.remove("over"); });
  zone.addEventListener("drop", (event) => { const file = event.dataTransfer.files[0]; if (file) upload(file); });
  $("#sampleBtn").addEventListener("click", async () => {
    $("#sampleBtn").disabled = true;
    try { const { dataset } = await api("/api/datasets/sample", { method: "POST" }); window.location.href = `/d/${dataset.id}`; }
    catch (err) { $("#uploadError").textContent = err.message; $("#sampleBtn").disabled = false; }
  });
  try { await refresh(); } catch (err) { toast(err.message, "error"); }
}
