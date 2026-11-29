/* Tableau triable des statistiques : en-têtes boutons (aria-sort), nombres à droite en
   chiffres tabulaires, première colonne = lien vers la page concernée, affichage par tranches. */

import { Button, h, icon } from "../core/ui.js";
import { num } from "../core/format.js";

/**
 * SortTable({ caption, columns: [{ key, label, num, format, value(row) }], rows, link(row),
 *             sort: { key, dir: "asc"|"desc" }, limit })
 */
export function SortTable({ caption, columns, rows, link, sort = {}, limit = 25 } = {}) {
  const state = { key: sort.key || columns[1]?.key || columns[0].key, dir: sort.dir || "desc", limit };
  const wrap = h("div", { class: "stack-s" });
  const valueOf = (col, row) => (col.value ? col.value(row) : row[col.key]);

  function draw() {
    const col = columns.find((c) => c.key === state.key) || columns[0];
    const sorted = [...rows].sort((a, b) => {
      const x = valueOf(col, a);
      const y = valueOf(col, b);
      const cmp = typeof x === "number" || typeof y === "number" ? (Number(x) || 0) - (Number(y) || 0) : String(x ?? "").localeCompare(String(y ?? ""), "fr");
      return state.dir === "asc" ? cmp : -cmp;
    });
    const head = h("tr", {}, columns.map((c) => {
      const active = c.key === state.key;
      const btn = h("button", { class: "sort-btn", type: "button", on: { click: () => {
        if (state.key === c.key) state.dir = state.dir === "asc" ? "desc" : "asc";
        else { state.key = c.key; state.dir = c.num ? "desc" : "asc"; }
        draw();
        wrap.querySelector(`th[data-key="${c.key}"] .sort-btn`)?.focus();
      } } }, c.label, icon("chevron-down"));
      return h("th", { scope: "col", class: c.num ? "num" : null, dataset: { key: c.key }, "aria-sort": active ? (state.dir === "asc" ? "ascending" : "descending") : null }, btn);
    }));
    const body = sorted.slice(0, state.limit).map((row) => h("tr", {}, columns.map((c, i) => {
      const raw = valueOf(c, row);
      const text = c.format ? c.format(raw, row) : c.num ? num(raw) : String(raw ?? "—");
      if (i === 0) {
        const target = link?.(row);
        return h("th", { scope: "row" }, target ? h("a", { href: target, title: text, text }) : text);
      }
      return h("td", { class: c.num ? "num" : null, text });
    })));
    const more = sorted.length > state.limit
      ? Button({ label: sorted.length - state.limit === 1 ? "Afficher l'autre ligne" : `Afficher les ${num(sorted.length - state.limit)} autres lignes`, size: "small", variant: "ghost", attrs: { class: "btn btn--ghost btn--small sort-table-more" }, onClick: () => { state.limit = Infinity; draw(); } })
      : null;
    wrap.replaceChildren(
      h("div", { class: "table-wrap" }, h("table", { class: "table sort-table" }, h("caption", { class: "sr-only", text: caption }), h("thead", {}, head), h("tbody", {}, body))));
    if (more) wrap.append(more);
  }
  if (!rows.length) wrap.append(h("p", { class: "muted", text: "Aucune ligne pour ces filtres." }));
  else draw();
  return wrap;
}
