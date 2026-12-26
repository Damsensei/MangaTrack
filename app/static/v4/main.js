/* MangaTrack 4.0 — démarrage : hors ligne, coquille (navigation, recherche globale, menu ＋),
   chargement des données puis routeur. Les pages vivent dans ./pages/<nom>.js. */

import { get } from "./core/api.js";
import * as offline from "./core/offline.js";
import * as store from "./core/store.js";
import { closePanel, detailRoute, href, navigate, onRoute, refresh as refreshRoute, start } from "./core/router.js";
import { buildSidebar, isDesktop, onDesktopChange } from "./core/nav.js";
import { globalSearch, unknownFieldsMessage } from "./core/search.js";
import { Button, Cover, ErrorState, Menu, Skeleton, closeMenu, h, icon, toast } from "./core/ui.js";
import { num, date } from "./core/format.js";
import { activeConnectors, mangacollecSearchUrl } from "./pages/serie-actions.js";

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
  closeMenu(); // menu ＋ (ou ⋯) resté ouvert après un Retour navigateur ou un changement de fragment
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
function option(target, { cover, title, sub, isbnIcon, external = false }) {
  return h("a", { class: "search-item", href: target, role: "option", id: `sr-${++optionSeq}`, "aria-selected": "false",
    ...(external ? { target: "_blank", rel: "noopener noreferrer", dataset: { external: "" } } : {}),
    on: { click: () => { input.value = ""; closeResults(); } } },
    isbnIcon ? h("span", { class: "btn btn--icon", "aria-hidden": "true" }, icon(isbnIcon)) : Cover({ src: cover, title, loading: "eager" }),
    h("span", { class: "search-item-text" }, h("span", { class: "truncate", text: title }), sub ? h("small", { text: sub }) : null));
}

/** Groupe de résultats : titre + options ; masqué tant qu'il est vide. */
function group(title, kind) {
  const el = h("div", { class: "search-group", dataset: { group: kind }, hidden: true }, h("div", { class: "search-group-title", text: title }));
  return {
    el,
    add(...nodes) { el.append(...nodes.filter(Boolean)); el.hidden = false; },
    note(text, ...links) {
      el.querySelector(".search-note")?.remove();
      el.append(h("div", { class: "search-note muted" }, h("p", { text }), ...links));
      el.hidden = false;
    },
    clearNote() { el.querySelector(".search-note")?.remove(); el.hidden = !el.querySelector("[role=option]"); },
  };
}

const stillShown = (query, controller) => !controller.signal.aborted && input.value.trim().slice(0, 200) === query;
const knownSub = (s) => [s.following ? "Suivie · aucun tome possédé" : s.removed ? "Retirée · non possédée" : "Connue · non suivie", s.publisher].filter(Boolean).join(" · ");

