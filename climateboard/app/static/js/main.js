/* ClimateBoard controller: wires search, geolocation, favorites, units, theme and data loading. */
import { $, el, boot, toast } from "./ui.js";
import { store } from "./store.js";
import { createCombobox } from "./search.js";
import { renderReport } from "./dashboard.js";

let units = store.units();
let place = null;        // { name, lat, lon } currently shown
let report = null;
let requestId = 0;       // ignore responses that arrive after a newer request
let refreshTimer = null;

// ---------------------------------------------------------------------- data
async function fetchReport(target) {
  const params = new URLSearchParams({ lat: target.lat, lon: target.lon, units, name: target.name });
  let response;
  try { response = await fetch(`/api/report?${params}`); } catch { throw new Error("Network error. Check your connection and try again."); }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "Something went wrong.");
  return data;
}

function setLoading(on) {
  $("#status").replaceChildren(...(on ? [el("div", { class: "skeleton" }), el("div", { class: "skeleton short" })] : []));
}

function showError(message) {
  $("#status").replaceChildren(el("div", { class: "error-box", role: "alert" }, el("span", {}, message),
    place ? el("button", { class: "btn small", onclick: () => load(place) }, "Try again") : null));
}

async function load(target, { silent = false } = {}) {
  const id = ++requestId;
  place = target;
  if (!silent) { setLoading(true); $("#welcome").hidden = true; }
  try {
    const data = await fetchReport(target);
    if (id !== requestId) return;
    report = data;
    $("#status").replaceChildren();
    $("#welcome").hidden = true;
    draw();
    store.setLast(target);
    document.title = `${target.name} · ClimateBoard`;
    history.replaceState(null, "", `?${new URLSearchParams({ lat: target.lat, lon: target.lon, name: target.name })}`);
    renderFavorites();
  } catch (err) {
    if (id !== requestId) return;
    if (silent && report) return;                // a failed background refresh keeps the old data on screen
    $("#dashboard").replaceChildren();
    showError(err.message);
  }
}

function draw() {
  renderReport(report, {
    isFavorite: () => store.isFavorite(place),
    onRefresh: () => load(place),
    onToggleFavorite() {
      const result = store.toggleFavorite(place);
      if (result.limitReached) toast("You can save up to 8 locations. Remove one first.", "error");
      else toast(result.saved ? "Location saved" : "Location removed");
      renderFavorites();
      draw();
    },
  });
}

// ----------------------------------------------------------------- favorites
function renderFavorites() {
  const list = store.favorites();
  const box = $("#favorites");
  box.hidden = list.length === 0;
  box.replaceChildren(...list.map((fav) => el("span", { class: `chip${place && Math.abs(fav.lat - place.lat) < 0.01 && Math.abs(fav.lon - place.lon) < 0.01 ? " current" : ""}` },
    el("button", { class: "chip-main", onclick: () => load(fav) }, fav.name.split(",")[0]),
    el("button", { class: "chip-x", "aria-label": `Remove ${fav.name}`, onclick: () => { store.removeFavorite(fav); renderFavorites(); if (report) draw(); } }, "✕"))));
}

// ------------------------------------------------------------------ controls
function setUnits(next) {
  if (next === units) return;
  units = next;
  store.setUnits(units);
  syncUnitButtons();
  if (place) load(place, { silent: true });
}
function syncUnitButtons() {
  $("#unitMetric").setAttribute("aria-pressed", String(units === "metric"));
  $("#unitImperial").setAttribute("aria-pressed", String(units === "imperial"));
}

function locate() {
  if (!navigator.geolocation) { toast("Your browser does not support location access.", "error"); return; }
  $("#locateBtn").disabled = true;
  navigator.geolocation.getCurrentPosition(
    (pos) => { $("#locateBtn").disabled = false; load({ name: "My location", lat: +pos.coords.latitude.toFixed(4), lon: +pos.coords.longitude.toFixed(4) }); },
    (err) => {
      $("#locateBtn").disabled = false;
      toast(err.code === 1 ? "Location permission was denied. Search for a city instead." : "Could not determine your location.", "error");
    },
    { timeout: 10000, maximumAge: 300000 });
}

function startFromUrl() {
  const params = new URLSearchParams(location.search);
  const target = { name: (params.get("name") || "").slice(0, 80), lat: Number(params.get("lat")), lon: Number(params.get("lon")) };
  const valid = params.has("lat") && params.has("lon") && Number.isFinite(target.lat) && Number.isFinite(target.lon)
    && Math.abs(target.lat) <= 90 && Math.abs(target.lon) <= 180;
  return valid ? { ...target, name: target.name || `${target.lat.toFixed(2)}, ${target.lon.toFixed(2)}` } : null;
}

// ---------------------------------------------------------------------- init
$("#themeBtn").addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  try { localStorage.setItem("theme", next); } catch { /* ignore */ }
  if (report) draw();   // charts read theme colours when drawn
});
$("#unitMetric").addEventListener("click", () => setUnits("metric"));
$("#unitImperial").addEventListener("click", () => setUnits("imperial"));
$("#locateBtn").addEventListener("click", locate);
createCombobox({ input: $("#q"), list: $("#suggestions"), onSelect: (selected) => load(selected) });

$("#popular").replaceChildren(...boot.popular.map((city) =>
  el("button", { class: "chip solo", onclick: () => load({ name: city.name, lat: city.lat, lon: city.lon }) }, city.name)));
syncUnitButtons();
renderFavorites();

const initial = startFromUrl() || store.last();
if (initial) load(initial);
refreshTimer = setInterval(() => { if (!document.hidden && place) load(place, { silent: true }); }, 10 * 60 * 1000);
