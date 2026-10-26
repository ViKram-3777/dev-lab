import { $, api, toast, runsTable } from "./ui.js";

export async function init() {
  try {
    const { runs } = await api("/api/runs");
    $("#empty").hidden = runs.length > 0;
    if (runs.length) $("#runs").replaceChildren(runsTable(runs));
  } catch (err) { toast(err.message, "error"); }
}
