/* Achats › Envies — #/achats/envies : want list par priorité (besoin B5, GET /api/wishlist?sort=).
   Séries sans tome possédé (suivies, marquées envie ou idée en liste) et tomes « à acheter ».
   Une envie n'entre jamais dans la collection (collection = possession) et rien n'est compté
   comme payé : le coût est un prix connu, sinon le barème (« estimé »).
   Écritures : priorité/retrait d'une série PUT /api/wishlist/series/{id} {wish, priority} ;
   priorité d'un tome PATCH /api/todos/{id} {priority} ; passage en liste d'achats POST /api/series/{id}/todos
   (purchaseDialog de serie-actions.js). */

import * as store from "../core/store.js";
import { get, send } from "../core/api.js";
import { getView, setView } from "../core/state.js";
import { href } from "../core/router.js";
import { Button, Cover, EmptyState, ErrorState, Notice, Segmented, Skeleton, Tag, guard, h, select } from "../core/ui.js";
import { date, eur, num, plural } from "../core/format.js";
import { purchaseDialog } from "./serie-actions.js";

const SORTS = [{ value: "priority", label: "Priorité" }, { value: "release", label: "Sortie" }, { value: "cost", label: "Coût" }];
export const PRIORITY_LABEL = { 1: "Haute", 2: "Normale", 3: "Basse" };

/** Pastille de priorité : chiffre + libellé + forme (pleine / contour / tiretée), jamais la couleur seule. */
export function PriorityBadge(priority) {
  const p = [1, 2, 3].includes(Number(priority)) ? Number(priority) : 2;
  return h("span", { class: "prio-badge", dataset: { priority: String(p) }, title: `Priorité ${PRIORITY_LABEL[p].toLowerCase()}` },
    h("span", { class: "prio-badge-num", "aria-hidden": "true", text: String(p) }), PRIORITY_LABEL[p]);
}

