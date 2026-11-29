/* Ajout (lot L5) — #/ajout (et menu ＋). Ajouter une série en ≤ 3 étapes :
   1. une seule recherche dans le catalogue local (/api/catalog/search) ;
   2. choisir une série connue (« Suivre ») ou « Créer moi-même » — formulaire prérempli avec le titre :
      titre, auteurs, éditeur, tomes parus, tomes possédés « 1-5, 7 », statut ; le reste replié ;
   3. confirmation → page de la série.
   Autres entrées : importer un fichier (Paramètres › Données), scanner un code-barres (mode magasin). */

import * as store from "../core/store.js";
import { get, send } from "../core/api.js";
import { href } from "../core/router.js";
import { Button, EmptyState, Field, Notice, PageHead, Segmented, Tag, confirmDialog, guard, h, icon, input, toast } from "../core/ui.js";
import { normalize } from "../core/search.js";
import { plural } from "../core/format.js";
import { ShoppingSearch, ensureCss } from "./achats-common.js";
import { openDiscover } from "./collection-tabs.js";
import { activeConnectors } from "./serie-actions.js";

export function render(root, params, ctx) {
  ensureCss("achats");
  ctx.setTitle("Ajouter une série");
  const field = input({ name: "q", type: "search", maxlength: 200, placeholder: "Titre de la série", autocomplete: "off", enterkeyhint: "search", "aria-label": "Titre de la série", value: params.query?.q || "" });
  const results = h("div", { class: "stack-s", "aria-live": "polite" });
  const mcHost = h("div");
  const formHost = h("div");
  let timer = null;
  let token = 0;

  const searchForm = h("form", { class: "shop-search", role: "search" }, icon("search", "shop-search-ico"), field, Button({ label: "Chercher", type: "submit", variant: "primary" }));
  searchForm.addEventListener("submit", (e) => { e.preventDefault(); clearTimeout(timer); search(); });
  field.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(search, 250); });

  root.append(h("div", { class: "page ajout" },
    PageHead({ title: "Ajouter une série", subtitle: "Cherchez le titre ; s'il n'est pas connu, créez-la vous-même en un formulaire." }),
    h("ol", { class: "steps", "aria-label": "Étapes" }, h("li", { text: "Chercher" }), h("li", { text: "Choisir ou créer" }), h("li", { text: "C'est fait" })),
    searchForm, results, formHost,
    h("section", { class: "card stack-s ajout-others" }, h("h2", { text: "Autres façons d'ajouter" }),
      h("div", { class: "btn-row" },
        Button({ label: "Scanner un code-barres", icon: "scan", href: href("/magasin", { scan: 1 }) }),
        Button({ label: "Importer un fichier", icon: "upload", href: "#/parametres/donnees" })),
      h("p", { class: "muted xs", text: "Import : CSV, Excel ou liste d'ISBN, dans Paramètres › Ma collection et données." }),
      mcHost)));

  // Connecteurs actifs (cache 30 s) : « Chercher sur AniList » et le lien MangaCollec n'apparaissent que s'ils sont actifs.
  const connectors = activeConnectors({ force: true }).catch(() => ({}));

  // Lien MangaCollec (connecteur actif seulement) : la série est suivie, sans tome possédé.
  connectors.then((c) => {
    if (!c.mangacollec || !mcHost.isConnected) return;
    const link = input({ name: "reference", type: "url", maxlength: "300", placeholder: "https://www.mangacollec.com/series/…", required: true });
    const submit = Button({ label: "Suivre depuis ce lien", icon: "star", type: "submit" });
    const form = h("form", { class: "stack-s" }, Field({ label: "Lien MangaCollec d'une série", control: link, help: "La série sera suivie, sans entrer dans la collection (aucun tome possédé)." }), h("div", { class: "btn-row" }, submit));
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const res = await guard(submit, () => send("/api/local/series", "POST", { reference: link.value.trim() }, { noQueue: true }), { success: "Série suivie depuis MangaCollec." });
      if (!res) return;
      await store.load({ force: true }).catch(() => {});
      ctx.navigate(href("/serie", res.series_id));
    });
    mcHost.replaceChildren(form);
  }).catch(() => {});

  async function search() {
    const q = field.value.trim().slice(0, 200);
    const mine = ++token;
    if (q.length < 2) { results.replaceChildren(); return; }
    let found = [];
    const online = connectors.then((c) => Boolean(c.anilist));
    try { found = (await get(`/api/catalog/search?q=${encodeURIComponent(q)}`)).local || []; } catch (error) {
      if (mine === token) results.replaceChildren(Notice({ tone: "warn", text: error.message }), ShoppingSearch({ query: q }));
      return;
    }
    const anilist = await online;
    if (mine !== token) return;
    const createBtn = Button({ label: `Créer « ${q} » moi-même`, icon: "plus", variant: found.length ? "secondary" : "primary", onClick: () => showForm(q) });
    results.replaceChildren(
      found.length ? h("ul", { class: "list card ajout-results" }, found.slice(0, 12).map((r) => h("li", { class: "list-row" },
        h("span", { class: "list-row-main" }, h("span", { text: r.title }),
          h("small", { text: [r.publisher, r.volumes ? plural(r.volumes, "tome") : null, r.editions > 1 ? plural(r.editions, "édition") : null].filter(Boolean).join(" · ") })),
        r.owned > 0
          ? h("span", { class: "row" }, Tag("Dans ma collection", { tone: "read", icon: "check" }), Button({ label: "Ouvrir", size: "small", variant: "ghost", href: href("/serie", r.series_id) }))
          : h("span", { class: "row" }, Tag(r.following ? "Suivie · non possédée" : "Hors collection", {}), Button({ label: "Voir la fiche", size: "small", href: href("/serie", r.series_id) })))))
        : EmptyState({ icon: "search", title: "Série inconnue du catalogue", text: "Créez-la vous-même : titre et tomes possédés suffisent." }),
      h("div", { class: "btn-row" }, createBtn, anilist ? Button({ label: "Chercher sur AniList", onClick: (event) => searchOnline(q, event.currentTarget) }) : null),
      ...(!found.some((r) => r.owned > 0) ? [ShoppingSearch({ query: q })] : []));
  }

  async function searchOnline(query, button) {
    await guard(button, async () => {
      const connectors = await get("/api/connectors");
      if (!connectors.some((connector) => connector.id === "anilist" && connector.enabled)) {
        toast("Activez AniList dans Paramètres › Connecteurs pour rechercher en ligne.");
        return;
      }
      const { result } = await get(`/api/catalog/anilist?q=${encodeURIComponent(query)}`);
      if (!button.isConnected || field.value.trim() !== query) return;
      if (!result) { toast("Aucune fiche correspondante sur AniList."); return; }
      const title = result.title_en || result.title;
      results.append(h("section", { class: "card stack-s" },
        h("h2", { text: title }), h("p", { class: "muted", text: "AniList · Correspondance à vérifier" }),
        Button({ label: "Voir la fiche AniList", onClick: () => openDiscover({ ...result, title }) }),
        ShoppingSearch({ query: title })));
    });
  }

  /** Série déjà connue (store local : suivie ou possédée) de même titre normalisé. */
  const sameTitle = (title) => {
    const key = normalize(title);
    return key ? store.seriesList().find((x) => normalize(x.title) === key) || null : null;
  };
  const knownLabel = (x) => (x.owned > 0 ? "dans votre collection" : x.following ? "déjà suivie" : "déjà connue");

  function showForm(title) {
    let status = "en_cours";
    const titleInput = input({ name: "title", value: title, required: true, maxlength: "200" });
    const dupHost = h("div", { "aria-live": "polite" });
    const drawDup = () => {
      const x = sameTitle(titleInput.value);
      dupHost.replaceChildren(...(x ? [Notice({ tone: "warn", text: `« ${x.title} » existe déjà (${knownLabel(x)}). La créer à nouveau ferait un doublon.` },
        h("div", { class: "btn-row" }, Button({ label: "Ouvrir la fiche existante", icon: "chevron-right", size: "small", href: href("/serie", x.id) })))] : []));
    };
    titleInput.addEventListener("input", drawDup);
    drawDup();
    const form = h("form", { class: "card stack ajout-form", novalidate: true },
      h("h2", { text: "Créer la série" }),
      dupHost,
      h("div", { class: "form-grid" },
        Field({ label: "Titre", full: true, control: titleInput }),
        Field({ label: "Tomes possédés", control: input({ name: "owned", placeholder: "1-5, 7", maxlength: "500", inputmode: "numeric" }), help: "Exemple : 1-5, 7. Vide = aucun : la série est suivie sans entrer dans la collection." }),
        Field({ label: "Tomes parus", control: input({ name: "released", type: "number", min: "0", max: "1000", inputmode: "numeric", placeholder: "Facultatif" }), help: "Si vous ne savez pas : le plus grand tome possédé." }),
        Field({ label: "Auteurs", control: input({ name: "authors", maxlength: "300", placeholder: "Prénom Nom, Autre Auteur" }) }),
        Field({ label: "Éditeur", control: input({ name: "publisher", maxlength: "100", list: "ajout-editeurs" }) }),
        h("datalist", { id: "ajout-editeurs" }, [...new Set(store.editions().map((e) => e.publisher).filter(Boolean))].sort().map((p) => h("option", { value: p }))),
        h("div", { class: "field" }, h("span", { class: "field-label", text: "Statut de la série" }),
          Segmented({ label: "Statut de la série", value: status, options: [{ value: "en_cours", label: "En cours" }, { value: "terminee", label: "Terminée" }, { value: "arret", label: "Arrêtée" }], onChange: (v) => { status = v; } }))),
      h("details", { class: "ajout-advanced" }, h("summary", { text: "Plus d'options" }),
        h("div", { class: "form-grid" },
          Field({ label: "Tomes prévus au total", control: input({ name: "total", type: "number", min: "0", max: "1000", inputmode: "numeric" }), help: "Tomes annoncés non parus compris." }),
          Field({ label: "Type", control: input({ name: "type", value: "Manga", maxlength: "40" }) }),
          Field({ label: "Nom de l'édition", control: input({ name: "edition", maxlength: "100", placeholder: "Collector, Perfect…" }) }),
          Field({ label: "ISBN du tome 1", control: input({ name: "isbn", maxlength: "20", inputmode: "numeric" }) }),
          Field({ label: "Couverture (adresse https)", full: true, control: input({ name: "cover", type: "url", maxlength: "500", placeholder: "https://…" }) }))),
      h("div", { class: "form-actions" }, Button({ label: "Créer la série", icon: "check", type: "submit", variant: "primary" }), Button({ label: "Annuler", variant: "ghost", onClick: () => formHost.replaceChildren() })));
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const el = form.elements;
      const owned = el.owned.value.trim();
      if (owned && !/^\s*\d+(\s*-\s*\d+)?(\s*[,;]\s*\d+(\s*-\s*\d+)?)*\s*$/.test(owned)) { el.owned.setAttribute("aria-invalid", "true"); toastErr("Tomes possédés : format « 1-5, 7 »."); return; }
      const maxOwned = Math.max(0, ...owned.split(/[,;]/).flatMap((p) => p.split("-")).map((n) => parseInt(n, 10)).filter(Number.isFinite));
      const released = el.released.value ? parseInt(el.released.value, 10) : Math.max(maxOwned, 1);
      const cover = el.cover.value.trim();
      if (cover && !/^https:\/\/\S+$/.test(cover)) { toastErr("Couverture : adresse https:// attendue."); return; }
      const payload = { title: el.title.value.trim(), owned, released, status, authors: el.authors.value.trim(), publisher: el.publisher.value.trim(),
        type_name: el.type.value.trim() || "Manga", total: el.total.value ? parseInt(el.total.value, 10) : null,
        edition_title: el.edition.value.trim() || null, isbn_first: el.isbn.value.trim() || null, cover: cover || null };
      if (!payload.title) { toastErr("Titre : obligatoire."); return; }
      const dup = sameTitle(payload.title);
      if (dup && !await confirmDialog({
        title: "Cette série existe déjà",
        text: `« ${dup.title} » est ${knownLabel(dup)}. Créer une seconde série du même titre ? (Pour une autre édition, utilisez plutôt « Créer une autre édition » dans sa fiche.)`,
        confirmLabel: "Créer quand même",
      })) { drawDup(); return; }
      const res = await guard(form.querySelector("[type=submit]"), () => send("/api/local/series/create", "POST", payload), { success: `« ${payload.title} » créée${res0(owned)}` });
      if (!res) return;
      await store.load({ force: true }).catch(() => {});
      ctx.navigate(href("/serie", res.series_id));
    });
    formHost.replaceChildren(form);
    form.elements.owned.focus();
  }

  const res0 = (owned) => (owned ? ` (tomes ${owned} possédés)` : "");
  const toastErr = (message) => toast(message, { tone: "error" });

  if (params.query?.creer) showForm(field.value.trim());
  if (field.value) search();
  else field.focus({ preventScroll: true });
}
