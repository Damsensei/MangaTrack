/* Vue d'ensemble personnalisable des Statistiques : registre des blocs, préférence
   `stats_blocks` (GET/PUT /api/preferences via accueil-prefs.js, repli sur l'appareil),
   tableau de bord et panneau « Personnaliser » (cases à cocher, monter/descendre, glisser-déposer).
   Préférence : { v: 1, order: [id…], hidden: [id…] } ; un bloc inconnu de la préférence (ajouté
   par une version ultérieure) prend sa visibilité par défaut, à sa place dans le registre. */

import { href } from "../core/router.js";
import { Button, Check, Notice, Sheet, h, icon, toast } from "../core/ui.js";
import { eur, num, plural } from "../core/format.js";
import { BarChart, Donut, HBars, Ring, StatTile } from "../charts.js";
import { setPref } from "./accueil-prefs.js";
import {
  currentMonth, demographicParts, entityParts, eur0, lastMonths, monthly, serieLink, shelfBlock, statesStack, tagPaid, valuation, valueBlock,
} from "./stats-common.js";

export const PREF_KEY = "stats_blocks";

const link = (path, sq) => href(path, sq);

/**
 * Blocs disponibles. size : "full" (toute la largeur) | "half". section : onglet de détail.
 * render(s, ctx) → nœuds ; available(s) → false masque le bloc (donnée absente).
 */
