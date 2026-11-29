/* Sections de l'espace Statistiques. Chaque fonction reçoit (s, ctx) :
   s = réponse de GET /api/stats (filtrée), ctx = { filters, scopeQuery, extras: { budget, reading,
   ledger, year, goal }, saveGoal(n) } et renvoie des nœuds. Toute ligne mène à la page concernée.
   Vocabulaire monétaire constant : « payé » (registre des dépenses, réel), « estimé » (prix
   public ou moyen d'un tome non acheté), « prix public » (valeur neuve de la collection). */

import * as store from "../core/store.js";
import { href } from "../core/router.js";
import { Button, Field, Meter, Notice, SectionHead, Tag, h, input } from "../core/ui.js";
import { eur, month, num, plural } from "../core/format.js";
import { BarChart, HBars, Split, StatTile } from "../charts.js";
import { SortTable } from "./stats-table.js";

const eur0 = (v) => eur(v, { round: true });
const tagPaid = () => Tag("payé", { tone: "owned", icon: "check", title: "Montant réellement dépensé (registre)" });
const tagEst = () => Tag("estimé", { tone: "unreleased", title: "Prix estimé : pas une dépense" });
const tagPublic = () => Tag("prix public", { tone: "unreleased", title: "Valeur neuve au prix public" });
const card = (title, ...children) => h("section", { class: "card stack-s" }, title ? h("h2", { class: "chart-title", text: title }) : null, ...children);
const tiles = (list) => h("div", { class: "stat-tiles" }, list);
/** Carte de graphique « lecture » : barres en --st-read (le vert signifie lu, uniquement). */
const readCard = (...children) => h("section", { class: "card stack-s chart-tone-read" }, ...children);

/** « nov. 26 » (axe) et « novembre 2026 » (titre). */
function shortMonth(ym) {
  const d = new Date(`${ym}-01T00:00:00`);
  if (Number.isNaN(d.getTime())) return ym;
  return `${d.toLocaleDateString("fr-FR", { month: "short" }).replace(".", "")} ${String(d.getFullYear()).slice(2)}`;
}
const longMonth = (ym) => { const d = new Date(`${ym}-01T00:00:00`); return Number.isNaN(d.getTime()) ? ym : d.toLocaleDateString("fr-FR", { month: "long", year: "numeric" }); };
const currentMonth = () => { const t = store.data()?.today || new Date().toISOString().slice(0, 10); return t.slice(0, 7); };

