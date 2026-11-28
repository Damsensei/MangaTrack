/* Service worker : coquille applicative hors serveur (HTML, CSS, JS, icône).
   Jamais de réponse /api/* en cache : les données privées vivent dans IndexedDB, par compte,
   et sont purgées à la déconnexion. Stratégie « réseau d'abord » : la version en ligne
   prime toujours, le cache ne sert qu'en cas d'échec réseau. */
"use strict";
const CACHE = "shell-v3";

self.addEventListener("install", () => self.skipWaiting());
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
  event.respondWith((async () => {
    try {
      const response = await fetch(request);
      // Seules les vraies pages de l'application connectée (pas une redirection vers /login).
      if (response.ok && !response.redirected && response.type === "basic") {
        const cache = await caches.open(CACHE);
        await cache.put(url.pathname === "/" ? "/" : request, response.clone());
      }
      return response;
    } catch (error) {
      const cached = await caches.match(url.pathname === "/" ? "/" : request);
      if (cached) return cached;
      throw error;
    }
  })());
});