export const BLOCKS = [
  { id: "kpi", label: "Chiffres clés", hint: "Possédés, lus, à lire, manquants, payé, complétion (avec tendance sur 12 mois)", size: "full", section: "collection",
    render: (s, ctx) => {
      const o = s.overview;
      const sq = ctx.scopeQuery;
      const owned12 = lastMonths(s.progression?.cumulative, "owned");
      return [h("div", { class: "stat-tiles" },
        StatTile({ label: "Tomes possédés", value: num(o.owned), hint: `${plural(o.series, "série")} · ${plural(o.editions_owned ?? o.editions, "édition")}`, href: link("/stats/collection", sq), color: 1, spark: owned12, sparkLabel: "Tendance des tomes possédés sur 12 mois" }),
        StatTile({ label: "Tomes lus", value: num(o.read), hint: `${o.owned ? Math.round((100 * o.read) / o.owned) : 0} % de la collection`, href: link("/stats/lecture", sq), color: "read", spark: lastMonths(s.timeline, "read"), sparkLabel: "Tomes lus par mois sur 12 mois" }),
        StatTile({ label: "À lire", value: num(o.to_read), hint: "possédés non lus", href: href("/collection", { q: "lu:non" }), color: "owned" }),
        StatTile({ label: "Manquants (parus)", value: num(o.missing), hint: `${plural(o.upcoming, "tome")} à paraître`, href: href("/collection", { q: "etat:manquant" }), color: "missing" }),
        StatTile({ label: ctx.filters.from ? "Payé sur la période" : "Payé (total)", value: eur(o.paid), tag: tagPaid(), href: link("/stats/finances", sq), metric: "overview-paid", color: 4, spark: lastMonths(s.timeline, "paid"), sparkLabel: "Payé par mois sur 12 mois" }),
        StatTile({ label: "Complétion", value: `${o.completion} %`, hint: "tomes parus possédés", href: link("/stats/progression", sq), color: 3 }))];
    } },
  { id: "etats", label: "État des tomes", hint: "Lus, à lire, manquants, à paraître (barre 100 %)", size: "half", section: "collection",
    render: (s) => [statesStack(s.overview)] },
  { id: "completion", label: "Complétion", hint: "Jauge et éditions complètes", size: "half", section: "progression",
    render: (s) => {
      const p = s.progression || {};
      const c = s.collection || {};
      return [h("div", { class: "block-ring" },
        Ring({ value: p.completion ?? s.overview.completion, max: 100, color: 3, label: `Complétion : ${p.completion ?? s.overview.completion} % des tomes parus possédés`, sub: "des tomes parus possédés" }),
        h("ul", { class: "block-facts" },
          h("li", {}, h("b", { class: "num", text: num(c.complete_editions || 0) }), ` ${(c.complete_editions || 0) > 1 ? "éditions complètes" : "édition complète"} sur ${num(c.editions || 0)}`),
          h("li", {}, h("b", { class: "num", text: num(s.overview.missing) }), ` manquant${s.overview.missing > 1 ? "s" : ""} · ${eur0(c.missing_cost)} estimés`),
          h("li", {}, h("b", { class: "num", text: num(s.overview.upcoming) }), " à paraître")))];
    } },
  { id: "ajouts", label: "Tomes ajoutés par mois", hint: "Barres sur 24 mois", size: "half", section: "temps",
    render: (s, ctx) => [BarChart({ title: "Tomes ajoutés par mois", hideTitle: true, data: monthly(s.timeline, "acquired", ctx), valueLabel: "Tomes ajoutés", color: 1 })] },
  { id: "lectures", label: "Tomes lus par mois", hint: "Barres sur 24 mois (vert = lu)", size: "half", section: "lecture",
    render: (s, ctx) => [BarChart({ title: "Tomes lus par mois", hideTitle: true, data: monthly(s.timeline, "read", ctx), valueLabel: "Tomes lus", color: "read" })] },
  { id: "genres", label: "Répartition par genre", hint: "Anneau des tomes possédés", size: "half", section: "genres",
    render: (s) => [Donut({ parts: entityParts(s.by_kind, "kinds", "genre"), centerLabel: "tomes", emptyText: "Aucun genre renseigné." }),
      h("p", { class: "stats-legend-note", text: "Un tome compte dans chacun des genres de sa série." })] },
  { id: "demographie", label: "Par démographie", hint: "Shōnen, seinen, shōjo, josei, kodomo, autre, inconnu (anneau ; une part filtre la page)", size: "half", section: "genres",
    available: (s) => demographicParts(s.by_demographic) !== null,
    render: (s, ctx) => [Donut({ parts: demographicParts(s.by_demographic, (code) => href("/stats/apercu", { ...ctx.scopeQuery, demographie: code })), centerLabel: "tomes", max: 8, emptyText: "Aucune démographie renseignée." })] },
  { id: "editeurs", label: "Répartition par éditeur", hint: "Anneau des tomes possédés", size: "half", section: "editeurs",
    render: (s) => [Donut({ parts: entityParts(s.by_publisher, "publishers", "editeur"), centerLabel: "tomes", emptyText: "Aucun éditeur renseigné." })] },
  { id: "etagere", label: "Longueur d'étagère", hint: "Longueur estimée, règle graduée par éditeur", size: "half", section: "collection",
    render: (s) => shelfBlock(s) },
  { id: "objectif", label: "Objectif de lecture", hint: "Progression de l'année", size: "half", section: "lecture", needs: "year",
    render: (s, ctx) => {
      const year = currentMonth().slice(0, 4);
      const goal = Number(ctx.extras.goal) || 0;
      const done = ctx.extras.year?.reading?.read_in_period ?? 0;
      if (!goal) {
        return [h("p", { class: "shelf-figure" }, h("span", { class: "stat-value", text: num(done) }), h("span", { class: "muted", text: ` ${done > 1 ? "tomes lus" : "tome lu"} en ${year} (toutes séries)` })),
          h("p", { class: "small muted", text: "Aucun objectif annuel : fixez un nombre de tomes à lire pour suivre votre progression (sans rappel ni pénalité)." }),
          h("div", {}, Button({ label: "Fixer un objectif", icon: "edit", size: "small", href: link("/stats/lecture", ctx.scopeQuery) }))];
      }
      const left = Math.max(0, goal - done);
      const monthsLeft = 12 - Number(currentMonth().slice(5, 7)) + 1;
      return [h("div", { class: "block-ring" },
        Ring({ value: Math.min(done, goal), max: goal, color: "read", text: `${num(done)}/${num(goal)}`, label: `Objectif ${year} : ${done} tomes lus sur ${goal}`, sub: `tomes lus en ${year}` }),
        h("p", { class: "small muted", text: left ? `Encore ${plural(left, "tome")}, soit environ ${num(Math.ceil(left / monthsLeft))} par mois d'ici la fin de l'année.` : "Objectif atteint." }))];
    } },
  { id: "depenses", label: "Payé par mois", hint: "Montants réellement débités", size: "half", section: "finances",
    render: (s, ctx) => [BarChart({ title: "Payé par mois", hideTitle: true, data: monthly(s.timeline, "paid", ctx), format: eur0, valueLabel: "Payé", color: 4 })] },
  { id: "valeur", label: "Payé réel vs valeur estimée", hint: "Deux montants distincts ; la valeur est une estimation", size: "half", section: "finances",
    available: (s) => Boolean(valuation(s.finance)), render: (s) => valueBlock(s) },
  { id: "series", label: "Séries les plus fournies", hint: "Barres classées", size: "half", section: "collection",
    render: (s) => [HBars({ color: 1, limit: 8, rows: (s.by_series || []).slice().sort((a, b) => b.owned - a.owned).map((r) => ({ label: r.name, value: r.owned, sub: `${r.read} lus · ${r.missing} manquants`, href: serieLink(r) })) })] },
  { id: "auteurs", label: "Auteurs les plus présents", hint: "Barres classées", size: "half", section: "auteurs", off: true,
    render: (s) => [HBars({ color: 6, limit: 8, rows: (s.by_author || []).map((r) => ({ label: r.name, value: r.owned, sub: `${plural(r.series_count, "série")} · ${r.read_rate} % lus`, href: href("/collection", { q: `auteur:"${r.name}"` }) })) })] },
  { id: "cumul", label: "Croissance de la collection", hint: "Tomes possédés cumulés (aire)", size: "full", section: "progression", off: true,
    render: (s, ctx) => {
      const data = monthly(s.progression?.cumulative, "owned", ctx);
      return [BarChart({ title: "Tomes possédés (cumul en fin de mois)", hideTitle: true, kind: "area", data, valueLabel: "Possédés", color: 1,
        summary: data.length ? `Tomes possédés : de ${num(data[0].value)} à ${num(data.at(-1).value)} sur la période.` : undefined })];
    } },
  { id: "proches", label: "Les plus proches de la fin", hint: "Éditions presque complètes", size: "half", section: "progression", off: true,
    render: (s) => [HBars({ color: 3, limit: 8, rows: (s.progression?.closest_to_complete || []).map((r) => ({ label: r.label, value: r.completion, valueText: `${r.completion} %`, sub: `manque ${plural(r.missing, "tome")} · ${eur(r.missing_cost)} estimés`, href: serieLink(r) })) })] },
];