export function render(body, params, ctx) {
  const view = getView("achats-envies", { sort: "priority" });
  if (!SORTS.some((s) => s.value === view.sort)) view.sort = "priority";
  const host = h("div", { class: "stack achats-envies" });
  body.append(host);
  ctx.setTitle("Envies · Achats");
  let token = 0;

  async function draw() {
    const mine = ++token;
    if (!host.firstChild) host.replaceChildren(Skeleton({ kind: "lines", count: 6 }));
    let res;
    try {
      res = await get(`/api/wishlist?sort=${view.sort}`, { noQueue: true });
    } catch (error) {
      if (mine === token) host.replaceChildren(ErrorState({ message: error.message, onRetry: draw }));
      return;
    }
    if (mine !== token) return;
    const items = res.items || [];
    const sorter = h("div", { class: "row-between envies-toolbar" },
      h("p", { class: "muted small", text: `${plural(items.length, "envie")} · ${eur(res.totals?.cost || 0)}${res.totals?.estimated ? " (estimé)" : ""}` }),
      Segmented({ label: "Trier les envies", value: view.sort, options: SORTS, onChange: (sort) => { view.sort = sort; setView("achats-envies", { sort }); draw(); } }));
    if (!items.length) {
      host.replaceChildren(sorter, EmptyState({
        icon: "star", title: "Aucune envie pour l'instant",
        text: "Sur la fiche d'une série que vous n'avez pas, choisissez « Ajouter à mes envies » : elle arrive ici, hors de votre collection.",
        action: { label: "Chercher une série", icon: "search", href: "#/ajout" },
      }));
      return;
    }
    host.replaceChildren(...[
      sorter,
      totalsCard(res.totals),
      h("ul", { class: "list card envies-list", "aria-label": "Envies" }, items.map(row)),
      h("p", { class: "muted xs", text: res.note || "" }),
    ]);
  }

  function totalsCard(totals = {}) {
    return h("div", { class: "envies-totals", "aria-label": "Totaux par priorité" }, (totals.by_priority || []).map((t) =>
      h("div", { class: "card envies-total", dataset: { priority: String(t.priority) } },
        PriorityBadge(t.priority),
        h("span", { class: "stat-value num", text: eur(t.cost || 0) }),
        h("span", { class: "muted xs", text: `${plural(t.count, "envie")} · ${plural(t.volumes || 0, "tome")}${t.estimated ? ` · ${t.estimated} estimé${t.estimated > 1 ? "s" : ""}` : ""}` }))));
  }

  function row(item) {
    const isSeries = item.kind === "series";
    const link = isSeries ? href("/serie", item.series_id) : href("/serie", item.series_id, "tome", item.id);
    const title = isSeries ? item.title : `${item.title} — tome ${item.number ?? "?"}`;
    const meta = [
      isSeries ? (item.edition && item.edition !== "Édition simple" ? item.edition : null) : item.edition !== "Édition simple" ? item.edition : null,
      isSeries ? `${plural(item.volumes || 0, "tome paru", "tomes parus")}${item.total ? ` sur ${num(item.total)}` : ""}` : null,
      isSeries && item.volumes_in_list ? `${item.volumes_in_list} déjà en liste` : null,
      item.next_release ? `prochaine sortie ${date(item.next_release)}` : (!isSeries && !item.released ? "date de sortie inconnue" : null),
    ].filter(Boolean).join(" · ");
    const prio = select({ name: "priority", value: String(item.priority || 2), "aria-label": `Priorité de ${title}`, class: "select envies-prio" },
      [["1", "Priorité haute"], ["2", "Priorité normale"], ["3", "Priorité basse"]]);
    prio.addEventListener("change", () => guard(prio, async () => {
      const priority = Number(prio.value);
      if (isSeries) await send(`/api/wishlist/series/${encodeURIComponent(item.series_id)}`, "PUT", { wish: Boolean(item.wish), priority }, { noQueue: true });
      else await send(`/api/todos/${item.todo_id}`, "PATCH", { priority }, { noQueue: true });
      if (!isSeries) await store.reloadTodos().catch(() => {});
      await draw();
    }, { success: "Priorité enregistrée." }));
    const status = isSeries
      ? Tag(item.wish ? "Envie" : item.following ? "Suivie" : "Idée en liste", { icon: item.wish ? "star" : item.following ? "bell" : "list" })
      : Tag("Tome à acheter", { tone: "missing", icon: "cart" });
    return h("li", { class: "list-row envie-row", dataset: { kind: item.kind, seriesId: item.series_id, priority: String(item.priority) } },
      h("a", { class: "thumb", href: link, "aria-label": title }, Cover({ src: item.image, title: item.title, number: isSeries ? undefined : item.number })),
      h("div", { class: "list-row-main envie-main" },
        h("a", { class: "envie-title", href: link, text: title }),
        meta ? h("small", { text: meta }) : null,
        h("div", { class: "row envie-tags" }, PriorityBadge(item.priority), status,
          h("span", { class: ["price-tag", item.cost_estimated && "is-estimated"] }, h("b", { class: "num", text: eur(item.cost || 0) }), " ", item.cost_estimated ? "estimé" : "connu"))),
      h("div", { class: "btn-row envie-actions" },
        prio,
        isSeries ? Button({ label: "En liste d'achats", icon: "cart", size: "small", onClick: () => purchaseDialog(item.series_id, item.title, { editionId: item.edition_id }) })
          : Button({ label: "Voir ma liste", size: "small", variant: "ghost", href: "#/achats" }),
        isSeries && item.wish ? Button({ label: "Retirer des envies", icon: "x", size: "small", variant: "ghost", onClick: (event) => guard(event.currentTarget, async () => {
          await send(`/api/wishlist/series/${encodeURIComponent(item.series_id)}`, "PUT", { wish: false }, { noQueue: true });
          await draw();
        }, { success: "Retirée des envies." }) }) : null));
  }

  draw();
  return store.subscribe(() => draw(), "todos");
}

/** Notice affichée par une fiche de série non possédée quand elle est déjà dans les envies. */
export const wishNotice = () => Notice({ text: "Dans vos envies (Achats › Envies) : hors collection, rien n'est compté comme payé." });
