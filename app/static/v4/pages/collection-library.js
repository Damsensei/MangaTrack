/* Bibliothèque (onglet « Séries » de #/collection) : 10 à 5 000 tomes.
   - unité Séries ou Tomes ; modes Immersif, Grille, Compact, Liste détaillée, Tableau ; densité S/M/L ;
   - recherche unifiée (core/search.js) + filtres combinés (facettes) + tris ;
   - filtres sauvegardés et collections/favoris (/api/lists) ;
   - sélection (Maj+clic, « tout ») limitée aux éléments filtrés, actions groupées ;
   - rendu progressif par tranches (IntersectionObserver, ajout seul) ; état conservé (state.js). */
import * as store from "../core/store.js";
import { download, send } from "../core/api.js";
import { filter as searchFilter, HELP, unknownFieldsMessage } from "../core/search.js";
import { getView, resetView, savedScroll, setView } from "../core/state.js";
import { href } from "../core/router.js";
import {
  Button, Check, Chip, Cover, EmptyState, Gauge, Legend, MangaCard, Menu, Modal, Segmented, Sheet, Tag, seriesBadge,
  confirmDialog, guard, h, icon, input, select, toast, volumeLabel,
} from "../core/ui.js";
import { date, eur, num, plural, ranges } from "../core/format.js";
import {
  addTodos, addToList, collectionEditions, createList, deleteList, isFavorite, listsNow, loadLists, onListsChange,
  runPool, seriesExtras,
} from "./collection-shared.js";

const KEY = "collection";
const CHUNK = { immersif: 36, grille: 60, compact: 80, liste: 60, tableau: 100 };

export const MODES = [
  { value: "immersif", label: "Immersif", icon: "books" },
  { value: "grille", label: "Grille", icon: "grid" },
  { value: "compact", label: "Compact", icon: "list" },
  { value: "liste", label: "Liste détaillée", icon: "sliders" },
  { value: "tableau", label: "Tableau", icon: "database" },
];

const DEFAULTS = {
  q: "", unit: "series", mode: "grille", density: "m", sort: "titre", dir: "asc", limit: 0, focus: null,
  filters: { own: [], read: [], loan: false, fav: false, lists: [], publisher: [], kind: [], status: [] },
  columns: { series: ["title", "publisher", "owned", "read", "missing", "next", "cost"], tomes: ["title", "number", "edition", "state", "read", "release", "price"] },
};

// ------------------------------------------------------------------ tris et colonnes
const lower = (s) => String(s ?? "");
const SERIES_SORTS = {
  titre: { label: "Titre", cmp: (a, b, x) => x.get(a.id).key.localeCompare(x.get(b.id).key, "fr") },
  manquants: { label: "Tomes manquants", desc: true, cmp: (a, b) => (a.missing || 0) - (b.missing || 0) },
  progression: { label: "Progression", desc: true, cmp: (a, b) => ratio(a.owned, a.released || a.total) - ratio(b.owned, b.released || b.total) },
  lecture: { label: "À lire", desc: true, cmp: (a, b) => (a.owned - a.read) - (b.owned - b.read) },
  sortie: { label: "Prochaine sortie", cmp: (a, b) => nextKey(a).localeCompare(nextKey(b)) },
  ajout: { label: "Dernier ajout", desc: true, cmp: (a, b) => lower(a.lastAcquired).localeCompare(lower(b.lastAcquired)) },
  note: { label: "Note", desc: true, cmp: (a, b) => (a.rating ?? -1) - (b.rating ?? -1) },
  cout: { label: "Coût pour compléter", desc: true, cmp: (a, b) => (a.missingCost || 0) - (b.missingCost || 0) },
  possedes: { label: "Tomes possédés", desc: true, cmp: (a, b) => a.owned - b.owned },
};
const TOME_SORTS = {
  titre: { label: "Titre", cmp: (a, b) => lower(a.series).localeCompare(lower(b.series), "fr") || (a.number ?? 0) - (b.number ?? 0) },
  sortie: { label: "Date de sortie", desc: true, cmp: (a, b) => lower(a.release_date).localeCompare(lower(b.release_date)) },
  ajout: { label: "Dernier ajout", desc: true, cmp: (a, b) => lower(a.acquired_at).localeCompare(lower(b.acquired_at)) },
  prix: { label: "Prix", desc: true, cmp: (a, b) => (a.price_new ?? 0) - (b.price_new ?? 0) },
  etat: { label: "État", cmp: (a, b) => stateRank(a) - stateRank(b) },
};
const ratio = (a, b) => (b > 0 ? a / b : 0);
const nextKey = (s) => { const n = s.nextRelease; return n ? String(n.release_date || n) : "9999"; };
// Filet d'état du tableau (td.state-cell) : même vocabulaire que les badges de carte (seriesBadge) et les Tags.
const STATE_TONE = { lu: "read", possede: "owned", manquant: "missing", commande: "ordered", precommande: "ordered", "non-paru": "unreleased" };
const STATE_ORDER = ["manquant", "commande", "precommande", "possede", "lu", "non-paru"];
const stateRank = (v) => STATE_ORDER.indexOf(store.volumeState(v).state);

const SERIES_COLUMNS = {
  title: { label: "Titre", sort: "titre" },
  publisher: { label: "Éditeur", value: (s) => s.publishers.join(", ") },
  kinds: { label: "Genres", value: (s) => s.kinds.join(", ") },
  status: { label: "Parution", value: (s) => s.statusLabel || "—" },
  owned: { label: "Possédés", num: true, sort: "possedes", value: (s) => `${num(s.owned)}/${num(s.total)}` },
  read: { label: "Lus", num: true, sort: "lecture", value: (s) => num(s.read) },
  missing: { label: "Manquants", num: true, sort: "manquants", value: (s) => (s.missing ? num(s.missing) : "—") },
  progress: { label: "Progression", num: true, sort: "progression", value: (s) => `${Math.round(100 * ratio(s.owned, s.released || s.total))} %` },
  next: { label: "Prochaine sortie", sort: "sortie", value: (s) => (s.nextRelease ? date(s.nextRelease.release_date || s.nextRelease) : "—") },
  cost: { label: "Pour compléter", num: true, sort: "cout", value: (s) => (s.missingCost ? eur(s.missingCost) : "—") },
  rating: { label: "Note", num: true, sort: "note", value: (s) => (s.rating ?? "—") },
  last: { label: "Dernier ajout", sort: "ajout", value: (s) => (s.lastAcquired ? date(s.lastAcquired) : "—") },
};
const TOME_COLUMNS = {
  title: { label: "Série", sort: "titre" },
  number: { label: "Tome", num: true, value: (v) => v.number ?? "—" },
  edition: { label: "Édition", value: (v) => v.edition },
  publisher: { label: "Éditeur", value: (v) => v.publisher },
  state: { label: "État", sort: "etat" },
  read: { label: "Lu", value: (v) => (v.read ? "Oui" : "Non") },
  release: { label: "Sortie", sort: "sortie", value: (v) => date(v.release_date) },
  price: { label: "Prix neuf", num: true, sort: "prix", value: (v) => eur(v.price_new) },
  acquired: { label: "Ajouté le", sort: "ajout", value: (v) => date(v.acquired_at) },
  loan: { label: "Prêté à", value: (v) => v.loaned_to || "—" },
};

// ------------------------------------------------------------------ facettes
const OWN_SERIES = [["incomplete", "Incomplètes"], ["uptodate", "À jour"], ["complete", "Complètes"], ["ordered", "Commandes en cours"], ["upcoming", "Sorties à venir"]];
const OWN_TOMES = [["possede", "Possédés"], ["manquant", "Manquants"], ["commande", "Commandés"], ["precommande", "Précommandés"], ["non-paru", "Non parus"]];
const READ_SERIES = [["none", "Pas commencées"], ["progress", "En cours"], ["done", "Tout lu"]];
const READ_TOMES = [["lu", "Lus"], ["alire", "À lire"]];

