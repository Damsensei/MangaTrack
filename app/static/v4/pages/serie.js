/* Page série — #/serie/<id>[/infos] : en-tête, double jauge, onglets Tomes · Infos.
   Tomes : grille aux 7 états (bascule Collection/Lecture) et panneau tome (Sheet) piloté par
   l'URL #/serie/<id>/tome/<vid>. Infos : descriptif AniList/Wikipédia, note et avis (serie-infos.js).
   Règle : collection = possession. Une série suivie sans tome possédé est signalée comme telle
   (Achats › Suivies) avec ses actions explicites ; une série hors /api/data a une fiche catalogue. */
import * as store from "../core/store.js";
import { get, send } from "../core/api.js";
import { getView, setView } from "../core/state.js";
import { href, navigate } from "../core/router.js";
import { Button, Cover, ErrorState, Field, Gauge, Legend, Notice, PageHead, Segmented, Sheet, Tabs, Tag, VolumeTile, confirmDialog, guard, h, select, volumeLabel } from "../core/ui.js";
import { date, eur, ranges } from "../core/format.js";
import { cameFrom, smartBack } from "./collection-shared.js";

import { ShoppingSearch, ensureCss } from "./achats-common.js";
import { SeriesInfo, Synopsis } from "./serie-infos.js";
import { followKnown, ownedDialog, purchaseDialog } from "./serie-actions.js";

const TABS = [{ id: "tomes", label: "Tomes", icon: "books" }, { id: "infos", label: "Infos et résumé", icon: "info" }];

function renderCatalog(root, params, ctx) {
  const host = h("div", { class: "page", "aria-live": "polite" }, h("p", { text: "Chargement de la fiche…" }));
  root.append(host);
  const controller = new AbortController();
  get(`/api/series/${encodeURIComponent(params.id)}/sheet`, { signal: controller.signal }).then(({ series, editions, removed, progress }) => {
    if (controller.signal.aborted) return;
    const back = { href: "#/collection", label: "Collection" };
    const follow = removed
      ? Button({ label: "Réintégrer à la collection", icon: "plus", variant: "primary", onClick: (event) =>
        guard(event.currentTarget, async () => {
          await send(`/api/series/${encodeURIComponent(series.id)}/restore`, "POST", {}, { noQueue: true });
          await store.load({ force: true });
          if (!controller.signal.aborted) ctx.navigate(href("/serie", series.id), { replace: true });
        }, { success: "Série réintégrée." }) })
      : Button({ label: "Suivre cette série", icon: "star", variant: "primary", onClick: async (event) => {
        if (await followKnown(series.id, event.currentTarget) && !controller.signal.aborted) ctx.navigate(href("/serie", series.id), { replace: true });
      } });
    const mainEdition = editions[0];
    const buy = mainEdition ? Button({ label: "Ajouter à mes achats", icon: "cart", onClick: () => purchaseDialog(series.id, series.title, { editionId: mainEdition.id }) }) : null;
    const owned = mainEdition ? Button({ label: "Je possède déjà des tomes", variant: "ghost", onClick: () => ownedDialog(mainEdition.id, series.title) }) : null;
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
    host.replaceChildren(...[
      PageHead({ title: series.title, subtitle: series.authors.map((author) => author.name).join(", "), back }),
      h("div", { class: "row serie-catalog-head" }, h("div", { class: "thumb thumb--l" }, Cover({ src: series.cover, title: series.title })),
        h("div", { class: "stack-s grow" }, h("div", { class: "row" }, Tag(removed ? "Retirée de la collection" : "Hors collection", {}),
          progress?.owned ? Tag(`${progress.owned} possédé(s)`, { tone: "owned" }) : null),
          h("div", { class: "btn-row" }, follow, buy, owned),
          h("p", { class: "muted xs", text: "Suivre ou acheter n'ajoute rien à la collection : elle ne contient que les tomes que vous possédez." }))),
      series.genres.length ? h("p", { class: "muted", text: series.genres.join(" · ") }) : null,
      h("section", { class: "card stack-s" }, h("h2", { class: "h3", text: "Résumé" }),
        Synopsis({ text: series.synopsis, source: series.synopsis_source === "Wikipédia" ? "Wikipédia FR" : "AniList (anglais)", lang: series.synopsis_source === "AniList" ? "en" : null })),
      h("details", { class: "card disclosure" }, h("summary", { text: "Infos détaillées, note et avis" }), SeriesInfo(series.id, { title: series.title })),
      volumes.size ? Field({ label: "Tome et édition", control: choice }) : null,
      shopping,
    ].filter(Boolean));
  }).catch((error) => {
    if (!controller.signal.aborted) host.replaceChildren(ErrorState({ message: error.message }));
  });
  return () => controller.abort();
}

let sheet = null;
let currentId = null;
let currentTab = "tomes";

