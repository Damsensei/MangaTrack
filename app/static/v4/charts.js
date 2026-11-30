/* Graphiques du front 4.0 (SVG/HTML maison, aucune dépendance, CSP stricte : aucune couleur ni
   style écrit dans le balisage, seulement des classes, des attributs data-* et des variables CSS
   posées par le CSSOM).
   Règles (docs/DESIGN-SYSTEM.md §7 et §2 bis) :
   - couleur = rôle : `color: 1..8` → palette catégorielle --viz-N (identité d'une série) ;
     `color: "read"|"owned"|"missing"|"ordered"|"unreleased"|"loan"|"gold"` → jeton d'état --st-*
     (le vert ne signifie que « lu ») ; « Autres » = --viz-other ;
   - marques fines : barres ≤ 24 px à bout arrondi, traits 2 px, écart de 2 px entre segments,
     grille et axes en filets ; texte toujours en encre (--text / --muted), jamais à la couleur
     de la série ; libellés 12 px jamais mis à l'échelle (SVG redessiné à la largeur réelle) ;
   - interaction : info-bulle au survol, au toucher et au clavier (← → Début Fin) ; elle
     n'apporte rien d'exclusif : chaque graphique a son résumé (aria-label) et ses valeurs en
     texte (légende chiffrée ou tableau « Voir les valeurs »).
   Styles : app/static/v4/css/pages/stats.css (classes chart-*, hbar*, split*, donut*, stack*,
   ring*, spark*). Appelants : pages/stats*.js, pages/accueil-widgets.js (Split). */

import { h, icon } from "./core/ui.js";
import { num } from "./core/format.js";

const SVG_NS = "http://www.w3.org/2000/svg";
const BAR_MAX = 24;
const LABEL_PX = 12;
const svg = (tag, attrs = {}) => {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== undefined && v !== null) el.setAttribute(k, String(v));
  return el;
};
const TONES = new Set(["read", "owned", "missing", "ordered", "unreleased", "loan", "gold", "other"]);
/** Attribut de couleur : { "data-c": "3" } (palette) ou { "data-c": "read" } (état). */
function colorAttr(color) {
  if (TONES.has(color)) return String(color);
  const n = Number(color);
  return n >= 1 && n <= 8 ? String(Math.round(n)) : "1";
}
const pct = (v, total) => (total ? Math.round((v / total) * 1000) / 10 : 0);
const pctText = (v, total) => `${num(pct(v, total))} %`;

/** Graduation « ronde » au-dessus du maximum (1, 2, 2,5, 5 × 10^n). */
function niceMax(max) {
  if (max <= 0) return 1;
  const p = 10 ** Math.floor(Math.log10(max));
  for (const m of [1, 2, 2.5, 5, 10]) if (m * p >= max) return m * p;
  return 10 * p;
}

/** Largeur approximative d'un texte de 12 px (évite de mesurer le DOM à chaque barre). */
const textWidth = (s) => String(s).length * 6.6 + 4;

/** État vide soigné : pictogramme + phrase (jamais un graphique à zéro). */
export function ChartEmpty(text = "Aucune donnée sur la période.") {
  return h("p", { class: "chart-empty" }, icon("chart"), h("span", { text }));
}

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
 * Info-bulle d'un graphique : posée dans `host` (position relative), placée par variables CSS
 * (--tx, --ty) et bornée à la largeur du graphique. Valeur en gras d'abord, libellé ensuite.
 */
function tooltip(host) {
  const tip = h("div", { class: "chart-tip", role: "status", "aria-live": "polite", hidden: true });
  host.append(tip);
  return {
    show({ value, label, sub, color }, x, y) {
      tip.replaceChildren(...[
        h("span", { class: "chart-tip-value" }, color ? h("span", { class: "chart-tip-key", dataset: { c: colorAttr(color) }, "aria-hidden": "true" }) : null, h("b", { text: value })),
        h("span", { class: "chart-tip-label", text: label }),
        sub ? h("span", { class: "chart-tip-sub", text: sub }) : null].filter(Boolean)); // replaceChildren(null) écrirait « null »
      tip.hidden = false;
      const w = tip.offsetWidth;
      const max = host.clientWidth;
      const left = Math.min(Math.max(x, w / 2 + 2), Math.max(w / 2 + 2, max - w / 2 - 2));
      tip.style.setProperty("--tx", `${Math.round(left)}px`);
      tip.style.setProperty("--ty", `${Math.round(y)}px`);
    },
    hide() { tip.hidden = true; },
    el: tip,
  };
}

