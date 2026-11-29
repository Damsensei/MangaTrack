/* Achats › Plan d'achat (lot L5) — explicable : pour chaque tome, la raison (sortie du mois,
   risque d'épuisement, presque complète, rattrapage), le prix et sa nature (public ou estimé),
   les tomes écartés et pourquoi, et la comparaison des 4 stratégies. Calcul serveur (POST /api/plan). */

import * as store from "../core/store.js";
import { send } from "../core/api.js";
import { getView, setView } from "../core/state.js";
import { href } from "../core/router.js";
import { Button, Cover, EmptyState, ErrorState, Notice, Segmented, Skeleton, Switch, Tag, guard, h } from "../core/ui.js";
import { date, eur, num, plural } from "../core/format.js";
import { addVolumesToList, sourceLabel } from "./achats-common.js";

const STRATEGIES = [
  { value: "equilibre", label: "Équilibré" },
  { value: "sorties", label: "Sorties d'abord" },
  { value: "completer", label: "Compléter" },
  { value: "economies", label: "Économies" },
];

export function render(body) {
  const view = getView("achats-plan", { strategy: "equilibre", shipping: true });
  const host = h("div", { class: "stack plan" });
  body.append(host);
  let token = 0;
  let excluded = new Set();

  async function draw() {
    const mine = ++token;
    host.replaceChildren(controls(), Skeleton({ kind: "lines", count: 6 }));
    let res;
    try {
      res = await send("/api/plan", "POST", { strategy: view.strategy, include_shipping: view.shipping, cart: [] });
    } catch (error) {
      if (mine === token) host.replaceChildren(controls(), ErrorState({ message: error.message, onRetry: draw }));
      return;
    }
    if (mine !== token) return;
    excluded = new Set();
    const plan = res.plan;
    const items = plan.items || [];
    const inList = (id) => store.todos().some((t) => t.kind === "volume" && t.ref_id === id && t.status !== "achete");
    const list = h("ul", { class: "plan-list" });
    const addBtn = Button({ label: "Ajouter à ma liste", icon: "cart", variant: "primary" });
    const refreshAdd = () => {
      const chosen = items.filter((i) => !excluded.has(i.id) && !inList(i.id));
      addBtn.lastChild.textContent = chosen.length ? `Ajouter ${plural(chosen.length, "tome")} à ma liste` : "Tout est déjà dans la liste";
      addBtn.disabled = !chosen.length;
    };
    addBtn.addEventListener("click", () => guard(addBtn, async () => {
      const chosen = items.filter((i) => !excluded.has(i.id) && !inList(i.id)).map((i) => store.volume(i.id) || { id: i.id, series: i.series, number: i.number, price_new: i.price });
      const added = await addVolumesToList(chosen);
      draw();
      return added;
    }, { success: "Plan ajouté à la liste d'achats" }));
    for (const item of items) {
      const already = inList(item.id);
      const box = h("input", { type: "checkbox", checked: !already, disabled: already, "aria-label": `Garder ${item.series} t.${item.number} dans le plan`,
        on: { change: (e) => { if (e.target.checked) excluded.delete(item.id); else excluded.add(item.id); refreshAdd(); } } });
      const v = store.volume(item.id);
      const s = v ? store.seriesOfVolume(v) : null;
      const [reason, ...rest] = String(item.why || "").split(" · ");
      list.append(h("li", { class: "plan-item" },
        h("label", { class: "plan-check" }, box),
        h("span", { class: "thumb" }, Cover({ src: item.image, title: item.series, number: item.number })),
        h("div", { class: "grow stack-s" },
          s ? h("a", { class: "plan-title", href: href("/serie", s.id, "tome", item.id), text: `${item.series} t.${item.number}` }) : h("span", { class: "plan-title", text: `${item.series} t.${item.number}` }),
          h("p", { class: "plan-why" }, h("b", { text: "Pourquoi : " }), reason),
          h("div", { class: "todo-tags" },
            item.release_date ? Tag(`Sortie ${date(item.release_date)}`, { tone: "unreleased", icon: "calendar" }) : null,
            item.price_known ? Tag("Prix public", { tone: "owned" }) : Tag("Prix estimé", { tone: "loan", icon: "alert" }),
            already ? Tag("Déjà dans la liste", { tone: "brand", icon: "check" }) : null),
          h("p", { class: "muted xs", text: `${sourceLabel(item.price_source)}${rest.length ? ` · ${rest.join(" · ")}` : ""}` })),
        h("b", { class: "num plan-price", text: eur(item.price) })));
    }
    refreshAdd();

    const alt = res.alternatives || {};
    const compare = h("details", { class: "card plan-compare" }, h("summary", { text: "Comparer les stratégies" }),
      h("div", { class: "table-wrap" }, h("table", { class: "table" },
        h("thead", {}, h("tr", {}, h("th", { text: "Stratégie" }), h("th", { class: "num", text: "Tomes" }), h("th", { class: "num", text: "Total" }), h("th", { class: "num", text: "Reste" }))),
        h("tbody", {}, [[res.strategy, { label: plan.label, count: plan.count, total: plan.total, left: plan.left }], ...Object.entries(alt)].map(([key, a]) => h("tr", { class: key === res.strategy ? "is-current" : null },
          h("td", {}, h("b", { text: STRATEGIES.find((s) => s.value === key)?.label || key }), h("br"), h("small", { class: "muted", text: a.label.split(" : ")[1] || a.label })),
          h("td", { class: "num", text: num(a.count) }), h("td", { class: "num", text: eur(a.total) }), h("td", { class: "num", text: eur(a.left) })))))));

    const skipped = plan.skipped || [];
    host.replaceChildren(...[ // filtre : replaceChildren écrirait « null »
      controls(),
      h("section", { class: "card plan-head" },
        h("p", { class: "plan-strategy", text: plan.label }),
        h("div", { class: "budget-stats" },
          stat("Disponible ce mois", eur(res.available), "budget − payé − engagé"),
          stat("Frais de port", eur(res.shipping), view.shipping ? "réservés (une commande)" : "non comptés"),
          stat("Plan", eur(plan.total), plural(plan.count, "tome")),
          stat("Reste après le plan", eur(plan.left), null)),
        res.available <= 0 ? Notice({ tone: "warn", text: "Aucun budget disponible ce mois : le plan est vide. Le calendrier montre les mois suivants." }) : null,
        plan.estimated_prices ? Notice({ tone: "warn", text: `${plural(plan.estimated_prices, "prix est estimé", "prix sont estimés")} (moyenne éditeur ou type) : à vérifier en boutique. Rien n'est payé tant que vous n'avez pas commandé ou acheté.` }) : null),
      items.length ? h("section", { class: "stack-s" }, list, h("div", { class: "btn-row plan-actions" }, addBtn)) : EmptyState({ icon: "star", title: "Rien à proposer", text: "Aucun tome manquant ou à paraître ce mois ne rentre dans le budget disponible." }),
      skipped.length ? h("details", { class: "card" }, h("summary", { text: `Écartés (${skipped.length})` }),
        h("ul", { class: "list" }, skipped.map((s) => h("li", { class: "list-row" }, h("span", { class: "list-row-main" }, h("span", { text: s.label }), h("small", { text: s.why })))))) : null,
      compare].filter(Boolean));
  }

  const stat = (label, value, sub) => h("div", { class: "budget-stat" }, h("span", { class: "stat-label", text: label }), h("span", { class: "stat-value", text: value }), sub ? h("span", { class: "muted xs", text: sub }) : null);

  function controls() {
    return h("div", { class: "row-between plan-controls" },
      Segmented({ label: "Stratégie", value: view.strategy, options: STRATEGIES, onChange: (v) => { view.strategy = v; setView("achats-plan", { strategy: v }); draw(); } }),
      Switch({ label: "Réserver les frais de port", checked: view.shipping, onChange: (on) => { view.shipping = on; setView("achats-plan", { shipping: on }); draw(); } }));
  }

  draw();
  return () => { token += 1; };
}