const byId = new Map(BLOCKS.map((b) => [b.id, b]));
export const defaultLayout = () => ({ v: 1, order: BLOCKS.map((b) => b.id), hidden: BLOCKS.filter((b) => b.off).map((b) => b.id) });

/** Préférence lue → disposition complète et valide (ids inconnus ignorés, nouveaux ajoutés). */
export function normalize(pref) {
  const base = defaultLayout();
  if (!pref || typeof pref !== "object" || !Array.isArray(pref.order)) return base;
  const order = [...new Set(pref.order.filter((id) => byId.has(id)))];
  BLOCKS.forEach((b, i) => {
    if (order.includes(b.id)) return;
    // Bloc absent de la préférence : inséré après son prédécesseur dans le registre.
    const prev = BLOCKS.slice(0, i).reverse().find((p) => order.includes(p.id));
    order.splice(prev ? order.indexOf(prev.id) + 1 : 0, 0, b.id);
  });
  const known = new Set(pref.order);
  const hidden = order.filter((id) => (known.has(id) ? (pref.hidden || []).includes(id) : byId.get(id).off));
  return { v: 1, order, hidden };
}

/** Blocs visibles, dans l'ordre (sans tenir compte de la disponibilité des données). */
export const visibleIds = (layout) => layout.order.filter((id) => !layout.hidden.includes(id));

/** Tableau de bord : barre « Personnaliser » + grille de blocs. */
export function Board(s, ctx, { layout, onCustomize }) {
  const ids = visibleIds(layout).filter((id) => byId.get(id).available?.(s) !== false);
  const bar = h("div", { class: "stats-board-bar" },
    h("p", { class: "stats-scope", text: `${plural(ids.length, "bloc affiché", "blocs affichés")} · vue d'ensemble personnalisable` }),
    Button({ label: "Personnaliser", icon: "sliders", size: "small", attrs: { class: "btn btn--small stats-customize", "aria-haspopup": "dialog" }, onClick: onCustomize }));
  if (!ids.length) {
    return [bar, h("div", { class: "card stack-s stats-board-empty" },
      h("p", { text: "Aucun bloc n'est affiché." }),
      Button({ label: "Choisir des blocs", icon: "sliders", variant: "primary", onClick: onCustomize }))];
  }
  // Un bloc « moitié » seul sur sa rangée prend toute la largeur (pas de trou dans la grille).
  const sizes = [];
  let col = 0;
  ids.forEach((id, i) => {
    const b = byId.get(id);
    if (b.size === "full") { sizes.push("full"); col = 0; return; }
    const nextHalf = ids[i + 1] && byId.get(ids[i + 1]).size !== "full";
    if (col === 0 && !nextHalf) { sizes.push("full"); return; }
    sizes.push("half");
    col = col === 0 ? 1 : 0;
  });
  const grid = h("div", { class: "stats-board" }, ids.map((id, i) => {
    const b = byId.get(id);
    let body;
    try { body = b.render(s, ctx) || []; } catch (error) { body = [h("p", { class: "small muted", text: `Bloc indisponible : ${error.message}` })]; }
    const head = h("header", { class: "stats-block-head" },
      h("h2", { class: "stats-block-title", text: b.label }),
      b.section ? h("a", { class: "stats-block-more", href: link(`/stats/${b.section}`, ctx.scopeQuery) }, "Détail", icon("chevron-right")) : null);
    return h("section", { class: "card stats-block", dataset: { block: id, size: sizes[i] }, "aria-label": b.label }, head, ...body);
  }));
  return [bar, grid];
}

