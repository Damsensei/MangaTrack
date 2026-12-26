/* Routeur par fragment (#/…). Chaque page est un module app/static/v4/pages/<nom>.js qui exporte
   render(root, params, ctx) — et facultativement update(params, ctx) pour un changement de
   paramètres sans réaffichage complet (ex. ouvrir le panneau d'un tome dans la page série).
   render peut renvoyer une fonction de nettoyage, appelée en quittant la page.

   Défilement : Retour/Suivant du navigateur → position restaurée ; clic sur un lien → haut de page. */

import { cancelRestore, restoreScroll, saveScroll } from "./state.js";

/** Table des routes : motif → page + section de navigation (barre/rail) + titre par défaut. */
export const ROUTES = [
  { pattern: /^\/$/, page: "accueil", nav: "accueil", title: "Accueil" },
  { pattern: /^\/collection(?:\/([\w-]+))?$/, page: "collection", nav: "collection", title: "Collection", keys: ["tab"] },
  { pattern: /^\/serie\/([^/]+)\/tome\/([^/]+)$/, page: "serie", nav: "collection", title: "Série", keys: ["id", "volumeId"] },
  { pattern: /^\/serie\/([^/]+)(?:\/([\w-]+))?$/, page: "serie", nav: "collection", title: "Série", keys: ["id", "tab"] },
  { pattern: /^\/decouverte\/(\d+)$/, page: "decouverte", nav: "collection", title: "Découverte", keys: ["id"] },
  { pattern: /^\/achats(?:\/([\w-]+))?$/, page: "achats", nav: "achats", title: "Achats", keys: ["tab"] },
  { pattern: /^\/stats(?:\/([\w-]+))?$/, page: "stats", nav: "stats", title: "Statistiques", keys: ["section"] },
  { pattern: /^\/parametres(?:\/([\w-]+))?$/, page: "parametres", nav: "parametres", title: "Paramètres", keys: ["section"] },
  { pattern: /^\/magasin$/, page: "magasin", nav: "ajout", title: "Mode magasin" },
  { pattern: /^\/ajout$/, page: "ajout", nav: "ajout", title: "Ajouter" },
  { pattern: /^\/capture$/, page: "capture", nav: "ajout", title: "Confirmer un prix" },
];

/** Anciennes ancres (3.x) → nouvelles routes. */
export const LEGACY = {
  accueil: "/", collection: "/collection", lecture: "/collection?vue=lecture", stats: "/stats",
  statistiques: "/stats", suggestions: "/collection/idees", decouvrir: "/collection/idees",
  manquants: "/achats/a-completer", sorties: "/achats/calendrier", todo: "/achats", liste: "/achats",
  budget: "/achats/budget", boutiques: "/magasin", magasin: "/magasin", reglages: "/parametres",
};

const routerState = { current: null, cleanup: null, module: null, fresh: false, token: 0, root: null, listeners: new Set() };