function renderResults() {
  catalogRequest?.abort();
  const query = input.value.trim().slice(0, 200);
  shownQuery = query;
  if (!query || !store.data()) { closeResults(); return; }
  const controller = new AbortController();
  catalogRequest = controller;
  const res = globalSearch(query, { limit: 7 });
  // « Boruto tome 4 » : numéro de tome décodé ; seules les recherches locales l'utilisent,
  // les recherches en ligne et la création reçoivent le titre seul.
  const decoded = res.parsed.volume != null;
  const title = decoded ? res.parsed.title : query;
  // Collection = possession : une série suivie sans tome possédé n'est pas « dans ma collection ».
  const mine = group("Dans ma collection", "collection");
  const known = group("Suivies ou connues, non possédées", "connues");
  const online = group("Trouvées en ligne", "en-ligne");
  const footer = h("a", { class: "search-footer", href: href("/ajout", { q: title }), on: { click: closeResults } }, "Voir tous les résultats et créer une série");
  const empty = h("p", { class: "search-footer muted search-empty", text: "Aucun résultat dans votre collection." });
  const unknownMsg = unknownFieldsMessage(res.parsed);
  const decodedMsg = decoded ? `Tome ${res.parsed.volume} de « ${title} »` : null;
  panel.replaceChildren(unknownMsg ? h("p", { class: "search-note", role: "note", text: unknownMsg }) : "",
    decodedMsg ? h("p", { class: "search-note", role: "note", text: decodedMsg }) : "", mine.el, known.el, online.el, empty, footer);
  const refreshEmpty = () => { empty.hidden = !mine.el.hidden || !known.el.hidden || !online.el.hidden; };

  if (res.isbn) {
    footer.remove();
    if (res.volume) {
      const s = store.seriesOfVolume(res.volume);
      const st = store.volumeState(res.volume);
      (st.owned ? mine : known).add(option(href("/serie", s?.id || "", "tome", res.volume.id), { cover: res.volume.image, title: `${res.volume.series} — tome ${res.volume.number}`, sub: `ISBN · ${store.STATE_LABELS[st.state]} · ${res.volume.edition}` }));
    } else {
      mine.add(option(href("/magasin", { isbn: res.isbn }), { isbnIcon: "store", title: `Chercher ${res.isbn}`, sub: "ISBN absent de votre collection · mode magasin" }));
      searchIsbn(res.isbn, query, controller, { known, online, refreshEmpty });
    }
    refreshEmpty();
    showPanel();
    return;
  }

  for (const s of res.series) {
    const sub = s.owned > 0 ? `${num(s.owned)}/${num(s.total)} possédés · ${s.publishers.join(", ")}` : `Suivie · aucun tome possédé · ${s.publishers.join(", ")}`;
    (s.owned > 0 ? mine : known).add(option(href("/serie", s.id), { cover: s.cover, title: s.title, sub }));
  }
  for (const v of res.volumes) {
    const s = store.seriesOfVolume(v);
    (store.volumeState(v).owned ? mine : known).add(option(href("/serie", s?.id || "", "tome", v.id), { cover: v.image, title: `${v.series} — tome ${v.number}`, sub: `${store.STATE_LABELS[store.volumeState(v).state]}${v.release_date ? ` · ${date(v.release_date)}` : ""}` }));
  }
  refreshEmpty();
  showPanel();
  if (title.length < 2) return;

  const shown = new Set(res.series.map((s) => s.id));
  get(`/api/catalog/search?q=${encodeURIComponent(title)}`, { signal: controller.signal, noQueue: true }).then(({ local }) => {
    if (!stillShown(query, controller)) return;
    const other = (local || []).filter((s) => !shown.has(s.series_id) && !(s.owned > 0)).slice(0, 7);
    if (!other.length) return;
    known.add(...other.map((s) => option(href("/serie", s.series_id), { title: s.title, sub: knownSub(s) })));
    refreshEmpty();
  }).catch(() => {});

  if (title.length < 3) return;
  activeConnectors().then((c) => {
    if (!stillShown(query, controller)) return;
    if (!c.online) {
      online.note("Recherche en ligne désactivée : aucun connecteur actif (AniList, MangaCollec).",
        option(href("/parametres", "connecteurs"), { isbnIcon: "plug", title: "Activer un connecteur", sub: "Paramètres › Connecteurs" }),
        option(href("/ajout", { q: title, creer: 1 }), { isbnIcon: "plus", title: `Créer « ${title} » à la main`, sub: "La série sera suivie, sans entrer dans la collection" }));
      refreshEmpty();
      return;
    }
    if (c.mangacollec) {
      online.add(option(mangacollecSearchUrl(title), { isbnIcon: "external", title: `Chercher « ${title} » sur MangaCollec`, sub: "Puis coller le lien dans Ajouter › lien MangaCollec", external: true }));
    }
    if (c.anilist) {
      online.note("Recherche sur AniList…");
      setTimeout(() => {
        if (!stillShown(query, controller)) return;
        get(`/api/catalog/anilist?q=${encodeURIComponent(title)}`, { signal: controller.signal, noQueue: true }).then(({ result }) => {
          if (!stillShown(query, controller)) return;
          online.clearNote();
          if (!result) { online.note("Aucun résultat sur AniList."); refreshEmpty(); return; }
          const title = result.title_en || result.title;
          online.add(option(href("/decouverte", result.anilist_id, { q: title }), {
            cover: result.cover, title,
            sub: ["AniList", result.volumes ? `${result.volumes} tomes (JP)` : null, result.match < 0.75 ? "correspondance à vérifier" : null, "non possédée"].filter(Boolean).join(" · "),
          }));
          refreshEmpty();
        }).catch((error) => {
          if (stillShown(query, controller)) { online.clearNote(); online.note(`AniList indisponible : ${error.message}`); refreshEmpty(); }
        });
      }, 350);
    }
    refreshEmpty();
  });
}

