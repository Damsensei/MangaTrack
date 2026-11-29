/* Outils partagés par la bibliothèque (collection*.js) et la fiche série (serie*.js) :
   feuille de style de page, listes (/api/lists), exécution par lots, données dérivées par série,
   mémoire de la route précédente (bouton « Retour » qui revient à la collection intacte). */
import * as store from "../core/store.js";
import { get, send } from "../core/api.js";
import { onRoute } from "../core/router.js";
import { h } from "../core/ui.js";

// ------------------------------------------------------------------ feuille de style de page
const cssLoads = new Map();
/** Charge (une fois) /assets/v4/css/pages/<nom>.css ; résolu au chargement (ou après 1,5 s). */
export function useCss(name) {
  if (cssLoads.has(name)) return cssLoads.get(name);
  const link = h("link", { rel: "stylesheet", href: `/assets/v4/css/pages/${name}.css`, dataset: { pageCss: name } });
  const done = new Promise((resolve) => {
    link.addEventListener("load", resolve, { once: true });
    link.addEventListener("error", resolve, { once: true });
    setTimeout(resolve, 1500);
  });
  document.head.append(link);
  cssLoads.set(name, done);
  return done;
}

// ------------------------------------------------------------------ route précédente
let previousRoute = null;
onRoute((next, previous) => { previousRoute = previous || null; });
/** Route quittée juste avant la route courante (null au premier affichage). */
export const cameFrom = () => previousRoute;

/** Lien « Retour » : revient dans l'historique si l'on vient de `page`, sinon suit le lien. */
export function smartBack(link, page) {
  const from = previousRoute;
  link.addEventListener("click", (event) => {
    if (from?.route?.page === page && history.length > 1 && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
      event.preventDefault();
      history.back();
    }
  });
  return link;
}

// ------------------------------------------------------------------ exécution par lots
/** Exécute `tasks` (fonctions async) avec au plus `limit` appels simultanés ; renvoie { ok, failed, errors }. */
export async function runPool(tasks, limit = 6) {
  let index = 0, ok = 0, failed = 0;
  const errors = [];
  async function worker() {
    while (index < tasks.length) {
      const task = tasks[index++];
      try { await task(); ok += 1; } catch (error) { failed += 1; errors.push(error); }
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, tasks.length) }, worker));
  return { ok, failed, errors };
}

/** Découpe un tableau en tranches de `size`. */
export const chunks = (list, size) => Array.from({ length: Math.ceil(list.length / size) }, (_, i) => list.slice(i * size, (i + 1) * size));

// ------------------------------------------------------------------ données dérivées
let extrasCache = null;
let extrasData = null;
store.subscribe(() => { extrasCache = null; });
store.subscribe(() => { extrasCache = null; }, "todos");

/** Éditions « de la collection » d'une série : suivies ou avec au moins un tome possédé. */
export const collectionEditions = (s) => (s?.editions || []).filter((e) => e.following === "suivie" || (e.owned || 0) > 0);

/**
 * Données calculées par série (index des tomes) : prêtés, commandés, à lire, clé de tri.
 * Recalculé seulement quand le store change.
 */
export function seriesExtras() {
  if (extrasCache && extrasData === store.data()) return extrasCache;
  const map = new Map();
  for (const s of store.seriesList()) {
    let loaned = 0, ordered = 0;
    for (const e of s.editions) {
      for (const v of store.volumesOf(e.id)) {
        if (v.loaned_to) loaned += 1;
        if (v.state !== "possede") {
          const st = store.volumeState(v).state;
          if (st === "commande" || st === "precommande") ordered += 1;
        }
      }
    }
    map.set(s.id, { loaned, ordered, key: s.title.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase() });
  }
  extrasCache = map;
  extrasData = store.data();
  return map;
}

// ------------------------------------------------------------------ listes (favoris, collections, filtres sauvegardés)
let listsState = null;
let listsLoading = null;
const listListeners = new Set();
export const onListsChange = (fn) => { listListeners.add(fn); return () => listListeners.delete(fn); };
const emitLists = () => listListeners.forEach((fn) => { try { fn(listsState); } catch (error) { console.error(error); } });

function seriesIdOf(ref) {
  if (ref.ref_kind === "series") return ref.ref_id;
  if (ref.ref_kind === "edition") return store.edition(ref.ref_id)?.series_id || null;
  if (ref.ref_kind === "volume") return store.seriesOfVolume(store.volume(ref.ref_id))?.id || null;
  return null;
}

