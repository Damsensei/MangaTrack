/* Outils partagés par l'espace Statistiques (stats-sections.js, stats-blocks.js) : cartes, mois,
   couleurs stables par entité, et les visualisations réutilisées entre la vue d'ensemble et les
   sections détaillées (état des tomes, longueur d'étagère, payé réel vs valeur estimée).
   Vocabulaire monétaire constant : « payé » (registre, réel), « estimé » (prix d'un tome pas
   encore acheté, ou valeur actuelle estimée), « prix public » (valeur neuve). */

import * as store from "../core/store.js";
import { href } from "../core/router.js";
import { Tag, h } from "../core/ui.js";
import { eur, num, plural } from "../core/format.js";
import { ChartEmpty, StackBar } from "../charts.js";

export const eur0 = (v) => eur(v, { round: true });
export const tagPaid = () => Tag("payé", { tone: "owned", icon: "check", title: "Montant réellement dépensé (registre)" });
export const tagEst = (label = "estimé", title = "Prix estimé : pas une dépense") => Tag(label, { tone: "unreleased", title });
export const tagPublic = () => Tag("prix public", { tone: "unreleased", title: "Valeur neuve au prix public" });
export const card = (title, ...children) => h("section", { class: "card stack-s" }, title ? h("h2", { class: "chart-title", text: title }) : null, ...children);
export const tiles = (list) => h("div", { class: "stat-tiles" }, list);

/** « nov. 26 » (axe) et « novembre 2026 » (titre). */
export function shortMonth(ym) {
  const d = new Date(`${ym}-01T00:00:00`);
  if (Number.isNaN(d.getTime())) return ym;
  return `${d.toLocaleDateString("fr-FR", { month: "short" }).replace(".", "")} ${String(d.getFullYear()).slice(2)}`;
}
export const longMonth = (ym) => { const d = new Date(`${ym}-01T00:00:00`); return Number.isNaN(d.getTime()) ? ym : d.toLocaleDateString("fr-FR", { month: "long", year: "numeric" }); };
export const currentMonth = () => { const t = store.data()?.today || new Date().toISOString().slice(0, 10); return t.slice(0, 7); };

/** Série mensuelle bornée : sans période choisie, les `max` derniers mois seulement. */
export function monthly(rows, key, { filters, max = 24 } = {}) {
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

/** 12 dernières valeurs mensuelles (mini-courbes des chiffres clés). */
export function lastMonths(rows, key, n = 12) {
  const now = currentMonth();
  return (rows || []).filter((r) => /^\d{4}-\d{2}$/.test(r.month) && r.month <= now).slice(-n).map((r) => Number(r[key]) || 0);
}

export const q = (field, value) => href("/collection", { q: `${field}:"${value}"` });
export const serieLink = (row) => (row.series_id ? href("/serie", row.series_id) : null);

/**
 * Couleur stable par entité (genre, éditeur) : rang dans TOUTE la collection (store, non filtrée),
 * pas dans la vue courante — un filtre ne repeint jamais les survivants (« la couleur suit
 * l'entité »). Les `slots` premiers prennent --viz-1..N, les autres « Autres » (neutre).
 */
export function stableColors(key, slots = 5) {
  const counts = new Map();
  for (const s of store.seriesList()) {
    if (!(s.owned > 0)) continue;
    for (const k of s[key] || []) counts.set(k, (counts.get(k) || 0) + s.owned);
  }
  const ranked = [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "fr")).map(([k]) => k);
  return (name) => { const i = ranked.indexOf(name); return i >= 0 && i < slots ? i + 1 : "other"; };
}

/** Parts d'un anneau par entité : couleurs stables (5 teintes + « Autres » = 6 parts au plus). */
export function entityParts(rows, key, field, { value = (r) => r.owned, slots = 5 } = {}) {
  const color = stableColors(key, slots);
  const named = [];
  let other = { label: "Autres", value: 0, color: "other", names: [] };
  for (const r of rows || []) {
    const v = Number(value(r)) || 0;
    if (!v) continue;
    const c = color(r.name);
    if (c === "other") { other.value += v; other.names.push(r.name); } else named.push({ label: r.name, value: v, color: c, href: q(field, r.name), sub: plural(r.series_count, "série") });
  }
  named.sort((a, b) => a.color - b.color);
  if (other.value) other = { ...other, sub: `${num(other.names.length)} ${other.names.length > 1 ? "autres" : "autre"}`, title: other.names.join(", ") };
  return other.value ? [...named, other] : named;
}

