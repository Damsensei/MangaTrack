/* Accueil = assistant à widgets (lot L4, exigence 6 de docs/MISSION-REFONTE.md).
   Chaque widget répond à une question et mène à une action (pages/accueil-widgets.js).
   Personnalisation : réordonner, masquer, réafficher — persistée dans /api/preferences sous
   `home.widgets` = { order: [ids], hidden: [ids] } (repli localStorage, pages/accueil-prefs.js).
   Collection vide : écran de premier lancement guidé. Aucune statistique détaillée ici
   (elles vivent dans #/stats) ; aucun chiffre sans action. */

import * as store from "../core/store.js";
import { get, send } from "../core/api.js";
import { Button, ErrorState, Notice, PageHead, Skeleton, h, icon, toast } from "../core/ui.js";
import { GROUPS, WIDGETS, addDays, today } from "./accueil-widgets.js";
import { num, plural, relative } from "../core/format.js";
import { href } from "../core/router.js";
import { StatTile } from "../charts.js";
import { getPref, setPref } from "./accueil-prefs.js";

const PREF = "home.widgets";
const STYLES = ["/assets/v4/css/pages/stats.css", "/assets/v4/css/pages/accueil.css"]; // stats.css : styles de charts.js

/** Feuille de la page, ajoutée une seule fois (CSP : <link> vers 'self', jamais de style inline). */
function loadStyle(url) {
  if (document.querySelector(`link[data-page-style="${url}"]`)) return Promise.resolve();
  return new Promise((resolve) => {
    const link = h("link", { rel: "stylesheet", href: url, dataset: { pageStyle: url } });
    link.addEventListener("load", resolve, { once: true });
    link.addEventListener("error", resolve, { once: true });
    setTimeout(resolve, 1500);
    document.head.append(link);
  });
}

/** Ordre et masquage normalisés (ids inconnus retirés, nouveaux widgets ajoutés à la fin). */
export function normalizeLayout(raw) {
  const ids = WIDGETS.map((w) => w.id);
  const order = [...new Set((Array.isArray(raw?.order) ? raw.order : []).filter((id) => ids.includes(id)))];
  for (const id of ids) if (!order.includes(id)) order.push(id);
  const hidden = [...new Set((Array.isArray(raw?.hidden) ? raw.hidden : []).filter((id) => ids.includes(id)))];
  return { order, hidden };
}

/** « Bonjour » + dernière synchronisation (les compteurs sont dans la bande de chiffres clés). */
function greeting() {
  const hour = new Date().getHours();
  const sync = store.status()?.sync?.finished_at;
  return [`${hour >= 18 || hour < 5 ? "Bonsoir" : "Bonjour"} !`, sync ? `Collection synchronisée ${relative(sync)}.` : null].filter(Boolean).join(" ");
}

/** Bande de chiffres clés : un coup d'œil sur la collection, chaque chiffre mène à sa liste. */
function KeyFigures() {
  const t = store.data()?.stats?.totals || {};
  const toRead = store.volumes().filter((v) => v.state === "possede" && !v.read).length;
  const tiles = [
    { label: "Séries", value: num(t.series || 0), hint: plural(t.editions || 0, "édition suivie", "éditions suivies"), href: "#/collection" },
    { label: "Tomes possédés", value: num(t.volumes || 0), hint: t.completion != null ? `${t.completion} % des tomes parus` : "", href: href("/collection", { q: "etat:possede" }), color: "owned" },
    { label: "À lire", value: num(toRead), hint: "possédés non lus", href: href("/collection", { q: "lu:non" }) },
    { label: "Manquants", value: num(t.missing || 0), hint: "tomes parus", href: href("/collection", { q: "etat:manquant" }) },
    { label: "À paraître", value: num(t.upcoming || 0), hint: "tomes annoncés", href: "#/achats/calendrier" },
  ];
  return h("section", { class: "home-kpis", "aria-label": "Chiffres clés" }, tiles.map((x) => StatTile(x)));
}

