// Runs before first paint (loaded in <head>) so there is no light/dark flash.
(function () {
  try {
    var saved = localStorage.getItem("theme");
    var dark = window.matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = saved || (dark ? "dark" : "light");
  } catch (e) { /* storage blocked: keep default light theme */ }
})();