// ------------------------------------------------------------------ état des tomes
/** Répartition des tomes par état (sémantique des états : vert = lu, etc.). */
export function statesStack(o, { title } = {}) {
  const owned = Number(o.owned) || 0;
  const read = Math.min(owned, Number(o.read) || 0);
  return StackBar({ title, caption: "État des tomes", parts: [
    { label: "Lus", value: read, color: "read", href: href("/collection", { q: "lu:oui" }) },
    { label: "Possédés à lire", value: Math.max(0, owned - read), color: "owned", href: href("/collection", { q: "lu:non" }) },
    { label: "Manquants (parus)", value: Number(o.missing) || 0, color: "missing", pattern: "hatch", href: href("/collection", { q: "etat:manquant" }) },
    { label: "À paraître", value: Number(o.upcoming) || 0, color: "unreleased", pattern: "dots", href: "#/achats/calendrier" },
  ], emptyText: "Aucun tome suivi pour ces filtres." });
}

// ------------------------------------------------------------------ longueur d'étagère
/** « 8,5 m » (≥ 1 m) ou « 85 cm ». */
export function lengthText(cm) {
  const v = Number(cm) || 0;
  return v >= 100 ? `${num(Math.round(v / 10) / 10)} m` : `${num(Math.round(v))} cm`;
}
/** Pas de graduation de la règle (1 m, 50 cm, 20 cm, 10 cm, 5 m…). */
function rulerStep(total) {
  for (const step of [5, 10, 20, 50, 100, 200, 500, 1000, 2000]) if (total / step <= 8) return step;
  return 5000;
}

/**
 * Bloc « Longueur d'étagère » : chiffre ≈ X,X m + règle graduée colorée par éditeur
 * (tomes possédés × épaisseur moyenne). `shelf_cm` du serveur repose sur une épaisseur estimée
 * d'un tankōbon (≈ 1,6 cm) : la valeur est marquée « estimation ».
 */
export function shelfBlock(s) {
  const c = s.collection || {};
  const cm = Number(c.shelf_cm) || 0;
  const owned = Number(c.owned) || 0;
  if (!cm || !owned) return [ChartEmpty("Aucun tome possédé : l'étagère est vide.")];
  const perVolume = cm / owned;
  const parts = entityParts(s.by_publisher, "publishers", "editeur", { value: (r) => (Number(r.owned) || 0) * perVolume })
    .map((p) => ({ ...p, sub: plural(Math.round(p.value / perVolume), "tome") }));
  const base = Math.max(cm, parts.reduce((t, p) => t + p.value, 0));
  const step = rulerStep(base);
  const ticks = [];
  for (let at = 0; at <= base + 0.01; at += step) ticks.push({ at: at / base, label: lengthText(at).replace(/^0 cm$/, "0") });
  const shelves = Math.round(cm / 80);
  return [
    h("p", { class: "shelf-figure" },
      h("span", { class: "stat-value", dataset: { metric: "shelf" }, text: `≈ ${lengthText(cm)}` }),
      h("span", { class: "muted", text: ` pour ${plural(owned, "tome")}` }), " ",
      tagEst("estimation", `Épaisseur moyenne estimée : ${num(Math.round(perVolume * 10) / 10)} cm par tome`)),
    StackBar({ caption: "Longueur d'étagère par éditeur", parts, format: lengthText, ticks }),
    h("p", { class: "stats-legend-note", text: `Épaisseur moyenne estimée de ${num(Math.round(perVolume * 10) / 10)} cm par tome${shelves >= 1 ? `, soit environ ${plural(shelves, "étagère")} de 80 cm` : ""}.` }),
  ];
}

// ------------------------------------------------------------------ payé réel vs valeur estimée
/**
 * Valeur actuelle estimée de /api/stats (docs/API-V4.md « Payé réel et valeur estimée ») :
 * `finance.estimated_value` (nombre) + `finance.valuation { by_source: { boutique, googlebooks,
 * bareme: { count, value } }, coverage, unknown, owned }`. Absente (ancien serveur) → null, et le
 * bloc est masqué. Tolère aussi { total|value, by_source: [{ source, value, count }] }.
 */
export function valuation(f) {
  const v = f?.estimated_value;
  if (v === undefined || v === null) return null;
  const detail = f.valuation && typeof f.valuation === "object" ? f.valuation : {};
  const obj = typeof v === "object" ? v : {};
  const total = Number(typeof v === "object" ? (v.total ?? v.value ?? v.amount ?? v.estimated_value) : v);
  if (!Number.isFinite(total)) return null;
  let src = obj.by_source ?? detail.by_source ?? [];
  if (!Array.isArray(src)) src = Object.entries(src).map(([source, x]) => (x && typeof x === "object" ? { source, ...x } : { source, value: x }));
  const sources = src.map((r) => ({ source: String(r.source ?? r.label ?? "inconnue"), value: Number(r.value ?? r.amount ?? r.total) || 0, count: Number(r.count ?? r.volumes) || 0 }))
    .filter((r) => r.value > 0).sort((a, b) => b.value - a.value);
  const coverage = Number(detail.coverage ?? obj.coverage);
  return { total, sources, coverage: Number.isFinite(coverage) ? coverage : null };
}

