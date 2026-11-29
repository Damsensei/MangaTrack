/* Graphiques sobres et accessibles du front 4.0 (SVG/HTML maison, aucune dépendance).
   Règles (docs/DESIGN-SYSTEM.md §7, graphiste A.1) : barres ≤ 48 px, hauteur fixe 200 px,
   libellés 12 px jamais mis à l'échelle (le SVG est redessiné à la largeur réelle, viewBox 1:1),
   valeurs inscrites, grille --border, série par défaut --st-owned, mise en avant --brand.
   Accessibilité : chaque graphique a un titre, un résumé (aria-label) et ses valeurs en texte
   (tableau dépliable) ; une catégorie se distingue par un motif + un libellé, jamais par la
   seule couleur. Styles : app/static/v4/css/pages/stats.css (classes chart-*, hbar*, split*). */

import { h } from "./core/ui.js";
import { num } from "./core/format.js";

const SVG_NS = "http://www.w3.org/2000/svg";
const BAR_MAX = 48;
const LABEL_PX = 12;
const svg = (tag, attrs = {}) => {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== undefined && v !== null) el.setAttribute(k, String(v));
  return el;
};

/** Graduation « ronde » au-dessus du maximum (1, 2, 2,5, 5 × 10^n). */
function niceMax(max) {
  if (max <= 0) return 1;
  const p = 10 ** Math.floor(Math.log10(max));
  for (const m of [1, 2, 2.5, 5, 10]) if (m * p >= max) return m * p;
  return 10 * p;
}

/** Largeur approximative d'un texte de 12 px (évite de mesurer le DOM à chaque barre). */
const textWidth = (s) => String(s).length * 6.6 + 4;

/** Tableau des valeurs (texte), replié : lecteurs d'écran, copie, vérification. */
function dataTable(caption, rows, valueHead, format) {
  return h("details", { class: "disclosure chart-data" },
    h("summary", { text: "Voir les valeurs" }),
    h("div", { class: "table-wrap" }, h("table", { class: "table" },
      h("caption", { class: "sr-only", text: caption }),
      h("thead", {}, h("tr", {}, h("th", { scope: "col", text: "Libellé" }), h("th", { scope: "col", class: "num", text: valueHead }))),
      h("tbody", {}, rows.map((r) => h("tr", {}, h("th", { scope: "row", text: r.title || r.label }), h("td", { class: "num", text: format(r.value) })))))));
}

/**
 * Histogramme vertical : BarChart({ title, data: [{ label, value, title?, highlight? }], format,
 * valueLabel, emptyText, summary }). Hauteur fixe 200 px ; redessiné à chaque changement de largeur.
 */
export function BarChart({ title, data = [], format = num, valueLabel = "Valeur", emptyText = "Aucune donnée sur la période.", summary } = {}) {
  const fig = h("figure", { class: "chart" }, h("figcaption", { class: "chart-title", text: title }));
  if (!data.length || data.every((d) => !d.value)) {
    fig.append(h("p", { class: "chart-empty muted", text: emptyText }));
    return fig;
  }
  const max = Math.max(...data.map((d) => d.value));
  const peak = data.find((d) => d.value === max);
  const total = data.reduce((t, d) => t + (Number(d.value) || 0), 0);
  const label = summary || `${title}. ${data.length} valeurs, maximum ${format(max)} (${peak.title || peak.label}), total ${format(total)}.`;
  const host = h("div", { class: "chart-host", role: "img", "aria-label": label });
  fig.append(host, dataTable(title, data, valueLabel, format));

  const H = 200;
  const top = 18;
  const bottom = 22;
  const scale = niceMax(max);
  const axisW = Math.max(28, textWidth(format(scale)));
  let lastWidth = 0;

  function draw(width) {
    if (!width || Math.abs(width - lastWidth) < 2) return;
    lastWidth = width;
    const plotW = Math.max(40, width - axisW);
    const slot = plotW / data.length;
    const barW = Math.max(2, Math.min(BAR_MAX, slot * 0.7));
    const plotH = H - top - bottom;
    const root = svg("svg", { width, height: H, viewBox: `0 0 ${width} ${H}`, class: "chart-svg", "aria-hidden": "true", focusable: "false" });
    // grille horizontale + graduations
    for (const f of [0, 0.5, 1]) {
      const y = top + plotH - f * plotH;
      root.append(svg("line", { x1: axisW, x2: width, y1: y, y2: y, class: f ? "chart-grid" : "chart-axis" }));
      const t = svg("text", { x: axisW - 6, y: y + 4, "text-anchor": "end", class: "chart-text" });
      t.textContent = format(scale * f);
      root.append(t);
    }
    // étiquettes de l'axe X : pas assez de place → une sur `step`
    const widest = Math.max(...data.map((d) => textWidth(d.label)));
    const step = Math.max(1, Math.ceil(widest / slot));
    const valueFits = data.every((d) => textWidth(format(d.value)) <= slot);
    data.forEach((d, i) => {
      const cx = axisW + slot * i + slot / 2;
      const bh = Math.max(d.value > 0 ? 1 : 0, (d.value / scale) * plotH);
      const rect = svg("rect", { x: cx - barW / 2, y: top + plotH - bh, width: barW, height: bh, rx: 2, class: d.highlight ? "chart-bar is-hl" : "chart-bar" });
      const tip = svg("title");
      tip.textContent = `${d.title || d.label} : ${format(d.value)}`;
      rect.append(tip);
      root.append(rect);
      if (d.value > 0 && (valueFits || d === peak || d.highlight)) {
        const v = svg("text", { x: cx, y: top + plotH - bh - 4, "text-anchor": "middle", class: "chart-text chart-value" });
        v.textContent = format(d.value);
        root.append(v);
      }
      if (i % step === 0) {
        const t = svg("text", { x: cx, y: H - 6, "text-anchor": "middle", class: "chart-text" });
        t.textContent = d.label;
        root.append(t);
      }
    });
    host.replaceChildren(root);
  }
  const ro = new ResizeObserver((entries) => draw(Math.floor(entries[0].contentRect.width)));
  ro.observe(host);
  // Premier tracé dès l'insertion (sans attendre l'observateur : captures, tests).
  requestAnimationFrame(() => draw(Math.floor(host.getBoundingClientRect().width)));
  return fig;
}