/** Analyse un fragment (« #/serie/12?ed=3 ») → { path, query, route, params } ou null. */
export function resolve(hash = location.hash) {
  const raw = hash.replace(/^#/, "") || "/";
  const separator = raw.indexOf("?");
  const path = separator < 0 ? raw : raw.slice(0, separator);
  const search = separator < 0 ? "" : raw.slice(separator + 1);
  const query = Object.fromEntries(new URLSearchParams(search));
  for (const route of ROUTES) {
    const m = path.match(route.pattern);
    if (!m) continue;
    const params = { query };
    try {
      (route.keys || []).forEach((k, i) => { if (m[i + 1] !== undefined) params[k] = decodeURIComponent(m[i + 1]); });
    } catch { continue; }
    return { path, search, query, route, params, key: raw };
  }
  return { path, search, query, route: null, params: { query }, key: raw };
}

/** Construit un fragment : href("/serie", id, "tome", vid) → « #/serie/<id>/tome/<vid> ». */
export function href(...parts) {
  let query = null;
  if (parts.length && typeof parts[parts.length - 1] === "object") query = parts.pop();
  const path = parts.map((p, i) => (i === 0 ? String(p) : encodeURIComponent(p))).join("/").replace(/\/{2,}/g, "/");
  const qs = query ? new URLSearchParams(Object.entries(query).filter(([, v]) => v !== undefined && v !== null && v !== "")).toString() : "";
  return `#${path.startsWith("/") ? path : `/${path}`}${qs ? `?${qs}` : ""}`;
}

/** Navigue. `replace` = sans nouvelle entrée d'historique ; `fresh:false` = restaurer le défilement. */
export function navigate(target, { replace = false, fresh = true } = {}) {
  const hashValue = target.startsWith("#") ? target : `#${target}`;
  routerState.fresh = fresh;
  if (replace) {
    history.replaceState(history.state, "", hashValue);
    onChange();
  } else if (location.hash === hashValue) {
    onChange();
  } else {
    location.hash = hashValue;
  }
}

/** Met à jour la requête de la route courante sans recharger la page ni empiler l'historique. */
export function setQuery(patch) {
  const current = resolve();
  const query = { ...current.query, ...patch };
  const qs = new URLSearchParams(Object.entries(query).filter(([, v]) => v !== undefined && v !== null && v !== "")).toString();
  history.replaceState(history.state, "", `#${current.path}${qs ? `?${qs}` : ""}`);
  if (routerState.current) routerState.current = resolve();
}

/** Route courante. */
export const current = () => routerState.current;

/** Être prévenu de chaque changement de route (navigation, titre de l'onglet…). */
export function onRoute(fn) { routerState.listeners.add(fn); return () => routerState.listeners.delete(fn); }

function legacyRedirect() {
  const raw = location.hash.replace(/^#/, "");
  if (!raw || raw.startsWith("/")) return false;
  const target = LEGACY[raw.split("?")[0]] || "/";
  history.replaceState(history.state, "", `#${target}`);
  return true;
}

function setTitle(title) { document.title = title ? `${title} · MangaTrack` : "MangaTrack"; }

async function renderNotFound(root) {
  const { EmptyState } = await import("./ui.js");
  root.replaceChildren(EmptyState({ icon: "search", title: "Page introuvable", text: "Cette adresse ne correspond à aucune page de MangaTrack.", action: { label: "Retour à l'accueil", href: "#/" } }));
}

async function onChange() {
  legacyRedirect();
  const next = resolve();
  const previous = routerState.current;
  const fresh = routerState.fresh;
  routerState.fresh = false;
  if (previous && previous.key === next.key && !fresh) return;
  if (previous) saveScroll(previous.key);
  cancelRestore();
  routerState.current = next;
  const token = ++routerState.token;
  const root = routerState.root;
  routerState.listeners.forEach((fn) => fn(next, previous));

  // Même page, paramètres différents : la page peut se mettre à jour sans tout redessiner.
  if (previous && next.route && previous.route?.page === next.route.page && routerState.module?.update) {
    const handled = await routerState.module.update(next.params, context(next));
    if (handled !== false) return;
  }

  if (typeof routerState.cleanup === "function") { try { routerState.cleanup(); } catch (error) { console.error(error); } }
  routerState.cleanup = null;
  routerState.module = null;
  root.setAttribute("aria-busy", "true");
  setTitle(next.route?.title);
  try {
    if (!next.route) { await renderNotFound(root); return; }
    const module = await import(`../pages/${next.route.page}.js`);
    if (token !== routerState.token) return; // navigation plus récente entre-temps
    routerState.module = module;
    root.replaceChildren();
    root.dataset.page = next.route.page;
    const cleanup = await module.render(root, next.params, context(next));
    if (token !== routerState.token) { if (typeof cleanup === "function") cleanup(); return; }
    routerState.cleanup = cleanup;
  } catch (error) {
    console.error(error);
    if (token !== routerState.token) return;
    const { ErrorState } = await import("./ui.js");
    root.replaceChildren(ErrorState({ message: `Impossible d'afficher cette page : ${error.message}`, onRetry: () => navigate(next.key, { replace: true }) }));
  } finally {
    if (token === routerState.token) {
      root.removeAttribute("aria-busy");
      if (fresh || !previous) {
        window.scrollTo(0, 0);
        if (previous) root.focus({ preventScroll: true });
      } else {
        restoreScroll(next.key);
      }
    }
  }
}

function context(route) {
  return { route, setTitle, navigate, href, setQuery };
}

/** Démarre le routeur dans l'élément `root` (le <main>). */
export function start(root) {
  routerState.root = root;
  if ("scrollRestoration" in history) history.scrollRestoration = "manual";
  // Un clic sur un lien interne = nouvelle destination (haut de page) ; Retour = restauration.
  document.addEventListener("click", (event) => {
    const a = event.target.closest?.("a[href^='#/']");
    if (a && !event.defaultPrevented && event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey && a.hash !== location.hash) routerState.fresh = true;
  });
  window.addEventListener("hashchange", onChange);
  window.addEventListener("pagehide", () => routerState.current && saveScroll(routerState.current.key));
  onChange();
}
