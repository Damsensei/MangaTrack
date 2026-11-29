/* Service worker : coquille applicative hors serveur (HTML, CSS, JS, icône).
   Jamais de réponse /api/* en cache : les données privées vivent dans IndexedDB, par compte,
   et sont purgées à la déconnexion. Stratégie « réseau d'abord » : la version en ligne
   prime toujours, le cache ne sert qu'en cas d'échec réseau.
   Pré-cache à l'installation : la page et TOUS les modules et feuilles v4 (liste injectée par
   la route /sw.js), pour qu'une page jamais ouverte en ligne s'affiche quand même hors ligne.
   Le nom du cache suit la version des fichiers : un déploiement réinstalle et purge l'ancien. */
"use strict";
const VERSION = "__ASSET_VERSION__";
const CACHE = `shell-v4-${VERSION}`;
const PRECACHE = /*__PRECACHE__*/[];

// Seules les vraies pages de l'application connectée (pas une redirection vers /login).
const cacheable = (response) => response && response.ok && !response.redirected && response.type === "basic";

self.addEventListener("install", (event) => {
  self.skipWaiting();
  // Chaque fichier indépendamment : un échec (session expirée, fichier retiré) n'empêche pas le reste.
  event.waitUntil(caches.open(CACHE).then((cache) => Promise.allSettled(PRECACHE.map(async (path) => {
    const response = await fetch(path, { credentials: "same-origin", cache: "no-cache" });
    if (cacheable(response)) await cache.put(path, response);
  }))));
});
self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("message", (event) => {
  if (event.data === "purge") event.waitUntil(caches.delete(CACHE));
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  const shell = url.pathname === "/" || url.pathname.startsWith("/assets/");
  if (!shell) return; // API, calendrier, liste cadeaux, connexion : toujours le réseau
  const key = url.pathname === "/" ? "/" : request;
  event.respondWith((async () => {
    try {
      const response = await fetch(request);
      if (cacheable(response)) {
        const cache = await caches.open(CACHE);
        await cache.put(key, response.clone());
      }
      return response;
    } catch (error) {
      // Adresse exacte d'abord, puis sans « ?v=… » : les modules pré-cachés sont sans paramètre.
      const cached = (await caches.match(key)) || (await caches.match(url.pathname, { ignoreSearch: true }));
      if (cached) return cached;
      throw error;
    }
  })());
});
