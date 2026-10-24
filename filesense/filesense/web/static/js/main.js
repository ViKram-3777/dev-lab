import { $, } from "./ui.js";

$("#themeBtn").addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  try { localStorage.setItem("theme", next); } catch { /* storage blocked */ }
  document.dispatchEvent(new Event("theme:changed"));
});
const closeNav = () => document.body.classList.remove("nav-open");
$("#menuBtn").addEventListener("click", () => document.body.classList.toggle("nav-open"));
$("#scrim").addEventListener("click", closeNav);
document.addEventListener("keydown", (event) => { if (event.key === "Escape") closeNav(); });

const pages = { dashboard: () => import("./dashboard.js"), runs: () => import("./runs.js"),
  folders: () => import("./folders.js"), rules: () => import("./rules.js") };
const page = document.body.dataset.page === "runs" && document.body.dataset.runId ? "run" : document.body.dataset.page;
(page === "run" ? import("./run.js") : pages[page]?.())?.then((module) => module.init());
