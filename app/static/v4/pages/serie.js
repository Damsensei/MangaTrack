/* PROVISOIRE (lot L3) — Page série. Version minimale du socle : en-tête, double jauge,
   grille de tomes aux 7 états avec bascule Collection/Lecture et panneau tome (Sheet) piloté
   par l'URL #/serie/<id>/tome/<vid>. À réécrire par le lot L3 (onglets, actions rapides…). */
import * as store from "../core/store.js";
import { getView, setView } from "../core/state.js";
import { href, navigate } from "../core/router.js";
import { Cover, EmptyState, Gauge, Legend, PageHead, Segmented, Sheet, Tag, VolumeTile, h, volumeLabel } from "../core/ui.js";
import { date, eur } from "../core/format.js";

let sheet = null;
let currentId = null;

export function render(root, params, ctx) {
  currentId = params.id;
  const s = store.series(params.id);
  if (!s) {
    root.append(EmptyState({ icon: "search", title: "Série introuvable", text: "Elle a peut-être été retirée de la collection.", action: { label: "Retour à la collection", href: "#/collection" } }));
    return undefined;
  }
  ctx.setTitle(s.title);
  const view = getView("serie", { mode: "collection" });
  const grids = h("div", { class: "stack" });
  function draw() {
    grids.replaceChildren(...s.editions.map((e) => h("section", { class: "card stack-s" },
      h("div", { class: "row-between" }, h("h3", { text: e.edition }), h("span", { class: "muted small", text: e.publisher })),
      h("div", { class: "vol-grid" }, store.volumesOf(e.id).map((v) => VolumeTile(v, { mode: view.mode, href: href("/serie", s.id, "tome", v.id) }))))));
    legend.replaceChildren(Legend({ mode: view.mode }));
  }
  const legend = h("div");
  root.append(h("div", { class: "page" },
    PageHead({ title: s.title, subtitle: [s.authors.join(", "), s.publishers.join(", ")].filter(Boolean).join(" · "), back: { href: "#/collection", label: "Collection" } }),
    h("div", { class: "row" }, h("div", { class: "thumb thumb--l" }, Cover({ src: s.cover, title: s.title })),
      h("div", { class: "grow stack-s" }, Gauge({ owned: s.owned, read: s.read, total: s.total }),
        h("div", { class: "row" }, s.statusLabel ? Tag(s.statusLabel, { icon: "info" }) : null, s.missing ? Tag(`Manque ${s.missing}`, { tone: "missing", icon: "plus" }) : null))),
    h("div", { class: "row-between" },
      Segmented({ label: "Affichage des tomes", value: view.mode, options: [{ value: "collection", label: "Collection", icon: "books" }, { value: "lecture", label: "Lecture", icon: "book-open" }],
        onChange: (mode) => { view.mode = mode; setView("serie", { mode }); draw(); } }),
      legend),
    grids));
  draw();
  update(params);
  return () => { sheet?.close("route"); sheet = null; };
}

/** Ouverture/fermeture du panneau tome sans redessiner la page. */
export function update(params) {
  if (params.id !== currentId) return false;
  if (!params.volumeId) { sheet?.close("route"); sheet = null; return true; }
  const v = store.volume(params.volumeId);
  if (!v) return true;
  sheet?.close("route");
  const st = store.volumeState(v);
  sheet = Sheet({
    title: `${v.series} — tome ${v.number}`,
    content: h("div", { class: "stack" },
      h("div", { class: "row" }, h("div", { class: "thumb thumb--m" }, Cover({ src: v.image, title: v.series, number: v.number })),
        h("div", { class: "stack-s" }, h("p", { text: volumeLabel(v, st) }), h("p", { class: "muted small", text: `${v.edition} · ${v.publisher}` }))),
      h("dl", { class: "kv" }, h("dt", { text: "Sortie" }), h("dd", { text: date(v.release_date) }), h("dt", { text: "ISBN" }), h("dd", { text: v.isbn || "—" }),
        h("dt", { text: "Prix neuf" }), h("dd", { text: eur(v.price_new) }))),
    onClose: (reason) => { sheet = null; if (reason !== "route") navigate(href("/serie", currentId), { fresh: false }); },
  });
  return true;
}
