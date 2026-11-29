/* Hors ligne (PWA) — reprise de app/static/offline.js pour le front 4.0, sans variables globales.
   - Service worker (/sw.js) : coquille applicative, jamais de réponse /api/* en cache.
   - Instantané de /api/data et /api/todos dans IndexedDB, une base par compte.
   - Écritures simples mises en file hors ligne, rejouées dans l'ordre au retour ; un refus du
     serveur devient un conflit visible, jamais une perte silencieuse.
   - Déconnexion : bases, file, cache et service worker purgés (purge()). */

import { ApiError, request, setNetworkHandler, setOnlineListener } from "./api.js";

const USER_KEY = "manga-offline-user";
const QUEUEABLE = [
  ["PUT", /^\/api\/volumes\/[^/]+\/owned$/], ["PUT", /^\/api\/editions\/[^/]+\/(reading|follow)$/],
  ["POST", /^\/api\/volumes\/[^/]+\/(read|read-until)$/],
  ["POST", /^\/api\/todos$/], ["PATCH", /^\/api\/todos\/\d+$/],
];
const ctx = { db: null, user: null, offline: false, replaying: false, notify: () => {}, reconnect: new Set() };

function openDb(name) {
  return new Promise((resolve, reject) => {
    const open = indexedDB.open(name, 1);
    open.onupgradeneeded = () => {
      open.result.createObjectStore("kv");
      open.result.createObjectStore("queue", { keyPath: "id", autoIncrement: true });
      open.result.createObjectStore("conflicts", { keyPath: "id", autoIncrement: true });
    };
    open.onsuccess = () => resolve(open.result);
    open.onerror = () => reject(open.error);
  });
}
function tx(store, mode, fn) {
  return new Promise((resolve, reject) => {
    const t = ctx.db.transaction(store, mode);
    const result = fn(t.objectStore(store));
    t.oncomplete = () => resolve(result && "result" in result ? result.result : undefined);
    t.onerror = () => reject(t.error);
  });
}
const all = (store) => (ctx.db ? tx(store, "readonly", (s) => s.getAll()) : Promise.resolve([]));

async function ensureDb() {
  if (ctx.db) return;
  let user = null;
  try { user = localStorage.getItem(USER_KEY); } catch { /* stockage indisponible */ }
  if (user) await setUser(user);
}

/** Ouvre la base du compte connecté (appelé dès que /api/status est connu). */
export async function setUser(user) {
  if (!("indexedDB" in window)) return;
  if (ctx.db && ctx.user === user) return;
  ctx.db?.close();
  ctx.user = user;
  ctx.db = await openDb(`manga-offline-${user || "compte"}`);
  try { localStorage.setItem(USER_KEY, user || "compte"); } catch { /* indisponible */ }
}

export async function saveSnapshot({ data, todos }) {
  try {
    await ensureDb();
    if (!ctx.db || !data) return;
    await tx("kv", "readwrite", (s) => s.put({ at: Date.now(), data, todos }, "snapshot"));
  } catch { /* quota, navigation privée : l'instantané est un confort */ }
}

export async function loadSnapshot() {
  await ensureDb();
  if (!ctx.db) return null;
  const snap = await tx("kv", "readonly", (s) => s.get("snapshot"));
  if (snap) { ctx.offline = true; banner(); }
  return snap || null;
}

export const isOffline = () => ctx.offline;
export function onReconnect(fn) { ctx.reconnect.add(fn); return () => ctx.reconnect.delete(fn); }

// ------------------------------------------------------------------ file d'attente
async function handleNetworkError({ path, method, body }) {
  ctx.offline = true;
  const queueable = QUEUEABLE.some(([m, re]) => m === method && re.test(path));
  if (method === "GET" || !queueable || !ctx.db || (body !== undefined && body !== null && typeof body !== "object")) {
    banner();
    throw new ApiError(method === "GET" ? "Serveur injoignable." : "Serveur injoignable : cette action nécessite le serveur.", { network: true });
  }
  await tx("queue", "readwrite", (s) => s.add({ path, method, body: body ?? null, at: Date.now() }));
  banner();
  ctx.notify("Hors ligne : modification enregistrée, elle sera envoyée au retour du serveur.");
  return new Response(JSON.stringify({ status: "en_attente", queued: true }), { status: 202, headers: { "Content-Type": "application/json" } });
}

export async function replay() {
  if (ctx.replaying || !ctx.db) return;
  ctx.replaying = true;
  let sent = 0;
  try {
    for (const item of await all("queue")) {
      try {
        await request(item.path, { method: item.method, body: item.body ?? undefined, noQueue: true });
        sent += 1;
      } catch (error) {
        if (error?.network) { ctx.offline = true; break; } // toujours hors ligne : on garde la file
        await tx("conflicts", "readwrite", (s) => s.add({ ...item, id: undefined, error: error.message, at: Date.now() }));
      }
      await tx("queue", "readwrite", (s) => s.delete(item.id));
    }
  } finally {
    ctx.replaying = false;
  }
  if (sent) ctx.notify(`${sent} modification(s) hors ligne envoyée(s).`);
  banner();
}