/**
 * Listes de l'utilisateur : { filters[], favorites (liste « favoris » ou null), collections[],
 * members: Map(listId → Set(seriesId)), volumes: Map(listId → Set(volumeId)) }.
 */
export function loadLists({ force = false } = {}) {
  if (listsState && !force) return Promise.resolve(listsState);
  if (listsLoading) return listsLoading;
  listsLoading = (async () => {
    const all = await get("/api/lists");
    const withItems = all.filter((l) => l.kind !== "filtre");
    const details = await Promise.all(withItems.map((l) => get(`/api/lists/${l.id}`).catch(() => ({ ...l, items: [] }))));
    const members = new Map();
    const volumes = new Map();
    for (const l of details) {
      const set = new Set();
      const vols = new Set();
      for (const item of l.items || []) {
        const sid = seriesIdOf(item);
        if (sid) set.add(sid);
        if (item.ref_kind === "volume") vols.add(item.ref_id);
      }
      members.set(l.id, set);
      volumes.set(l.id, vols);
    }
    listsState = {
      filters: all.filter((l) => l.kind === "filtre"),
      favorites: details.find((l) => l.kind === "favoris") || null,
      collections: details.filter((l) => l.kind === "collection"),
      members, volumes,
    };
    return listsState;
  })().finally(() => { listsLoading = null; });
  return listsLoading;
}
export const listsNow = () => listsState;

/** Liste « Favoris » (créée à la demande). */
export async function favoritesList() {
  const lists = await loadLists();
  if (lists.favorites) return lists.favorites;
  const created = await send("/api/lists", "POST", { kind: "favoris", name: "Favoris" });
  await loadLists({ force: true });
  emitLists();
  return created;
}

/** Série favorite ? (lecture synchrone du cache des listes). */
export function isFavorite(seriesId) {
  const lists = listsState;
  return Boolean(lists?.favorites && lists.members.get(lists.favorites.id)?.has(seriesId));
}

/** Ajoute ou retire une série des favoris (liste + note personnelle de la série). */
export async function setFavorite(seriesId, on) {
  const fav = await favoritesList();
  if (on) await send(`/api/lists/${fav.id}/items`, "POST", { items: [{ ref_kind: "series", ref_id: seriesId }] });
  else await send(`/api/lists/${fav.id}/items?ref_kind=series&ref_id=${encodeURIComponent(seriesId)}`, "DELETE");
  await send(`/api/series/${encodeURIComponent(seriesId)}/personal`, "PUT", { favorite: on }).catch(() => {});
  const set = listsState?.members.get(fav.id);
  if (set) { if (on) set.add(seriesId); else set.delete(seriesId); }
  emitLists();
}

/** Ajoute des éléments à une liste (découpés par 5 000). */
export async function addToList(listId, items) {
  let added = 0;
  for (const part of chunks(items, 5000)) added += (await send(`/api/lists/${listId}/items`, "POST", { items: part })).added || 0;
  await loadLists({ force: true });
  emitLists();
  return added;
}

/** Crée une liste ; renvoie la liste créée. */
export async function createList(kind, name, payload) {
  const created = await send("/api/lists", "POST", { kind, name, ...(payload !== undefined ? { payload } : {}) });
  await loadLists({ force: true });
  emitLists();
  return created;
}

export async function deleteList(id) {
  await send(`/api/lists/${id}`, "DELETE");
  await loadLists({ force: true });
  emitLists();
}

// ------------------------------------------------------------------ actions sur des tomes
/** Lignes de liste d'achats pour des tomes (ignore possédés et déjà présents). */
export function todoItems(volumes) {
  return volumes.filter((v) => v.state !== "possede" && !v.in_todo && !store.todoFor(v.id))
    .map((v) => ({ kind: "volume", ref_id: v.id, label: `${v.series} t.${v.number ?? "?"}${v.edition && v.edition !== "Édition simple" ? ` (${v.edition})` : ""}`, price: v.price_new ?? null }));
}

/** Ajoute des tomes à la liste d'achats (lots de 5 000) puis recharge la liste. */
export async function addTodos(volumes) {
  const items = todoItems(volumes);
  let added = 0;
  for (const part of chunks(items, 5000)) added += (await send("/api/todos/bulk", "POST", { items: part })).added || 0;
  await store.reloadTodos();
  return { added, skipped: volumes.length - items.length };
}