/** Navigation clavier commune : ← → Début Fin sur un hôte focalisable. */
function keyNav(host, count, getIndex, setIndex) {
  host.addEventListener("keydown", (e) => {
    const i = getIndex();
    const next = { ArrowRight: i + 1, ArrowDown: i + 1, ArrowLeft: i - 1, ArrowUp: i - 1, Home: 0, End: count - 1 }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    setIndex(Math.max(0, Math.min(count - 1, next < 0 ? 0 : next)));
  });
}

/** Rectangle à bout arrondi (4 px) en haut, carré sur la ligne de base. */
function barPath(x, y, w, hgt) {
  const r = Math.min(4, w / 2, hgt);
  if (hgt <= 0) return "";
  return `M${x},${y + hgt}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + hgt}Z`;
}

/**
 * Série temporelle (une seule série) : BarChart({ title, data: [{ label, value, title?, highlight? }],
 * format, valueLabel, emptyText, summary, color = 1, kind: "bar"|"area", highlightLabel, hideTitle }).
 * `hideTitle` : titre réservé aux lecteurs d'écran (carte déjà titrée).
 * `highlight` = période en cours (partielle) : barre hachurée de la même teinte + mention en note.
 * `kind: "area"` = courbe 2 px + lavis (cumuls, tendances). Hauteur fixe 200 px.
 */