function backOnline() {
  if (!ctx.offline) return;
  ctx.offline = false;
  replay().finally(() => { ctx.reconnect.forEach((fn) => fn()); retryFailedView(); });
}

/** Retour du réseau : un écran resté en erreur (module de page introuvable hors ligne,
    collection non chargée…) est relancé par son propre bouton « Réessayer », sans action. */
function retryFailedView() {
  if (navigator.onLine === false) return;
  const retry = document.querySelector("#view .error-state button");
  if (retry) retry.click();
}

function onBrowserOnline() {
  if (ctx.offline) { backOnline(); return; }
  replay().finally(retryFailedView);
}

// ------------------------------------------------------------------ bandeau
async function banner() {
  const view = document.getElementById("view");
  if (!view) return;
  let el = document.getElementById("offline-banner");
  if (!el) {
    el = document.createElement("div");
    el.id = "offline-banner";
    el.setAttribute("role", "status");
    el.hidden = true;
    view.before(el);
  }
  const queue = await all("queue");
  const conflicts = await all("conflicts");
  el.hidden = !ctx.offline && !queue.length && !conflicts.length;
  if (el.hidden) return;
  el.className = `offline-banner${conflicts.length ? " conflict" : ""}`;
  el.replaceChildren();
  const text = document.createElement("span");
  text.textContent = [
    ctx.offline ? "Hors ligne : vous consultez la dernière copie enregistrée sur cet appareil." : "Serveur joignable.",
    queue.length ? `${queue.length} modification(s) en attente d'envoi.` : "",
    conflicts.length ? `${conflicts.length} modification(s) refusée(s) par le serveur.` : "",
  ].filter(Boolean).join(" ");
  el.append(text);
  const addButton = (label, fn) => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "btn btn--small"; b.textContent = label;
    b.addEventListener("click", fn);
    el.append(b);
  };
  if (!ctx.offline && queue.length) addButton("Envoyer maintenant", () => replay());
  if (conflicts.length) {
    addButton("Voir le détail", () => {
      const lines = conflicts.map((c) => `• ${c.method} ${c.path} — ${c.error}`).join("\n");
      // Liste en texte brut, assez rare pour ne pas mériter un écran dédié.
      if (confirm(`Modifications refusées (rien n'a été écrasé) :\n\n${lines}\n\nEffacer cette liste ?`)) {
        tx("conflicts", "readwrite", (s) => s.clear()).then(banner);
      }
    });
  }
}

// ------------------------------------------------------------------ déconnexion
export async function purge() {
  ctx.db?.close();
  ctx.db = null;
  let user = null;
  try { user = localStorage.getItem(USER_KEY); localStorage.removeItem(USER_KEY); } catch { /* indisponible */ }
  const names = new Set([`manga-offline-${user || "compte"}`]);
  if (indexedDB.databases) (await indexedDB.databases()).forEach((d) => d.name?.startsWith("manga-offline-") && names.add(d.name));
  await Promise.all([...names].map((name) => new Promise((resolve) => {
    const r = indexedDB.deleteDatabase(name); r.onsuccess = r.onerror = r.onblocked = () => resolve();
  })));
  if (window.caches) await Promise.all((await caches.keys()).map((k) => caches.delete(k)));
  const registrations = navigator.serviceWorker ? await navigator.serviceWorker.getRegistrations() : [];
  await Promise.all(registrations.map((r) => r.unregister()));
}

/** Déconnexion complète : purge locale puis fin de session serveur. */
export async function logout() {
  await purge().catch(() => {});
  await request("/api/logout", { method: "POST", body: {} }).catch(() => {});
  location.href = "/login";
}

// ------------------------------------------------------------------ installation (PWA)
let installPrompt = null;
window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); installPrompt = e; });
window.addEventListener("appinstalled", () => { installPrompt = null; });
/** Invite d'installation du navigateur si disponible (Chrome/Edge/Android), sinon null. */
export const getInstallPrompt = () => installPrompt;
export const isInstalled = () => window.matchMedia?.("(display-mode: standalone)").matches || navigator.standalone === true;

/** Démarrage : service worker, gestionnaire réseau, rejeu au retour. `notify` = toast. */
export function init({ notify } = {}) {
  if (notify) ctx.notify = notify;
  setNetworkHandler(handleNetworkError);
  setOnlineListener(backOnline);
  window.addEventListener("online", onBrowserOnline);
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
  ensureDb().then(banner).catch(() => {});
}
