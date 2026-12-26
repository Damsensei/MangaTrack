/* Informations techniques jointes aux rapports de bug (Paramètres › Signaler un problème).
   Les dernières erreurs JavaScript de l'onglet sont gardées en sessionStorage (10 au plus, texte
   court) ; rien n'est envoyé tant que l'utilisateur n'enregistre pas un rapport. */

const KEY = "mt4:erreurs-js";
const MAX = 10;

function remember(text) {
  try {
    const list = JSON.parse(sessionStorage.getItem(KEY) || "[]");
    list.push(`${new Date().toISOString().slice(0, 19)} ${String(text).slice(0, 300)}`);
    sessionStorage.setItem(KEY, JSON.stringify(list.slice(-MAX)));
  } catch { /* stockage indisponible */ }
}

/** À appeler une fois au démarrage. */
export function watchErrors() {
  window.addEventListener("error", (e) => {
    if (e.message) remember(`${e.message}${e.filename ? ` (${e.filename.split("/").pop()}:${e.lineno})` : ""}`);
  });
  window.addEventListener("unhandledrejection", (e) => remember(`Promesse rejetée : ${e.reason?.message || e.reason}`));
}

export function recentErrors() {
  try { return JSON.parse(sessionStorage.getItem(KEY) || "[]"); } catch { return []; }
}

/** Contexte du navigateur : appareil, écran, mode d'affichage, page, erreurs récentes. */
export function clientContext() {
  return {
    user_agent: navigator.userAgent,
    viewport: `${window.innerWidth}×${window.innerHeight} (×${window.devicePixelRatio || 1})`,
    mode: document.documentElement.classList.contains("is-desktop") ? "ordinateur" : window.innerWidth >= 768 ? "tablette" : "téléphone",
    page: location.hash.split("?")[0] || "#/",
    language: navigator.language,
    standalone: String(window.matchMedia?.("(display-mode: standalone)").matches || navigator.standalone === true),
    online: String(navigator.onLine),
    errors: recentErrors(),
  };
}
