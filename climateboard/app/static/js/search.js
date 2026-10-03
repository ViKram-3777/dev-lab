/* Accessible autocomplete (ARIA combobox): debounced, abortable, keyboard navigable. */
import { el } from "./ui.js";

export function createCombobox({ input, list, onSelect }) {
  let items = [], active = -1, timer = null, controller = null;

  const close = () => { list.hidden = true; input.setAttribute("aria-expanded", "false"); input.removeAttribute("aria-activedescendant"); active = -1; };

  function setActive(index) {
    active = index;
    [...list.children].forEach((node, i) => {
      node.classList.toggle("active", i === index);
      node.setAttribute("aria-selected", String(i === index));
    });
    if (index >= 0) { input.setAttribute("aria-activedescendant", list.children[index].id); list.children[index].scrollIntoView({ block: "nearest" }); }
    else input.removeAttribute("aria-activedescendant");
  }

  function choose(place) { close(); input.value = ""; onSelect({ name: place.label, lat: place.lat, lon: place.lon }); }

  function show(results, message) {
    items = results;
    list.replaceChildren(...(results.length
      ? results.map((place, i) => el("li", { id: `opt-${i}`, role: "option", "aria-selected": "false",
          onmousedown: (event) => { event.preventDefault(); choose(place); } },
          el("strong", {}, place.name), el("span", { class: "muted" }, ` ${place.label.slice(place.name.length).replace(/^,\s*/, "")}`)))
      : [el("li", { class: "no-result", role: "option", "aria-disabled": "true" }, message)]));
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
    active = -1;
  }

  async function search(query) {
    controller?.abort();
    controller = new AbortController();
    try {
      const response = await fetch(`/api/search?q=${encodeURIComponent(query)}`, { signal: controller.signal });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) return show([], data.error || "Search is unavailable right now.");
      show(data.results, "No places found. Try another spelling.");
    } catch (err) {
      if (err.name !== "AbortError") show([], "Search is unavailable right now.");
    }
  }

  input.addEventListener("input", () => {
    clearTimeout(timer);
    const query = input.value.trim();
    if (query.length < 2) { controller?.abort(); close(); return; }
    timer = setTimeout(() => search(query), 250);
  });
  input.addEventListener("keydown", (event) => {
    if (list.hidden) return;
    if (event.key === "ArrowDown") { event.preventDefault(); setActive((active + 1) % list.children.length); }
    else if (event.key === "ArrowUp") { event.preventDefault(); setActive((active - 1 + list.children.length) % list.children.length); }
    else if (event.key === "Enter") { event.preventDefault(); const pick = items[active >= 0 ? active : 0]; if (pick) choose(pick); }
    else if (event.key === "Escape") close();
  });
  input.addEventListener("blur", close);
  input.addEventListener("focus", () => { if (items.length && input.value.trim().length >= 2) { list.hidden = false; input.setAttribute("aria-expanded", "true"); } });
}