/**
 * Barres horizontales (catégories) : HBars({ title, rows: [{ label, value, href, sub, valueText }],
 * format, tone: "owned"|"read"|"ordered"|"missing", limit }). HTML pur : libellé, barre, valeur écrite.
 */
export function HBars({ title, rows = [], format = num, tone = "owned", limit = 10, emptyText = "Aucune donnée." } = {}) {
  const fig = h("figure", { class: "chart" }, title ? h("figcaption", { class: "chart-title", text: title }) : null);
  const shown = rows.slice(0, limit);
  if (!shown.length) { fig.append(h("p", { class: "chart-empty muted", text: emptyText })); return fig; }
  const max = Math.max(1, ...shown.map((r) => r.value));
  fig.append(h("ul", { class: "hbars", dataset: { tone } }, shown.map((r) => {
    const content = [
      h("span", { class: "hbar-label" }, h("span", { class: "truncate", text: r.label }), r.sub ? h("small", { class: "muted", text: r.sub }) : null),
      h("span", { class: "hbar-track", "aria-hidden": "true" }, h("span", { class: "hbar-fill", vars: { "--p": Math.round((r.value / max) * 100) } })),
      h("span", { class: "hbar-value num", text: r.valueText ?? format(r.value) }),
    ];
    return h("li", {}, r.href ? h("a", { class: "hbar", href: r.href }, content) : h("div", { class: "hbar" }, content));
  })));
  return fig;
}

/**
 * Répartition d'un total (payé / engagé / prévu…) : Split({ label, parts: [{ key, label, value,
 * pattern: "solid"|"hatch"|"dots"|"outline", tone }], total, format, over }).
 * Chaque part = motif + libellé + montant écrit (lisible en niveaux de gris).
 */
export function Split({ label, parts = [], total, format = num, compact = false } = {}) {
  const sum = parts.reduce((t, p) => t + Math.max(0, p.value || 0), 0);
  const base = Math.max(total || 0, sum, 1);
  const bar = h("div", { class: "split-bar", role: "img", "aria-label": `${label} : ${parts.map((p) => `${p.label} ${format(p.value)}`).join(", ")}${total ? ` sur ${format(total)}` : ""}` },
    parts.filter((p) => p.value > 0).map((p) => h("span", { class: "split-seg", dataset: { pattern: p.pattern || "solid", tone: p.tone || "owned" }, vars: { "--p": ((p.value / base) * 100).toFixed(2) } })));
  if (total && sum > total) bar.dataset.over = "";
  if (total) bar.append(h("span", { class: "split-limit", vars: { "--p": ((total / base) * 100).toFixed(2) }, "aria-hidden": "true" }));
  const legend = h("ul", { class: ["split-legend", compact && "split-legend--compact"] }, parts.map((p) => h("li", { dataset: p.key ? { part: p.key } : {} },
    h("span", { class: "split-swatch", dataset: { pattern: p.pattern || "solid", tone: p.tone || "owned" }, "aria-hidden": "true" }),
    h("span", { class: "split-name", text: p.label }),
    h("span", { class: "split-amount num", dataset: { value: p.value ?? 0 }, text: format(p.value) }))));
  return h("div", { class: "split" }, bar, legend);
}

/** Chiffre clé : StatTile({ label, value, hint, href, tone, tag }). Un lien si `href` (jamais décoratif). */
export function StatTile({ label, value, hint, href, tag, metric } = {}) {
  const content = [
    h("span", { class: "stat-label", text: label }),
    h("span", { class: "stat-value", dataset: metric ? { metric } : {}, text: value }),
    hint || tag ? h("span", { class: "stat-hint" }, tag || null, hint ? h("span", { text: hint }) : null) : null,
  ];
  return href ? h("a", { class: "stat-tile", href }, content) : h("div", { class: "stat-tile" }, content);
}

export { LABEL_PX };
