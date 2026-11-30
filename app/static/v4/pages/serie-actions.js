/* Actions explicites sur une série NON possédée (fiche série, fiche découverte, recherche) :
   « Suivre cette série » (sans possession), « Ajouter à mes achats » (tomes choisis → liste
   d'achats), « Je possède déjà des tomes » (action secondaire). Règle : collection = possession ;
   rien n'est jamais ajouté implicitement à la collection.
   Contrats : POST /api/catalog/series/{id}/follow, POST /api/catalog/online/adopt,
   POST /api/series/{id}/todos, POST /api/editions/{id}/owned-range, GET /api/connectors,
   PUT /api/wishlist/series/{id} {wish} (« Ajouter à mes envies », WishButton). */
import * as store from "../core/store.js";
import { get, send } from "../core/api.js";
import { href, navigate } from "../core/router.js";
import { Button, Field, Modal, Notice, guard, h, input, toast } from "../core/ui.js";

const RANGE = /^\s*\d+(\s*-\s*\d+)?(\s*[,;]\s*\d+(\s*-\s*\d+)?)*\s*$/;

// ------------------------------------------------------------------ connecteurs (cache court)
let connectorsCache = null;
let connectorsAt = 0;
/** { anilist, wikipedia, mangacollec, isbn, any } : connecteurs actifs (mis en cache 30 s). */
export async function activeConnectors({ force = false } = {}) {
  if (!force && connectorsCache && Date.now() - connectorsAt < 30000) return connectorsCache;
  const list = await get("/api/connectors").catch(() => []);
  const on = (id) => list.some((c) => c.id === id && c.enabled);
  connectorsCache = {
    anilist: on("anilist"), wikipedia: on("wikipedia"), mangacollec: on("mangacollec"),
    isbn: on("openlibrary") || on("googlebooks"),
  };
  connectorsCache.online = connectorsCache.anilist || connectorsCache.mangacollec;
  connectorsAt = Date.now();
  return connectorsCache;
}

/** Lien de recherche MangaCollec (pages publiques, via le moteur ; même motif que le report ⇄). */
export const mangacollecSearchUrl = (query) => `https://www.google.com/search?q=${encodeURIComponent(`site:mangacollec.com ${query}`)}`;

// ------------------------------------------------------------------ série connue localement
/** Suit une série du catalogue local (aucun tome possédé). */
export async function followKnown(seriesId, button) {
  return guard(button, async () => {
    await send(`/api/catalog/series/${encodeURIComponent(seriesId)}/follow`, "POST", {}, { noQueue: true });
    await store.load({ force: true });
    return true;
  }, { success: "Série suivie : elle n'entre dans la collection qu'avec un premier tome possédé." });
}

function numbersField(label, help, value = "") {
  const control = input({ name: "numbers", value, placeholder: "1-3", maxlength: "200", inputmode: "numeric", required: true });
  return { control, field: Field({ label, control, help }) };
}

function readNumbers(control) {
  const value = control.value.trim();
  if (!RANGE.test(value)) {
    control.setAttribute("aria-invalid", "true");
    toast("Tomes : format « 1-3, 5 ».", { tone: "error" });
    return null;
  }
  control.removeAttribute("aria-invalid");
  return value;
}

/** Feedback après ajout à la liste d'achats. */
function purchasesToast(result) {
  const skipped = (result.skipped_numbers || []).length;
  const missing = (result.missing_numbers || []).length;
  const extra = [skipped ? `${skipped} déjà possédé(s) ou déjà dans la liste` : null, missing ? `tome(s) ${result.missing_numbers.join(", ")} inconnu(s)` : null].filter(Boolean).join(" · ");
  toast(`${result.added} tome(s) ajouté(s) à vos achats${extra ? ` (${extra})` : ""}.`, {
    tone: result.added ? "success" : "info", action: { label: "Voir mes achats", onClick: () => navigate("#/achats") },
  });
}

