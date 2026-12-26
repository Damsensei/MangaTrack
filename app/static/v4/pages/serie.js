/* Page série — #/serie/<id>[/infos] : en-tête (Favori, Priorité, Manquants → liste), double jauge,
   onglets Tomes · Casting · Univers · Infos (façon BetaSeries : note de référence, statut VO, démographie,
   description dépliable, « Où l'acheter » — serie-reference.js ; Casting et Univers — serie-casting.js). Tomes : grille aux 7 états ; mode Collection = toucher ouvre le panneau
   tome (Sheet, serie-tome.js) piloté par l'URL #/serie/<id>/tome/<vid> ; mode Lecture = toucher N
   marque lus 1→N (read-until). Outils d'édition et autres éditions : serie-editions.js. Infos : descriptif AniList/Wikipédia, note et avis (serie-infos.js).
   Règle : collection = possession. Une série suivie sans tome possédé est signalée comme telle
   (Achats › Suivies) avec ses actions explicites ; une série hors /api/data a une fiche catalogue. */
import * as store from "../core/store.js";
import { get, send } from "../core/api.js";
import { getView, setView } from "../core/state.js";
import { href, navigate } from "../core/router.js";
import { Button, Cover, ErrorState, Field, Gauge, Legend, Menu, Notice, PageHead, Segmented, Sheet, Switch, Tabs, Tag, VolumeTile, confirmDialog, guard, h, icon, select, toast } from "../core/ui.js";
import { eur, plural } from "../core/format.js";
import { addTodos, cameFrom, isFavorite, loadLists, setFavorite, smartBack, useCss } from "./collection-shared.js";

import { ShoppingSearch, ensureCss, isEstimated } from "./achats-common.js";
import { coverageText, usePrixCss } from "./prix-common.js";
import { SeriesInfo, Synopsis, synopsisSource } from "./serie-infos.js";
import { WishButton, followKnown, ownedDialog, purchaseDialog } from "./serie-actions.js";
import { EditionTools, SeriesEditions, deleteLocalSeries, isLocalSeries } from "./serie-editions.js";
import { VolumePanel } from "./serie-tome.js";
import { ConcordanceBadge, Description, ReferenceHead, SourcesBlock, WhereToBuy, buyTarget } from "./serie-reference.js";
import { Casting, Universe } from "./serie-casting.js";

const TABS = [{ id: "tomes", label: "Tomes", icon: "books" }, { id: "casting", label: "Casting", icon: "user" },
  { id: "univers", label: "Univers", icon: "shelf" }, { id: "infos", label: "Infos", icon: "info" }];

