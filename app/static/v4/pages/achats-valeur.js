/* Statistiques › Finances — « Valeur actuelle de la collection » par catégorie, série ou éditeur
   (GET /api/valuation?group=). Ce que coûterait aujourd'hui la collection possédée au prix public neuf :
   une valeur fictive, jamais additionnée au payé (docs/DECISIONS.md, 29/11). Ce n'est pas un budget :
   elle n'apparaît plus dans Achats › Budget. Chargée à part : une valeur lente ou en erreur ne bloque
   pas le reste de l'écran. */

import { get } from "../core/api.js";
import { getView, setView } from "../core/state.js";
import { href } from "../core/router.js";
import { Button, ErrorState, Segmented, Skeleton, h } from "../core/ui.js";
import { eur, num } from "../core/format.js";
import { usePrixCss } from "./prix-common.js";

const GROUPS = [{ value: "categorie", label: "Catégorie" }, { value: "serie", label: "Série" }, { value: "editeur", label: "Éditeur" }];
const SHOWN = 12; // lignes visibles avant « Tout afficher »

export function ValueGroupsCard() {
  usePrixCss();
  const view = getView("budget-valeur", { group: "categorie" });
  if (!GROUPS.some((g) => g.value === view.group)) view.group = "categorie";
  const title = () => h("h2", { class: "chart-title", id: "valeur-titre", text: "Valeur actuelle par groupe" });
  const table = h("div", { class: "stack-s" }, Skeleton({ kind: "lines", count: 4 }));
  const host = h("section", { class: "card stack-s value-card", "aria-labelledby": "valeur-titre", dataset: { testid: "stats-valeur-groupes" } },
    h("div", { class: "row-between value-group-head" }, title(),
      Segmented({ label: "Regrouper par", value: view.group, options: GROUPS, onChange: (group) => { view.group = group; all = false; setView("budget-valeur", { group }); load(); } })),
    h("p", { class: "small muted", text: "Ce que coûteraient aujourd'hui vos tomes possédés au prix public neuf, à côté de ce que vous avez payé. Valeur indicative, jamais additionnée au payé." }),
    table);
  let token = 0;
  let all = false;

  async function load() {
    const mine = ++token;
    table.replaceChildren(Skeleton({ kind: "lines", count: 4 }));
    let res;
    try {
      res = await get(`/api/valuation?group=${view.group}`, { noQueue: true });
    } catch (error) {
      if (mine === token) table.replaceChildren(ErrorState({ title: "Valeur indisponible", message: error.message, onRetry: load }));
      return;
    }
    if (mine === token) drawTable(res);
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

  load();
  return host;
}