/**
 * « Ajouter à mes envies » / « Retirer des envies » (PUT /api/wishlist/series/{id} {wish}) pour une série
 * sans tome possédé : ni suivi ni possession, elle n'entre jamais dans la collection (Achats › Envies).
 * `wish` : état actuel (sheet.personal.wish) ; `onChange(wish)` après l'écriture.
 */
export function WishButton(seriesId, { wish = false, onChange } = {}) {
  let current = Boolean(wish);
  const button = Button({ label: current ? "Dans mes envies" : "Ajouter à mes envies", icon: "star",
    attrs: { "aria-pressed": String(current), class: "btn btn--ghost wish-btn" },
    onClick: () => guard(button, async () => {
      const next = !current;
      await send(`/api/wishlist/series/${encodeURIComponent(seriesId)}`, "PUT", { wish: next }, { noQueue: true });
      current = next;
      button.setAttribute("aria-pressed", String(current));
      button.lastChild.textContent = current ? "Dans mes envies" : "Ajouter à mes envies";
      onChange?.(current);
      toast(current ? "Ajoutée à vos envies (Achats › Envies) : hors collection." : "Retirée de vos envies.", {
        tone: "success", action: current ? { label: "Voir mes envies", onClick: () => navigate(href("/achats", "envies")) } : undefined });
    }) });
  return button;
}

/** « Ajouter à mes achats » pour une série connue localement (édition principale). */
export function purchaseDialog(seriesId, title, { editionId } = {}) {
  const { control, field } = numbersField("Tomes à acheter", "Exemple : 1-3, 5. Ils vont dans Achats › Ma liste, sans entrer dans la collection.", "1");
  const modal = Modal({
    title: `Ajouter à mes achats — ${title}`,
    content: h("form", { class: "stack", on: { submit: (e) => { e.preventDefault(); modal.foot?.querySelector(".btn--primary")?.click(); } } }, field),
    actions: [{ label: "Annuler", variant: "ghost", value: false }, {
      label: "Ajouter à mes achats", variant: "primary", icon: "cart",
      onClick: (e, m) => guard(e.currentTarget, async () => {
        const numbers = readNumbers(control);
        if (!numbers) return;
        const result = await send(`/api/series/${encodeURIComponent(seriesId)}/todos`, "POST", { numbers, ...(editionId ? { edition_id: editionId } : {}) }, { noQueue: true });
        await store.reloadTodos().catch(() => {});
        m.close(true);
        purchasesToast(result);
      }),
    }],
  });
  control.focus();
  return modal;
}

/** « Je possède déjà des tomes » : action explicite, la série entre alors dans la collection. */
export function ownedDialog(editionId, title) {
  const { control, field } = numbersField("Tomes que vous possédez", "Exemple : 1-5, 7. La série entrera dans votre collection.");
  const modal = Modal({
    title: `Je possède déjà des tomes — ${title}`,
    content: h("form", { class: "stack", on: { submit: (e) => { e.preventDefault(); modal.foot?.querySelector(".btn--primary")?.click(); } } }, field),
    actions: [{ label: "Annuler", variant: "ghost", value: false }, {
      label: "Marquer possédés", variant: "primary", icon: "check",
      onClick: (e, m) => guard(e.currentTarget, async () => {
        const numbers = readNumbers(control);
        if (!numbers) return;
        const result = await send(`/api/editions/${encodeURIComponent(editionId)}/owned-range`, "POST", { numbers, owned: true }, { noQueue: true });
        await store.load({ force: true });
        m.close(true);
        toast(`${result.changed} tome(s) marqué(s) possédé(s).`, { tone: "success" });
      }),
    }],
  });
  control.focus();
  return modal;
}

// ------------------------------------------------------------------ résultat en ligne
/**
 * Formulaire prérempli (titre, auteurs, éditeur, tomes) pour un résultat en ligne, puis :
 * mode "suivre" → série locale créée et suivie (0 tome possédé) ;
 * mode "achats" → série locale créée (non suivie) + tomes choisis dans la liste d'achats ;
 * mode "possede" → série créée avec les tomes possédés indiqués (action secondaire).
 * `item` : { title, authors?, publisher?, volumes?, cover?, anilist_id? }.
 */
