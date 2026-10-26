import { $, el, api, toast, plural } from "./ui.js";

export async function init() {
  try {
    const data = await api("/api/rules");
    $("#settings").textContent = `${plural(data.rules.length, "rule")}, checked top to bottom (first match wins). On name clashes: ${data.conflict}. Files changed in the last ${data.min_age_seconds}s are left alone.`;
    $("#rules").replaceChildren(...data.rules.map((rule) => el("li", { class: "rule" },
      el("div", { class: "rule-head" }, el("strong", {}, rule.name), el("span", { class: "chip muted" }, rule.action)),
      el("div", { class: "mono path" }, `-> ${rule.destination}/`),
      el("div", { class: "conds" }, rule.conditions.map((c) => el("span", { class: "chip" }, c))))));
  } catch (err) { toast(err.message, "error"); }

  $("#tester").addEventListener("submit", async (event) => {
    event.preventDefault();
    const f = event.target.elements;
    const out = $("#testResult");
    try {
      const params = new URLSearchParams({ name: f.name.value, size: f.size.value, age_days: f.age.value });
      const r = await api(`/api/match?${params}`);
      out.className = "test-result";
      out.replaceChildren(r.matched ? el("span", {}, "Matches ", el("strong", {}, r.rule), ` (${r.action}) -> `, el("span", { class: "mono" }, r.destination))
        : "No rule matches, so this file would be left alone.");
    } catch (err) { out.className = "test-result error-text"; out.textContent = err.message; }
  });
}
