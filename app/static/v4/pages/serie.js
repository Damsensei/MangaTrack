/* PROVISOIRE (lot L3) — Page série. Version minimale du socle : en-tête, double jauge,
   grille de tomes aux 7 états avec bascule Collection/Lecture et panneau tome (Sheet) piloté
   par l'URL #/serie/<id>/tome/<vid>. À réécrire par le lot L3 (onglets, actions rapides…). */
import * as store from "../core/store.js";
import { send } from "../core/api.js";
import { getView, setView } from "../core/state.js";
import { href, navigate } from "../core/router.js";
import { Button, Cover, EmptyState, Gauge, Legend, PageHead, Segmented, Sheet, Tag, VolumeTile, guard, h, volumeLabel } from "../core/ui.js";
import { date, eur, ranges } from "../core/format.js";
import { cameFrom, smartBack } from "./collection-shared.js";

let sheet = null;
let currentId = null;

export function render(root, params, ctx) {
  currentId = params.id;
  let s = store.series(params.id);
  if (!s) {
    root.append(EmptyState({ icon: "search", title: "Série introuvable", text: "Elle a peut-être été retirée de la collection.", action: { label: "Retour à la collection", href: "#/collection" } }));
    return undefined;
  }
  ctx.setTitle(s.title);
  const view = getView("serie", { mode: "collection" });
  const grids = h("div", { class: "stack" });
  const gauge = h("div");
  function draw() {
    s = store.series(params.id) || s;
    gauge.replaceChildren(Gauge({ owned: s.owned, read: s.read, total: s.total }));
    grids.replaceChildren(...s.editions.map((e) => h("section", { class: "card stack-s" },
      h("div", { class: "row-between" }, h("h3", { text: e.edition }), h("span", { class: "muted small", text: e.publisher })),
      h("div", { class: "vol-grid" }, store.volumesOf(e.id).map((v) => VolumeTile(v, { mode: view.mode, href: href("/serie", s.id, "tome", v.id) }))))));
    legend.replaceChildren(Legend({ mode: view.mode }));
  }
  const legend = h("div");
  root.append(h("div", { class: "page" },
    PageHead({ title: s.title, subtitle: [s.authors.join(", "), s.publishers.join(", ")].filter(Boolean).join(" · "), back: { href: "#/collection", label: "Collection" } }),
    h("div", { class: "row" }, h("div", { class: "thumb thumb--l" }, Cover({ src: s.cover, title: s.title })),
      h("div", { class: "grow stack-s" }, gauge,
        h("div", { class: "row" }, s.statusLabel ? Tag(s.statusLabel, { icon: "info" }) : null, s.missing ? Tag(`Manque ${s.missing}`, { tone: "missing", icon: "plus" }) : null))),
    h("div", { class: "row-between" },
      Segmented({ label: "Affichage des tomes", value: view.mode, options: [{ value: "collection", label: "Collection", icon: "books" }, { value: "lecture", label: "Lecture", icon: "book-open" }],
        onChange: (mode) => { view.mode = mode; setView("serie", { mode }); draw(); } }),
      legend),
    grids));
  smartBack(root.querySelector(".back-link"), "collection");
  draw();
  update(params);
  const unsubscribe = store.subscribe(draw);
  return () => { unsubscribe(); sheet?.close("route"); sheet = null; };
}

/** Ouverture/fermeture du panneau tome sans redessiner la page. */
export function update(params) {
  if (params.id !== currentId) return false;
  if (!params.volumeId) { sheet?.close("route"); sheet = null; return true; }
  const v = store.volume(params.volumeId);
  if (!v || store.seriesOfVolume(v)?.id !== currentId) {
    sheet?.close("route");
    sheet = null;
    return true;
  }
  sheet?.close("route");
  const st = store.volumeState(v);
  const id = encodeURIComponent(v.id);
  const action = (label, path, method, payload) => Button({
    label,
    onClick: (event) => guard(event.currentTarget, async () => {
      const origin = sheet;
      await send(path, method, payload, { noQueue: true });
      await store.load({ force: true });
      if (sheet === origin) update(params);
    }),
  });
  const released = (volume) => volume.state === "manquant" || (volume.release_date && volume.release_date <= store.data()?.today);
  const earlier = store.volumesOf(v.edition_id).filter((volume) => Number.isInteger(volume.number) && volume.number > 0
    && volume.number < v.number && released(volume) && !["lu", "possede", "commande", "precommande"].includes(store.volumeState(volume).state) && !store.todoFor(volume.id));
  const covered = ranges([...earlier.map((volume) => volume.number), v.number]);
  const canOwn = st.owned || released(v);
  const actions = h("div", { class: "btn-row" },
    canOwn
      ? action(st.owned ? "Retirer de la collection" : "Marquer possédé", `/api/volumes/${id}/owned`, "PUT", { owned: !st.owned })
      : null,
    st.owned ? action(st.read ? "Marquer non lu" : "Marquer lu", `/api/volumes/${id}/read`, "POST", { read: !st.read }) : null);
  const fill = canOwn && !st.owned && Number.isInteger(v.number) && earlier.length && covered.length <= 500
    ? h("div", { class: "stack-s" },
      h("p", { text: `Marquer aussi les tomes précédents comme possédés ? ${ranges(earlier.map((volume) => volume.number))}` }),
      action("Marquer ce tome et les précédents", `/api/editions/${encodeURIComponent(v.edition_id)}/owned-range`, "POST", { numbers: covered, owned: true }))
    : null;
  const back = cameFrom();
  sheet = Sheet({
    title: `${v.series} — tome ${v.number}`,
    content: h("div", { class: "stack" },
      h("div", { class: "row" }, h("div", { class: "thumb thumb--m" }, Cover({ src: v.image, title: v.series, number: v.number })),
        h("div", { class: "stack-s" }, h("p", { text: volumeLabel(v, st) }), h("p", { class: "muted small", text: `${v.edition} · ${v.publisher}` }))),
      h("dl", { class: "kv" }, h("dt", { text: "Sortie" }), h("dd", { text: date(v.release_date) }), h("dt", { text: "ISBN" }), h("dd", { text: v.isbn || "—" }),
        h("dt", { text: "Prix neuf" }), h("dd", { text: eur(v.price_new) })), actions, fill),
    onClose: (reason) => {
      sheet = null;
      if (reason === "route") return;
      if (back?.params.id === currentId && !back.params.volumeId) history.back();
      else navigate(href("/serie", currentId), { fresh: false, replace: true });
    },
  });
  return true;
}