function renderCatalog(root, params, ctx) {
  const host = h("div", { class: "page", "aria-live": "polite" }, h("p", { text: "Chargement de la fiche…" }));
  root.append(host);
  const controller = new AbortController();
  get(`/api/series/${encodeURIComponent(params.id)}/sheet`, { signal: controller.signal }).then(({ series, editions, removed, progress, personal }) => {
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
          ReferenceHead(series.id, { demographic: series.demographic, demographicText: series.demographic_label }),
          h("div", { class: "btn-row" }, follow, buy, progress?.owned ? null : WishButton(series.id, { wish: personal?.wish }), owned),
          h("p", { class: "muted xs", text: "Suivre ou acheter n'ajoute rien à la collection : elle ne contient que les tomes que vous possédez." }))),
      series.genres.length ? h("p", { class: "muted", text: series.genres.join(" · ") }) : null,
      h("section", { class: "card stack-s" }, h("h2", { class: "h3", text: "Résumé" }),
        Synopsis({ text: series.synopsis, source: series.synopsis_source, url: series.synopsis_url, lang: series.synopsis_lang, other: series.synopsis_other })),
      h("details", { class: "card disclosure" }, h("summary", { text: "Infos détaillées, note et avis" }), SeriesInfo(series.id, { title: series.title })),
      SourcesBlock(series.id),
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
// Tablette et ordinateur : le détail du tome s'affiche sous la grille de son édition (pas de volet
// latéral) ; téléphone : volet qui monte du bas (Sheet).
const INLINE = "(min-width: 768px)";
let inline = null; // { node, body, vid, editionId }

/** Place le détail du tome ouvert sous la grille de son édition et repère la case du tome. */
function placeInline() {
  for (const el of document.querySelectorAll(".vol-grid .is-current")) el.classList.remove("is-current");
  if (!inline) return;
  const section = document.querySelector(`.serie-grids [data-edition-id="${CSS.escape(inline.editionId)}"]`);
  const grid = section?.querySelector(".vol-grid");
  if (!grid) return;
  if (grid.nextElementSibling !== inline.node) grid.after(inline.node);
  const target = `/tome/${inline.vid}`;
  for (const a of grid.querySelectorAll("a[href]")) if (a.getAttribute("href").endsWith(target)) a.classList.add("is-current");
}

function closeInline() {
  inline?.node.remove();
  inline = null;
  placeInline();
}

/** Recharge le store en attendant d'abord un chargement déjà en vol (lancé avant l'écriture). */
async function fresh() {
  await store.load();
  await store.load({ force: true });
}

/** Mode Lecture : toucher N = lus 1→N ; toucher un tome lu = non lus N→fin (POST read-until). */
function toggleRead(vol, button) {
  const read = !vol.read;
  const affected = store.volumesOf(vol.edition_id).filter((x) => Number.isInteger(x.number) && (read ? x.number <= vol.number : x.number >= vol.number));
  const label = read ? `Lus : tomes 1 à ${vol.number}.` : `Non lus : tome ${vol.number} et suivants.`;
  return guard(button, () => store.mutate({
    apply: () => {
      const before = affected.map((x) => [x, x.read]);
      affected.forEach((x) => { x.read = read; });
      store.patchVolume(vol.id, { read });
      return () => { before.forEach(([x, r]) => { x.read = r; }); store.patchVolume(vol.id, { read: before.find(([x]) => x === vol)?.[1] ?? !read }); };
    },
    run: () => send(`/api/volumes/${encodeURIComponent(vol.id)}/read-until`, "POST", { read }),
  }), { success: label });
}

export function render(root, params, ctx) {
  let s = store.series(params.id);
  currentId = s ? params.id : null;
  if (!s) return renderCatalog(root, params, ctx);
  useCss("serie");
  ctx.setTitle(s.title);
  const tab = TABS.some((t) => t.id === params.tab) ? params.tab : "tomes";
  currentTab = tab;
  const view = getView("serie", { mode: "collection", covers: false });
  const grids = h("div", { class: "stack serie-grids" });
  const gauge = h("div");
  const status = h("div", { class: "stack-s" });
  const legend = h("div", { class: "serie-legend" });
  const tags = h("div", { class: "row serie-tags" });
  const main0 = s.main || s.editions[0];
  const refHead = ReferenceHead(s.id, { demographic: main0?.demographic ?? null });
  const descSlot = h("div", { class: "serie-desc-slot" }); // description courte (fiche), dépliable
  const universe = tab === "univers" ? Universe(() => info) : null;
  const missingSlot = h("span", { class: "serie-missing-slot" });
  const concordance = ConcordanceBadge(s.id, { infosHref: href("/serie", s.id, "infos") }); // « Identique à MangaCollec » / écarts // « Manquants → liste d'achats » (barre d'actions)
  const hint = h("p", { class: "muted small serie-hint", "aria-live": "polite" }); // mode Lecture seulement
  const spend = h("dl", { class: "serie-spend", hidden: true, "aria-label": "Dépenses de la série" });
  // Relevé des prix de la série (POST /api/prices/refresh {series_id}, suivi par GET jusqu'à running:false).
  const priceMsg = h("p", { class: "muted xs serie-price-msg", "aria-live": "polite" });
  const priceTools = h("div", { class: "serie-price-tools" },
    Button({ label: "Relever les prix de la série", icon: "refresh", size: "small", variant: "ghost", onClick: (event) => refreshPrices(event.currentTarget) }), priceMsg);
  let worth = null; // groupe de /api/valuation?group=serie pour cette série (valeur estimée, jamais additionnée au payé)
  const ownedNow = () => (store.series(params.id) || s).owned > 0;
  let info = null; // GET /api/series/{id}/sheet : coffrets, éditions non suivies, favori/priorité
  let alive = true;
  const tools = new Map(); // édition → outils (conservés entre deux dessins : saisies et dépliage)
  const reload = async () => { await fresh(); await loadSheet(); };
  const editionsBlock = SeriesEditions({
    seriesId: s.id, title: s.title, publisher: s.publishers[0] || "", sheet: () => info, reload,
  });

  // Favori et priorité (PUT /api/series/{id}/personal ; favori = liste « Favoris » + note personnelle).
  let favorite = isFavorite(s.id);
  const favButton = Button({ label: "Favori", icon: "star", variant: "ghost", attrs: { "aria-pressed": String(favorite), class: "btn btn--ghost serie-fav" },
    onClick: (event) => {
      const next = !favorite;
      guard(event.currentTarget, async () => {
        await setFavorite(s.id, next);
        favorite = next;
        favButton.setAttribute("aria-pressed", String(favorite));
      }, { success: next ? "Ajoutée aux favoris." : "Retirée des favoris." });
    } });
  const priority = select({ name: "priority", value: "", "aria-label": "Priorité de la série", class: "select serie-priority" },
    [["", "Priorité : —"], ["1", "Priorité haute"], ["2", "Priorité normale"], ["3", "Priorité basse"]]);
  priority.addEventListener("change", () => guard(priority, () => send(`/api/series/${encodeURIComponent(s.id)}/personal`, "PUT",
    { priority: priority.value ? Number(priority.value) : null }, { noQueue: true }), { success: "Priorité enregistrée." }));

  async function loadSheet() {
    try {
      info = await get(`/api/series/${encodeURIComponent(params.id)}/sheet`, { noQueue: true });
    } catch { /* fiche agrégée indisponible (hors ligne) : outils limités au store */ }
    if (!alive) return;
    universe?.refresh(!info);
    if (info?.series) {
      refHead.setDemographic(info.series.demographic, info.series.demographic_label);
      descSlot.replaceChildren(Description({ text: info.series.synopsis, source: synopsisSource(info.series.synopsis_source, info.series.synopsis_lang), lang: info.series.synopsis_lang }) || "");
    }
    if (info?.personal) {
      favorite = Boolean(info.personal.favorite) || isFavorite(s.id);
      favButton.setAttribute("aria-pressed", String(favorite));
      priority.value = info.personal.priority ? String(info.personal.priority) : "";
    }
    editionsBlock.refresh();
    tools.forEach((el) => el.refresh());
    drawSpend();
    drawStatus(); // « Ajouter à mes envies » reflète personal.wish
  }

  async function loadWorth() {
    try {
      const all = await get("/api/valuation?group=serie", { noQueue: true });
      if (!alive) return;
      worth = (all.groups || []).find((g) => g.key === s.id) || null;
    } catch { worth = null; }
    if (alive) drawSpend();
  }

  async function refreshPrices(button) {
    const say = (text, tone) => { priceMsg.textContent = text; priceMsg.dataset.tone = tone || ""; };
    await guard(button, async () => {
      let job;
      try {
        job = await send("/api/prices/refresh", "POST", { series_id: s.id }, { noQueue: true });
      } catch (error) {
        if (error.status !== 409) throw error;
        say(`Relevé impossible : ${error.detail || error.message}`, "warn");
        return;
      }
      say(`Relevé lancé : ${plural(job.total || 0, "tome")}${job.skipped ? ` (${job.skipped} au-delà de 50 non relevés)` : ""}…`);
      for (let i = 0; i < 400 && alive; i += 1) {
        await new Promise((resolve) => { setTimeout(resolve, 1500); });
        if (!alive) return;
        job = await get("/api/prices/refresh", { noQueue: true });
        if (!job.running) break;
        say(`Relevé en cours : ${job.done || 0}/${job.total || 0} tomes…`);
      }
      if (!alive) return;
      if (job.running) { say("Relevé toujours en cours en arrière-plan : revenez plus tard."); return; }
      say(job.error ? `Relevé interrompu : ${job.error}` : `Relevé terminé : ${plural(job.ok || 0, "tome avec un prix", "tomes avec un prix")}, ${plural(job.errors || 0, "échec")}.`, job.error ? "warn" : "ok");
      await loadWorth();
    });
  }

  /** Dépenses de la série (D6) : payé = registre (sheet.spending : achats + port − remboursements) ;
   *  tomes possédés sans achat enregistré valorisés à part, au prix public ou estimé (jamais ajoutés au payé). */
  function drawSpend() {
    const paid = info?.spending;
    if (!paid && !worth) { spend.hidden = true; return; }
    const boxed = new Set(); // tomes d'un coffret possédé : payés avec le coffret
    for (const e of info?.editions || []) for (const box of e.boxes || []) if (box.owned) for (const n of box.numbers || []) boxed.add(`${e.id}:${n}`);
    const unpaid = s.editions.flatMap((e) => store.volumesOf(e.id))
      .filter((v) => store.volumeState(v).owned && typeof v.paid !== "number" && !boxed.has(`${v.edition_id}:${v.number}`));
    let pub = 0; let est = 0; let pubN = 0; let estN = 0; let unknown = 0;
    for (const v of unpaid) {
      if (v.price_new === null || v.price_new === undefined) unknown += 1;
      else if (isEstimated(v.price_source)) { est += Number(v.price_new); estN += 1; } else { pub += Number(v.price_new); pubN += 1; }
    }
    const item = (label, value, note, tone) => h("div", { class: "serie-spend-item", dataset: { tone } },
      h("dt", { text: label }), h("dd", {}, h("span", { class: "num", text: value }), note ? h("small", { class: "serie-spend-note", text: note }) : null));
    const observed = worth ? worth.count - (worth.by_source?.bareme?.count || 0) - (worth.by_source?.estimation?.count || 0) : 0;
    spend.replaceChildren(...[
      paid ? item("Payé", eur(paid.paid || 0), paid.lines ? plural(paid.lines, "ligne au registre", "lignes au registre") : "aucun achat enregistré", "paid") : null,
      worth?.count ? item("Valeur estimée", eur(worth.value || 0), `estimation · ${coverageText(worth.count ? (100 * observed) / worth.count : 0)}`, "value") : null,
      // Tomes possédés sans ligne au registre : leur prix catalogue n'entre ni dans « Payé » ni dans la valeur.
      unpaid.length ? item("Possédés sans achat enregistré", plural(unpaid.length, "tome"),
        [pubN || estN ? `prix catalogue ${eur(pub + est)}${estN ? ` (dont ${plural(estN, "estimé", "estimés")})` : ""}` : null,
          unknown ? `${plural(unknown, "prix inconnu", "prix inconnus")}` : null].filter(Boolean).join(" · ") || null, "unpaid") : null,
    ].filter(Boolean));
    spend.hidden = !(paid?.lines || pubN || estN || worth?.count);
  }

  function drawStatus() {
    const main = s.main || s.editions[0];
    status.replaceChildren(...(s.owned > 0 ? [] : [Notice({
      text: "Série suivie, aucun tome possédé : elle n'est pas dans votre collection. Vous la retrouvez dans Achats › Suivies, le calendrier et les alertes de sortie.",
    }, h("div", { class: "btn-row" },
      Button({ label: "Ajouter à mes achats", icon: "cart", variant: "primary", onClick: () => purchaseDialog(s.id, s.title, { editionId: main?.id }) }),
      WishButton(s.id, { wish: info?.personal?.wish }),
      main ? Button({ label: "Je possède déjà des tomes", variant: "ghost", onClick: () => ownedDialog(main.id, s.title) }) : null,
      Button({ label: "Voir mes séries suivies", variant: "ghost", href: href("/achats", "suivies") })))]));
  }
  function drawTags() {
    const missing = s.editions.flatMap((e) => store.volumesOf(e.id)).filter((v) => store.volumeState(v).state === "manquant" && !v.in_todo && !store.todoFor(v.id));
    tags.replaceChildren(...[
      s.statusLabel ? Tag(s.statusLabel, { icon: "info" }) : null,
      s.missing ? Tag(`Manque ${s.missing}`, { tone: "missing", icon: "plus" }) : null,
      concordance,
    ].filter(Boolean));
    missingSlot.replaceChildren(...[
      missing.length ? Button({ label: `Manquants → liste d'achats (${missing.length})`, icon: "cart", size: "small", onClick: (event) => guard(event.currentTarget, async () => {
        const result = await addTodos(missing);
        toast(`${result.added} tome(s) ajouté(s) à la liste d'achats.`, { tone: "success", action: { label: "Voir mes achats", onClick: () => navigate("#/achats") } });
      }) }) : null,
    ].filter(Boolean));
  }
  /** Case « couverture » : image propre au tome (choisie, ou différente de la couverture d'édition) ;
   *  sinon couverture typographique numérotée, pour ne pas répéter la couverture d'édition. */
  function coverCell(v, e) {
    const own = v.image && (v.image_custom || v.image !== e.cover) ? v.image : null;
    return h("div", { class: "vol-cover-cell", dataset: { own: own ? "1" : "0" } },
      h("span", { class: "thumb vol-cover-thumb", "aria-hidden": "true" }, Cover({ src: own, title: s.title, number: v.number })),
      VolumeTile(v, { mode: "collection", href: href("/serie", s.id, "tome", v.id) }));
  }
  function draw() {
    s = store.series(params.id) || s;
    gauge.replaceChildren(Gauge({ owned: s.owned, read: s.read, total: s.total }));
    drawStatus();
    drawTags();
    if (tab !== "tomes") return;
    const reading = view.mode === "lecture";
    // Aide seulement en mode Lecture (le toucher y change de sens) : pas d'aide permanente en mode Collection.
    hint.textContent = reading ? "Mode Lecture : touchez un tome pour marquer lus les tomes 1 à N ; touchez un tome lu pour le marquer non lu, avec les suivants." : "";
    hint.hidden = !reading;
    grids.replaceChildren(...s.editions.map((e) => {
      if (!tools.has(e.id)) tools.set(e.id, EditionTools(e, { sheet: () => info, reload }));
      const el = tools.get(e.id);
      el.refresh();
      return h("section", { class: "card stack-s", dataset: { editionId: e.id } },
        h("div", { class: "row-between" }, h("h3", { text: e.edition }), h("span", { class: "muted small", text: e.publisher })),
        h("div", { class: ["vol-grid", !reading && view.covers && "vol-grid--covers"] }, store.volumesOf(e.id).map((v) => (reading
          ? VolumeTile(v, { mode: "lecture", state: v.read && !store.volumeState(v).owned ? "lu" : undefined, onClick: (vol, event) => toggleRead(vol, event.currentTarget) })
          : view.covers ? coverCell(v, e)
            : VolumeTile(v, { mode: "collection", href: href("/serie", s.id, "tome", v.id) })))),
        el);
    }), editionsBlock);
    legend.replaceChildren(Legend({ mode: view.mode }));
    placeInline();
    drawSpend();
  }
  const owning = ownedNow();
  // Actions destructives regroupées dans un menu ⋯ unique (jamais au niveau de Favori).
  const moreBtn = Button({ label: "Plus d'actions sur la série", icon: "more", variant: "ghost", iconOnly: true, attrs: { "aria-haspopup": "menu", "aria-expanded": "false" },
    onClick: (event) => Menu(event.currentTarget, [
      { label: owning ? "Retirer cette série" : "Ne plus suivre", hint: owning ? "La masquer de la collection (réversible)" : "Ni alertes, ni calendrier", icon: "x", danger: true, onClick: removeSeries },
      ...(isLocalSeries(s.id) ? [{ label: "Supprimer définitivement la série", hint: "Série créée ici : tout est effacé", icon: "trash", danger: true,
        onClick: () => deleteLocalSeries({ seriesId: s.id, title: s.title, button: moreBtn, onDeleted: async () => { await fresh(); ctx.navigate("#/collection", { replace: true }); } }) }] : []),
    ]) });
  async function removeSeries() {
    const button = moreBtn;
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
  }
  const back = owning ? { href: "#/collection", label: "Collection" } : { href: href("/achats", "suivies"), label: "Séries suivies" };
  const body = tab === "infos"
    ? h("div", { class: "stack" }, SourcesBlock(s.id), SeriesInfo(s.id, { title: s.title }))
    : tab === "casting" ? Casting(s.id)
    : tab === "univers" ? universe
    : h("div", { class: "stack" },
      h("div", { class: "serie-toolbar" },
        Segmented({ label: "Affichage des tomes", value: view.mode, options: [{ value: "collection", label: "Collection", icon: "books" }, { value: "lecture", label: "Lecture", icon: "book-open" }],
          onChange: (mode) => { view.mode = mode; setView("serie", { mode }); draw(); } }),
        // Couvertures propres à chaque tome (option : la grille compacte reste le défaut, plus légère).
        h("div", { class: "serie-covers-switch" }, Switch({ label: "Couvertures des tomes", checked: Boolean(view.covers), onChange: (on) => { view.covers = on; setView("serie", { covers: on }); draw(); } })),
        // Légende repliée par défaut sur mobile (< 768 px) : la grille passe avant.
        h("details", { class: "disclosure serie-legend-box", open: matchMedia("(min-width: 768px)").matches }, h("summary", { text: "Légende" }), legend)),
      hint,
      grids);
  const subtitle = [s.authors.join(", "), s.publishers.join(", ")].filter(Boolean).join(" · ");
  root.append(h("div", { class: "page serie-page" },
    h("a", { class: "back-link", href: back.href }, icon("chevron-left"), back.label),
    // En-tête : couverture (96 px sur mobile) à côté du titre, jauge, état, dépenses, actions.
    h("header", { class: "serie-hero" }, h("div", { class: "thumb serie-cover" }, Cover({ src: s.cover, title: s.title })),
      h("div", { class: "serie-hero-main" },
        h("h1", { class: "serie-title", text: s.title, tabindex: "-1" }),
        subtitle ? h("p", { class: "serie-sub", text: subtitle }) : null,
        refHead,
        gauge, tags, spend, priceTools),
      h("div", { class: "serie-actions" }, missingSlot, favButton, priority, moreBtn)),
    status,
    descSlot,
    WhereToBuy(buyTarget(s)),
    Tabs({ label: "Rubriques de la série", current: tab, items: TABS.map((t) => ({ ...t, href: t.id === "tomes" ? href("/serie", s.id) : href("/serie", s.id, t.id) })) }),
    body));
  smartBack(root.querySelector(".back-link"), owning ? "collection" : "achats");
  draw();
  loadSheet();
  usePrixCss();
  loadWorth();
  loadLists().then(() => { if (alive && !info?.personal) { favorite = isFavorite(s.id); favButton.setAttribute("aria-pressed", String(favorite)); } }).catch(() => {});
  update(params);
  const unsubscribe = store.subscribe(draw);
  return () => { alive = false; unsubscribe(); sheet?.close("route"); sheet = null; inline?.node.remove(); inline = null; };
}

/** Détail du tome sous la grille (tablette, ordinateur) : on garde la grille sous les yeux et on
    passe d'un tome à l'autre d'un clic ; « Fermer » revient à la fiche de la série. */
function openInline(v) {
  const vid = v.id;
  const body = h("div", {});
  const refresh = async (open = null) => {
    await fresh();
    if (inline?.vid !== vid) return;
    const now = store.volume(vid);
    if (now) body.replaceChildren(VolumePanel(now, { open, refresh }));
    else navigate(href("/serie", currentId), { fresh: false, replace: true });
  };
  body.append(VolumePanel(v, { refresh }));
  const node = h("section", { class: "card stack-s tome-inline", "aria-label": `Détail du tome ${v.number}` },
    h("div", { class: "row-between" }, h("h4", { class: "tome-inline-title", text: `${v.series} — tome ${v.number}` }),
      Button({ label: "Fermer le détail", icon: "x", variant: "ghost", iconOnly: true, onClick: () => navigate(href("/serie", currentId), { fresh: false, replace: true }) })),
    body);
  inline?.node.remove();
  inline = { node, body, vid, editionId: v.edition_id };
  placeInline();
  requestAnimationFrame(() => node.isConnected && node.scrollIntoView({ block: "nearest", behavior: "smooth" }));
}

/** Ouverture/fermeture du panneau tome sans redessiner la page (contenu : serie-tome.js). */
export function update(params) {
  if (params.id !== currentId || !store.series(currentId)) return false;
  if ((TABS.some((t) => t.id === params.tab) ? params.tab : "tomes") !== currentTab) return false;
  if (!params.volumeId) { sheet?.close("route"); sheet = null; closeInline(); return true; }
  const v = store.volume(params.volumeId);
  if (!v || store.seriesOfVolume(v)?.id !== currentId) {
    sheet?.close("route");
    sheet = null;
    closeInline();
    return true;
  }
  sheet?.close("route");
  sheet = null;
  const vid = v.id;
  if (window.matchMedia?.(INLINE).matches) {
    openInline(v);
    return true;
  }
  closeInline();
  const back = cameFrom();
  let panel = null;
  const refresh = async (open = null) => {
    const origin = panel;
    await fresh();
    if (sheet !== origin || !origin) return;
    const now = store.volume(vid);
    if (now) origin.body.replaceChildren(VolumePanel(now, { open, refresh }));
    else origin.close("route");
  };
  panel = Sheet({
    title: `${v.series} — tome ${v.number}`,
    content: VolumePanel(v, { refresh }),
    onClose: (reason) => {
      if (sheet === panel) sheet = null;
      if (reason === "route") return;
      if (back?.params.id === currentId && !back.params.volumeId) history.back();
      else navigate(href("/serie", currentId), { fresh: false, replace: true });
    },
  });
  sheet = panel;
  return true;
}