export function BarChart({ title, data = [], format = num, valueLabel = "Valeur", emptyText = "Aucune donnée sur la période.", summary, color = 1, kind = "bar", highlightLabel = "mois en cours", hideTitle = false } = {}) {
  const c = colorAttr(color);
  const fig = h("figure", { class: "chart", dataset: { c } }, h("figcaption", { class: hideTitle ? "chart-title sr-only" : "chart-title", text: title }));
  if (!data.length || data.every((d) => !d.value)) {
    fig.append(ChartEmpty(emptyText));
    return fig;
  }
  const max = Math.max(...data.map((d) => d.value));
  const peak = data.find((d) => d.value === max);
  const total = data.reduce((t, d) => t + (Number(d.value) || 0), 0);
  const label = summary || `${title}. ${data.length} valeurs, maximum ${format(max)} (${peak.title || peak.label}), total ${format(total)}.`;
  const host = h("div", { class: "chart-host", role: "img", tabindex: "0", "aria-label": `${label} Flèches gauche et droite : détail par période.` });
  const hl = kind === "bar" && data.some((d) => d.highlight);
  fig.append(host);
  if (hl) fig.append(h("p", { class: "chart-note" }, h("span", { class: "chart-swatch chart-swatch--partial", "aria-hidden": "true" }), h("span", { text: `Hachuré : ${highlightLabel} (partiel)` })));
  fig.append(dataTable(title, data, valueLabel, format));

  const H = 200;
  const top = 18;
  const bottom = 22;
  const scale = niceMax(max);
  const axisW = Math.max(28, textWidth(format(scale)));
  const tip = tooltip(host);
  let lastWidth = 0;
  let active = -1;
  let geom = null;
  let canvas = null;

  function draw(width) {
    if (!width || Math.abs(width - lastWidth) < 2) return;
    lastWidth = width;
    const plotW = Math.max(40, width - axisW);
    const slot = plotW / data.length;
    const barW = Math.max(2, Math.min(BAR_MAX, slot - 2, slot * 0.72));
    const plotH = H - top - bottom;
    const root = svg("svg", { width, height: H, viewBox: `0 0 ${width} ${H}`, class: "chart-svg", "aria-hidden": "true", focusable: "false" });
    const defs = svg("defs");
    const patId = `hatch-${Math.random().toString(36).slice(2, 8)}`;
    const pat = svg("pattern", { id: patId, width: 6, height: 6, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" });
    pat.append(svg("rect", { width: 6, height: 6, class: "chart-hatch-bg" }), svg("rect", { width: 3, height: 6, class: "chart-hatch" }));
    defs.append(pat);
    root.append(defs);
    for (const f of [0, 0.5, 1]) {
      const y = top + plotH - f * plotH;
      root.append(svg("line", { x1: axisW, x2: width, y1: y, y2: y, class: f ? "chart-grid" : "chart-axis" }));
      const t = svg("text", { x: axisW - 6, y: y + 4, "text-anchor": "end", class: "chart-text" });
      t.textContent = format(scale * f);
      root.append(t);
    }
    const widest = Math.max(...data.map((d) => textWidth(d.label)));
    const step = Math.max(1, Math.ceil(widest / slot));
    const xs = data.map((d, i) => axisW + slot * i + slot / 2);
    const ys = data.map((d) => top + plotH - Math.max(d.value > 0 ? 1 : 0, (d.value / scale) * plotH));
    const cursor = svg("line", { x1: 0, x2: 0, y1: top, y2: top + plotH, class: "chart-cursor", visibility: "hidden" });
    const marks = [];
    if (kind === "area") {
      const line = xs.map((x, i) => `${i ? "L" : "M"}${x.toFixed(1)},${ys[i].toFixed(1)}`).join("");
      root.append(svg("path", { d: `${line}L${xs.at(-1).toFixed(1)},${top + plotH}L${xs[0].toFixed(1)},${top + plotH}Z`, class: "chart-area" }));
      root.append(cursor);
      root.append(svg("path", { d: line, class: "chart-line" }));
      const last = data.length - 1;
      root.append(svg("circle", { cx: xs[last], cy: ys[last], r: 4, class: "chart-dot" }));
      const v = svg("text", { x: Math.min(xs[last], width - 2), y: ys[last] - 10, "text-anchor": xs[last] > width - 40 ? "end" : "middle", class: "chart-text chart-value" });
      v.textContent = format(data[last].value);
      root.append(v);
      const dot = svg("circle", { cx: 0, cy: 0, r: 5, class: "chart-dot chart-dot--active", visibility: "hidden" });
      root.append(dot);
      marks.push(dot);
    } else {
      root.append(cursor);
      const valueFits = data.every((d) => textWidth(format(d.value)) <= slot);
      data.forEach((d, i) => {
        const bh = top + plotH - ys[i];
        const bar = svg("path", { d: barPath(xs[i] - barW / 2, ys[i], barW, bh), class: d.highlight ? "chart-bar is-partial" : "chart-bar" });
        // Motif hachuré : posé par le CSSOM (un attribut fill perdrait contre la règle CSS de la série).
        if (d.highlight) bar.style.setProperty("fill", `url(#${patId})`);
        marks.push(bar);
        root.append(bar);
        if (d.value > 0 && (valueFits || d === peak || d.highlight)) {
          const v = svg("text", { x: xs[i], y: ys[i] - 4, "text-anchor": "middle", class: "chart-text chart-value" });
          v.textContent = format(d.value);
          root.append(v);
        }
      });
    }
    data.forEach((d, i) => {
      if (i % step !== 0) return;
      const t = svg("text", { x: xs[i], y: H - 6, "text-anchor": "middle", class: "chart-text" });
      t.textContent = d.label;
      root.append(t);
    });
    // Zone de survol : toute la hauteur du tracé (on vise une date, pas un trait de 2 px).
    root.append(svg("rect", { x: axisW, y: 0, width: plotW, height: H, class: "chart-hit" }));
    geom = { xs, ys, slot, axisW, cursor, marks };
    canvas = root;
    host.replaceChildren(root, tip.el);
    if (active >= 0) setActive(active);
  }

  function setActive(i) {
    if (!geom) return;
    active = i;
    geom.marks.forEach((m) => m.classList?.remove("is-active"));
    if (kind === "area") {
      const dot = geom.marks[0];
      dot.setAttribute("cx", geom.xs[i]); dot.setAttribute("cy", geom.ys[i]); dot.setAttribute("visibility", "visible");
    } else geom.marks[i]?.classList.add("is-active");
    geom.cursor.setAttribute("x1", geom.xs[i]); geom.cursor.setAttribute("x2", geom.xs[i]);
    geom.cursor.setAttribute("visibility", kind === "area" ? "visible" : "hidden");
    const d = data[i];
    tip.show({ value: format(d.value), label: d.title || d.label, sub: d.highlight ? `${highlightLabel} (partiel)` : null, color: c }, geom.xs[i], geom.ys[i] - 10);
  }
  function clear() {
    active = -1;
    tip.hide();
    if (!geom) return;
    geom.marks.forEach((m) => m.classList?.remove("is-active"));
    if (kind === "area") geom.marks[0].setAttribute("visibility", "hidden");
    geom.cursor.setAttribute("visibility", "hidden");
  }
  host.addEventListener("pointermove", (e) => {
    if (!geom || !canvas) return;
    const x = e.clientX - canvas.getBoundingClientRect().left;
    const i = Math.max(0, Math.min(data.length - 1, Math.floor((x - geom.axisW) / geom.slot)));
    if (x >= geom.axisW - 4 && i !== active) setActive(i);
  });
  host.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse" && document.activeElement !== host) clear(); });
  host.addEventListener("focus", () => setActive(active >= 0 ? active : data.length - 1));
  host.addEventListener("blur", clear);
  keyNav(host, data.length, () => active, setActive);

  const ro = new ResizeObserver((entries) => draw(Math.floor(entries[0].contentRect.width)));
  ro.observe(host);
  // Premier tracé dès l'insertion (sans attendre l'observateur : captures, tests).
  requestAnimationFrame(() => draw(Math.floor(host.getBoundingClientRect().width)));
  return fig;
}

/**
 * Barres horizontales classées (catégories) : HBars({ title, rows: [{ label, value, href, sub, valueText }],
 * format, tone: "owned"|"read"|"ordered"|"missing", color: 1..8, limit }). HTML pur : libellé,
 * barre, valeur écrite. `color` (palette) l'emporte sur `tone` (état).
 */
export function HBars({ title, rows = [], format = num, tone = "owned", color, limit = 10, emptyText = "Aucune donnée." } = {}) {
  const fig = h("figure", { class: "chart" }, title ? h("figcaption", { class: "chart-title", text: title }) : null);
  const shown = rows.slice(0, limit);
  if (!shown.length || shown.every((r) => !r.value)) { fig.append(ChartEmpty(emptyText)); return fig; }
  const max = Math.max(1, ...shown.map((r) => r.value));
  fig.append(h("ul", { class: "hbars", dataset: { tone, c: color ? colorAttr(color) : undefined } }, shown.map((r) => {
    const content = [
      h("span", { class: "hbar-label" }, h("span", { class: "truncate", text: r.label }), r.sub ? h("small", { class: "muted", text: r.sub }) : null),
      h("span", { class: "hbar-track", "aria-hidden": "true" }, h("span", { class: "hbar-fill", vars: { "--p": Math.max(r.value > 0 ? 1 : 0, Math.round((r.value / max) * 100)) } })),
      h("span", { class: "hbar-value num", text: r.valueText ?? format(r.value) }),
    ];
    return h("li", {}, r.href ? h("a", { class: "hbar", href: r.href }, content) : h("div", { class: "hbar" }, content));
  })));
  if (rows.length > limit) fig.append(h("p", { class: "chart-note", text: `${num(limit)} premiers sur ${num(rows.length)}.` }));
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

/**
 * Barre empilée 100 % (une répartition, ≤ 8 parts) : StackBar({ title, parts: [{ label, value,
 * color: 1..8|état, pattern: "solid"|"hatch"|"dots", href, sub }], format, total, ticks, caption }).
 * Écart de 2 px entre segments ; légende chiffrée (valeur + part) dont chaque ligne est
 * focalisable et met son segment en avant ; info-bulle au survol d'un segment.
 * `ticks: [{ at: 0..1, label }]` ajoute une règle graduée sous la barre (longueur d'étagère).
 */
export function StackBar({ title, parts = [], format = num, total, ticks, caption, emptyText = "Aucune donnée." } = {}) {
  const fig = h("figure", { class: "chart stack" }, title ? h("figcaption", { class: "chart-title", text: title }) : null);
  const shown = parts.filter((p) => p.value > 0);
  const sum = shown.reduce((t, p) => t + p.value, 0);
  if (!sum) { fig.append(ChartEmpty(emptyText)); return fig; }
  const base = Math.max(total || 0, sum);
  const host = h("div", { class: "stack-host" });
  const tip = tooltip(host);
  const segs = shown.map((p) => h("span", { class: "stack-seg", dataset: { c: colorAttr(p.color), pattern: p.pattern || "solid" }, vars: { "--p": ((p.value / base) * 100).toFixed(3) } }));
  const bar = h("div", { class: "stack-bar", role: "img", "aria-label": `${title || caption || "Répartition"} : ${shown.map((p) => `${p.label} ${format(p.value)} (${pctText(p.value, sum)})`).join(", ")}.` }, segs);
  host.append(bar, tip.el);
  if (ticks?.length) {
    host.append(h("div", { class: "stack-ticks", "aria-hidden": "true" }, ticks.map((t) => h("span", { class: "stack-tick", vars: { "--p": (t.at * 100).toFixed(2) }, dataset: { edge: t.at > 0.92 ? "end" : t.at < 0.04 ? "start" : undefined } }, h("span", { text: t.label })))));
  }
  const focusSeg = (i, on) => {
    segs.forEach((s, j) => s.classList.toggle("is-dim", on && j !== i));
    if (!on) { tip.hide(); return; }
    const seg = segs[i];
    const p = shown[i];
    tip.show({ value: format(p.value), label: p.label, sub: pctText(p.value, sum), color: p.color }, seg.offsetLeft + seg.offsetWidth / 2, seg.offsetTop - 6);
  };
  segs.forEach((s, i) => {
    s.addEventListener("pointerenter", () => focusSeg(i, true));
    s.addEventListener("pointerleave", () => focusSeg(i, false));
  });
  const legend = h("ul", { class: "chart-legend" }, shown.map((p, i) => {
    const inner = [
      h("span", { class: "chart-swatch", dataset: { c: colorAttr(p.color), pattern: p.pattern || "solid" }, "aria-hidden": "true" }),
      h("span", { class: "chart-legend-name" }, h("span", { text: p.label }), p.sub ? h("small", { class: "muted", text: p.sub }) : null),
      h("span", { class: "chart-legend-value num", text: format(p.value) }),
      h("span", { class: "chart-legend-pct num", text: pctText(p.value, sum) }),
    ];
    const row = p.href ? h("a", { class: "chart-legend-row", href: p.href }, inner) : h("span", { class: "chart-legend-row", tabindex: "0" }, inner);
    row.addEventListener("pointerenter", () => focusSeg(i, true));
    row.addEventListener("pointerleave", () => focusSeg(i, false));
    row.addEventListener("focus", () => focusSeg(i, true));
    row.addEventListener("blur", () => focusSeg(i, false));
    return h("li", {}, row);
  }));
  fig.append(host, legend);
  return fig;
}

/** Arc de couronne entre deux angles (radians, 0 = midi, sens horaire). */
function arcPath(cx, cy, r0, r1, a0, a1) {
  const pt = (r, a) => [cx + r * Math.sin(a), cy - r * Math.cos(a)];
  const large = a1 - a0 > Math.PI ? 1 : 0;
  const [x0, y0] = pt(r1, a0); const [x1, y1] = pt(r1, a1);
  const [x2, y2] = pt(r0, a1); const [x3, y3] = pt(r0, a0);
  return `M${x0},${y0}A${r1},${r1} 0 ${large} 1 ${x1},${y1}L${x2},${y2}A${r0},${r0} 0 ${large} 0 ${x3},${y3}Z`;
}

/**
 * Anneau de répartition (part d'un tout, ≤ 6 parts lisibles) : Donut({ title, parts: [{ label,
 * value, color, href, sub }], format, centerLabel, max = 6, otherLabel }).
 * Au-delà de `max`, la queue est regroupée en « Autres » (neutre). Le centre affiche le total,
 * ou la part survolée / focalisée (légende au clavier). Couleurs : `color` de chaque part
 * (suivre l'entité, pas son rang), sinon ordre de la palette.
 */
export function Donut({ title, parts = [], format = num, centerLabel = "au total", max = 6, otherLabel = "Autres", emptyText = "Aucune donnée." } = {}) {
  const fig = h("figure", { class: "chart donut" }, title ? h("figcaption", { class: "chart-title", text: title }) : null);
  let list = parts.filter((p) => p.value > 0).map((p, i) => ({ ...p, color: p.color ?? (i % 8) + 1 }));
  const sum = list.reduce((t, p) => t + p.value, 0);
  if (!sum) { fig.append(ChartEmpty(emptyText)); return fig; }
  if (list.length > max) {
    const rest = list.slice(max - 1);
    list = [...list.slice(0, max - 1), { label: otherLabel, value: rest.reduce((t, p) => t + p.value, 0), color: "other", sub: `${num(rest.length)} autres`, title: rest.map((p) => p.label).join(", ") }];
  }
  const S = 168; const c = S / 2; const r1 = c - 2; const r0 = r1 - 26;
  const root = svg("svg", { width: S, height: S, viewBox: `0 0 ${S} ${S}`, class: "donut-svg", "aria-hidden": "true", focusable: "false" });
  const gap = list.length > 1 ? 0.012 : 0; // ≈ 2 px d'écart au rayon moyen
  let a = 0;
  const arcs = list.map((p) => {
    const span = (p.value / sum) * Math.PI * 2;
    const a0 = a + gap; const a1 = Math.max(a0 + 0.001, a + span - gap);
    a += span;
    const path = list.length === 1
      ? svg("path", { d: `${arcPath(c, c, r0, r1, 0, Math.PI)}${arcPath(c, c, r0, r1, Math.PI, Math.PI * 2 - 0.0001)}`, class: "donut-arc", "data-c": colorAttr(p.color) })
      : svg("path", { d: arcPath(c, c, r0, r1, a0, a1), class: "donut-arc", "data-c": colorAttr(p.color) });
    root.append(path);
    return path;
  });
  const centerValue = h("span", { class: "donut-value num", text: format(sum) });
  const centerSub = h("span", { class: "donut-sub", text: centerLabel });
  const center = h("div", { class: "donut-center", "aria-hidden": "true" }, centerValue, centerSub);
  const ring = h("div", { class: "donut-ring", role: "img", "aria-label": `${title || "Répartition"} : ${list.map((p) => `${p.label} ${format(p.value)} (${pctText(p.value, sum)})`).join(", ")}.` }, root, center);
  const focus = (i, on) => {
    arcs.forEach((p, j) => p.classList.toggle("is-dim", on && j !== i));
    if (on) { centerValue.textContent = pctText(list[i].value, sum); centerSub.textContent = list[i].label; }
    else { centerValue.textContent = format(sum); centerSub.textContent = centerLabel; }
  };
  arcs.forEach((p, i) => {
    p.addEventListener("pointerenter", () => focus(i, true));
    p.addEventListener("pointerleave", () => focus(i, false));
  });
  const legend = h("ul", { class: "chart-legend" }, list.map((p, i) => {
    const inner = [
      h("span", { class: "chart-swatch", dataset: { c: colorAttr(p.color) }, "aria-hidden": "true" }),
      h("span", { class: "chart-legend-name", title: p.title || null }, h("span", { class: "truncate", text: p.label }), p.sub ? h("small", { class: "muted", text: p.sub }) : null),
      h("span", { class: "chart-legend-value num", text: format(p.value) }),
      h("span", { class: "chart-legend-pct num", text: pctText(p.value, sum) }),
    ];
    const row = p.href ? h("a", { class: "chart-legend-row", href: p.href }, inner) : h("span", { class: "chart-legend-row", tabindex: "0" }, inner);
    row.addEventListener("pointerenter", () => focus(i, true));
    row.addEventListener("pointerleave", () => focus(i, false));
    row.addEventListener("focus", () => focus(i, true));
    row.addEventListener("blur", () => focus(i, false));
    return h("li", {}, row);
  }));
  fig.append(h("div", { class: "donut-body" }, ring, legend));
  return fig;
}

/**
 * Jauge circulaire (progression vers un objectif, complétion) : Ring({ value, max, label, sub,
 * color = 1, text }). Le centre écrit le pourcentage (ou `text`) ; role="meter".
 */
export function Ring({ value = 0, max = 100, label = "", sub, color = 1, text, size = 120 } = {}) {
  const p = max > 0 ? Math.max(0, Math.min(1, value / max)) : 0;
  const S = size; const c = S / 2; const r = c - 8; const L = 2 * Math.PI * r;
  const root = svg("svg", { width: S, height: S, viewBox: `0 0 ${S} ${S}`, class: "ring-svg", "aria-hidden": "true", focusable: "false" });
  root.append(svg("circle", { cx: c, cy: c, r, class: "ring-track" }));
  if (p > 0) root.append(svg("circle", { cx: c, cy: c, r, class: "ring-fill", "data-c": colorAttr(color), "stroke-dasharray": `${(L * p).toFixed(2)} ${L.toFixed(2)}`, transform: `rotate(-90 ${c} ${c})` }));
  return h("div", { class: "ring", role: "meter", "aria-valuemin": "0", "aria-valuemax": String(max), "aria-valuenow": String(value), "aria-label": label },
    h("div", { class: "ring-dial" }, root, h("span", { class: "ring-value num", "aria-hidden": "true", text: text ?? `${Math.round(p * 100)} %` })),
    sub ? h("p", { class: "ring-sub", text: sub }) : null);
}

/** Mini-courbe (tendance d'un chiffre clé, ~12 points) : Sparkline({ values, color, label }). */
export function Sparkline({ values = [], color = 1, label } = {}) {
  const pts = values.map((v) => Number(v) || 0);
  if (pts.length < 2 || pts.every((v) => v === pts[0] && !v)) return null;
  const W = 120; const H = 32; const pad = 4;
  const lo = Math.min(...pts); const hi = Math.max(...pts); const span = hi - lo || 1;
  const xy = pts.map((v, i) => [(i / (pts.length - 1)) * (W - pad * 2) + pad, H - pad - ((v - lo) / span) * (H - pad * 2)]);
  const line = xy.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join("");
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", class: "spark-svg", "aria-hidden": "true", focusable: "false" });
  root.append(svg("path", { d: `${line}L${xy.at(-1)[0]},${H}L${xy[0][0]},${H}Z`, class: "spark-area" }), svg("path", { d: line, class: "spark-line", "vector-effect": "non-scaling-stroke" }));
  return h("span", { class: "spark", dataset: { c: colorAttr(color) }, role: label ? "img" : null, "aria-label": label || null, "aria-hidden": label ? null : "true" }, root,
    h("span", { class: "spark-dot", vars: { "--y": (xy.at(-1)[1] / H * 100).toFixed(1) } }));
}

/**
 * Chiffre clé : StatTile({ label, value, hint, href, tag, metric, spark, color, sparkLabel }).
 * Un lien si `href` (jamais décoratif). `spark` = valeurs de la mini-courbe (12 derniers mois).
 */
export function StatTile({ label, value, hint, href, tag, metric, spark, color, sparkLabel } = {}) {
  const line = spark ? Sparkline({ values: spark, color: color || 1, label: sparkLabel }) : null;
  const content = [
    h("span", { class: "stat-label" }, color ? h("span", { class: "stat-key", dataset: { c: colorAttr(color) }, "aria-hidden": "true" }) : null, h("span", { text: label })),
    h("span", { class: "stat-value", dataset: metric ? { metric } : {}, text: value }),
    hint || tag ? h("span", { class: "stat-hint" }, tag || null, hint ? h("span", { text: hint }) : null) : null,
    line,
  ];
  const cls = ["stat-tile", line && "stat-tile--spark"];
  return href ? h("a", { class: cls, href }, content) : h("div", { class: cls }, content);
}

export { LABEL_PX };
