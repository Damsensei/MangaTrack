/* Sections de l'espace Statistiques. Chaque fonction reçoit (s, ctx) :
   s = réponse de GET /api/stats (filtrée), ctx = { filters, scopeQuery, extras: { budget, reading,
   ledger, year, goal }, saveGoal(n) } et renvoie des nœuds. Toute ligne mène à la page concernée.
   Vocabulaire monétaire constant : « payé » (registre des dépenses, réel), « estimé » (prix
   public ou moyen d'un tome non acheté), « prix public » (valeur neuve de la collection). */

import * as store from "../core/store.js";
import { href } from "../core/router.js";
import { Button, Field, Meter, Notice, SectionHead, h, input } from "../core/ui.js";
import { eur, month, num, plural } from "../core/format.js";
import { BarChart, Donut, HBars, Ring, Split, StackBar, StatTile } from "../charts.js";
import { SortTable } from "./stats-table.js";
import {
  card, currentMonth, demographicParts, entityParts, eur0, longMonth, monthly, q, serieLink, shelfBlock, statesStack, tagEst, tagPaid, tagPublic, tiles,
  valueBlock,
} from "./stats-common.js";
import { Board } from "./stats-blocks.js";
import { ValueGroupsCard } from "./achats-valeur.js";

/** Carte titrée dont le graphique ne répète pas le titre. */
const block = (title, ...children) => h("section", { class: "card stack-s" }, h("h2", { class: "chart-title", text: title }), ...children);

const stdColumns = (first) => [
  { key: "name", label: first },
  { key: "series_count", label: "Séries", num: true },
  { key: "owned", label: "Possédés", num: true },
  { key: "read", label: "Lus", num: true },
  { key: "read_rate", label: "% lus", num: true, format: (v) => `${v} %` },
  { key: "to_read", label: "À lire", num: true },
  { key: "missing", label: "Manquants", num: true },
  { key: "value", label: "Prix public", num: true, format: eur0 },
  { key: "paid", label: "Payé", num: true, format: eur0 },
];

// ------------------------------------------------------------------ Vue d'ensemble
/** Tableau de bord personnalisable (blocs choisis : stats-blocks.js). */
export function apercu(s, ctx) {
  return Board(s, ctx, { layout: ctx.layout, onCustomize: ctx.customize });
}

// ------------------------------------------------------------------ Collection
export function collection(s) {
  const c = s.collection;
  return [
    tiles([
      StatTile({ label: "Tomes possédés", value: num(c.owned), hint: `${plural(c.editions, "édition")} dont ${num(c.complete_editions)} ${c.complete_editions > 1 ? "complètes" : "complète"}`, href: "#/collection", color: 1 }),
      StatTile({ label: "Coffrets", value: num(c.boxes), href: href("/collection", { q: "coffret:oui" }) }),
      StatTile({ label: "Manquants (parus)", value: num(c.missing), tag: tagEst(), hint: eur0(c.missing_cost), href: href("/collection", { q: "etat:manquant" }), color: "missing" }),
      StatTile({ label: "À paraître", value: num(c.upcoming), tag: tagEst(), hint: eur0(c.upcoming_cost), href: "#/achats/calendrier", color: "unreleased" }),
      StatTile({ label: "Valeur de la collection", value: eur0(c.value_new), tag: tagPublic(), hint: `occasion ≈ ${eur0(c.value_used)}` }),
      StatTile({ label: "Prix moyen d'un tome", value: eur(c.average_price), tag: tagPublic() }),
      StatTile({ label: "Pages", value: num(c.pages) }),
      StatTile({ label: "Prêtés", value: num(c.loans), href: href("/collection", { q: "pret:oui" }), color: "loan" }),
    ]),
    h("div", { class: "stats-cols" },
      block("État des tomes", statesStack({ ...s.overview, owned: c.owned, missing: c.missing, upcoming: c.upcoming })),
      block("Longueur d'étagère", ...shelfBlock(s))),
    h("div", { class: "stats-cols" },
      block("Éditions par statut de parution", Donut({ parts: (c.by_status || []).map((r, i) => ({ label: r.label, value: r.count, color: i + 1, href: q("statut", r.label) })), centerLabel: "éditions" })),
      block("Séries les plus fournies", HBars({ color: 1, limit: 8, rows: (s.by_series || []).slice().sort((a, b) => b.owned - a.owned).map((r) => ({ label: r.name, value: r.owned, sub: `${r.read} lus · ${r.missing} manquants`, href: serieLink(r) })) }))),
    SectionHead({ title: "Par série" }),
    SortTable({ caption: "Statistiques par série", columns: stdColumns("Série").filter((col) => col.key !== "series_count"), rows: s.by_series || [], link: serieLink, sort: { key: "owned" } }),
  ];
}