const SOURCE_LABELS = { boutique: "prix neuf relevé en boutique", manuel: "prix saisi pour l’édition", editeur: "tarif éditeur par catégorie (BnF)", googlebooks: "prix catalogue Google Books",
  estimation: "moyenne des prix éditeur (estimé)", bareme: "barème par catégorie (estimé)" };
const sourceLabel = (s) => SOURCE_LABELS[s] || SOURCE_LABELS[s.split(":")[0]] || s.replace(/_/g, " ");

/** Bloc « Payé réel vs valeur estimée » : deux montants distincts, la valeur marquée estimation. */
export function valueBlock(s) {
  const f = s.finance || {};
  const val = valuation(f);
  if (!val) return null;
  const paid = Number(f.paid) || 0;
  if (!paid && !val.total) return [ChartEmpty("Rien à comparer : aucun montant payé ni tome possédé.")];
  const max = Math.max(paid, val.total, 1);
  const diff = val.total - paid;
  const row = (label, amount, c, pattern, tag) => h("div", { class: "vs-row" },
    h("div", { class: "vs-head" }, h("span", { class: "vs-label", text: label }), tag),
    h("div", { class: "vs-line" },
      h("span", { class: "vs-track", "aria-hidden": "true" }, h("span", { class: "vs-fill", dataset: { c, pattern }, vars: { "--p": amount > 0 ? Math.max(1, Math.round((amount / max) * 100)) : 0 } })),
      h("span", { class: "vs-amount num", text: eur0(amount) })));
  return [
    h("div", { class: "vs", role: "group", "aria-label": `Payé réel ${eur0(paid)} ; valeur actuelle estimée ${eur0(val.total)}` },
      row("Payé réel", paid, "1", "solid", tagPaid()),
      row("Valeur actuelle estimée", val.total, "2", "hatch", tagEst("estimation", "Valeur estimée : pas une dépense ni une vente"))),
    h("p", { class: "small muted", text: `${diff >= 0 ? "Écart estimé : +" : "Écart estimé : −"}${eur0(Math.abs(diff))} par rapport au payé (indicatif).` }),
    val.sources.length ? h("ul", { class: "vs-sources", "aria-label": "Sources de l'estimation" }, val.sources.map((r) => h("li", {},
      h("span", { text: `Source : ${sourceLabel(r.source)}` }),
      h("span", { class: "num", text: `${eur0(r.value)}${r.count ? ` · ${plural(r.count, "tome")}` : ""}` })))) : h("p", { class: "stats-legend-note", text: "Source de l'estimation non précisée." }),
    h("p", { class: "stats-legend-note", text: `Valeur fictive au prix public neuf des tomes possédés${val.coverage !== null ? ` ; ${num(Math.round(val.coverage))} % des tomes ont un prix observé, les autres suivent le barème` : ""}. La période choisie ne s'y applique pas.` }),
  ];
}

// ------------------------------------------------------------------ démographie (shōnen, seinen…)
/**
 * Démographies (codes de /api/stats `by_demographic[].name`) dans l'ordre fixe d'affichage ;
 * la couleur suit cet ordre, jamais le rang : 5 publics + « Autre » (violet) + « Inconnu » (neutre).
 */
export const DEMOGRAPHICS = [
  ["shonen", "Shōnen", 1], ["seinen", "Seinen", 2], ["shojo", "Shōjo", 3], ["josei", "Josei", 4], ["kodomo", "Kodomo", 5],
  ["autre", "Autre", 6], ["inconnu", "Inconnu", "other"],
];
const demoKey = (v) => String(v ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z]/g, "");

/**
 * `by_demographic` (/api/stats ; absent = null, bloc masqué) → parts d'anneau dans l'ordre fixe.
 * Ligne : { name: code|"inconnu", label, owned, series_count, … } (forme de by_kind) ; un code non
 * reconnu ou vide compte dans « Inconnu ». `link(code)` → lien de la part (filtre Démographie).
 */
export function demographicParts(raw, link) {
  if (raw === undefined || raw === null) return null;
  let rows = raw;
  if (!Array.isArray(rows)) {
    if (typeof rows !== "object") return null;
    rows = Object.entries(rows).map(([key, x]) => (x && typeof x === "object" ? { key, ...x } : { key, owned: x }));
  }
  const sums = new Map();
  for (const r of rows) {
    let key = demoKey(r.name ?? r.key ?? r.demographic);
    if (!DEMOGRAPHICS.some(([k]) => k === key)) key = "inconnu";
    const cur = sums.get(key) || { value: 0, series: 0, label: null };
    sums.set(key, { value: cur.value + (Number(r.owned ?? r.count ?? r.volumes ?? r.value) || 0), series: cur.series + (Number(r.series_count) || 0), label: cur.label || r.label || null });
  }
  return DEMOGRAPHICS.map(([key, label, color]) => {
    const x = sums.get(key);
    return { label: x?.label || label, value: x?.value || 0, color, sub: x?.series ? plural(x.series, "série") : null, href: link ? link(key) : null };
  });
}