export function render(root, params, ctx) {
  let s = store.series(params.id);
  currentId = s ? params.id : null;
  if (!s) return renderCatalog(root, params, ctx);
  ctx.setTitle(s.title);
  const tab = TABS.some((t) => t.id === params.tab) ? params.tab : "tomes";
  currentTab = tab;
  const view = getView("serie", { mode: "collection" });
  const grids = h("div", { class: "stack" });
  const gauge = h("div");
  const status = h("div", { class: "stack-s" });
  const legend = h("div");
  const ownedNow = () => (store.series(params.id) || s).owned > 0;
  function drawStatus() {
    const main = s.main || s.editions[0];
    status.replaceChildren(...(s.owned > 0 ? [] : [Notice({
      text: "Série suivie, aucun tome possédé : elle n'est pas dans votre collection. Vous la retrouvez dans Achats › Suivies, le calendrier et les alertes de sortie.",
    }, h("div", { class: "btn-row" },
      Button({ label: "Ajouter à mes achats", icon: "cart", variant: "primary", onClick: () => purchaseDialog(s.id, s.title, { editionId: main?.id }) }),
      main ? Button({ label: "Je possède déjà des tomes", variant: "ghost", onClick: () => ownedDialog(main.id, s.title) }) : null,
      Button({ label: "Voir mes séries suivies", variant: "ghost", href: href("/achats", "suivies") })))]));
  }
  function draw() {
    s = store.series(params.id) || s;
    gauge.replaceChildren(Gauge({ owned: s.owned, read: s.read, total: s.total }));
    drawStatus();
    if (tab !== "tomes") return;
    grids.replaceChildren(...s.editions.map((e) => h("section", { class: "card stack-s" },
      h("div", { class: "row-between" }, h("h3", { text: e.edition }), h("span", { class: "muted small", text: e.publisher })),
      h("div", { class: "vol-grid" }, store.volumesOf(e.id).map((v) => VolumeTile(v, { mode: view.mode, href: href("/serie", s.id, "tome", v.id) }))))));
    legend.replaceChildren(Legend({ mode: view.mode }));
  }
  const owning = ownedNow();
  const remove = Button({ label: owning ? "Retirer cette série" : "Ne plus suivre", variant: "ghost", onClick: async (event) => {
    const button = event.currentTarget;
    const confirmed = await confirmDialog(owning ? {
      title: "Retirer cette série de la collection ?",
      text: `« ${s.title} » et ses éditions disparaîtront de la collection. Vous pourrez réintégrer la série depuis sa fiche. Votre historique est conservé.`,
      confirmLabel: "Retirer la série",
      danger: true,
    } : {
      title: "Ne plus suivre cette série ?",
      text: `« ${s.title} » ne sera plus suivie (ni alertes, ni calendrier). Sa fiche reste accessible par la recherche.`,
      confirmLabel: "Ne plus suivre",
      danger: true,
    });
    if (!confirmed || !button.isConnected) return;
    await guard(button, async () => {
      await send(`/api/series/${encodeURIComponent(params.id)}/remove`, "POST", {}, { noQueue: true });
      await store.load({ force: true });
      if (button.isConnected) ctx.navigate(href("/serie", params.id), { replace: true });
    }, { success: owning ? "Série retirée de la collection." : "Série plus suivie." });
  } });
  const back = owning ? { href: "#/collection", label: "Collection" } : { href: href("/achats", "suivies"), label: "Séries suivies" };
  const body = tab === "infos"
    ? SeriesInfo(s.id, { title: s.title })
    : h("div", { class: "stack" },
      h("div", { class: "row-between" },
        Segmented({ label: "Affichage des tomes", value: view.mode, options: [{ value: "collection", label: "Collection", icon: "books" }, { value: "lecture", label: "Lecture", icon: "book-open" }],
          onChange: (mode) => { view.mode = mode; setView("serie", { mode }); draw(); } }),
        legend),
      grids);
  root.append(h("div", { class: "page" },
    PageHead({ title: s.title, subtitle: [s.authors.join(", "), s.publishers.join(", ")].filter(Boolean).join(" · "), actions: [remove], back }),
    h("div", { class: "row" }, h("div", { class: "thumb thumb--l" }, Cover({ src: s.cover, title: s.title })),
      h("div", { class: "grow stack-s" }, gauge,
        h("div", { class: "row" }, s.statusLabel ? Tag(s.statusLabel, { icon: "info" }) : null, s.missing ? Tag(`Manque ${s.missing}`, { tone: "missing", icon: "plus" }) : null))),
    status,
    Tabs({ label: "Rubriques de la série", current: tab, items: TABS.map((t) => ({ ...t, href: t.id === "tomes" ? href("/serie", s.id) : href("/serie", s.id, t.id) })) }),
    body));
  smartBack(root.querySelector(".back-link"), owning ? "collection" : "achats");
  draw();
  update(params);
  const unsubscribe = store.subscribe(draw);
  return () => { unsubscribe(); sheet?.close("route"); sheet = null; };
}

/** Ouverture/fermeture du panneau tome sans redessiner la page. */
export function update(params) {
  if (params.id !== currentId || !store.series(currentId)) return false;
  if ((TABS.some((t) => t.id === params.tab) ? params.tab : "tomes") !== currentTab) return false;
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
