/* Consultation hors serveur et modifications en file d'attente (PWA).
   - Instantané de /api/data et /api/todos dans IndexedDB, base propre à chaque compte.
   - Serveur injoignable : l'application s'ouvre sur l'instantané (bandeau « hors ligne »).
   - Modifications simples (posséder un tome, liste d'achats, lecture, suivi) mises en file,
     rejouées dans l'ordre au retour du serveur ; un refus du serveur devient un conflit
     visible, jamais une perte silencieuse.
   - Déconnexion : bases, file, cache et service worker purgés.
   Chargé après app.js et v3.js. */
"use strict";

const Offline = { db: null, user: null, offline: false, snapshotAt: null, replaying: false };
const USER_KEY = "manga-offline-user";
const QUEUEABLE = [
  ["PUT", /^\/api\/volumes\/[^/]+\/owned$/], ["PUT", /^\/api\/editions\/[^/]+\/(reading|follow)$/],
  ["POST", /^\/api\/todos$/], ["PATCH", /^\/api\/todos\/\d+$/],
];

function idb(name) {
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
    const t = Offline.db.transaction(store, mode);
    const result = fn(t.objectStore(store));
    t.oncomplete = () => resolve(result && "result" in result ? result.result : undefined);
    t.onerror = () => reject(t.error);
  });
}
const kvGet = (key) => tx("kv", "readonly", (s) => s.get(key));
const kvSet = (key, value) => tx("kv", "readwrite", (s) => s.put(value, key));
const all = (store) => tx(store, "readonly", (s) => s.getAll());

async function offlineOpen(user) {
  const name = `manga-offline-${user || "compte"}`;
  if (Offline.db && Offline.user === user) return;
  Offline.db?.close();
  Offline.user = user;
  Offline.db = await idb(name);
  try { localStorage.setItem(USER_KEY, user || "compte"); } catch { /* stockage indisponible */ }
}

const isNetworkError = (error) => error instanceof TypeError; // fetch rejeté : serveur injoignable

// ---------------------------------------------------------------- bandeau
async function offlineBanner() {
  // Élément créé avant toute attente : des appels concurrents partagent le même bandeau.
  let el = $("#offline-banner");
  if (!el) {
    el = document.createElement("div");
    el.id = "offline-banner";
    el.setAttribute("role", "status");
    el.hidden = true;
    $("#view").before(el);
  }
  const queue = Offline.db ? await all("queue") : [];
  const conflicts = Offline.db ? await all("conflicts") : [];
  el.hidden = !Offline.offline && !queue.length && !conflicts.length;
  if (el.hidden) return;
  el.className = `offline-banner ${Offline.offline ? "off" : conflicts.length ? "conflict" : "pending"}`;
  el.innerHTML = `${Offline.offline ? `Hors ligne — données du ${esc(new Date(Offline.snapshotAt || Date.now()).toLocaleString("fr-FR"))}.` : "Serveur joignable."}
    ${queue.length ? ` ${queue.length} modification(s) en attente d'envoi.` : ""}
    ${conflicts.length ? ` <button class="btn small" type="button" data-conflicts>${conflicts.length} conflit(s) à vérifier</button>` : ""}
    ${!Offline.offline && queue.length ? ' <button class="btn small" type="button" data-replay>Envoyer maintenant</button>' : ""}`;
  $("[data-replay]", el)?.addEventListener("click", () => offlineReplay());
  $("[data-conflicts]", el)?.addEventListener("click", () => showConflicts());
}

async function showConflicts() {
  const conflicts = await all("conflicts");
  openDialog(`<div class="dialog-head"><div><h2>Modifications refusées par le serveur</h2>
      <p class="muted">Faites hors ligne, elles n'ont pas pu être appliquées (élément supprimé, déjà modifié…). Rien n'a été écrasé.</p></div>
      <button class="btn ghost small close" data-close aria-label="Fermer">✕</button></div>
    <ul class="plain">${conflicts.map((c) => `<li><strong>${esc(c.method)} ${esc(c.path)}</strong> — ${esc(c.error)}<br><span class="muted">${esc(new Date(c.at).toLocaleString("fr-FR"))} · ${esc(JSON.stringify(c.body ?? {}))}</span></li>`).join("")}</ul>
    <div class="toolbar"><button class="btn" data-clear-conflicts>J'ai vérifié, effacer la liste</button></div>`);
  $("[data-clear-conflicts]").addEventListener("click", async () => {
    await tx("conflicts", "readwrite", (s) => s.clear()); closeDialog(); offlineBanner();
  });
}

