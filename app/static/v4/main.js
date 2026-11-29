/* MangaTrack 4.0 — démarrage : hors ligne, coquille (navigation, recherche globale, menu ＋),
   chargement des données puis routeur. Les pages vivent dans ./pages/<nom>.js. */

import { get } from "./core/api.js";
import * as offline from "./core/offline.js";
import * as store from "./core/store.js";
import { href, navigate, onRoute, start } from "./core/router.js";
import { globalSearch } from "./core/search.js";
import { Cover, ErrorState, Menu, Skeleton, h, icon, toast } from "./core/ui.js";
import { num, date } from "./core/format.js";

offline.init({ notify: (message) => toast(message) });

// ------------------------------------------------------------------ navigation : élément actif
const navItems = [...document.querySelectorAll("[data-nav]")];
onRoute((route) => {
  const section = route.route?.nav;
  for (const el of navItems) {
    if (el.tagName === "A") {
      if (el.dataset.nav === section) el.setAttribute("aria-current", "page");
      else el.removeAttribute("aria-current");
    }
  }
  const settings = document.getElementById("settings-link");
  if (section === "parametres") settings.setAttribute("aria-current", "page"); else settings.removeAttribute("aria-current");
  closeResults();
});

// ------------------------------------------------------------------ menu ＋
const addBtn = document.getElementById("add-btn");
addBtn.addEventListener("click", () => {
  if (addBtn.getAttribute("aria-expanded") === "true") return;
  Menu(addBtn, [
    { label: "Ajouter une série", hint: "Chercher un titre ou créer la vôtre", icon: "plus", href: "#/ajout" },
    { label: "Scanner un code-barres", hint: "Ajouter un tome par son ISBN", icon: "scan", href: href("/magasin", { scan: 1 }) },
    { label: "Mode magasin", hint: "« Je l'ai déjà ? » et budget en librairie", icon: "store", href: "#/magasin" },
    "sep",
    { label: "Importer un fichier", hint: "CSV, Excel ou liste d'ISBN", icon: "upload", href: "#/parametres/donnees" },
  ]);
});

// ------------------------------------------------------------------ recherche globale
const input = document.getElementById("global-search");
const panel = document.getElementById("search-results");
let searchTimer = null;
let activeIndex = -1;
let catalogRequest = null;
let shownQuery = "";

function closeResults() {
  clearTimeout(searchTimer);
  catalogRequest?.abort();
  shownQuery = "";
  panel.hidden = true;
  input.setAttribute("aria-expanded", "false");
  input.removeAttribute("aria-activedescendant");
  activeIndex = -1;
}
function options() { return [...panel.querySelectorAll("[role=option]")]; }
function setActive(i) {
  const list = options();
  if (!list.length) return;
  activeIndex = (i + list.length) % list.length;
  list.forEach((el, n) => el.setAttribute("aria-selected", String(n === activeIndex)));
  input.setAttribute("aria-activedescendant", list[activeIndex].id);
  list[activeIndex].scrollIntoView({ block: "nearest" });
}

let optionSeq = 0;
function option(target, { cover, title, sub, isbnIcon }) {
  return h("a", { class: "search-item", href: target, role: "option", id: `sr-${++optionSeq}`, "aria-selected": "false", on: { click: () => { input.value = ""; closeResults(); } } },
    isbnIcon ? h("span", { class: "btn btn--icon", "aria-hidden": "true" }, icon(isbnIcon)) : Cover({ src: cover, title, loading: "eager" }),
    h("span", { class: "search-item-text" }, h("span", { class: "truncate", text: title }), sub ? h("small", { text: sub }) : null));
}

