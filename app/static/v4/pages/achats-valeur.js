/* Achats › Budget — carte « Payé réel » / « Valeur actuelle estimée » (GET /api/valuation?group=).
   Deux montants distincts, jamais additionnés (docs/DECISIONS.md, 29/11) : le payé vient du registre
   (tout l'historique), la valeur est fictive (prix public neuf : boutique → Google Books → barème).
   Chargée à part du reste de l'écran : une valeur lente ou en erreur ne bloque pas le budget du mois. */

import { get } from "../core/api.js";
import { getView, setView } from "../core/state.js";
import { href } from "../core/router.js";
import { Button, ErrorState, Notice, Segmented, Skeleton, Tag, h } from "../core/ui.js";
import { date, eur, num, plural } from "../core/format.js";
import { SOURCES, coverageText, usePrixCss } from "./prix-common.js";

const GROUPS = [{ value: "categorie", label: "Catégorie" }, { value: "serie", label: "Série" }, { value: "editeur", label: "Éditeur" }];
const SHOWN = 12; // lignes visibles avant « Tout afficher »

export function ValueCard() {
  usePrixCss();
  const view = getView("budget-valeur", { group: "categorie" });
  if (!GROUPS.some((g) => g.value === view.group)) view.group = "categorie";
  const host = h("section", { class: "card stack value-card", "aria-labelledby": "valeur-titre", dataset: { testid: "budget-valeur" } },
    h("h3", { id: "valeur-titre", text: "Payé réel et valeur estimée" }), Skeleton({ kind: "lines", count: 4 }));
  const table = h("div", { class: "stack-s" });
  let token = 0;
  let all = false;

  async function load(first = false) {
    const mine = ++token;
    if (!first) table.replaceChildren(Skeleton({ kind: "lines", count: 4 }));
    let res;
    try {
      res = await get(`/api/valuation?group=${view.group}`, { noQueue: true });
    } catch (error) {
      if (mine !== token) return;
      const err = ErrorState({ title: "Valeur estimée indisponible", message: error.message, onRetry: () => load(first) });
      if (first) host.replaceChildren(h("h3", { id: "valeur-titre", text: "Payé réel et valeur estimée" }), err); else table.replaceChildren(err);
      return;
    }
    if (mine !== token) return;
    if (first) drawSummary(res);
    drawTable(res);
  }

  function drawSummary(res) {
    const sources = res.by_source || {};
    const total = SOURCES.reduce((n, [key]) => n + (sources[key]?.count || 0), 0) || 1;
    host.replaceChildren(
      h("h3", { id: "valeur-titre", text: "Payé réel et valeur estimée" }),
      h("div", { class: "value-duo" },
        h("div", { class: "value-stat", dataset: { kind: "paid" } },
          h("span", { class: "stat-label", text: "Payé réel" }),
          h("span", { class: "stat-value num", dataset: { testid: "valeur-paye" }, text: eur(res.paid_total) }),
          h("span", { class: "muted xs", text: "registre des dépenses, tout l'historique" })),
        h("div", { class: "value-stat", dataset: { kind: "value" } },
          h("span", { class: "stat-label" }, "Valeur actuelle estimée ", Tag("estimation", { tone: "unreleased", icon: "info" })),
          h("span", { class: "stat-value num", dataset: { testid: "valeur-estimee" }, text: eur(res.estimated_value) }),
          h("span", { class: "muted xs", dataset: { testid: "valeur-couverture" }, text: `${coverageText(res.coverage)} · ${plural(res.unknown || 0, "tome", "tomes")} au barème seul` }))),
      Notice({ text: "Deux montants distincts, jamais additionnés. La valeur est fictive : ce que coûterait aujourd'hui votre collection possédée au prix public neuf." }),
      h("h4", { class: "value-sub", text: `Répartition par source (${plural(res.owned || 0, "tome possédé", "tomes possédés")})` }),
      h("div", { class: "value-split", role: "img", "aria-label": SOURCES.map(([key, label]) => `${label} : ${sources[key]?.count || 0} tomes`).join(", ") },
        SOURCES.map(([key]) => (sources[key]?.count ? h("span", { class: "value-split-part", dataset: { source: key }, vars: { "--p": ((100 * sources[key].count) / total).toFixed(2) } }) : null))),
      h("ul", { class: "value-sources" }, SOURCES.map(([key, label, kind]) => h("li", { class: "value-source-row", dataset: { source: key } },
        h("span", { class: "value-swatch", dataset: { source: key }, "aria-hidden": "true" }),
        h("span", { class: "grow" }, h("span", { text: label }), " ", h("small", { class: "muted", text: kind })),
        h("span", { class: "num muted small", text: plural(sources[key]?.count || 0, "tome") }),
        h("b", { class: "num", text: eur(sources[key]?.value || 0) })))),
      h("p", { class: "muted xs" }, res.reference_date ? `Barème par catégorie du ${date(res.reference_date)} (estimation). ` : "Barème par catégorie modifié par vous (estimation). ",
        h("a", { href: href("/parametres", "prix"), text: "Modifier le barème" })),
      h("div", { class: "row-between value-group-head" }, h("h4", { class: "value-sub", text: "Par groupe" }),
        Segmented({ label: "Regrouper par", value: view.group, options: GROUPS, onChange: (group) => { view.group = group; all = false; setView("budget-valeur", { group }); load(); } })),
      table);
  }

  function drawTable(res) {
    const rows = res.groups || [];
    if (!rows.length) { table.replaceChildren(h("p", { class: "muted small", text: "Aucun tome possédé ni achat enregistré." })); return; }
    const shown = all ? rows : rows.slice(0, SHOWN);
    const name = GROUPS.find((g) => g.value === res.group)?.label || "Groupe";
    // replaceChildren écrirait « null » en texte : blocs absents filtrés.
    table.replaceChildren(...[
      h("div", { class: "table-wrap" }, h("table", { class: "table value-table" },
        h("caption", { class: "sr-only", text: `Payé réel et valeur estimée par ${name.toLowerCase()}` }),
        h("thead", {}, h("tr", {}, h("th", { scope: "col", text: name }), h("th", { scope: "col", class: "num", text: "Tomes" }),
          h("th", { scope: "col", class: "num", text: "Payé réel" }), h("th", { scope: "col", class: "num", text: "Valeur estimée" }),
          h("th", { scope: "col", class: "num", text: "Prix observés" }))),
        h("tbody", {}, shown.map((g) => {
          const observed = g.count ? Math.round((100 * (g.count - (g.by_source?.bareme?.count || 0) - (g.by_source?.estimation?.count || 0))) / g.count) : null;
          const label = res.group === "serie" && g.key && g.key !== "non_rattache" ? h("a", { href: href("/serie", g.key), text: g.label }) : g.label;
          return h("tr", { dataset: { key: g.key } },
            h("th", { scope: "row", class: "value-table-label" }, label),
            h("td", { class: "num", text: num(g.count || 0) }),
            h("td", { class: "num", text: eur(g.paid || 0) }),
            h("td", { class: "num", text: eur(g.value || 0) }),
            h("td", { class: "num", text: observed === null ? "—" : `${observed} %` }));
        })))),
      rows.length > SHOWN ? h("div", { class: "btn-row" }, Button({ label: all ? "Réduire" : `Tout afficher (${rows.length})`, size: "small", variant: "ghost", onClick: () => { all = !all; drawTable(res); } })) : null].filter(Boolean));
  }

  load(true);
  return host;
}
