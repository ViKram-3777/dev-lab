import { $ } from "./ui.js";

$("#themeBtn").addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  try { localStorage.setItem("theme", next); } catch { /* storage blocked */ }
  document.dispatchEvent(new Event("theme:changed"));
});

const pages = { home: () => import("./home.js"), workspace: () => import("./workspace.js") };
pages[document.body.dataset.page]?.().then((module) => module.init());
