/* PROVISOIRE (lot L3) — Page série. Version minimale du socle : en-tête, double jauge,
   grille de tomes aux 7 états avec bascule Collection/Lecture et panneau tome (Sheet) piloté
   par l'URL #/serie/<id>/tome/<vid>. À réécrire par le lot L3 (onglets, actions rapides…). */
import * as store from "../core/store.js";
import { get, send } from "../core/api.js";
import { getView, setView } from "../core/state.js";
import { href, navigate } from "../core/router.js";
import { Button, Cover, ErrorState, Field, Gauge, Legend, PageHead, Segmented, Sheet, Tag, VolumeTile, confirmDialog, guard, h, select, volumeLabel } from "../core/ui.js";
import { date, eur, ranges } from "../core/format.js";
import { cameFrom, smartBack } from "./collection-shared.js";

import { ShoppingSearch, ensureCss } from "./achats-common.js";

function renderCatalog(root, params, ctx) {
  const host = h("div", { class: "page", "aria-live": "polite" }, h("p", { text: "Chargement de la fiche…" }));
  root.append(host);
  const controller = new AbortController();
  get(`/api/series/${encodeURIComponent(params.id)}/sheet`, { signal: controller.signal }).then(({ series, editions, removed }) => {
    if (controller.signal.aborted) return;
    const back = { href: "#/collection", label: "Collection" };
    const follow = Button({ label: removed ? "Réintégrer à la collection" : "Suivre cette série", icon: "plus", variant: "primary", onClick: (event) =>
      guard(event.currentTarget, async () => {
        const id = encodeURIComponent(series.id);
        const path = removed ? `/api/series/${id}/restore` : `/api/catalog/series/${id}/follow`;
        await send(path, "POST", {}, { noQueue: true });
        await store.load({ force: true });
        if (!controller.signal.aborted) ctx.navigate(href("/serie", series.id), { replace: true });
      }, { success: "Série ajoutée à votre collection." }),
    });
    const volumes = new Map();
    for (const edition of editions) for (const volume of edition.volumes) volumes.set(volume.id, volume);
    const choice = select({}, [["", "Toute la série"], ...Array.from(volumes, ([id, v]) => [
      id, `Tome ${v.number} · ${v.edition} · ${v.publisher}`,
    ])]);
    const shopping = h("div");
    const drawShopping = () => {
      const volume = volumes.get(choice.value);
      shopping.replaceChildren(ShoppingSearch(volume ? { volume } : { query: series.title }));
    };
    if (volumes.has(params.volumeId)) choice.value = params.volumeId;
    drawShopping();
    choice.addEventListener("change", drawShopping);
    ensureCss("achats");
    ctx.setTitle(series.title);
    host.replaceChildren(
      PageHead({ title: series.title, subtitle: series.authors.map((author) => author.name).join(", "), back }),
      h("div", { class: "row" }, h("div", { class: "thumb thumb--l" }, Cover({ src: series.cover, title: series.title })),
        h("div", { class: "stack-s" }, Tag("Hors collection", {}), follow)),
      ...[series.synopsis ? h("p", { text: series.synopsis }) : null,
        series.genres.length ? h("p", { class: "muted", text: series.genres.join(" · ") }) : null,
        volumes.size ? Field({ label: "Tome et édition", control: choice }) : null].filter(Boolean),
      shopping,
    );
  }).catch((error) => {
    if (!controller.signal.aborted) host.replaceChildren(ErrorState({ message: error.message }));
  });
  return () => controller.abort();
}

let sheet = null;
let currentId = null;

export function render(root, params, ctx) {
  let s = store.series(params.id);
  currentId = s ? params.id : null;
  if (!s) return renderCatalog(root, params, ctx);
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
  const remove = Button({ label: "Retirer cette série", variant: "ghost", onClick: async (event) => {
    const button = event.currentTarget;
    const confirmed = await confirmDialog({
      title: "Retirer cette série de la collection ?",
      text: `« ${s.title} » et ses éditions disparaîtront de la collection. Vous pourrez réintégrer la série depuis sa fiche. Votre historique est conservé.`,
      confirmLabel: "Retirer la série",
      danger: true,
    });
    if (!confirmed || !button.isConnected) return;
    await guard(button, async () => {
      await send(`/api/series/${encodeURIComponent(params.id)}/remove`, "POST", {}, { noQueue: true });
      await store.load({ force: true });
      if (button.isConnected) ctx.navigate(href("/serie", params.id), { replace: true });
    }, { success: "Série retirée de la collection." });
  } });
  root.append(h("div", { class: "page" },
    PageHead({ title: s.title, subtitle: [s.authors.join(", "), s.publishers.join(", ")].filter(Boolean).join(" · "), actions: [remove], back: { href: "#/collection", label: "Collection" } }),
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
  if (params.id !== currentId || !store.series(currentId)) return false;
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