function seriesPass(s, f, x, lists) {
  const ex = x.get(s.id);
  if (f.own.length && !f.own.some((k) => (
    k === "incomplete" ? s.missing > 0 : k === "uptodate" ? s.missing === 0 && s.owned > 0 : k === "complete" ? s.complete
      : k === "ordered" ? ex.ordered > 0 : k === "upcoming" ? s.upcoming > 0 : false))) return false;
  if (f.read.length && !f.read.some((k) => (
    k === "none" ? s.read === 0 && s.owned > 0 : k === "progress" ? s.read > 0 && s.read < s.owned : k === "done" ? s.owned > 0 && s.read >= s.owned : false))) return false;
  if (f.loan && !ex.loaned) return false;
  if (f.fav && !isFavorite(s.id)) return false;
  if (f.lists.length && !f.lists.some((id) => lists?.members.get(id)?.has(s.id))) return false;
  if (f.publisher.length && !s.publishers.some((p) => f.publisher.includes(p))) return false;
  if (f.kind.length && !s.kinds.some((k) => f.kind.includes(k))) return false;
  if (f.status.length && !f.status.includes(s.statusLabel || "")) return false;
  return true;
}

function tomePass(v, f, lists) {
  const st = store.volumeState(v);
  if (f.own.length && !f.own.some((k) => (k === "possede" ? st.owned : k === st.state))) return false;
  if (f.read.length && !f.read.some((k) => (k === "lu" ? v.read : k === "alire" ? st.owned && !v.read : false))) return false;
  if (f.loan && !v.loaned_to) return false;
  const e = store.edition(v.edition_id);
  const sid = e?.series_id;
  if (f.fav && !isFavorite(sid)) return false;
  if (f.lists.length && !f.lists.some((id) => lists?.members.get(id)?.has(sid) || lists?.volumes.get(id)?.has(v.id))) return false;
  if (f.publisher.length && !f.publisher.includes(v.publisher)) return false;
  if (f.kind.length && !(e?.kinds || []).some((k) => f.kind.includes(k))) return false;
  if (f.status.length && !f.status.includes(e?.status_label || "")) return false;
  return true;
}

const activeCount = (f) => f.own.length + f.read.length + (f.loan ? 1 : 0) + (f.fav ? 1 : 0) + f.lists.length + f.publisher.length + f.kind.length + f.status.length;