// ------------------------------------------------------------------ Lecture
export function lecture(s, ctx) {
  const r = s.reading;
  const rs = ctx.extras.reading?.stats || {};
  const pace = Number(rs.pace_per_month) || 0;
  const owned = (r.read || 0) + (r.to_read || 0);
  return [
    tiles([
      StatTile({ label: ctx.filters.from ? "Lus sur la période" : "Tomes lus", value: num(ctx.filters.from ? r.read_in_period : r.read), hint: `${r.read_rate} % de la collection lue`, href: href("/collection", { q: "lu:oui" }), color: "read" }),
      StatTile({ label: "Pile à lire", value: num(r.to_read), tag: tagPublic(), hint: eur0(r.to_read_value), href: href("/collection", { q: "lu:non" }), color: "owned" }),
      StatTile({ label: "Rythme", value: pace ? `${num(Math.round(pace * 10) / 10)} / mois` : "—", hint: "moyenne des 12 derniers mois" }),
      StatTile({ label: "Durée estimée de la pile", value: pace && rs.months_to_clear ? plural(Math.ceil(rs.months_to_clear), "mois", "mois") : "—", hint: pace ? "au rythme actuel" : "aucune lecture datée récente" }),
      StatTile({ label: "Pages lues", value: num(r.pages_read) }),
    ]),
    h("div", { class: "stats-cols" },
      block("Taux de lecture", h("div", { class: "block-ring" },
        Ring({ value: r.read || 0, max: owned || 1, color: "read", label: `${r.read_rate} % des tomes possédés sont lus`, sub: `${num(r.read || 0)} lus sur ${num(owned)} possédés` }),
        StackBar({ caption: "Lus et à lire", parts: [
          { label: "Lus", value: r.read || 0, color: "read", href: href("/collection", { q: "lu:oui" }) },
          { label: "À lire", value: r.to_read || 0, color: "owned", href: href("/collection", { q: "lu:non" }) },
        ] }))),
      goalCard(ctx)),
    card(null, BarChart({ title: "Tomes lus par mois", data: monthly(r.by_month, "read", ctx), valueLabel: "Tomes lus", color: "read" })),
    h("div", { class: "stats-cols" },
      card(null, HBars({ title: "Lecture par auteur", tone: "read", rows: (s.by_author || []).filter((a) => a.owned).sort((a, b) => b.read - a.read).map((a) => ({ label: a.name, value: a.read, valueText: `${num(a.read)} / ${num(a.owned)}`, sub: `${a.read_rate} % lus · ${a.to_read} à lire`, href: q("auteur", a.name) })) })),
      card(null, HBars({ title: "Lecture par genre", tone: "read", rows: (s.by_kind || []).filter((a) => a.owned).sort((a, b) => b.read - a.read).map((a) => ({ label: a.name, value: a.read, valueText: `${num(a.read)} / ${num(a.owned)}`, sub: `${a.read_rate} % lus · ${a.to_read} à lire`, href: q("genre", a.name) })) }))),
  ];
}

function goalCard(ctx) {
  const year = currentMonth().slice(0, 4);
  const goal = Number(ctx.extras.goal) || 0;
  const done = ctx.extras.year?.reading?.read_in_period ?? 0;
  const field = input({ type: "number", min: "1", max: "5000", step: "1", inputmode: "numeric", value: goal || "", name: "goal" });
  const save = Button({ label: goal ? "Modifier" : "Fixer l'objectif", size: "small", onClick: () => ctx.saveGoal(Number(field.value) || 0, save) });
  const body = [];
  if (goal) {
    const m = Number(currentMonth().slice(5, 7));
    const left = Math.max(0, goal - done);
    const monthsLeft = 12 - m + 1;
    body.push(h("div", { class: "block-ring" },
      Ring({ value: Math.min(done, goal), max: goal, color: "read", text: `${num(done)}/${num(goal)}`, label: `Objectif ${year} : ${done} sur ${goal}`, sub: `tomes lus en ${year}` }),
      h("div", { class: "stack-s" },
        Meter({ value: Math.min(done, goal), max: goal, tone: "read", label: `Objectif ${year} : ${done} sur ${goal}` }),
        h("p", { class: "small muted", text: left ? `Encore ${plural(left, "tome")}, soit environ ${num(Math.ceil(left / monthsLeft))} par mois d'ici la fin de l'année.` : "Objectif atteint." }))));
  } else {
    body.push(h("p", { class: "small muted", text: "Fixez un nombre de tomes à lire cette année : la progression s'affiche ici, sans rappel ni pénalité." }));
  }
  body.push(h("div", { class: "goal-form" }, Field({ label: `Objectif de lecture ${year}`, control: field }), save),
    ctx.extras.goalSource === "appareil" ? h("p", { class: "stats-legend-note", text: "Enregistré sur cet appareil seulement (serveur injoignable)." }) : null);
  return card(`Objectif annuel (${year}, toutes séries)`, ...body);
}