function renderResults() {
  catalogRequest?.abort();
  const query = input.value.trim().slice(0, 200);
  shownQuery = query;
  if (!query || !store.data()) { closeResults(); return; }
  const res = globalSearch(query, { limit: 7 });
  const groups = [];
  if (res.isbn) {
    if (res.volume) {
      const s = store.seriesOfVolume(res.volume);
      const st = store.volumeState(res.volume);
      groups.push(h("div", { class: "search-group-title", text: "Tome trouvé par ISBN" }),
        option(href("/serie", s?.id || "", "tome", res.volume.id), { cover: res.volume.image, title: `${res.volume.series} — tome ${res.volume.number}`, sub: `${store.STATE_LABELS[st.state]} · ${res.volume.edition}` }));
    } else {
      groups.push(h("div", { class: "search-group-title", text: "ISBN absent de votre collection" }),
        option(href("/magasin", { isbn: res.isbn }), { isbnIcon: "store", title: `Chercher ${res.isbn}`, sub: "Ouvrir le mode magasin pour l'identifier" }));
    }
  } else {
    if (res.series.length) {
      groups.push(h("div", { class: "search-group-title", text: "Séries" }));
      for (const s of res.series) {
        groups.push(option(href("/serie", s.id), { cover: s.cover, title: s.title, sub: `${num(s.owned)}/${num(s.total)} possédés · ${s.publishers.join(", ")}` }));
      }
    }
    if (res.volumes.length) {
      groups.push(h("div", { class: "search-group-title", text: "Tomes" }));
      for (const v of res.volumes) {
        const s = store.seriesOfVolume(v);
        groups.push(option(href("/serie", s?.id || "", "tome", v.id), { cover: v.image, title: `${v.series} — tome ${v.number}`, sub: `${store.STATE_LABELS[store.volumeState(v).state]}${v.release_date ? ` · ${date(v.release_date)}` : ""}` }));
      }
    }
    if (!groups.length) groups.push(h("p", { class: "search-footer muted", text: "Aucun résultat dans votre collection." }));
    groups.push(
      h("a", { class: "search-footer", href: href("/ajout", { q: query.slice(0, 200) }), on: { click: closeResults } }, "Voir tous les résultats"));
  }
  panel.replaceChildren(...groups);
  panel.hidden = false;
  input.setAttribute("aria-expanded", "true");
  activeIndex = -1;
  if (res.isbn || query.length < 2) return;
  const controller = new AbortController();
  catalogRequest = controller;
  get(`/api/catalog/search?q=${encodeURIComponent(query)}`, { signal: controller.signal }).then(({ local }) => {
    if (controller.signal.aborted || input.value.trim().slice(0, 200) !== query) return;
    const localIds = new Set(res.series.map((s) => s.id));
    const other = (local || []).filter((s) => !localIds.has(s.series_id)).slice(0, 7);
    if (!other.length) return;
    panel.querySelector(".search-footer.muted")?.remove();
    panel.querySelector("a.search-footer").before(
      h("div", { class: "search-group-title", text: "Catalogue" }),
      ...other.map((s) => option(href("/serie", s.series_id), {
        title: s.title, sub: [s.in_collection ? "Dans ma collection" : "Hors collection", s.publisher].filter(Boolean).join(" · "),
      })),
    );
  }).catch(() => {});
}

input.addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(renderResults, 80); });
input.addEventListener("focus", () => { if (input.value.trim()) renderResults(); });
input.addEventListener("keydown", (e) => {
  if (e.key === "ArrowDown") { e.preventDefault(); if (panel.hidden) renderResults(); setActive(activeIndex + 1); }
  else if (e.key === "ArrowUp") { e.preventDefault(); setActive(activeIndex - 1); }
  else if (e.key === "Escape") { closeResults(); }
  else if (e.key === "Enter") {
    e.preventDefault();
    clearTimeout(searchTimer);
    if (shownQuery !== input.value.trim().slice(0, 200)) renderResults();
    const list = options();
    const target = list[activeIndex] || list[0];
    if (target) { navigate(target.getAttribute("href")); input.value = ""; closeResults(); input.blur(); }
    else if (input.value.trim()) { navigate(href("/ajout", { q: input.value.trim().slice(0, 200) })); closeResults(); }
  }
});
document.addEventListener("pointerdown", (e) => { if (!e.target.closest(".global-search")) closeResults(); });
document.addEventListener("keydown", (e) => {
  if (e.key === "/" && !e.target.closest("input, textarea, select, [contenteditable]")) { e.preventDefault(); input.focus(); }
});

// ------------------------------------------------------------------ démarrage
const view = document.getElementById("view");

async function boot() {
  view.replaceChildren(Skeleton({ kind: "cards", count: 12 }));
  try {
    await store.load();
  } catch (error) {
    view.replaceChildren(ErrorState({ title: "Impossible de charger votre collection", message: error.message, onRetry: boot }));
    return;
  }
  store.loadStatus().catch(() => {});
  start(view);
}
boot();
