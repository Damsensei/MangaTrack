/* État de vue conservé par route : filtres, recherche, mode d'affichage, densité, onglet…
   et position de défilement restaurée au retour (Retour navigateur, retour depuis une fiche).
   Mémoire + sessionStorage (survit à un rechargement de l'onglet, pas d'un appareil à l'autre ;
   les préférences durables passeront par /api/preferences côté backend). */

const PREFIX = "mt4:view:";
const SCROLL_KEY = "mt4:scroll";
const memory = new Map();
let scrolls = {};
try { scrolls = JSON.parse(sessionStorage.getItem(SCROLL_KEY) || "{}"); } catch { scrolls = {}; }

function read(key) {
  if (memory.has(key)) return memory.get(key);
  let value = null;
  try { value = JSON.parse(sessionStorage.getItem(PREFIX + key) || "null"); } catch { value = null; }
  if (value) memory.set(key, value);
  return value;
}

/**
 * État d'une vue (clé libre, ex. "collection"). Les valeurs par défaut complètent ce qui manque.
 *   const view = getView("collection", { q: "", mode: "grille", density: "m", filters: {} });
 */
export function getView(key, defaults = {}) {
  return { ...structuredClone(defaults), ...(read(key) || {}) };
}

/** Met à jour (fusion superficielle) et mémorise l'état d'une vue ; renvoie le nouvel état. */
export function setView(key, patch) {
  const next = { ...(read(key) || {}), ...patch };
  memory.set(key, next);
  try { sessionStorage.setItem(PREFIX + key, JSON.stringify(next)); } catch { /* quota, navigation privée */ }
  return next;
}

/** Oublie l'état d'une vue (bouton « Réinitialiser les filtres »). */
export function resetView(key) {
  memory.delete(key);
  try { sessionStorage.removeItem(PREFIX + key); } catch { /* indisponible */ }
}

// ------------------------------------------------------------------ défilement
function persistScrolls() {
  try { sessionStorage.setItem(SCROLL_KEY, JSON.stringify(scrolls)); } catch { /* indisponible */ }
}

/** Mémorise la position de défilement de la route `key` (appelé par le routeur avant de quitter). */
export function saveScroll(key, y = window.scrollY) {
  scrolls[key] = Math.round(y);
  persistScrolls();
}

/** Position mémorisée (0 si aucune) : utile à une page qui charge par tranches pour en afficher assez. */
export const savedScroll = (key) => scrolls[key] || 0;

let restoreToken = 0;
/**
 * Restaure la position mémorisée. La page peut s'afficher en plusieurs temps : on réessaie
 * jusqu'à ce que la hauteur le permette (au plus ~1,5 s), sans jamais lutter contre un
 * défilement de l'utilisateur.
 */
export function restoreScroll(key) {
  const target = scrolls[key] || 0;
  const token = ++restoreToken;
  if (!target) { window.scrollTo(0, 0); return; }
  const started = performance.now();
  let userMoved = false;
  const stop = () => { userMoved = true; };
  window.addEventListener("wheel", stop, { once: true, passive: true });
  window.addEventListener("touchstart", stop, { once: true, passive: true });
  window.addEventListener("keydown", stop, { once: true });
  const attempt = () => {
    if (token !== restoreToken || userMoved) return;
    const max = document.documentElement.scrollHeight - window.innerHeight;
    window.scrollTo(0, Math.min(target, Math.max(0, max)));
    if (max < target && performance.now() - started < 1500) requestAnimationFrame(attempt);
  };
  attempt();
}

/** Abandonne une restauration en cours (navigation vers une nouvelle page). */
export function cancelRestore() { restoreToken += 1; }