// ------------------------------------------------------------------ Finances
export function finances(s, ctx) {
  const f = s.finance;
  const c = s.collection;
  const b = ctx.extras.budget;
  const forecast = (b?.forecast || []).reduce((t, m) => t + (Number(m.cost) || 0), 0);
  const value = valueBlock(s);
  const nodes = [
    Notice({ text: "Payé = montants réellement débités (registre des dépenses). Estimé = prix moyen ou public d'un tome pas encore acheté, ou valeur actuelle estimée. Prix public = valeur neuve. Ces montants ne s'additionnent jamais." }),
    tiles([
      StatTile({ label: ctx.filters.from ? "Payé sur la période" : "Payé (total)", value: eur(f.paid), tag: tagPaid(), hint: `${plural(f.lines, "ligne")} · achats ${eur0(f.purchases)} + port ${eur0(f.shipping)} − remb. ${eur0(f.refunds)}`, metric: "stats-paid", color: 4 }),
      StatTile({ label: "Engagé (commandes en cours)", value: eur(f.committed), hint: `${plural(f.preorders, "précommande comprise", "précommandes comprises")} · débité à réception`, href: "#/achats", color: "ordered" }),
      StatTile({ label: "Prévu (12 mois)", value: eur0(forecast), tag: tagEst(), hint: b ? `ce mois-ci ${eur0(b.estimated)}` : "sorties suivies", href: "#/achats/calendrier" }),
      StatTile({ label: "Remboursé", value: eur(f.refunds) }),
      StatTile({ label: "Revente", value: eur(f.resale), hint: "à part du payé" }),
      StatTile({ label: "Prix moyen payé", value: eur(f.average_paid), tag: tagPaid(), hint: plural(f.paid_volumes, "tome payé", "tomes payés") }),
      StatTile({ label: "Coût pour compléter", value: eur0(c.missing_cost), tag: tagEst(), hint: plural(c.missing, "tome manquant", "tomes manquants"), href: href("/collection", { q: "etat:manquant" }) }),
      StatTile({ label: "Valeur de la collection", value: eur0(c.value_new), tag: tagPublic() }),
    ]),
  ];
  const top = [];
  if (value) top.push(block("Payé réel vs valeur estimée", ...value));
  if (b && Number(b.budget) > 0) {
    top.push(card(`Budget de ${longMonth(b.month)} (hors filtres)`, Split({ label: "Budget du mois", total: b.budget, format: (v) => eur(v), parts: [
      { key: "paid", label: "Payé", value: b.paid, pattern: "solid", tone: "owned" },
      // même « engagé » que /api/budget/overview, la page Budget et l'accueil (précommandes du mois seulement)
      { key: "committed", label: "Engagé (commandes et précommandes du mois)", value: b.committed, pattern: "hatch", tone: "ordered" },
      { key: "estimated", label: "Prévu (sorties, prix estimés)", value: b.estimated, pattern: "dots", tone: "unreleased" },
    ] }), h("p", { class: "small muted", text: `Budget ${eur(b.budget)} · reste après payé et engagé : ${eur(b.available)}.` })));
  }
  if (top.length) nodes.push(top.length > 1 ? h("div", { class: "stats-cols" }, top) : top[0]);
  // Valeur actuelle (coût aujourd'hui) : ici et non dans Achats › Budget, qui ne parle que de ce qu'on met de côté.
  nodes.push(ValueGroupsCard());
  nodes.push(card(null, BarChart({ title: "Payé par mois", data: monthly(f.by_month, "paid", ctx), format: eur0, valueLabel: "Payé", color: 4 })));
  const shops = byShop(ctx.extras.ledger, ctx.filters);
  nodes.push(h("div", { class: "stats-cols" },
    card(null, HBars({ title: "Payé par boutique", color: 2, rows: shops.map((r) => ({ label: r.shop, value: r.paid, valueText: eur(r.paid), sub: plural(r.lines, "ligne") })), emptyText: "Aucune dépense enregistrée sur la période." })),
    card(null, HBars({ title: "Séries où vous dépensez le plus", color: 4, rows: (f.top_series || []).map((r) => ({ label: r.name, value: r.paid, valueText: eur(r.paid), href: serieLink(r) })) }))));
  return nodes;
}

