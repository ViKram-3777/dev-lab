/* localStorage wrapper: every access is guarded (storage can be blocked) and stored data is validated. */
const KEYS = { favorites: "cb.favorites", units: "cb.units", last: "cb.last" };
const MAX_FAVORITES = 8;

function read(key, fallback) {
  try { const raw = localStorage.getItem(key); return raw ? JSON.parse(raw) : fallback; } catch { return fallback; }
}
function write(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* storage blocked: keep working in memory */ }
}

const validPlace = (p) => p && typeof p.name === "string" && p.name.length <= 80
  && Number.isFinite(p.lat) && Number.isFinite(p.lon) && Math.abs(p.lat) <= 90 && Math.abs(p.lon) <= 180;
const same = (a, b) => Math.abs(a.lat - b.lat) < 0.01 && Math.abs(a.lon - b.lon) < 0.01;

export const store = {
  units: () => (read(KEYS.units, "metric") === "imperial" ? "imperial" : "metric"),
  setUnits: (units) => write(KEYS.units, units),
  last() { const p = read(KEYS.last, null); return validPlace(p) ? p : null; },
  setLast: (place) => write(KEYS.last, place),
  favorites() { const list = read(KEYS.favorites, []); return Array.isArray(list) ? list.filter(validPlace).slice(0, MAX_FAVORITES) : []; },
  isFavorite(place) { return this.favorites().some((f) => same(f, place)); },
  /** Add or remove; returns { saved, limitReached }. */
  toggleFavorite(place) {
    const list = this.favorites();
    if (list.some((f) => same(f, place))) { write(KEYS.favorites, list.filter((f) => !same(f, place))); return { saved: false }; }
    if (list.length >= MAX_FAVORITES) return { saved: false, limitReached: true };
    write(KEYS.favorites, [...list, { name: place.name, lat: place.lat, lon: place.lon }]);
    return { saved: true };
  },
  removeFavorite(place) { write(KEYS.favorites, this.favorites().filter((f) => !same(f, place))); },
};
