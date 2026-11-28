/* Thème clair / sombre / automatique. Chargé dans <head> (avant la feuille de style) pour
   éviter un flash de la mauvaise couleur. Choix mémorisé sur cet appareil. */
"use strict";
(() => {
  const KEY = "manga-theme";
  const LABEL = { auto: "Thème : automatique (système)", light: "Thème : clair", dark: "Thème : sombre" };
  const ICON = {
    auto: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor"/></svg>',
    light: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>',
    dark: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/></svg>',
  };
  const get = () => { try { return localStorage.getItem(KEY) || "auto"; } catch { return "auto"; } };
  const apply = (mode) => {
    if (mode === "light" || mode === "dark") document.documentElement.dataset.theme = mode;
    else delete document.documentElement.dataset.theme;
    const button = document.getElementById("theme-btn");
    if (button) { button.innerHTML = ICON[mode]; button.title = LABEL[mode]; button.setAttribute("aria-label", LABEL[mode]); }
  };
  const set = (mode) => {
    try { if (mode === "auto") localStorage.removeItem(KEY); else localStorage.setItem(KEY, mode); } catch { /* indisponible */ }
    apply(mode);
  };
  window.Theme = { get, set, LABEL };
  // Une erreur de script ne doit jamais passer inaperçue : bandeau visible avec le détail
  // (fichier, ligne) à transmettre, au lieu d'un écran incomplet sans explication.
  window.addEventListener("error", (event) => {
    if (!event.message) return;
    const show = () => {
      let bar = document.getElementById("script-error");
      if (!bar) {
        bar = document.createElement("div");
        bar.id = "script-error";
        bar.className = "script-error";
        bar.setAttribute("role", "alert");
        document.body.prepend(bar);
      }
      const where = (event.filename || "").split("/").pop().split("?")[0];
      bar.textContent = `Erreur d'affichage : ${event.message}${where ? ` (${where}:${event.lineno})` : ""} — version ${document.querySelector('meta[name="app-version"]')?.content || "?"}`;
    };
    if (document.body) show(); else document.addEventListener("DOMContentLoaded", show);
  });
  apply(get());
  document.addEventListener("DOMContentLoaded", () => {
    apply(get());
    const button = document.getElementById("theme-btn");
    if (button) button.addEventListener("click", () => set({ auto: "light", light: "dark", dark: "auto" }[get()]));
  });
})();