/** Agrégat par boutique depuis les lignes du registre (filtres éditeur/genre/démographie/série appliqués ici). */
function byShop(ledger, filters) {
  const rows = new Map();
  for (const l of ledger?.lines || []) {
    if (filters.serie && l.series_id !== filters.serie) continue;
    if (filters.editeur || filters.genre || filters.demographie) {
      const s = l.series_id ? store.series(l.series_id) : null;
      if (!s) continue;
      if (filters.editeur && !s.publishers.includes(filters.editeur)) continue;
      if (filters.genre && !s.kinds.includes(filters.genre)) continue;
      // Démographie de la série (portée par ses éditions dans /api/data ; null = « inconnu »).
      if (filters.demographie && !(s.editions || []).some((e) => (e.demographic || "inconnu") === filters.demographie)) continue;
    }
    const sign = l.kind === "remboursement" ? -1 : l.kind === "revente" ? 0 : 1;
    if (!sign) continue;
    const key = l.shop || "Boutique non renseignée";
    const r = rows.get(key) || { shop: key, paid: 0, lines: 0 };
    r.paid += sign * (Number(l.amount) || 0);
    r.lines += 1;
    rows.set(key, r);
  }
  return [...rows.values()].map((r) => ({ ...r, paid: Math.round(r.paid * 100) / 100 })).sort((a, b) => b.paid - a.paid);
}


// ------------------------------------------------------------------ Auteurs, Éditeurs, Genres, Éditions
/**
 * Section par dimension. Auteurs : barres classées (une teinte). Éditeurs et genres : anneau de
 * répartition (couleur stable par entité) + barres classées du taux de lecture.
 */
function dimension(rows, first, field, { color, entity } = {}) {
  const ranked = HBars({ title: `${first}s les plus présents`, color, rows: rows.map((r) => ({ label: r.name, value: r.owned, sub: `${plural(r.series_count, "série")} · ${r.read_rate} % lus`, href: q(field, r.name) })) });
  const nodes = [];
  if (entity) {
    nodes.push(h("div", { class: "stats-cols" },
      block(`Répartition des tomes par ${first.toLowerCase()}`, Donut({ parts: entityParts(rows, entity, field), centerLabel: "tomes" }),
        entity === "kinds" ? h("p", { class: "stats-legend-note", text: "Un tome compte dans chacun des genres de sa série." }) : null),
      card(null, ranked)));
  } else nodes.push(card(null, ranked));
  nodes.push(SortTable({ caption: `Statistiques par ${first.toLowerCase()}`, columns: stdColumns(first), rows, link: (r) => q(field, r.name), sort: { key: "owned" } }));
  return nodes;
}
export const auteurs = (s) => dimension(s.by_author || [], "Auteur", "auteur", { color: 6 });
// Avec un anneau par entité, les barres classées restent à l'encre « possédé » : une teinte de la
// palette y désignerait à tort l'entité qui porte cette couleur dans l'anneau.
export const editeurs = (s) => dimension(s.by_publisher || [], "Éditeur", "editeur", { entity: "publishers" });
export function genres(s, ctx) {
  const nodes = dimension(s.by_kind || [], "Genre", "genre", { entity: "kinds" });
  const demo = demographicParts(s.by_demographic, (code) => href("/stats/genres", { ...ctx.scopeQuery, demographie: code }));
  // Par démographie (shōnen, seinen…) : affiché seulement si le serveur fournit by_demographic.
  if (demo) nodes.unshift(block("Par démographie", Donut({ parts: demo, centerLabel: "tomes", max: 8, emptyText: "Aucune démographie renseignée." }),
    h("p", { class: "stats-legend-note", text: "Démographie éditoriale de la série (public visé), distincte des genres. Une part filtre la page." }),
    SortTable({ caption: "Statistiques par démographie", columns: stdColumns("Démographie").map((c) => (c.key === "name" ? { ...c, value: (r) => r.label || r.name } : c)), rows: s.by_demographic || [], link: (r) => href("/stats/genres", { ...ctx.scopeQuery, demographie: r.name }), sort: { key: "owned" } })));
  return nodes;
}
export function editions(s) {
  const rows = (s.by_edition || []).map((r) => {
    const e = store.edition(r.edition_id);
    const label = e?.edition && !/^[ÉE]dition simple$/i.test(e.edition) ? `${r.name} · ${e.edition}` : r.name;
    return { ...r, label, publisher: e?.publisher || "—" };
  });
  return [card(null, HBars({ title: "Éditions les plus fournies", color: 8, limit: 8, rows: rows.slice().sort((x, y) => y.owned - x.owned).map((r) => ({ label: r.label, value: r.owned, sub: `${r.publisher} · ${r.read_rate} % lus`, href: serieLink(r) })) })),
    SortTable({ caption: "Statistiques par édition", rows, link: serieLink, sort: { key: "owned" }, columns: [
    { key: "label", label: "Édition" }, { key: "publisher", label: "Éditeur" },
    ...stdColumns("").slice(2),
  ] })];
}