/** ISBN absent de la collection : tome connu du catalogue, sinon identification en ligne. */
function searchIsbn(isbn, query, controller, { known, online, refreshEmpty }) {
  get(`/api/isbn/${encodeURIComponent(isbn)}`, { signal: controller.signal, noQueue: true }).then(async (found) => {
    if (!stillShown(query, controller)) return;
    if (found.found) {
      const v = found.volume;
      known.add(option(href("/serie", found.series_id), { cover: v.image, title: `${v.series} — tome ${v.number}`, sub: "Connu du catalogue · non possédé" }));
      refreshEmpty();
      return;
    }
    const c = await activeConnectors();
    if (!stillShown(query, controller)) return;
    if (!c.isbn) {
      online.note("Identification en ligne désactivée (Open Library, Google Books).",
        option(href("/parametres", "connecteurs"), { isbnIcon: "plug", title: "Activer un connecteur", sub: "Paramètres › Connecteurs" }),
        option(href("/ajout", { creer: 1 }), { isbnIcon: "plus", title: "Créer la série à la main", sub: "Suivie, sans entrer dans la collection" }));
      refreshEmpty();
      return;
    }
    online.note("Identification en ligne…");
    const { result } = await get(`/api/isbn/${encodeURIComponent(isbn)}/identify`, { signal: controller.signal, noQueue: true });
    if (!stillShown(query, controller)) return;
    online.clearNote();
    if (!result) { online.note("ISBN introuvable en ligne."); refreshEmpty(); return; }
    online.add(option(href("/ajout", { q: result.series_guess || result.title }), {
      cover: result.cover, title: result.title || isbn,
      sub: [result.source, result.publisher, result.number ? `tome ${result.number}` : null, "suivre ou acheter"].filter(Boolean).join(" · "),
    }));
    refreshEmpty();
  }).catch(() => {});
}

function showPanel() {
  panel.hidden = false;
  input.setAttribute("aria-expanded", "true");
  activeIndex = -1;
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
    if (target && target.dataset.external !== undefined) target.click();
    else if (target) { navigate(target.getAttribute("href")); input.value = ""; closeResults(); input.blur(); }
    else if (input.value.trim()) { navigate(href("/ajout", { q: input.value.trim().slice(0, 200) })); closeResults(); }
  }
});
document.addEventListener("pointerdown", (e) => { if (!e.target.closest(".global-search")) closeResults(); });
document.addEventListener("keydown", (e) => {
  if (e.key === "/" && !e.target.closest("input, textarea, select, [contenteditable]")) { e.preventDefault(); input.focus(); }
});

// ------------------------------------------------------------------ report ⇄ (options avancées seulement)
// Compteur discret en en-tête des changements à reporter vers d'autres outils (GET /api/outbox) ;
// la liste et « Fait » vivent dans Paramètres › Avancé. Masqué hors mode avancé (REFONTE-PLAN §1).
const expertMode = () => { try { return localStorage.getItem("mt4:expert") === "1"; } catch { return false; } };
const outboxLink = h("a", { class: "btn btn--ghost btn--small", id: "outbox-link", href: "#/parametres/avance", hidden: true });
document.querySelector(".header-actions")?.prepend(outboxLink);
let outboxTimer = null;
async function refreshOutbox() {
  if (!expertMode() || store.isOffline()) { outboxLink.hidden = true; return; }
  const items = await get("/api/outbox", { noQueue: true }).catch(() => null);
  if (!items) return;
  const n = items.length;
  outboxLink.hidden = n === 0;
  outboxLink.replaceChildren(h("span", { "aria-hidden": "true", text: `⇄ ${num(n)}` }), h("span", { class: "sr-only", text: `${n} changement${n > 1 ? "s" : ""} à reporter` }));
  outboxLink.title = `${n} changement${n > 1 ? "s" : ""} à reporter dans vos autres outils`;
}
const scheduleOutbox = (delay = 1500) => { clearTimeout(outboxTimer); outboxTimer = setTimeout(refreshOutbox, delay); };
window.addEventListener("mt4:outbox", () => scheduleOutbox(0));
onRoute(() => scheduleOutbox(300)); // l'interrupteur « Avancé » change d'une page à l'autre

// ------------------------------------------------------------------ synchronisation en direct
// Lancée depuis Paramètres (événement mt4:sync) : suivi de /api/status jusqu'à la fin, puis toast et rechargement.
let syncWatch = null;
async function watchSync() {
  if (syncWatch) return;
  syncWatch = setInterval(async () => {
    const status = await store.loadStatus({ force: true }).catch(() => null);
    const sync = status?.sync;
    if (!sync || sync.running) return;
    clearInterval(syncWatch);
    syncWatch = null;
    if (sync.error) toast(`Synchronisation interrompue : ${sync.error}`, { tone: "error" });
    else {
      toast("Synchronisation terminée.", { tone: "success" });
      store.load({ force: true }).catch(() => {});
    }
  }, 3000);
}
window.addEventListener("mt4:sync", watchSync);