// ---------------------------------------------------------------- appels API
const _apiOnline = api;
api = async function apiOffline(path, options = {}) { // eslint-disable-line no-global-assign
  const method = (options.method || "GET").toUpperCase();
  try {
    const response = await _apiOnline(path, options);
    if (Offline.offline) { Offline.offline = false; offlineReplay(); }
    return response;
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    Offline.offline = true;
    const queueable = QUEUEABLE.some(([m, re]) => m === method && re.test(path));
    if (method === "GET" || !queueable || !Offline.db) {
      offlineBanner();
      throw new Error(method === "GET" ? "Serveur injoignable." : "Serveur injoignable : cette action nécessite le serveur.");
    }
    await tx("queue", "readwrite", (s) => s.add({ path, method, body: options.body ?? null, at: Date.now() }));
    applyLocally(path, method, options.body);
    offlineBanner();
    toast("Hors ligne : modification enregistrée, elle sera envoyée au retour du serveur.");
    return new Response(JSON.stringify({ status: "en_attente", queued: true }), { status: 202, headers: { "Content-Type": "application/json" } });
  }
};

// Reflet immédiat des modifications hors ligne dans l'instantané affiché.
function applyLocally(path, method, body) {
  const owned = path.match(/^\/api\/volumes\/([^/]+)\/owned$/);
  if (owned && S.data?.volumesById?.[decodeURIComponent(owned[1])] && body) {
    const v = S.data.volumesById[decodeURIComponent(owned[1])];
    if (body.owned === true) v.state = "possede";
    if (body.owned === false && v.state === "possede") v.state = "manquant";
  }
  if (method === "POST" && path === "/api/todos" && body) {
    S.todos.push({ id: `attente-${Date.now()}`, created_at: new Date().toISOString(), status: "a_acheter", priority: 2, ...body });
  }
  saveSnapshot();
  render();
}

async function offlineReplay() {
  if (Offline.replaying || !Offline.db) return;
  Offline.replaying = true;
  let sent = 0;
  try {
    for (const item of await all("queue")) {
      try {
        await _apiOnline(item.path, { method: item.method, body: item.body ?? undefined });
        sent += 1;
      } catch (error) {
        if (isNetworkError(error)) { Offline.offline = true; break; } // toujours hors ligne : on garde la file
        await tx("conflicts", "readwrite", (s) => s.add({ ...item, id: undefined, error: error.message, at: Date.now() }));
      }
      await tx("queue", "readwrite", (s) => s.delete(item.id));
    }
  } finally {
    Offline.replaying = false;
  }
  if (sent) { toast(`${sent} modification(s) hors ligne envoyée(s).`); await reload(); await reloadTodos(); render(); }
  offlineBanner();
}

// ---------------------------------------------------------------- instantané
async function saveSnapshot() {
  if (!Offline.db || !S.data) return;
  Offline.snapshotAt = Date.now();
  const raw = { ...S.data };
  delete raw.volumesById; delete raw.editionsById; // index recalculés au chargement
  await kvSet("snapshot", { at: Offline.snapshotAt, data: JSON.parse(JSON.stringify(raw, (k, v) => (k === "_s" ? undefined : v))), todos: S.todos });
}

async function ensureDb() {
  if (Offline.db) return;
  let user = null;
  try { user = localStorage.getItem(USER_KEY); } catch { /* indisponible */ }
  if (user) await offlineOpen(user);
}

const _reloadOnline = reload;
reload = async function reloadOffline() { // eslint-disable-line no-global-assign
  await ensureDb().catch(() => {});
  try {
    await _reloadOnline();
    Offline.offline = false;
    saveSnapshot();
  } catch (error) {
    const snapshot = Offline.db && await kvGet("snapshot");
    if (!snapshot) throw error;
    Offline.offline = true;
    Offline.snapshotAt = snapshot.at;
    S.data = snapshot.data;
    S.todos = snapshot.todos || [];
    indexData(S.data);
    indexTodos();
    render();
  }
  offlineBanner();
};

const _reloadTodosOnline = reloadTodos;
reloadTodos = async function reloadTodosOffline() { // eslint-disable-line no-global-assign
  try { await _reloadTodosOnline(); saveSnapshot(); } catch (error) { if (!Offline.offline) throw error; }
};

const _refreshStatusOnline = refreshStatus;
refreshStatus = async function refreshStatusOffline() { // eslint-disable-line no-global-assign
  try {
    await _refreshStatusOnline();
    const user = S.status?.account?.username;
    if (user) await offlineOpen(user);
  } catch (error) { if (!isNetworkError(error) && !Offline.offline) throw error; }
};

// ---------------------------------------------------------------- déconnexion : purge
async function offlinePurge() {
  Offline.db?.close();
  Offline.db = null;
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

document.addEventListener("click", (e) => {
  if (!e.target.closest("[data-logout]")) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  guarded(e.target, async () => {
    await offlinePurge();
    await _apiOnline("/api/logout", { method: "POST", body: {} }).catch(() => {});
    location.href = "/login";
  });
}, true);

window.addEventListener("online", () => offlineReplay());

// ---------------------------------------------------------------- démarrage
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