/**
 * Panneau « Personnaliser » : cases à cocher, ↑ ↓, glisser-déposer. `onSave(layout)` renvoie
 * une promesse ("serveur" | "appareil"). `availableFor(id)` signale les blocs sans donnée.
 */
export function customize(layout, { onSave, availableFor }) {
  let work = { ...layout, order: [...layout.order], hidden: [...layout.hidden] };
  const list = h("ol", { class: "stats-custom-list" });
  let dragId = null;

  function move(id, delta) {
    const i = work.order.indexOf(id);
    const j = i + delta;
    if (j < 0 || j >= work.order.length) return;
    work.order.splice(i, 1);
    work.order.splice(j, 0, id);
    draw();
    list.querySelector(`[data-id="${id}"] .${delta < 0 ? "stats-custom-up" : "stats-custom-down"}`)?.focus();
  }
  function draw() {
    list.replaceChildren(...work.order.map((id, i) => {
      const b = byId.get(id);
      const off = availableFor?.(id) === false;
      const item = h("li", { class: "stats-custom-item", draggable: "true", dataset: { id } },
        h("span", { class: "stats-custom-grip", title: "Glisser pour déplacer", "aria-hidden": "true" }, icon("list")),
        h("div", { class: "stats-custom-main" },
          Check({ label: b.label, name: `bloc-${id}`, checked: !work.hidden.includes(id), onChange: (on) => {
            work.hidden = on ? work.hidden.filter((x) => x !== id) : [...work.hidden, id];
          } }),
          h("small", { class: "muted", text: off ? `${b.hint} — masqué tant que la donnée est absente.` : b.hint })),
        h("div", { class: "stats-custom-moves" },
          Button({ label: `Monter « ${b.label} »`, icon: "chevron-down", variant: "ghost", size: "small", iconOnly: true, attrs: { class: "btn btn--ghost btn--small btn--icon stats-custom-up", disabled: i === 0 }, onClick: () => move(id, -1) }),
          Button({ label: `Descendre « ${b.label} »`, icon: "chevron-down", variant: "ghost", size: "small", iconOnly: true, attrs: { class: "btn btn--ghost btn--small btn--icon stats-custom-down", disabled: i === work.order.length - 1 }, onClick: () => move(id, 1) })));
      item.addEventListener("dragstart", (e) => { dragId = id; item.classList.add("is-dragging"); e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", id); });
      item.addEventListener("dragend", () => { dragId = null; item.classList.remove("is-dragging"); list.querySelectorAll(".is-over").forEach((n) => n.classList.remove("is-over")); });
      item.addEventListener("dragover", (e) => { if (!dragId || dragId === id) return; e.preventDefault(); item.classList.add("is-over"); });
      item.addEventListener("dragleave", () => item.classList.remove("is-over"));
      item.addEventListener("drop", (e) => {
        e.preventDefault();
        if (!dragId || dragId === id) return;
        work.order.splice(work.order.indexOf(dragId), 1);
        work.order.splice(work.order.indexOf(id), 0, dragId);
        draw();
      });
      return item;
    }));
  }
  draw();
  const sheet = Sheet({
    title: "Personnaliser la vue d'ensemble",
    content: [Notice({ text: "Cochez les blocs à afficher et réglez leur ordre (flèches, ou glisser-déposer à la souris). Les sections détaillées restent accessibles par les onglets." }), list],
    actions: [
      { label: "Rétablir par défaut", variant: "ghost", onClick: () => { work = defaultLayout(); draw(); } },
      { label: "Annuler", value: "annuler" },
      { label: "Enregistrer", variant: "primary", icon: "check", onClick: async (e, modal) => {
        const button = e.currentTarget;
        button.disabled = true;
        const source = await onSave(normalize(work));
        modal.close("ok");
        toast(source === "serveur" ? "Vue d'ensemble enregistrée." : "Enregistré sur cet appareil seulement (serveur injoignable).", { tone: source === "serveur" ? "success" : "info" });
      } },
    ],
  });
  return sheet;
}

/** Enregistre la disposition (préférence durable, repli sur l'appareil). */
export const saveLayout = (layout) => setPref(PREF_KEY, layout);