function isEmptyCollection() {
  return !store.editions().some((e) => (e.owned || 0) > 0 || e.following === "suivie");
}

// ------------------------------------------------------------------ premier lancement
function FirstRun() {
  const steps = [
    { n: 1, title: "Ajoutez votre première série", text: "Cherchez un titre, ou créez-le vous-même : seuls le titre et les tomes possédés (ex. 1-5) sont nécessaires.", action: Button({ label: "Ajouter une série", icon: "plus", variant: "primary", href: "#/ajout" }) },
    { n: 2, title: "Ou scannez vos tomes", text: "Le code-barres au dos d'un tome suffit ; en librairie, le mode magasin vous dit si vous l'avez déjà.", action: Button({ label: "Scanner un code-barres", icon: "scan", href: "#/magasin?scan=1" }) },
    { n: 3, title: "Vous avez déjà une liste ?", text: "Importez un fichier CSV, Excel ou une liste d'ISBN.", action: Button({ label: "Importer un fichier", icon: "upload", href: "#/parametres/donnees" }) },
    { n: 4, title: "Facultatif : votre budget du mois", text: "MangaTrack vous dira ce qu'il vous reste à dépenser et quoi acheter en priorité.", action: Button({ label: "Définir mon budget", icon: "euro", href: "#/parametres/prix" }) },
  ];
  return h("section", { class: "first-run", "aria-labelledby": "first-run-title" },
    h("div", { class: "first-run-intro" }, icon("shelf", "empty-art"),
      h("h2", { id: "first-run-title", text: "Bienvenue ! Commençons votre collection" }),
      h("p", { class: "muted", text: "Votre accueil se remplira ensuite tout seul : quoi lire, quoi acheter, ce qui sort et ce qu'il reste dans votre budget." })),
    h("ol", { class: "first-run-steps" }, steps.map((s) => h("li", { class: "card first-run-step" },
      h("span", { class: "first-run-num", "aria-hidden": "true", text: String(s.n) }),
      h("div", { class: "stack-s" }, h("h3", { text: s.title }), h("p", { class: "small muted", text: s.text }), h("div", {}, s.action))))));
}