/** Série mensuelle bornée : sans période choisie, les `max` derniers mois seulement. */
function monthly(rows, key, { filters, max = 24 } = {}) {
  let list = (rows || []).filter((r) => /^\d{4}-\d{2}$/.test(r.month));
  if (!filters?.from) {
    const cut = (() => { const [y, m] = currentMonth().split("-").map(Number); const d = new Date(y, m - max, 1); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`; })();
    list = list.filter((r) => r.month >= cut);
  }
  const now = currentMonth();
  const data = list.filter((r) => r.month <= now || r[key]).map((r) => ({ label: shortMonth(r.month), title: longMonth(r.month), value: Number(r[key]) || 0, highlight: r.month === now }));
  // L'axe commence au premier mois non nul (pas de colonnes vides à gauche).
  const first = data.findIndex((d) => d.value);
  return first > 0 ? data.slice(first) : data;
}

const q = (field, value) => href("/collection", { q: `${field}:"${value}"` });
const serieLink = (row) => (row.series_id ? href("/serie", row.series_id) : null);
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
export function apercu(s, ctx) {
  const o = s.overview;
  const sq = ctx.scopeQuery;
  return [
    tiles([
      StatTile({ label: "Tomes possédés", value: num(o.owned), hint: `${plural(o.series, "série")} · ${plural(o.editions_owned ?? o.editions, "édition")}`, href: href("/stats/collection", sq) }),
      StatTile({ label: "Tomes lus", value: num(o.read), hint: `${o.owned ? Math.round((100 * o.read) / o.owned) : 0} % de la collection`, href: href("/stats/lecture", sq) }),
      StatTile({ label: "À lire", value: num(o.to_read), hint: "possédés non lus", href: href("/collection", { q: "lu:non" }) }),
      StatTile({ label: "Manquants (parus)", value: num(o.missing), hint: `${plural(o.upcoming, "tome")} à paraître`, href: "#/achats/a-completer" }),
      StatTile({ label: ctx.filters.from ? "Payé sur la période" : "Payé (total)", value: eur(o.paid), tag: tagPaid(), href: href("/stats/finances", sq), metric: "overview-paid" }),
      StatTile({ label: "Complétion", value: `${o.completion} %`, hint: "tomes parus possédés", href: href("/stats/progression", sq) }),
    ]),
    h("div", { class: "stats-cols" },
      card(null, BarChart({ title: "Tomes ajoutés par mois", data: monthly(s.timeline, "acquired", ctx), valueLabel: "Tomes ajoutés" })),
      readCard(BarChart({ title: "Tomes lus par mois", data: monthly(s.timeline, "read", ctx), valueLabel: "Tomes lus" }))),
    card(null, HBars({ title: "Séries les plus fournies", rows: (s.by_series || []).slice().sort((a, b) => b.owned - a.owned).map((r) => ({ label: r.name, value: r.owned, sub: `${r.read} lus · ${r.missing} manquants`, href: serieLink(r) })), limit: 8 })),
  ];
}

// ------------------------------------------------------------------ Collection
export function collection(s) {
  const c = s.collection;
  return [
    tiles([
      StatTile({ label: "Tomes possédés", value: num(c.owned), hint: `${plural(c.editions, "édition")} dont ${num(c.complete_editions)} ${c.complete_editions > 1 ? "complètes" : "complète"}`, href: "#/collection" }),
      StatTile({ label: "Coffrets", value: num(c.boxes), href: href("/collection", { q: "coffret:oui" }) }),
      StatTile({ label: "Manquants (parus)", value: num(c.missing), tag: tagEst(), hint: eur0(c.missing_cost), href: "#/achats/a-completer" }),
      StatTile({ label: "À paraître", value: num(c.upcoming), tag: tagEst(), hint: eur0(c.upcoming_cost), href: "#/achats/calendrier" }),
      StatTile({ label: "Valeur de la collection", value: eur0(c.value_new), tag: tagPublic(), hint: `occasion ≈ ${eur0(c.value_used)}` }),
      StatTile({ label: "Prix moyen d'un tome", value: eur(c.average_price), tag: tagPublic() }),
      StatTile({ label: "Pages", value: num(c.pages), hint: `${num(Math.round((c.shelf_cm || 0) / 10) / 10)} m d'étagère` }),
      StatTile({ label: "Prêtés", value: num(c.loans), href: href("/collection", { q: "pret:oui" }) }),
    ]),
    card(null, HBars({ title: "Éditions par statut de parution", rows: (c.by_status || []).map((r) => ({ label: r.label, value: r.count, href: q("statut", r.label) })) })),
    SectionHead({ title: "Par série" }),
    SortTable({ caption: "Statistiques par série", columns: stdColumns("Série").filter((col) => col.key !== "series_count"), rows: s.by_series || [], link: serieLink, sort: { key: "owned" } }),
  ];
}

// ------------------------------------------------------------------ Lecture
export function lecture(s, ctx) {
  const r = s.reading;
  const rs = ctx.extras.reading?.stats || {};
  const pace = Number(rs.pace_per_month) || 0;
  const nodes = [
    tiles([
      StatTile({ label: ctx.filters.from ? "Lus sur la période" : "Tomes lus", value: num(ctx.filters.from ? r.read_in_period : r.read), hint: `${r.read_rate} % de la collection lue`, href: href("/collection", { q: "lu:oui" }) }),
      StatTile({ label: "Pile à lire", value: num(r.to_read), tag: tagPublic(), hint: eur0(r.to_read_value), href: href("/collection", { q: "lu:non" }) }),
      StatTile({ label: "Rythme", value: pace ? `${num(Math.round(pace * 10) / 10)} / mois` : "—", hint: "moyenne des 12 derniers mois" }),
      StatTile({ label: "Durée estimée de la pile", value: pace && rs.months_to_clear ? plural(Math.ceil(rs.months_to_clear), "mois", "mois") : "—", hint: pace ? "au rythme actuel" : "aucune lecture datée récente" }),
      StatTile({ label: "Pages lues", value: num(r.pages_read) }),
    ]),
    goalCard(ctx),
    readCard(BarChart({ title: "Tomes lus par mois", data: monthly(r.by_month, "read", ctx), valueLabel: "Tomes lus" })),
    h("div", { class: "stats-cols" },
      card(null, HBars({ title: "Lecture par auteur", tone: "read", rows: (s.by_author || []).filter((a) => a.owned).sort((a, b) => b.read - a.read).map((a) => ({ label: a.name, value: a.read, valueText: `${num(a.read)} / ${num(a.owned)}`, sub: `${a.read_rate} % lus · ${a.to_read} à lire`, href: q("auteur", a.name) })) })),
      card(null, HBars({ title: "Lecture par genre", tone: "read", rows: (s.by_kind || []).filter((a) => a.owned).sort((a, b) => b.read - a.read).map((a) => ({ label: a.name, value: a.read, valueText: `${num(a.read)} / ${num(a.owned)}`, sub: `${a.read_rate} % lus · ${a.to_read} à lire`, href: q("genre", a.name) })) }))),
  ];
  return nodes;
}