// ------------------------------------------------------------------ Temps
export function temps(s, ctx) {
  const note = ctx.filters.from ? null : h("p", { class: "stats-legend-note", text: "Sans période choisie : 24 derniers mois. Choisissez une date de début pour remonter plus loin." });
  return [
    note,
    h("div", { class: "stats-cols" },
      card(null, BarChart({ title: "Tomes ajoutés par mois", data: monthly(s.timeline, "acquired", ctx), valueLabel: "Ajoutés", color: 1 })),
      card(null, BarChart({ title: "Tomes lus par mois", data: monthly(s.timeline, "read", ctx), valueLabel: "Lus", color: "read" })),
      card(null, BarChart({ title: "Payé par mois", data: monthly(s.timeline, "paid", ctx), format: eur0, valueLabel: "Payé", color: 4 })),
      card(null, BarChart({ title: "Tomes possédés parus par mois", data: monthly(s.timeline, "released", ctx), valueLabel: "Parus", color: 3 }))),
    SectionHead({ title: "Par année" }),
    SortTable({ caption: "Statistiques par année", rows: s.by_year || [], sort: { key: "year", dir: "desc" }, link: (r) => href("/stats/apercu", { from: `${r.year}-01-01`, to: `${r.year}-12-31` }), columns: [
      { key: "year", label: "Année" }, { key: "acquired", label: "Ajoutés", num: true }, { key: "read", label: "Lus", num: true },
      { key: "pages_read", label: "Pages lues", num: true }, { key: "spent", label: "Payé", num: true, format: eur0 }, { key: "released_owned", label: "Parus possédés", num: true },
    ] }),
  ];
}

// ------------------------------------------------------------------ Progression
export function progression(s, ctx) {
  const p = s.progression;
  const cumul = monthly(p.cumulative, "owned", ctx);
  return [
    h("div", { class: "stats-cols" },
      block("Complétion", h("div", { class: "block-ring" },
        Ring({ value: p.completion, max: 100, color: 3, label: `Complétion : ${p.completion} % des tomes parus possédés (séries suivies)`, sub: "tomes parus possédés, séries suivies" }),
        h("ul", { class: "block-facts" },
          h("li", {}, h("b", { class: "num", text: num(s.collection.complete_editions) }), ` ${s.collection.complete_editions > 1 ? "éditions complètes" : "édition complète"} sur ${num(s.collection.editions)}`)))),
      card(null, HBars({ title: "Éditions par taux de complétion", color: 3, rows: (p.distribution || []).map((d) => ({ label: d.label, value: d.count })) }))),
    h("div", { class: "stats-cols" },
      card(null, BarChart({ title: "Tomes possédés (cumul en fin de mois)", kind: "area", data: cumul, valueLabel: "Possédés", color: 1, summary: cumul.length ? `Tomes possédés : de ${num(cumul[0].value)} à ${num(cumul.at(-1).value)} sur la période.` : undefined })),
      card(null, HBars({ title: "Les plus proches de la fin", tone: "missing", rows: (p.closest_to_complete || []).map((r) => ({ label: r.label, value: r.completion, valueText: `${r.completion} %`, sub: `manque ${plural(r.missing, "tome")} · ${eur(r.missing_cost)} estimés`, href: serieLink(r) })) }))),
  ];
}

export { month };