// ------------------------------------------------------------------ mode ordinateur : barre latérale complète et panneau
// Barre latérale : rubriques et sous-écrans (core/nav.js), visible seulement en mode ordinateur (CSS).
const updateSidebar = buildSidebar(document.querySelector(".app-nav"));
onRoute((route) => updateSidebar(route));

// Panneau latéral : la fiche d'une série s'ouvre à droite, la page courante reste à gauche.
const detailBody = h("div", { class: "app-detail-body" });
const detailPanel = h("aside", { class: "app-detail", id: "detail", hidden: true, tabindex: "-1", "aria-label": "Fiche de la série" },
  h("div", { class: "app-detail-bar" },
    h("span", { class: "app-detail-hint", text: "↑ ↓ série précédente ou suivante · Échap pour fermer" }),
    Button({ label: "Fermer la fiche", icon: "x", variant: "ghost", iconOnly: true, onClick: () => closePanel() })),
  detailBody);
document.getElementById("app").append(detailPanel);

/** Liens vers les fiches de série visibles dans la zone principale, dans l'ordre d'affichage, sans doublon. */
function seriesLinks() {
  const seen = new Set();
  return [...document.getElementById("view").querySelectorAll("a[href^='#/serie/']")]
    .map((a) => a.getAttribute("href").split("?")[0].split("/").slice(0, 3).join("/"))
    .filter((target) => target.split("/").length === 3 && !seen.has(target) && seen.add(target));
}

/** Repère dans la liste la série ouverte dans le panneau. */
function markSelected() {
  const route = detailRoute();
  const target = route ? href("/serie", route.params.id) : null;
  for (const a of document.getElementById("view").querySelectorAll("a[href^='#/serie/']")) {
    const own = target && (a.getAttribute("href") === target || a.getAttribute("href").startsWith(`${target}/`));
    a.classList.toggle("is-selected", Boolean(own));
  }
}
let markFrame = 0;
new MutationObserver(() => { if (!detailPanel.hidden) { cancelAnimationFrame(markFrame); markFrame = requestAnimationFrame(markSelected); } })
  .observe(document.getElementById("view"), { childList: true, subtree: true });

document.addEventListener("keydown", (e) => {
  if (detailPanel.hidden || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
  if (e.target.closest("input, textarea, select, [contenteditable]") || document.querySelector("dialog[open], .menu")) return;
  if (e.key === "Escape") { e.preventDefault(); closePanel(); return; }
  if (!["ArrowDown", "ArrowUp", "j", "k"].includes(e.key)) return;
  const links = seriesLinks();
  const route = detailRoute();
  if (!links.length || !route) return;
  const index = links.indexOf(href("/serie", route.params.id));
  const step = e.key === "ArrowDown" || e.key === "j" ? 1 : -1;
  const next = links[index < 0 ? 0 : Math.min(links.length - 1, Math.max(0, index + step))];
  e.preventDefault();
  if (next && next !== href("/serie", route.params.id)) navigate(next, { fresh: false });
});

// Passage ordinateur ↔ tablette avec une fiche affichée : panneau ↔ pleine page.
onDesktopChange(() => { if (detailRoute() || location.hash.startsWith("#/serie/")) refreshRoute(); });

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
  store.loadStatus().then((s) => { if (s?.sync?.running) watchSync(); }).catch(() => {});
  start(view, { detail: {
    panel: detailPanel, body: detailBody,
    wanted: (route) => isDesktop() && route.route?.page === "serie",
    onChange: () => markSelected(),
  } });
  store.subscribe(() => scheduleOutbox(), "data");
  announceUpdate();
}

/** Nouvelle version publiée sur GitHub (connecteur « github » actif) : un seul message par version. */
async function announceUpdate() {
  const SEEN = "mt4:maj-annoncee";
  try {
    const state = await get("/api/system/update", { noQueue: true });
    const version = state?.latest?.version;
    if (!state?.update_available || !version || localStorage.getItem(SEEN) === version) return;
    localStorage.setItem(SEEN, version);
    toast(`Nouvelle version de MangaTrack disponible : ${version}.`, { tone: "info", duration: 10000,
      action: { label: "Voir", onClick: () => navigate("/parametres/application") } });
  } catch { /* hors ligne, serveur ancien : rien à annoncer */ }
}
boot();