function goalCard(ctx) {
  const year = currentMonth().slice(0, 4);
  const goal = Number(ctx.extras.goal) || 0;
  const done = ctx.extras.year?.reading?.read_in_period ?? 0;
  const field = input({ type: "number", min: "1", max: "5000", step: "1", inputmode: "numeric", value: goal || "", name: "goal" });
  const save = Button({ label: goal ? "Modifier" : "Fixer l'objectif", size: "small", onClick: () => ctx.saveGoal(Number(field.value) || 0, save) });
  const body = [];
  if (goal) {
    const [y, m] = currentMonth().split("-").map(Number);
    const left = Math.max(0, goal - done);
    const monthsLeft = 12 - m + 1;
    body.push(h("p", { class: "widget-figure" }, h("span", { class: "stat-value", text: `${num(done)} / ${num(goal)}` }), h("span", { class: "muted", text: ` tomes lus en ${y}` })),
      Meter({ value: Math.min(done, goal), max: goal, tone: "read", label: `Objectif ${y} : ${done} sur ${goal}` }),
      h("p", { class: "small muted", text: left ? `Encore ${plural(left, "tome")}, soit environ ${num(Math.ceil(left / monthsLeft))} par mois d'ici la fin de l'année.` : "Objectif atteint." }));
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
  const nodes = [
    Notice({ text: "Payé = montants réellement débités (registre des dépenses). Estimé = prix moyen ou public d'un tome pas encore acheté. Prix public = valeur neuve. Ces trois montants ne s'additionnent jamais." }),
    tiles([
      StatTile({ label: ctx.filters.from ? "Payé sur la période" : "Payé (total)", value: eur(f.paid), tag: tagPaid(), hint: `${plural(f.lines, "ligne")} · achats ${eur0(f.purchases)} + port ${eur0(f.shipping)} − remb. ${eur0(f.refunds)}`, metric: "stats-paid" }),
      StatTile({ label: "Engagé (commandes en cours)", value: eur(f.committed), hint: `${plural(f.preorders, "précommande comprise", "précommandes comprises")} · débité à réception`, href: "#/achats" }),
      StatTile({ label: "Prévu (12 mois)", value: eur0(forecast), tag: tagEst(), hint: b ? `ce mois-ci ${eur0(b.estimated)}` : "sorties suivies", href: "#/achats/calendrier" }),
      StatTile({ label: "Remboursé", value: eur(f.refunds) }),
      StatTile({ label: "Revente", value: eur(f.resale), hint: "à part du payé" }),
      StatTile({ label: "Prix moyen payé", value: eur(f.average_paid), tag: tagPaid(), hint: plural(f.paid_volumes, "tome payé", "tomes payés") }),
      StatTile({ label: "Coût pour compléter", value: eur0(c.missing_cost), tag: tagEst(), hint: plural(c.missing, "tome manquant", "tomes manquants"), href: "#/achats/a-completer" }),
      StatTile({ label: "Valeur de la collection", value: eur0(c.value_new), tag: tagPublic() }),
    ]),
  ];
  if (b && Number(b.budget) > 0) {
    nodes.push(card(`Budget de ${longMonth(b.month)} (hors filtres)`, Split({ label: "Budget du mois", total: b.budget, format: (v) => eur(v), parts: [
      { key: "paid", label: "Payé", value: b.paid, pattern: "solid", tone: "owned" },
      // même « engagé » que /api/budget/overview, la page Budget et l'accueil (précommandes du mois seulement)
      { key: "committed", label: "Engagé (commandes et précommandes du mois)", value: b.committed, pattern: "hatch", tone: "ordered" },
      { key: "estimated", label: "Prévu (sorties, prix estimés)", value: b.estimated, pattern: "dots", tone: "unreleased" },
    ] }), h("p", { class: "small muted", text: `Budget ${eur(b.budget)} · reste après payé et engagé : ${eur(b.available)}.` })));
  }
  nodes.push(card(null, BarChart({ title: "Payé par mois", data: monthly(f.by_month, "paid", ctx), format: eur0, valueLabel: "Payé" })));
  const shops = byShop(ctx.extras.ledger, ctx.filters);
  nodes.push(h("div", { class: "stats-cols" },
    card(null, HBars({ title: "Payé par boutique", rows: shops.map((r) => ({ label: r.shop, value: r.paid, valueText: eur(r.paid), sub: plural(r.lines, "ligne") })), emptyText: "Aucune dépense enregistrée sur la période." })),
    card(null, HBars({ title: "Séries où vous dépensez le plus", rows: (f.top_series || []).map((r) => ({ label: r.name, value: r.paid, valueText: eur(r.paid), href: serieLink(r) })) }))));
  return nodes;
}

/** Agrégat par boutique depuis les lignes du registre (filtre éditeur/genre/série appliqué ici). */
function byShop(ledger, filters) {
  const rows = new Map();
  for (const l of ledger?.lines || []) {
    if (filters.serie && l.series_id !== filters.serie) continue;
    if (filters.editeur || filters.genre) {
      const s = l.series_id ? store.series(l.series_id) : null;
      if (!s) continue;
      if (filters.editeur && !s.publishers.includes(filters.editeur)) continue;
      if (filters.genre && !s.kinds.includes(filters.genre)) continue;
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
function dimension(rows, first, field) {
  return [
    card(null, HBars({ title: `${first}s les plus présents`, rows: rows.map((r) => ({ label: r.name, value: r.owned, sub: `${plural(r.series_count, "série")} · ${r.read_rate} % lus`, href: q(field, r.name) })) })),
    SortTable({ caption: `Statistiques par ${first.toLowerCase()}`, columns: stdColumns(first), rows, link: (r) => q(field, r.name), sort: { key: "owned" } }),
  ];
}
export const auteurs = (s) => dimension(s.by_author || [], "Auteur", "auteur");
export const editeurs = (s) => dimension(s.by_publisher || [], "Éditeur", "editeur");
export const genres = (s) => dimension(s.by_kind || [], "Genre", "genre");
export function editions(s) {
  const rows = (s.by_edition || []).map((r) => {
    const e = store.edition(r.edition_id);
    const label = e?.edition && !/^[ÉE]dition simple$/i.test(e.edition) ? `${r.name} · ${e.edition}` : r.name;
    return { ...r, label, publisher: e?.publisher || "—" };
  });
  return [SortTable({ caption: "Statistiques par édition", rows, link: serieLink, sort: { key: "owned" }, columns: [
    { key: "label", label: "Édition" }, { key: "publisher", label: "Éditeur" },
    ...stdColumns("").slice(2),
  ] })];
}

// ------------------------------------------------------------------ Temps
export function temps(s, ctx) {
  const note = ctx.filters.from ? null : h("p", { class: "stats-legend-note", text: "Sans période choisie : 24 derniers mois. Choisissez « Personnalisée » pour remonter plus loin." });
  return [
    note,
    h("div", { class: "stats-cols" },
      card(null, BarChart({ title: "Tomes ajoutés par mois", data: monthly(s.timeline, "acquired", ctx), valueLabel: "Ajoutés" })),
      readCard(BarChart({ title: "Tomes lus par mois", data: monthly(s.timeline, "read", ctx), valueLabel: "Lus" })),
      card(null, BarChart({ title: "Payé par mois", data: monthly(s.timeline, "paid", ctx), format: eur0, valueLabel: "Payé" })),
      card(null, BarChart({ title: "Tomes possédés parus par mois", data: monthly(s.timeline, "released", ctx), valueLabel: "Parus" }))),
    SectionHead({ title: "Par année" }),
    SortTable({ caption: "Statistiques par année", rows: s.by_year || [], sort: { key: "year", dir: "desc" }, link: (r) => href("/stats/apercu", { periode: "perso", du: `${r.year}-01`, au: `${r.year}-12` }), columns: [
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
    tiles([
      StatTile({ label: "Complétion", value: `${p.completion} %`, hint: "tomes parus possédés, séries suivies" }),
      StatTile({ label: "Éditions complètes", value: num(s.collection.complete_editions), hint: `sur ${num(s.collection.editions)}` }),
    ]),
    h("div", { class: "stats-cols" },
      card(null, HBars({ title: "Éditions par taux de complétion", rows: (p.distribution || []).map((d) => ({ label: d.label, value: d.count })) })),
      card(null, HBars({ title: "Les plus proches de la fin", tone: "missing", rows: (p.closest_to_complete || []).map((r) => ({ label: r.label, value: r.completion, valueText: `${r.completion} %`, sub: `manque ${plural(r.missing, "tome")} · ${eur(r.missing_cost)} estimés`, href: serieLink(r) })) }))),
    card(null, BarChart({ title: "Tomes possédés (cumul en fin de mois)", data: cumul.map((d, i) => ({ ...d, highlight: i === cumul.length - 1 })), valueLabel: "Possédés", summary: cumul.length ? `Tomes possédés : de ${num(cumul[0].value)} à ${num(cumul.at(-1).value)} sur la période.` : undefined })),
  ];
}

export { month };