// ------------------------------------------------------------------ page
export async function render(root, params, ctx) {
  await Promise.all(STYLES.map(loadStyle));
  ctx.setTitle("Accueil");
  const page = h("div", { class: "page home" });
  root.append(page);

  if (isEmptyCollection()) {
    page.append(PageHead({ title: "Accueil", subtitle: "Votre assistant de collection." }), FirstRun());
    const off = store.subscribe(() => { if (!isEmptyCollection()) ctx.navigate("/", { replace: true }); });
    return off;
  }

  // Sources partagées (une requête chacune, réutilisée par tous les widgets).
  const cache = new Map();
  const loaders = {
    budget: () => get("/api/budget/overview"),
    plan: () => send("/api/plan", "POST", { strategy: "equilibre", include_shipping: false, cart: [] }, { noQueue: true }),
    reading: () => get("/api/reading"),
    ledger: () => get(`/api/ledger?from=${addDays(today(), -30)}`),
    favorites: async () => {
      const lists = await get("/api/lists?kind=favoris");
      return Promise.all((lists || []).filter((l) => l.count > 0).slice(0, 5).map((l) => get(`/api/lists/${l.id}`)));
    },
  };
  const src = Object.fromEntries(Object.keys(loaders).map((k) => [k, () => {
    if (!cache.has(k)) cache.set(k, loaders[k]().catch((e) => { cache.delete(k); throw e; }));
    return cache.get(k);
  }]));

  let layout = normalizeLayout(await getPref(PREF, null));
  let editing = false;
  let alive = true;
  const grid = h("div", { class: "home-sections" });
  const hiddenBox = h("section", { class: "home-hidden", "aria-label": "Widgets masqués" });
  const customize = Button({ label: "Personnaliser", icon: "sliders", attrs: { "aria-pressed": "false" } });
  const status = h("p", { class: "sr-only", "aria-live": "polite" });
  customize.addEventListener("click", () => { editing = !editing; drawLayout(); });

  page.append(PageHead({ title: "Accueil", subtitle: greeting(), actions: [customize] }), KeyFigures(), status, grid, hiddenBox);

  const cards = new Map(); // id → { el, body, foot, count }

  async function fill(widget, { quiet = false } = {}) {
    const card = cards.get(widget.id);
    if (!card) return;
    if (!quiet) card.body.replaceChildren(Skeleton({ kind: "lines", count: 3 }));
    try {
      const out = await widget.render(src, { refresh });
      if (!alive) return;
      card.body.replaceChildren(...out.body);
      card.foot.replaceChildren(...(out.actions || []));
      card.count.textContent = out.count ? String(out.count) : "";
      card.count.hidden = !out.count;
    } catch (error) {
      if (!alive) return;
      card.body.replaceChildren(ErrorState({ title: "Widget indisponible", message: error.message, onRetry: () => fill(widget) }));
      card.foot.replaceChildren();
    }
  }

  function Card(widget) {
    const body = h("div", { class: "widget-body" });
    const foot = h("div", { class: "widget-actions" });
    const count = h("span", { class: "widget-count num", hidden: true });
    const tools = h("div", { class: "widget-tools" });
    const titleId = `w-${widget.id}`;
    const el = h("section", { class: `card widget${widget.wide ? " widget--wide" : ""}`, dataset: { widget: widget.id }, "aria-labelledby": titleId },
      h("header", { class: "widget-head" },
        h("span", { class: "widget-ico", "aria-hidden": "true" }, icon(widget.icon)),
        h("div", { class: "widget-heading" }, h("h3", { id: titleId }, widget.title, count), h("p", { class: "widget-question", text: widget.question })),
        tools),
      body, foot);
    cards.set(widget.id, { el, body, foot, count, tools });
    fill(widget);
    return el;
  }

  const groupOf = (id) => WIDGETS.find((w) => w.id === id)?.group;
  function move(id, delta) {
    const visible = layout.order.filter((x) => !layout.hidden.includes(x) && groupOf(x) === groupOf(id));
    const i = visible.indexOf(id);
    const j = i + delta;
    if (i < 0 || j < 0 || j >= visible.length) return;
    const a = layout.order.indexOf(visible[i]);
    const b = layout.order.indexOf(visible[j]);
    [layout.order[a], layout.order[b]] = [layout.order[b], layout.order[a]];
    persist(`${title(id)} déplacé ${delta < 0 ? "vers le haut" : "vers le bas"}.`);
    drawLayout(id, delta < 0 ? "up" : "down");
  }
  function hide(id) {
    layout.hidden = [...layout.hidden, id];
    persist(`${title(id)} masqué.`);
    drawLayout();
  }
  function show(id) {
    layout.hidden = layout.hidden.filter((x) => x !== id);
    persist(`${title(id)} réaffiché.`);
    drawLayout(id);
  }
  const title = (id) => WIDGETS.find((w) => w.id === id)?.title || id;

  let saveTimer = null;
  function persist(message) {
    status.textContent = message;
    clearTimeout(saveTimer);
    saveTimer = setTimeout(async () => {
      const where = await setPref(PREF, layout);
      if (where !== "serveur") toast("Disposition enregistrée sur cet appareil seulement (serveur injoignable).", { tone: "info" });
    }, 300);
  }

  function drawLayout(focusId, focusDir) {
    customize.setAttribute("aria-pressed", String(editing));
    customize.lastChild.textContent = editing ? "Terminer" : "Personnaliser";
    page.classList.toggle("is-editing", editing);
    const visible = layout.order.filter((id) => !layout.hidden.includes(id));
    const nodes = GROUPS.map((group) => {
      const ids = visible.filter((id) => groupOf(id) === group.id);
      if (!ids.length) return null;
      const cardsOf = ids.map((id, i) => {
        const widget = WIDGETS.find((w) => w.id === id);
        const card = cards.get(id)?.el ? cards.get(id) : (Card(widget), cards.get(id));
        card.tools.replaceChildren(...(editing ? [
          Button({ label: `Monter « ${widget.title} »`, icon: "chevron-down", iconOnly: true, variant: "ghost", attrs: { class: "btn btn--ghost btn--icon widget-up", disabled: i === 0, dataset: { dir: "up" } }, onClick: () => move(id, -1) }),
          Button({ label: `Descendre « ${widget.title} »`, icon: "chevron-down", iconOnly: true, variant: "ghost", attrs: { disabled: i === ids.length - 1, dataset: { dir: "down" } }, onClick: () => move(id, 1) }),
          Button({ label: `Masquer « ${widget.title} »`, icon: "x", iconOnly: true, variant: "ghost", attrs: { dataset: { dir: "hide" } }, onClick: () => hide(id) }),
        ] : []));
        return card.el;
      });
      const headId = `g-${group.id}`;
      return h("section", { class: "home-section", "aria-labelledby": headId },
        h("header", { class: "home-section-head" },
          h("span", { class: "home-section-ico", "aria-hidden": "true" }, icon(group.icon)),
          h("div", {}, h("h2", { id: headId, class: "home-section-title", text: group.title }), h("p", { class: "home-section-text", text: group.text }))),
        h("div", { class: "home-grid" }, cardsOf));
    }).filter(Boolean);
    grid.replaceChildren(...nodes);
    if (!visible.length) grid.append(h("div", { class: "card" }, h("p", { text: "Tous les widgets sont masqués." }), Button({ label: "Tout réafficher", variant: "primary", onClick: () => { layout.hidden = []; persist("Widgets réaffichés."); drawLayout(); } })));

    const hiddenIds = layout.order.filter((id) => layout.hidden.includes(id));
    hiddenBox.replaceChildren();
    hiddenBox.hidden = !(editing || hiddenIds.length);
    if (!hiddenBox.hidden) {
      hiddenBox.append(h("h2", { class: "home-hidden-title", text: hiddenIds.length ? `Widgets masqués (${hiddenIds.length})` : "Aucun widget masqué" }));
      if (hiddenIds.length) {
        hiddenBox.append(h("ul", { class: "chip-row home-hidden-list" }, hiddenIds.map((id) => h("li", {},
          Button({ label: `Réafficher « ${title(id)} »`, icon: "plus", size: "small", onClick: () => show(id) })))));
      }
      if (editing) {
        hiddenBox.append(h("div", { class: "btn-row" },
          Button({ label: "Rétablir la disposition par défaut", icon: "refresh", variant: "ghost", size: "small", onClick: () => { layout = normalizeLayout(null); persist("Disposition par défaut rétablie."); drawLayout(); } })));
      }
    }
    if (focusId) {
      const card = cards.get(focusId);
      const target = card?.tools.querySelector(focusDir ? `[data-dir="${focusDir}"]:not(:disabled)` : "button") || card?.tools.querySelector("button:not(:disabled)") || card?.el;
      target?.focus?.({ preventScroll: false });
    }
  }

  /** Recharge une source puis les widgets qui en dépendent (sans squelette : pas de clignotement). */
  function refresh(source) {
    if (source) cache.delete(source);
    for (const w of WIDGETS) if (cards.has(w.id) && !layout.hidden.includes(w.id)) fill(w, { quiet: true });
  }

  drawLayout();
  if (store.isOffline()) page.insertBefore(Notice({ tone: "warn", text: "Hors ligne : certains widgets (budget, plan, lecture) ont besoin du serveur." }), grid);

  // Données modifiées ailleurs (achat, lecture, synchronisation) : budget, plan et lecture rechargés.
  let timer = null;
  const off = store.subscribe(() => {
    clearTimeout(timer);
    timer = setTimeout(() => { ["budget", "plan", "reading", "ledger"].forEach((k) => cache.delete(k)); refresh(); }, 400);
  });
  return () => { alive = false; off(); clearTimeout(timer); };
}