export function onlineDialog(item, mode) {
  const titles = { suivre: "Suivre cette série", achats: "Ajouter à mes achats", possede: "Je possède déjà des tomes" };
  const known = Number(item.volumes) || null;
  const f = {
    title: input({ name: "title", value: item.title || "", maxlength: "200", required: true }),
    authors: input({ name: "authors", value: item.authors || "", maxlength: "300", placeholder: "Prénom Nom, Autre Auteur" }),
    publisher: input({ name: "publisher", value: item.publisher || "", maxlength: "100", placeholder: "Éditeur français" }),
    released: input({ name: "released", type: "number", min: "0", max: "1000", inputmode: "numeric", value: String(known || 1) }),
  };
  const numbers = mode === "suivre" ? null : numbersField(mode === "achats" ? "Tomes à acheter" : "Tomes que vous possédez",
    mode === "achats" ? "Exemple : 1-3. Liste d'achats seulement : ni suivi, ni collection." : "Exemple : 1-5. La série entrera dans votre collection.", "1");
  const modal = Modal({
    title: `${titles[mode]} — ${item.title || "série"}`,
    content: h("form", { class: "stack", on: { submit: (e) => { e.preventDefault(); modal.foot?.querySelector(".btn--primary")?.click(); } } },
      Notice({ text: mode === "suivre"
        ? "La série sera créée dans votre catalogue et suivie (sorties, calendrier, manquants « à commencer »), sans aucun tome possédé."
        : "Vérifiez les informations trouvées en ligne : elles restent modifiables ensuite." }),
      h("div", { class: "form-grid" },
        Field({ label: "Titre", full: true, control: f.title }),
        Field({ label: "Auteurs", control: f.authors }),
        Field({ label: "Éditeur", control: f.publisher }),
        Field({ label: "Tomes parus en France", control: f.released, help: known ? `${known} tome(s) connu(s) en ligne (souvent le décompte japonais).` : "À défaut, 1." }),
        numbers ? numbers.field : null)),
    actions: [{ label: "Annuler", variant: "ghost", value: false }, {
      label: titles[mode], variant: "primary", icon: mode === "achats" ? "cart" : mode === "suivre" ? "star" : "check",
      onClick: (e, m) => guard(e.currentTarget, async () => {
        const title = f.title.value.trim();
        if (!title) { f.title.setAttribute("aria-invalid", "true"); toast("Titre : obligatoire.", { tone: "error" }); return; }
        const chosen = numbers ? readNumbers(numbers.control) : "";
        if (numbers && !chosen) return;
        const released = Math.max(0, Math.min(1000, parseInt(f.released.value, 10) || 1));
        const cover = /^https:\/\/\S+$/.test(item.cover || "") ? item.cover : null;
        const adopted = await send("/api/catalog/online/adopt", "POST", {
          title, authors: f.authors.value.trim(), publisher: f.publisher.value.trim(), released,
          total: known && known > released ? known : null, cover, anilist_id: item.anilist_id || null,
          follow: mode !== "achats", owned: mode === "possede" ? chosen : "",
        }, { noQueue: true });
        if (mode === "achats") {
          const result = await send(`/api/series/${encodeURIComponent(adopted.series_id)}/todos`, "POST", { numbers: chosen }, { noQueue: true });
          await store.reloadTodos().catch(() => {});
          m.close(true);
          purchasesToast(result);
          navigate(href("/serie", adopted.series_id));
          return;
        }
        await store.load({ force: true });
        m.close(true);
        toast(mode === "suivre" ? `« ${title} » suivie, sans tome possédé (Achats › Suivies).` : `« ${title} » ajoutée à votre collection.`, { tone: "success" });
        navigate(href("/serie", adopted.series_id));
      }),
    }],
  });
  f.title.focus();
  return modal;
}
