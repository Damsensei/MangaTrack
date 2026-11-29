/* PROVISOIRE (lot L3) — Collection. Version minimale du socle : mur de cartes + recherche
   unifiée + état de vue conservé (recherche, défilement). À réécrire par le lot L3
   (modes, densité, filtres sauvegardés, actions groupées, Idées). */
import * as store from "../core/store.js";
import { filter } from "../core/search.js";
import { getView, setView } from "../core/state.js";
import { href } from "../core/router.js";
import { EmptyState, Legend, MangaCard, PageHead, Tabs, h, input } from "../core/ui.js";
import { plural } from "../core/format.js";

const PAGE = 120; // chargement par tranches

export function render(root, params, ctx) {
  if (params.tab === "idees") {
    root.append(h("div", { class: "page" }, PageHead({ title: "Collection" }), tabs("idees"),
      EmptyState({ icon: "star", title: "Idées", text: "Des séries proches de vos goûts (mêmes auteurs, même univers), même sans connecteur." })));
    return undefined;
  }
  const view = getView("collection", { q: "", limit: PAGE });
  if (params.query?.q !== undefined) view.q = params.query.q;
  const all = store.seriesList().filter((s) => s.following || s.owned > 0)
    .sort((a, b) => a.title.localeCompare(b.title, "fr"));
  const grid = h("div", { class: "manga-grid" });
  const count = h("p", { class: "muted", "aria-live": "polite" });
  const more = h("button", { class: "btn", type: "button", text: "Afficher plus" });
  const search = input({ type: "search", value: view.q, placeholder: "Filtrer : titre, auteur, editeur:…, lu:non…", "aria-label": "Filtrer la collection" });

  function draw() {
    const rows = filter(all, view.q, "series");
    grid.replaceChildren(...rows.slice(0, view.limit).map((s) => MangaCard(s, { href: href("/serie", s.id) })));
    count.textContent = view.q ? `${plural(rows.length, "série")} sur ${all.length}` : plural(rows.length, "série");
    more.hidden = rows.length <= view.limit;
    if (!rows.length) grid.replaceChildren(EmptyState({ icon: "search", title: "Aucune série ne correspond", text: "Essayez un autre mot, ou retirez un filtre." }));
  }
  let timer = null;
  search.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(() => { view.q = search.value; view.limit = PAGE; setView("collection", { q: view.q, limit: view.limit }); ctx.setQuery({ q: view.q }); draw(); }, 120);
  });
  more.addEventListener("click", () => { view.limit += PAGE; setView("collection", { limit: view.limit }); draw(); });

  root.append(h("div", { class: "page" },
    PageHead({ title: "Collection" }), tabs(null),
    all.length ? h("div", { class: "stack" }, search, h("div", { class: "row-between" }, count, Legend({ mode: "collection" })), grid, more)
      : EmptyState({ icon: "shelf", title: "Votre collection est vide", text: "Ajoutez une première série, ou importez un fichier.", action: { label: "Ajouter une série", icon: "plus", href: "#/ajout" } })));
  if (all.length) draw();
  const unsubscribe = store.subscribe(() => draw());
  return unsubscribe;
}

function tabs(current) {
  return Tabs({ label: "Vues de la collection", current: current || "series", items: [
    { id: "series", label: "Mes séries", href: "#/collection" },
    { id: "idees", label: "Idées", href: "#/collection/idees" },
  ] });
}