// ------------------------------------------------------------------ page
export function renderLibrary(container, params, ctx) {
  const view = getView(KEY, DEFAULTS);
  view.filters = { ...structuredClone(DEFAULTS.filters), ...(view.filters || {}) };
  view.columns = { ...structuredClone(DEFAULTS.columns), ...(view.columns || {}) };
  if (params.query?.q !== undefined) view.q = params.query.q;
  const save = (patch) => { Object.assign(view, patch); setView(KEY, patch); };
  let lists = listsNow();
  let rows = [];            // éléments filtrés et triés
  let shown = 0;            // nombre déjà affichés
  let selecting = false;
  const selected = new Set();
  let anchorIndex = -1;     // ancre de sélection par plage (Maj+clic)
  let scope = { series: [], tomes: [] };

  // ---- portée : collection = possession. Séries avec au moins un tome possédé, et leurs tomes ;
  // les séries seulement suivies vivent dans Achats › Suivies (lien sous la barre d'outils).
  const followedNote = h("p", { class: "lib-followed muted small", "aria-live": "polite" });
  function computeScope() {
    const all = store.seriesList();
    const series = all.filter((s) => s.owned > 0);
    const tomes = [];
    for (const s of series) for (const e of collectionEditions(s)) tomes.push(...store.volumesOf(e.id));
    scope = { series, tomes };
    const followedOnly = all.filter((s) => s.owned === 0 && s.following).length;
    followedNote.replaceChildren(...(followedOnly ? [`${plural(followedOnly, "série suivie", "séries suivies")} sans tome possédé (hors collection) : `,
      h("a", { href: href("/achats", "suivies"), text: "voir Achats › Suivies" })] : []));
    followedNote.hidden = !followedOnly;
  }

  // ---- éléments de la barre d'outils
  const search = input({ type: "search", value: view.q, placeholder: "Titre, auteur, ISBN, editeur:…, lu:non…", "aria-label": "Rechercher dans la collection", class: "input lib-search-input", autocomplete: "off" });
  const helpBtn = Button({ label: "Aide de la recherche", icon: "info", variant: "ghost", iconOnly: true, onClick: (e) => Menu(e.currentTarget, HELP.map(([k, t]) => ({ label: k, hint: t, onClick: () => insertQuery(k.split(" ")[0]) }))) });
  const filterBtn = Button({ label: "Filtres", icon: "filter", onClick: openFilters, attrs: { "aria-haspopup": "dialog" } });
  const sortSel = h("select", { class: "select lib-sort", "aria-label": "Trier par", on: { change: () => { const def = sorts()[sortSel.value]; save({ sort: sortSel.value, dir: def?.desc ? "desc" : "asc" }); refresh(); } } });
  const dirBtn = Button({ label: "Inverser l'ordre", icon: "chevron-down", variant: "ghost", iconOnly: true, onClick: () => { save({ dir: view.dir === "asc" ? "desc" : "asc" }); refresh(); } });
  const viewBtn = Button({ label: "Affichage", icon: "grid", onClick: (e) => openViewMenu(e.currentTarget), attrs: { "aria-haspopup": "menu" } });
  const selectBtn = Button({ label: "Sélectionner", icon: "check", onClick: () => setSelecting(!selecting) });
  // Sous 768 px : une seule rangée (recherche + Filtres + Affichage) ; tri, mode, densité, unité et
  // sélection passent dans un Sheet « Affichage » (la barre complète .lib-tools est masquée en CSS).
  const mFilterBtn = Button({ label: "Filtres", icon: "filter", iconOnly: true, onClick: openFilters, attrs: { "aria-haspopup": "dialog", class: "btn btn--icon lib-mobile-only" } });
  const displayBtn = Button({ label: "Affichage", icon: "sliders", iconOnly: true, onClick: openDisplay, attrs: { "aria-haspopup": "dialog", class: "btn btn--icon lib-mobile-only" } });
  const wide = () => matchMedia("(min-width: 768px)").matches;
  const unitSeg = h("div");
  const density = h("div");
  const savedRow = h("div", { class: "chip-row lib-saved", role: "group", "aria-label": "Filtres rapides et sauvegardés" });
  const activeRow = h("div", { class: "lib-active", "aria-live": "polite" });
  const count = h("p", { class: "lib-count muted small", "aria-live": "polite" });
  // Champ de recherche inconnu (« editeru:… ») : signalé sous la recherche, cherché comme texte.
  const queryHint = h("p", { class: "lib-query-hint muted xs", role: "status", hidden: true });
  const drawQueryHint = () => { const msg = unknownFieldsMessage(view.q); queryHint.textContent = msg || ""; queryHint.hidden = !msg; };
  const legendBox = h("div", { class: "lib-legend" });
  const legendInner = h("div", { class: "lib-legend-body" });
  // Légende des tomes repliée par défaut sur mobile ; l'état ouvert/fermé survit aux redessins.
  const legendDetails = h("details", { class: "disclosure lib-legend-box", open: wide() }, h("summary", { text: "Légende" }), legendInner);
  const results = h("div", { class: "lib-results" });
  const sentinel = h("div", { class: "lib-sentinel", "aria-hidden": "true" });
  const selBar = h("div", { class: "lib-selbar", role: "region", "aria-label": "Actions sur la sélection", hidden: true });

  function insertQuery(token) {
    search.value = `${search.value.trim()} ${token}`.trim();
    search.focus();
    onSearch();
  }

  // ---- données affichées
  const sorts = () => (view.unit === "tomes" ? TOME_SORTS : SERIES_SORTS);
  function compute() {
    const t0 = performance.now();
    const f = view.filters;
    let list;
    if (view.unit === "tomes") {
      list = searchFilter(scope.tomes, view.q, "volume");
      if (activeCount(f)) list = list.filter((v) => tomePass(v, f, lists));
    } else {
      const x = seriesExtras();
      list = searchFilter(scope.series, view.q, "series");
      if (activeCount(f)) list = list.filter((s) => seriesPass(s, f, x, lists));
    }
    const def = sorts()[view.sort] || sorts().titre;
    const x = seriesExtras();
    const sign = view.dir === "desc" ? -1 : 1;
    const titleCmp = view.unit === "tomes" ? TOME_SORTS.titre.cmp : SERIES_SORTS.titre.cmp;
    list = [...list].sort((a, b) => sign * def.cmp(a, b, x) || titleCmp(a, b, x));
    rows = list;
    for (const id of [...selected]) if (!rows.some((r) => r.id === id)) selected.delete(id);
    container.dataset.lastFilterMs = String(Math.round(performance.now() - t0));
  }

  // ---- rendu d'un élément selon le mode
  function seriesNode(s, index) {
    const ex = seriesExtras().get(s.id);
    const isSel = selected.has(s.id);
    const link = href("/serie", s.id);
    const common = { "data-id": s.id, "data-index": index };
    if (view.mode === "immersif" || view.mode === "grille") {
      const card = MangaCard(s, selecting ? { onClick: (e) => onItemClick(e, s, index) } : { href: link });
      Object.entries(common).forEach(([k, v]) => card.setAttribute(k, v));
      if (selecting) card.setAttribute("aria-pressed", String(isSel));
      if (isSel) card.classList.add("is-selected");
      // Prêté / Favori : Tag icône + texte sous la carte (jamais une icône seule).
      const extra = [ex.loaned ? Tag("Prêté", { tone: "loan", icon: "arrow-out", title: plural(ex.loaned, "tome prêté", "tomes prêtés") }) : null,
        isFavorite(s.id) ? Tag("Favori", { tone: "gold", icon: "star" }) : null].filter(Boolean);
      if (extra.length) card.append(h("span", { class: "lib-card-tags" }, extra));
      return card;
    }
    const meta = [s.publishers.join(", "), s.statusLabel].filter(Boolean).join(" · ");
    const tags = [];
    if (s.missing) tags.push(Tag(`Manque ${num(s.missing)}`, { tone: "missing", icon: "plus" }));
    else if (s.complete) tags.push(Tag("Complète", { tone: "gold", icon: "star" }));
    else if (s.owned) tags.push(Tag("À jour", { tone: "read", icon: "check" }));
    if (ex.ordered) tags.push(Tag(`${ex.ordered} commandé${ex.ordered > 1 ? "s" : ""}`, { tone: "ordered", icon: "package" }));
    if (ex.loaned) tags.push(Tag("Prêté", { tone: "loan", icon: "arrow-out" }));
    if (isFavorite(s.id)) tags.push(Tag("Favori", { tone: "gold", icon: "star" }));
    const next = s.nextRelease ? `Prochain : ${date(s.nextRelease.release_date || s.nextRelease, { year: false })}` : null;
    const body = view.mode === "compact"
      ? [h("span", { class: "lib-thumb" }, Cover({ src: s.cover, title: s.title })),
        h("span", { class: "lib-row-main" }, h("span", { class: "lib-row-title truncate", text: s.title }), Gauge({ owned: s.owned, read: s.read, total: s.total, compact: true })),
        h("span", { class: "lib-row-tags" }, tags.slice(0, 1))]
      : [h("span", { class: "lib-thumb lib-thumb--l" }, Cover({ src: s.cover, title: s.title })),
        h("span", { class: "lib-row-main" },
          h("span", { class: "lib-row-title", text: s.title }),
          h("span", { class: "muted small truncate", text: [s.authors.slice(0, 2).join(", "), meta].filter(Boolean).join(" · ") }),
          Gauge({ owned: s.owned, read: s.read, total: s.total }),
          h("span", { class: "lib-row-meta" }, tags, next ? h("span", { class: "muted xs", text: next }) : null,
            s.missingCost ? h("span", { class: "muted xs", text: `Compléter : ${eur(s.missingCost)}` }) : null))];
    return rowShell(body, { ...common, label: `${s.title} — ${num(s.owned)} sur ${num(s.total)} possédés, ${num(s.read)} lus`, link, isSel, item: s, index });
  }

  function tomeNode(v, index) {
    const st = store.volumeState(v);
    const isSel = selected.has(v.id);
    const sid = store.edition(v.edition_id)?.series_id;
    const link = href("/serie", sid, "tome", v.id);
    const label = `${v.series} — ${volumeLabel(v, st)}`;
    const common = { "data-id": v.id, "data-index": index };
    const tag = stateTag(st, v);
    if (view.mode === "immersif" || view.mode === "grille") {
      const content = [Cover({ src: v.image, title: v.series, number: v.number }),
        h("span", { class: "manga-card-title", text: `${v.series} t.${v.number ?? "?"}` }), tag];
      const card = selecting
        ? h("button", { class: ["manga-card", "lib-tome-card", isSel && "is-selected"], type: "button", "aria-pressed": String(isSel), "aria-label": label, dataset: { state: st.state }, on: { click: (e) => onItemClick(e, v, index) } }, content)
        : h("a", { class: "manga-card lib-tome-card", href: link, "aria-label": label, dataset: { state: st.state } }, content);
      Object.entries(common).forEach(([k, val]) => card.setAttribute(k, val));
      return card;
    }
    const body = [h("span", { class: view.mode === "compact" ? "lib-thumb" : "lib-thumb lib-thumb--l" }, Cover({ src: v.image, title: v.series, number: v.number })),
      h("span", { class: "lib-row-main" },
        h("span", { class: "lib-row-title truncate", text: `${v.series} — tome ${v.number ?? "?"}` }),
        h("span", { class: "muted small truncate", text: [v.edition, v.publisher, view.mode === "liste" && v.release_date ? `sortie ${date(v.release_date)}` : null].filter(Boolean).join(" · ") }),
        view.mode === "liste" && v.loaned_to ? h("span", { class: "muted xs", text: `Prêté à ${v.loaned_to}` }) : null),
      h("span", { class: "lib-row-tags" }, tag)];
    return rowShell(body, { ...common, label, link, isSel, item: v, index });
  }

  function rowShell(body, { label, link, isSel, item, index, ...attrs }) {
    const cls = ["lib-row", `lib-row--${view.mode}`, isSel && "is-selected"];
    const el = selecting
      ? h("button", { class: cls, type: "button", "aria-pressed": String(isSel), "aria-label": label, on: { click: (e) => onItemClick(e, item, index) } }, body)
      : h("a", { class: cls, href: link, "aria-label": label }, body);
    Object.entries(attrs).forEach(([k, v]) => el.setAttribute(k, v));
    return el;
  }

  // ---- tableau
  let tbody = null;
  function tableShell() {
    const cols = columnsFor();
    const defs = view.unit === "tomes" ? TOME_COLUMNS : SERIES_COLUMNS;
    const head = h("tr", {}, selecting ? h("th", { class: "lib-th-check" }, h("span", { class: "sr-only", text: "Sélection" })) : null,
      cols.map((c) => {
        const def = defs[c];
        const sorted = def.sort && view.sort === def.sort;
        const label = [def.label, sorted ? icon("chevron-down", view.dir === "asc" ? "lib-sort-asc" : "lib-sort-desc") : null];
        return h("th", { class: def.num ? "num" : null, scope: "col", "aria-sort": sorted ? (view.dir === "asc" ? "ascending" : "descending") : null },
          def.sort ? h("button", { class: "lib-th-btn", type: "button", on: { click: () => sortBy(def.sort) } }, label) : def.label);
      }));
    tbody = h("tbody");
    return h("div", { class: "table-wrap lib-table" }, h("table", { class: "table" }, h("caption", { class: "sr-only", text: "Collection" }), h("thead", {}, head), tbody));
  }
  function sortBy(key) {
    if (view.sort === key) save({ dir: view.dir === "asc" ? "desc" : "asc" });
    else save({ sort: key, dir: sorts()[key]?.desc ? "desc" : "asc" });
    refresh();
  }
  function tableRow(item, index) {
    const tomes = view.unit === "tomes";
    const defs = tomes ? TOME_COLUMNS : SERIES_COLUMNS;
    const isSel = selected.has(item.id);
    const tr = h("tr", { class: isSel ? "is-selected" : null, dataset: { id: item.id, index } });
    if (selecting) {
      const box = h("input", { type: "checkbox", checked: isSel, "aria-label": `Sélectionner ${tomes ? `${item.series} t.${item.number}` : item.title}`, on: { click: (e) => { e.preventDefault(); onItemClick(e, item, index); } } });
      tr.append(h("td", { class: "lib-td-check" }, h("label", { class: "lib-check-hit" }, box)));
    }
    for (const c of columnsFor()) {
      const def = defs[c];
      let cell;
      if (c === "title") {
        const sid = tomes ? store.edition(item.edition_id)?.series_id : item.id;
        const text = tomes ? item.series : item.title;
        const st = tomes ? store.volumeState(item).state : null;
        cell = h("td", { class: "state-cell lib-td-title", dataset: { tone: tomes ? (STATE_TONE[st] || null) : (seriesBadge({ ...item, loaned: seriesExtras().get(item.id)?.loaned }) || {}).tone } },
          h("a", { href: tomes ? href("/serie", sid, "tome", item.id) : href("/serie", sid), text }));
      } else if (c === "state") {
        cell = h("td", {}, stateTag(store.volumeState(item), item));
      } else {
        cell = h("td", { class: def.num ? "num" : null, text: String(def.value(item)) });
      }
      tr.append(cell);
    }
    return tr;
  }

  function columnsFor() {
    const defs = view.unit === "tomes" ? TOME_COLUMNS : SERIES_COLUMNS;
    const cols = (view.columns[view.unit] || []).filter((c) => defs[c]);
    return cols.includes("title") ? cols : ["title", ...cols];
  }

  // ---- affichage progressif
  let observer = null;
  function appendChunk(count) {
    const end = Math.min(rows.length, shown + count);
    if (end <= shown) return;
    const frag = document.createDocumentFragment();
    for (let i = shown; i < end; i += 1) {
      const item = rows[i];
      frag.append(view.mode === "tableau" ? tableRow(item, i) : view.unit === "tomes" ? tomeNode(item, i) : seriesNode(item, i));
    }
    (view.mode === "tableau" ? tbody : results.firstElementChild).append(frag);
    shown = end;
    sentinel.hidden = shown >= rows.length;
    if (shown > (view.limit || 0)) save({ limit: shown });
  }

  function draw({ keepLimit = true } = {}) {
    const t0 = performance.now();
    shown = 0;
    results.dataset.mode = view.mode;
    results.dataset.unit = view.unit;
    results.className = `lib-results lib-density-${view.density}`;
    if (!rows.length) {
      results.replaceChildren(scope.series.length
        ? EmptyState({ icon: "search", title: view.unit === "tomes" ? "Aucun tome ne correspond" : "Aucune série ne correspond", text: "Essayez un autre mot, retirez un filtre, ou cherchez dans tout le catalogue.", action: { label: "Réinitialiser la recherche et les filtres", icon: "refresh", onClick: resetAll } })
        : EmptyState({ icon: "shelf", title: "Votre collection est vide", text: "Ajoutez une première série, scannez un code-barres ou importez un fichier.", action: { label: "Ajouter une série", icon: "plus", href: "#/ajout" } }));
      sentinel.hidden = true;
    } else {
      const holder = view.mode === "tableau" ? tableShell() : h("div", { class: view.mode === "immersif" || view.mode === "grille" ? "manga-grid lib-grid" : "lib-list", role: "list" });
      results.replaceChildren(holder);
      const chunk = CHUNK[view.mode] || 60;
      // Au retour, afficher au moins ce qui l'était (restauration du défilement).
      const want = keepLimit ? Math.max(chunk, view.limit || 0, estimateFor(savedScroll(ctx.route.key))) : chunk;
      appendChunk(Math.min(want, rows.length));
      if (!keepLimit) save({ limit: shown });
    }
    updateCount();
    updateSelBar();
    container.dataset.lastRenderMs = String(Math.round(performance.now() - t0));
  }

  // Estimation grossière du nombre d'éléments nécessaires pour atteindre une position de défilement.
  function estimateFor(y) {
    if (!y) return 0;
    const rowH = { immersif: 420, grille: 300, compact: 64, liste: 150, tableau: 45 }[view.mode] || 200;
    const perRow = view.mode === "immersif" || view.mode === "grille" ? Math.max(2, Math.floor((results.clientWidth || window.innerWidth) / (view.mode === "immersif" ? 200 : 140))) : 1;
    return Math.ceil(((y + window.innerHeight * 2) / rowH) * perRow);
  }

  function updateCount() {
    const total = view.unit === "tomes" ? scope.tomes.length : scope.series.length;
    const noun = view.unit === "tomes" ? "tome" : "série";
    const filtered = view.q || activeCount(view.filters);
    // Résumé de la v3 : possédés et valeur neuve des éléments affichés (filtrés).
    const ownedTomes = view.unit === "tomes" ? rows.filter((v) => store.volumeState(v).owned).length : rows.reduce((n, s) => n + (s.owned || 0), 0);
    const value = view.unit === "tomes" ? 0 : rows.reduce((n, s) => n + (Number(s.valueNew) || 0), 0);
    count.textContent = [filtered ? `${plural(rows.length, noun)} sur ${num(total)}` : plural(rows.length, noun),
      view.unit === "tomes" ? `${num(ownedTomes)} possédés` : plural(ownedTomes, "tome possédé", "tomes possédés"),
      value > 0 ? `valeur ${eur(value, { round: true })}` : null].filter(Boolean).join(" · ");
    if (view.unit === "tomes") {
      legendInner.replaceChildren(Legend({ mode: "collection" }));
      if (legendBox.firstChild !== legendDetails) legendBox.replaceChildren(legendDetails);
    } else {
      legendBox.replaceChildren(h("span", { class: "lib-gauge-key muted xs" }, h("span", { class: "lib-key lib-key--owned" }), "possédés", h("span", { class: "lib-key lib-key--read" }), "lus"));
    }
  }

  // ---- sélection
  function setSelecting(on) {
    selecting = on;
    if (!on) { selected.clear(); anchorIndex = -1; }
    selectBtn.setAttribute("aria-pressed", String(on));
    selectBtn.lastChild.textContent = on ? "Terminer" : "Sélectionner";
    container.classList.toggle("is-selecting", on);
    draw();
  }
  function onItemClick(event, item, index) {
    event.preventDefault();
    if (event.shiftKey && anchorIndex >= 0) {
      const [a, b] = [Math.min(anchorIndex, index), Math.max(anchorIndex, index)];
      for (let i = a; i <= b; i += 1) selected.add(rows[i].id);
    } else if (selected.has(item.id)) selected.delete(item.id);
    else selected.add(item.id);
    anchorIndex = index;
    repaintSelection();
  }
  function repaintSelection() {
    results.querySelectorAll("[data-id]").forEach((el) => {
      const on = selected.has(el.dataset.id);
      el.classList.toggle("is-selected", on);
      if (el.tagName === "TR") { const box = el.querySelector("input[type=checkbox]"); if (box) box.checked = on; } else el.setAttribute("aria-pressed", String(on));
    });
    updateSelBar();
  }
  // Maj+clic hors mode sélection : entre en sélection sur cet élément (sans ouvrir de fenêtre).
  results.addEventListener("click", (event) => {
    if (selecting || !event.shiftKey) return;
    const target = event.target.closest("[data-index]");
    if (!target) return;
    event.preventDefault();
    const index = Number(target.dataset.index);
    selecting = true;
    selectBtn.setAttribute("aria-pressed", "true");
    selectBtn.lastChild.textContent = "Terminer";
    container.classList.add("is-selecting");
    selected.add(rows[index].id);
    anchorIndex = index;
    draw();
  });

  function updateSelBar() {
    selBar.hidden = !selecting;
    if (!selecting) { selBar.replaceChildren(); return; }
    const n = selected.size;
    const noun = view.unit === "tomes" ? "tome" : "série";
    const disabled = n === 0;
    const act = (label, ico, fn) => Button({ label, icon: ico, size: "small", onClick: (e) => fn(e.currentTarget), attrs: { disabled } });
    selBar.replaceChildren(
      h("div", { class: "lib-selbar-info" },
        h("strong", { text: `${num(n)} ${noun === "tome" ? (n > 1 ? "tomes sélectionnés" : "tome sélectionné") : (n > 1 ? "séries sélectionnées" : "série sélectionnée")}` }),
        h("span", { class: "muted xs", text: `sur ${num(rows.length)} affiché${rows.length > 1 ? "s" : ""} (filtrés)` })),
      h("div", { class: "lib-selbar-actions" },
        Button({ label: n === rows.length ? "Aucun" : `Tout (${num(rows.length)})`, variant: "ghost", size: "small", onClick: () => { if (n === rows.length) selected.clear(); else rows.forEach((r) => selected.add(r.id)); repaintSelection(); } }),
        act("Possédé", "check", bulkOwned), act("Lu", "book-open", bulkRead), act("Liste d'achats", "cart", bulkTodo), act("Collection…", "star", bulkCollection),
        Button({ label: "Fermer la sélection", icon: "x", variant: "ghost", size: "small", iconOnly: true, onClick: () => setSelecting(false) })));
  }

  // ---- actions groupées
  const chosenSeries = () => scope.series.filter((s) => selected.has(s.id));
  const chosenTomes = () => (view.unit === "tomes" ? scope.tomes.filter((v) => selected.has(v.id))
    : chosenSeries().flatMap((s) => collectionEditions(s).flatMap((e) => store.volumesOf(e.id))));

  async function bulkOwned(button) {
    const targets = chosenTomes().filter((v) => v.state === "manquant" || (view.unit === "tomes" && v.state !== "possede"));
    if (!targets.length) { toast("Aucun tome paru à marquer : tout est déjà possédé."); return; }
    if (!await confirmDialog({ title: "Marquer comme possédés", text: `${plural(targets.length, "tome")} ${view.unit === "tomes" ? "sélectionné" : "paru manquant"}${targets.length > 1 ? "s" : ""} deviendr${targets.length > 1 ? "ont" : "a"} possédé${targets.length > 1 ? "s" : ""}.`, confirmLabel: "Marquer possédés" })) return;
    const byEdition = groupBy(targets, (v) => v.edition_id);
    await guard(button, async () => {
      const res = await runPool([...byEdition].map(([eid, vols]) => () => send(`/api/editions/${encodeURIComponent(eid)}/owned-range`, "POST", { numbers: ranges(vols.map((v) => v.number)), owned: true })));
      report(res, `${plural(targets.length, "tome")} marqué${targets.length > 1 ? "s" : ""} possédé${targets.length > 1 ? "s" : ""}`);
      store.revalidate({ delay: 0 });
    });
  }

  async function bulkRead(button) {
    const targets = chosenTomes().filter((v) => v.state === "possede" && !v.read);
    if (!targets.length) { toast("Rien à marquer : les tomes possédés sélectionnés sont déjà lus."); return; }
    if (!await confirmDialog({ title: "Marquer comme lus", text: `${plural(targets.length, "tome")} possédé${targets.length > 1 ? "s" : ""} non lu${targets.length > 1 ? "s" : ""} passer${targets.length > 1 ? "ont" : "a"} en « lu ».`, confirmLabel: "Marquer lus" })) return;
    await guard(button, async () => {
      // Édition dont tous les tomes 1..N sont concernés : un seul appel « lu jusqu'à N ».
      const tasks = [];
      for (const [eid, vols] of groupBy(targets, (v) => v.edition_id)) {
        const all = store.volumesOf(eid);
        const max = Math.max(...vols.map((v) => v.number ?? 0));
        const prefix = all.filter((v) => (v.number ?? 0) <= max);
        const contiguous = prefix.every((v) => v.read || vols.includes(v));
        if (contiguous && vols.length > 1) tasks.push(() => send(`/api/volumes/${encodeURIComponent(vols.find((v) => v.number === max).id)}/read-until`, "POST", { read: true }));
        else vols.forEach((v) => tasks.push(() => send(`/api/volumes/${encodeURIComponent(v.id)}/read`, "POST", { read: true })));
      }
      const res = await runPool(tasks);
      report(res, `${plural(targets.length, "tome")} marqué${targets.length > 1 ? "s" : ""} lu${targets.length > 1 ? "s" : ""}`);
      store.revalidate({ delay: 0 });
    });
  }

  async function bulkTodo(button) {
    const targets = chosenTomes().filter((v) => v.state === "manquant" || (view.unit === "tomes" && v.state !== "possede"));
    if (!targets.length) { toast("Aucun tome manquant dans la sélection."); return; }
    await guard(button, async () => {
      const { added, skipped } = await addTodos(targets);
      toast(`${plural(added, "tome")} ajouté${added > 1 ? "s" : ""} à la liste d'achats${skipped ? ` (${skipped} déjà présent${skipped > 1 ? "s" : ""})` : ""}.`, { tone: "success", action: { label: "Voir la liste", onClick: () => { location.hash = "#/achats"; } } });
    });
  }

  async function bulkCollection(button) {
    const current = await guard(button, () => loadLists());
    if (!current) return;
    const items = view.unit === "tomes" ? [...selected].map((id) => ({ ref_kind: "volume", ref_id: id })) : [...selected].map((id) => ({ ref_kind: "series", ref_id: id }));
    const name = input({ name: "name", placeholder: "Nom de la nouvelle collection", maxlength: "80", "aria-label": "Nom de la nouvelle collection" });
    const choices = [...(current.favorites ? [current.favorites] : []), ...current.collections];
    let pick = choices[0]?.id ?? "new";
    const radios = h("div", { class: "stack-s", role: "radiogroup", "aria-label": "Collection" },
      choices.map((l) => h("label", { class: "check" }, h("input", { type: "radio", name: "lib-list", value: l.id, checked: l.id === pick, on: { change: () => { pick = l.id; } } }), h("span", { text: `${l.name} (${num(l.count ?? current.members.get(l.id)?.size ?? 0)})` }))),
      h("label", { class: "check" }, h("input", { type: "radio", name: "lib-list", value: "new", checked: pick === "new", on: { change: () => { pick = "new"; name.focus(); } } }), h("span", { text: "Nouvelle collection" })),
      name);
    name.addEventListener("focus", () => { pick = "new"; radios.querySelector("input[value=new]").checked = true; });
    Modal({
      title: `Ajouter ${plural(items.length, view.unit === "tomes" ? "tome" : "série")} à une collection`,
      content: radios,
      actions: [{ label: "Annuler", variant: "ghost", value: false }, {
        label: "Ajouter", variant: "primary", icon: "plus", onClick: async (e, modal) => {
          await guard(e.currentTarget, async () => {
            let listId = pick;
            if (pick === "new") {
              if (!name.value.trim()) { name.focus(); throw new Error("Donnez un nom à la collection."); }
              listId = (await createList("collection", name.value.trim())).id;
            }
            const added = await addToList(Number(listId), items);
            lists = listsNow();
            toast(`${plural(added, "élément")} ajouté${added > 1 ? "s" : ""}.`, { tone: "success" });
            modal.close(true);
            drawSaved();
          });
        },
      }],
    });
  }

  function report(res, success) {
    if (res.failed) toast(`${success} ; ${plural(res.failed, "lot refusé", "lots refusés")} : ${res.errors[0]?.message || "erreur"}`, { tone: "error" });
    else toast(`${success}.`, { tone: "success" });
  }

  // ---- filtres sauvegardés et filtres rapides
  const PRESETS_SERIES = [
    { id: "p-incomplete", label: "Incomplètes", icon: "plus", f: { own: ["incomplete"] } },
    { id: "p-toread", label: "À lire", icon: "book-open", f: { read: ["none", "progress"] } },
    { id: "p-loan", label: "Prêtées", icon: "arrow-out", f: { loan: true } },
    { id: "p-fav", label: "Favoris", icon: "star", f: { fav: true } },
  ];
  const PRESETS_TOMES = [
    { id: "p-missing", label: "Manquants", icon: "plus", f: { own: ["manquant"] } },
    { id: "p-toread", label: "À lire", icon: "book-open", f: { read: ["alire"] } },
    { id: "p-loan", label: "Prêtés", icon: "arrow-out", f: { loan: true } },
    { id: "p-ordered", label: "Commandés", icon: "package", f: { own: ["commande", "precommande"] } },
  ];
  const filtersKey = (f) => JSON.stringify(Object.keys(DEFAULTS.filters).map((k) => [k, Array.isArray(f[k]) ? [...f[k]].sort() : Boolean(f[k])]));
  function drawSaved() {
    lists = listsNow() || lists;
    const presets = view.unit === "tomes" ? PRESETS_TOMES : PRESETS_SERIES;
    const curKey = filtersKey(view.filters);
    const chips = presets.map((p) => {
      const f = { ...structuredClone(DEFAULTS.filters), ...p.f };
      const on = !view.q && filtersKey(f) === curKey;
      return Chip(p.label, { icon: p.icon, pressed: on, onClick: () => { applyFilters(on ? structuredClone(DEFAULTS.filters) : f, on ? "" : ""); } });
    });
    for (const l of lists?.filters || []) {
      const p = l.payload || {};
      const on = (p.q || "") === view.q && filtersKey({ ...DEFAULTS.filters, ...(p.filters || {}) }) === curKey && (p.unit || "series") === view.unit;
      const chip = Chip(l.name, { icon: "filter", pressed: on, title: "Filtre sauvegardé (clic droit ou appui long : supprimer)", onClick: () => {
        if (on) { applyFilters(structuredClone(DEFAULTS.filters), ""); return; }
        if (p.unit && p.unit !== view.unit) save({ unit: p.unit });
        if (p.sort) save({ sort: p.sort, dir: p.dir || "asc" });
        applyFilters({ ...structuredClone(DEFAULTS.filters), ...(p.filters || {}) }, p.q || "");
      } });
      chip.addEventListener("contextmenu", (e) => { e.preventDefault(); removeSaved(l, chip); });
      chips.push(chip);
    }
    const dirty = view.q || activeCount(view.filters);
    chips.push(Chip("Enregistrer ce filtre", { icon: "plus", onClick: saveFilter, title: dirty ? "Enregistrer la recherche et les filtres actuels" : "Choisissez d'abord une recherche ou des filtres" }));
    if (lists?.filters?.length) chips.push(Chip("Gérer", { icon: "edit", onClick: (e) => Menu(e.currentTarget, lists.filters.map((l) => ({ label: `Supprimer « ${l.name} »`, icon: "trash", danger: true, onClick: () => removeSaved(l) }))) }));
    savedRow.replaceChildren(...chips);
    const n = activeCount(view.filters);
    for (const btn of [filterBtn, mFilterBtn]) {
      btn.querySelector(".lib-filter-count")?.remove();
      if (n) btn.append(h("span", { class: "lib-filter-count", text: String(n), "aria-label": `${n} actif${n > 1 ? "s" : ""}` }));
    }
    drawActive();
  }
  async function removeSaved(l) {
    if (!await confirmDialog({ title: "Supprimer le filtre", text: `Supprimer le filtre sauvegardé « ${l.name} » ?`, confirmLabel: "Supprimer", danger: true })) return;
    await guard(null, async () => { await deleteList(l.id); drawSaved(); }, { success: "Filtre supprimé." });
  }
  function saveFilter() {
    if (!view.q && !activeCount(view.filters)) { toast("Choisissez d'abord une recherche ou des filtres à enregistrer."); return; }
    const name = input({ name: "name", maxlength: "80", placeholder: "ex. Seinen à compléter", required: true });
    Modal({
      title: "Enregistrer ce filtre",
      content: h("div", { class: "stack-s" }, h("label", { class: "field-label", for: "lib-filter-name", text: "Nom" }), Object.assign(name, { id: "lib-filter-name" }),
        h("p", { class: "muted small", text: `Recherche « ${view.q || "—"} », ${plural(activeCount(view.filters), "filtre")}, tri ${sorts()[view.sort]?.label || view.sort}.` })),
      actions: [{ label: "Annuler", variant: "ghost", value: false }, {
        label: "Enregistrer", variant: "primary", onClick: async (e, modal) => {
          await guard(e.currentTarget, async () => {
            if (!name.value.trim()) { name.focus(); throw new Error("Donnez un nom au filtre."); }
            await createList("filtre", name.value.trim(), { q: view.q, filters: view.filters, sort: view.sort, dir: view.dir, unit: view.unit, mode: view.mode });
            modal.close(true);
            drawSaved();
          }, { success: "Filtre enregistré." });
        },
      }],
    });
    setTimeout(() => name.focus(), 50);
  }

  function drawActive() {
    const f = view.filters;
    const chips = [];
    const own = view.unit === "tomes" ? OWN_TOMES : OWN_SERIES;
    const read = view.unit === "tomes" ? READ_TOMES : READ_SERIES;
    const drop = (patch) => () => applyFilters({ ...f, ...patch }, view.q);
    f.own.forEach((k) => chips.push(removable(own.find((o) => o[0] === k)?.[1] || k, drop({ own: f.own.filter((x) => x !== k) }))));
    f.read.forEach((k) => chips.push(removable(read.find((o) => o[0] === k)?.[1] || k, drop({ read: f.read.filter((x) => x !== k) }))));
    if (f.loan) chips.push(removable("Prêtés", drop({ loan: false })));
    if (f.fav) chips.push(removable("Favoris", drop({ fav: false })));
    f.lists.forEach((id) => chips.push(removable(lists?.collections.find((l) => l.id === id)?.name || "Collection", drop({ lists: f.lists.filter((x) => x !== id) }))));
    for (const k of ["publisher", "kind", "status"]) f[k].forEach((v) => chips.push(removable(v, drop({ [k]: f[k].filter((x) => x !== v) }))));
    if (chips.length > 1 || (chips.length && view.q)) chips.push(Button({ label: "Tout effacer", variant: "ghost", size: "small", onClick: resetAll }));
    activeRow.replaceChildren(...chips);
    activeRow.hidden = !chips.length;
  }
  const removable = (label, onClick) => h("button", { class: "chip lib-active-chip", type: "button", "aria-label": `Retirer le filtre ${label}`, on: { click: onClick } }, label, icon("x"));

  function applyFilters(filters, q) {
    search.value = q;
    save({ filters, q, limit: 0 });
    ctx.setQuery({ q: q || undefined });
    refresh({ resetLimit: true });
  }
  function resetAll() { applyFilters(structuredClone(DEFAULTS.filters), ""); }

  // ---- tiroir de filtres
  function openFilters() {
    const f = structuredClone(view.filters);
    const body = h("div", { class: "stack lib-filters" });
    const showBtn = Button({ label: "Afficher", variant: "primary", onClick: () => { sheet.close("ok"); applyFilters(f, view.q); } });
    const countFor = () => {
      const saved = view.filters;
      view.filters = f;
      compute();
      const n = rows.length;
      view.filters = saved;
      compute();
      return n;
    };
    const facets = facetValues();
    function group(title, entries, key, multi = true) {
      return h("fieldset", { class: "lib-facet" }, h("legend", { text: title }),
        h("div", { class: "lib-facet-chips" }, entries.map(([value, label, n]) => {
          const pressed = multi ? f[key].includes(value) : Boolean(f[key]);
          return Chip(label, { pressed, count: n, onClick: (e) => {
            if (multi) f[key] = f[key].includes(value) ? f[key].filter((x) => x !== value) : [...f[key], value];
            else f[key] = !f[key];
            e.currentTarget.setAttribute("aria-pressed", String(multi ? f[key].includes(value) : f[key]));
            updateShow();
          } });
        })));
    }
    function updateShow() {
      const n = countFor();
      showBtn.lastChild.textContent = `Afficher ${plural(n, view.unit === "tomes" ? "tome" : "série")}`;
    }
    // Natif append() écrirait « null » pour un groupe absent (ex. aucune collection) : on filtre.
    body.append(...[
      group("Possession", (view.unit === "tomes" ? OWN_TOMES : OWN_SERIES).map(([v, l]) => [v, l]), "own"),
      group("Lecture", (view.unit === "tomes" ? READ_TOMES : READ_SERIES).map(([v, l]) => [v, l]), "read"),
      h("fieldset", { class: "lib-facet" }, h("legend", { text: "Prêts et favoris" }), h("div", { class: "lib-facet-chips" },
        Chip(view.unit === "tomes" ? "Prêtés" : "Avec un tome prêté", { pressed: f.loan, icon: "arrow-out", onClick: (e) => { f.loan = !f.loan; e.currentTarget.setAttribute("aria-pressed", String(f.loan)); updateShow(); } }),
        Chip("Favoris", { pressed: f.fav, icon: "star", onClick: (e) => { f.fav = !f.fav; e.currentTarget.setAttribute("aria-pressed", String(f.fav)); updateShow(); } }))),
      lists?.collections?.length ? group("Mes collections", lists.collections.map((l) => [l.id, l.name, lists.members.get(l.id)?.size || 0]), "lists") : null,
      group("Éditeur", facets.publisher, "publisher"),
      group("Genre", facets.kind, "kind"),
      group("Statut de parution", facets.status, "status")].filter(Boolean));
    const sheet = Sheet({
      title: "Filtres", content: body,
      actions: [Button({ label: "Tout effacer", variant: "ghost", onClick: () => { sheet.close("reset"); resetAll(); } }), showBtn],
    });
    updateShow();
  }
  function facetValues() {
    const tally = (pick) => {
      const m = new Map();
      for (const s of scope.series) for (const v of pick(s)) if (v) m.set(v, (m.get(v) || 0) + 1);
      return [...m].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "fr")).map(([v, n]) => [v, v, n]);
    };
    return { publisher: tally((s) => s.publishers), kind: tally((s) => s.kinds), status: tally((s) => [s.statusLabel]) };
  }

  // ---- Sheet « Affichage » (mobile) : unité, mode, tri, densité, outils du tableau, sélection
  function openDisplay() {
    const body = h("div", { class: "stack lib-display" });
    const group = (title, ...children) => h("fieldset", { class: "lib-facet lib-display-group" }, h("legend", { text: title }), ...children);
    const fill = () => {
      const sortBox = h("select", { class: "select", "aria-label": "Trier par", on: { change: (e) => { const def = sorts()[e.target.value]; save({ sort: e.target.value, dir: def?.desc ? "desc" : "asc" }); refresh(); fill(); } } },
        Object.entries(sorts()).map(([k, d]) => h("option", { value: k, text: d.label, selected: k === view.sort })));
      body.replaceChildren(
        group("Afficher", Segmented({ label: "Unité", value: view.unit, options: [{ value: "series", label: "Séries" }, { value: "tomes", label: "Tomes" }],
          onChange: (unit) => { save({ unit, limit: 0, filters: { ...view.filters, own: [], read: [] } }); selected.clear(); drawToolbar(); drawSaved(); refresh({ resetLimit: true }); fill(); } })),
        group("Mode", h("div", { class: "lib-display-modes" }, Segmented({ label: "Mode d'affichage", value: view.mode, options: MODES.map((m) => ({ value: m.value, label: m.label, icon: m.icon })),
          onChange: (mode) => { save({ mode, limit: 0 }); drawToolbar(); draw({ keepLimit: false }); fill(); } }))),
        group("Tri", h("div", { class: "lib-sortbox" }, sortBox,
          Segmented({ label: "Ordre", value: view.dir, options: [{ value: "asc", label: "Croissant" }, { value: "desc", label: "Décroissant" }], onChange: (dir) => { save({ dir }); refresh(); } }))),
        view.mode === "tableau"
          ? group("Tableau", h("div", { class: "btn-row" },
            Button({ label: "Colonnes…", icon: "sliders", size: "small", onClick: () => { sheet.close("ok"); chooseColumns(); } }),
            Button({ label: "Exporter (Excel)", icon: "download", size: "small", onClick: () => exportTable() }),
            Button({ label: "Envoyer par e-mail", icon: "mail", size: "small", onClick: () => { sheet.close("ok"); mailTable(); } })))
          : group("Densité", Segmented({ label: "Densité", value: view.density, options: [{ value: "s", label: "Dense" }, { value: "m", label: "Normale" }, { value: "l", label: "Aérée" }],
            onChange: (d) => { save({ density: d }); results.className = `lib-results lib-density-${d}`; } })),
        Button({ label: selecting ? "Terminer la sélection" : "Sélectionner des éléments", icon: "check", block: true, onClick: () => { sheet.close("ok"); setSelecting(!selecting); } }));
    };
    fill();
    const sheet = Sheet({ title: "Affichage", content: body, actions: [{ label: "Fermer", variant: "primary", value: "ok" }] });
  }

  // ---- menu d'affichage
  function openViewMenu(anchor) {
    Menu(anchor, [
      ...MODES.map((m) => ({ label: m.label, icon: m.icon, hint: m.value === view.mode ? "Affichage actuel" : null, onClick: () => { save({ mode: m.value, limit: 0 }); drawToolbar(); draw({ keepLimit: false }); } })),
      ...(view.mode === "tableau" ? ["sep", { label: "Choisir les colonnes…", icon: "sliders", onClick: chooseColumns },
        { label: "Exporter ce tableau (Excel)", hint: "Lignes filtrées, colonnes affichées", icon: "download", onClick: () => exportTable() },
        { label: "Envoyer ce tableau par e-mail", hint: "Classeur Excel en pièce jointe", icon: "mail", onClick: () => mailTable() }] : []),
    ]);
  }
  /** Feuille de la vue Tableau (POST /api/export ou /api/mail) : lignes filtrées, colonnes choisies. */
  function sheet() {
    const tomes = view.unit === "tomes";
    const defs = tomes ? TOME_COLUMNS : SERIES_COLUMNS;
    const cols = columnsFor();
    const cell = (item, c) => (c === "title" ? (tomes ? item.series : item.title) : c === "state" ? store.STATE_LABELS[store.volumeState(item).state] : String(defs[c].value(item)));
    return { title: tomes ? "Tomes" : "Séries", columns: cols.map((c) => ({ key: c, label: defs[c].label })), rows: rows.slice(0, 20000).map((item) => cols.map((c) => cell(item, c))) };
  }
  async function exportTable() {
    try {
      await download("/api/export", "collection.xlsx", { method: "POST", body: sheet(), noQueue: true });
      toast(`${plural(Math.min(rows.length, 20000), "ligne exportée", "lignes exportées")}.`, { tone: "success" });
    } catch (error) { toast(error.message, { tone: "error" }); }
  }
  function mailTable() {
    const to = input({ type: "email", name: "to", required: true, autocomplete: "email", id: "lib-mail-to" });
    Modal({
      title: "Envoyer ce tableau par e-mail",
      content: h("div", { class: "field" }, h("label", { class: "field-label", for: "lib-mail-to", text: "Destinataire" }), to,
        h("p", { class: "field-help", text: "Nécessite un serveur d'envoi configuré (SMTP) et le connecteur e-mail actif." })),
      actions: [{ label: "Annuler", variant: "ghost", value: false }, { label: "Envoyer", variant: "primary", icon: "mail", onClick: (e, modal) => guard(e.currentTarget, async () => {
        await send("/api/mail", "POST", { to: [to.value.trim()], subject: `MangaTrack — ${sheet().title}`, sheet: sheet() }, { noQueue: true });
        modal.close(true);
      }, { success: "Tableau envoyé." }) }],
    });
  }
  function chooseColumns() {
    const defs = view.unit === "tomes" ? TOME_COLUMNS : SERIES_COLUMNS;
    const chosen = new Set(columnsFor());
    Modal({
      title: "Colonnes du tableau",
      content: h("div", { class: "stack-s" }, Object.entries(defs).map(([k, d]) => (k === "title" ? null : Check({ label: d.label, checked: chosen.has(k), onChange: (on) => { if (on) chosen.add(k); else chosen.delete(k); } })))),
      actions: [{ label: "Annuler", variant: "ghost", value: false }, { label: "Appliquer", variant: "primary", onClick: (e, modal) => {
        const order = Object.keys(defs).filter((k) => chosen.has(k));
        save({ columns: { ...view.columns, [view.unit]: order } });
        modal.close(true);
        draw();
      } }],
    });
  }

  function drawToolbar() {
    const def = MODES.find((m) => m.value === view.mode) || MODES[1];
    viewBtn.replaceChildren(icon(def.icon), h("span", { class: "lib-view-label", text: def.label }), icon("chevron-down", "ico-s"));
    viewBtn.setAttribute("aria-label", `Affichage : ${def.label}`);
    sortSel.replaceChildren(...Object.entries(sorts()).map(([k, d]) => h("option", { value: k, text: `Tri : ${d.label}`, selected: k === view.sort })));
    if (!sorts()[view.sort]) { save({ sort: "titre", dir: "asc" }); sortSel.value = "titre"; }
    dirBtn.querySelector(".ico")?.classList.toggle("lib-flip", view.dir === "asc");
    dirBtn.setAttribute("title", view.dir === "asc" ? "Ordre croissant (inverser)" : "Ordre décroissant (inverser)");
    unitSeg.replaceChildren(Segmented({ label: "Unité", value: view.unit, options: [{ value: "series", label: "Séries" }, { value: "tomes", label: "Tomes" }],
      onChange: (unit) => { save({ unit, limit: 0, filters: { ...view.filters, own: [], read: [] } }); selected.clear(); drawToolbar(); drawSaved(); refresh({ resetLimit: true }); } }));
    density.replaceChildren(...(view.mode === "tableau" ? [] : [Segmented({ label: "Densité", value: view.density, options: [{ value: "s", label: "S", title: "Dense" }, { value: "m", label: "M", title: "Normale" }, { value: "l", label: "L", title: "Aérée" }],
      onChange: (d) => { save({ density: d }); results.className = `lib-results lib-density-${d}`; } })]));
  }

  // ---- recherche
  let timer = null;
  function onSearch() {
    clearTimeout(timer);
    timer = setTimeout(() => {
      save({ q: search.value, limit: 0 });
      ctx.setQuery({ q: search.value || undefined });
      refresh({ resetLimit: true });
    }, 90);
  }
  search.addEventListener("input", onSearch);
  search.addEventListener("keydown", (e) => { if (e.key === "Escape" && search.value) { e.preventDefault(); search.value = ""; onSearch(); } });

  function refresh({ resetLimit = false } = {}) {
    drawQueryHint();
    compute();
    drawToolbar();
    drawSaved();
    draw({ keepLimit: !resetLimit });
  }

  // ---- mémoriser la carte ouverte (surlignée au retour)
  results.addEventListener("click", (e) => {
    const a = e.target.closest("a[data-id], a[href^='#/serie']");
    if (!a || selecting) return;
    const host = a.closest("[data-id]");
    if (host) save({ focus: host.dataset.id });
  });

  // ---- assemblage
  container.append(
    h("div", { class: "lib-toolbar" },
      h("div", { class: "lib-search" }, icon("search", "lib-search-ico"), search, helpBtn, mFilterBtn, displayBtn), queryHint,
      h("div", { class: "lib-tools" }, filterBtn, h("div", { class: "lib-sortbox" }, sortSel, dirBtn), viewBtn, density, unitSeg, selectBtn)),
    savedRow, activeRow,
    h("div", { class: "row-between lib-meta" }, count, legendBox), followedNote,
    results, sentinel, selBar);

  computeScope();
  drawQueryHint();
  compute();
  drawToolbar();
  drawSaved();
  draw();
  if (view.focus) {
    const el = results.querySelector(`[data-id="${CSS.escape(view.focus)}"]`);
    if (el) { el.classList.add("is-recent"); setTimeout(() => el.classList.remove("is-recent"), 2500); }
  }

  observer = new IntersectionObserver((entries) => {
    if (entries.some((en) => en.isIntersecting) && shown < rows.length) appendChunk(CHUNK[view.mode] || 60);
  }, { rootMargin: "1200px 0px" });
  observer.observe(sentinel);

  // Listes (favoris, collections, filtres) chargées en arrière-plan.
  // Redessin seulement si les listes changent ce qui est affiché (filtre favoris/collection, pastilles favori).
  loadLists().then((l) => {
    lists = l;
    drawSaved();
    if (view.filters.fav || view.filters.lists.length) refresh();
    else if (view.mode !== "tableau" && l.favorites && l.members.get(l.favorites.id)?.size) draw();
  }).catch(() => {});
  const offLists = onListsChange((l) => { lists = l; drawSaved(); });

  let pending = 0;
  const offData = store.subscribe(() => {
    cancelAnimationFrame(pending);
    pending = requestAnimationFrame(() => { computeScope(); compute(); updateCount(); draw(); drawActive(); });
  });
  const offTodos = store.subscribe(() => { cancelAnimationFrame(pending); pending = requestAnimationFrame(() => { compute(); draw(); }); }, "todos");

  return () => { observer?.disconnect(); offData(); offTodos(); offLists(); clearTimeout(timer); cancelAnimationFrame(pending); };
}

function stateTag(st, v) {
  const map = {
    lu: ["Lu", "read", "check"], possede: ["À lire", "owned", "books"], manquant: ["Manquant", "missing", "plus"],
    commande: ["Commandé", "ordered", "package"], precommande: ["Précommandé", "ordered", "clock"], "non-paru": [v.release_date ? `Sort le ${date(v.release_date, { year: false })}` : "Non paru", "unreleased", "calendar"],
  };
  const [label, tone, ico] = map[st.state] || map["non-paru"];
  return h("span", { class: "lib-tags" }, Tag(label, { tone, icon: ico }), st.loaned ? Tag("Prêté", { tone: "loan", icon: "arrow-out" }) : null);
}

function groupBy(list, keyFn) {
  const m = new Map();
  for (const item of list) { const k = keyFn(item); if (!m.has(k)) m.set(k, []); m.get(k).push(item); }
  return m;
}

export { resetView };
