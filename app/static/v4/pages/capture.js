/* Page #/capture (besoin B4) : confirmation d'un prix reçu du favori « Envoyer à MangaTrack » ou du
   partage mobile (share_target PWA → GET /capture → 303 vers #/capture?url=&title=&text=&isbn=&asin=&price=&currency=&shop=).
   Les paramètres viennent d'une page tierce : ils sont affichés en TEXTE uniquement (textContent),
   jamais interprétés comme HTML, et rien n'est écrit sans clic sur « Enregistrer ».
   Tome reconnu par ISBN dans le store, sinon choix série → tome (ou ISBN seul : tome du catalogue).
   Contrats : POST /api/prices/capture {volume_id | isbn, shop?, price, url, condition?} → 201 ;
   422 (adresse, boutique, prix) et 404 (ISBN inconnu) affichés tels quels.
   BookmarkletCard() : section « favori » (GET /api/capture/bookmarklet), aussi destinée aux Paramètres. */
import * as store from "../core/store.js";
import { get, send } from "../core/api.js";
import { href } from "../core/router.js";
import { Button, Field, Notice, PageHead, Segmented, guard, h, icon, input, select, toast } from "../core/ui.js";
import { eur } from "../core/format.js";
import { useCss } from "./collection-shared.js";

const isHttps = (url) => /^https:\/\/[^\s]+$/.test(url || "");
const clip = (value, n) => String(value ?? "").slice(0, n);
const ISBN_MODE = "__isbn";

/** Boutiques proposables (configurées, hors MangaCollec et recherches Google). */
const captureShops = () => (store.settings().shops || []).filter((s) => s.id !== "mangacollec" && !/google\.[a-z.]+\/search/.test(s.url || ""));

/** Ligne « reçu » : libellé + valeur en texte brut (jamais du HTML). */
const received = (label, value, { mono = false } = {}) => (value ? h("div", { class: "capture-field" },
  h("dt", { text: label }), h("dd", { class: mono ? "capture-mono" : null, text: value })) : null);

export function render(root, params, ctx) {
  useCss("capture");
  ctx.setTitle("Confirmer un prix");
  const q = params.query || {};
  const given = {
    url: clip(q.url, 2000), title: clip(q.title, 200), text: clip(q.text, 500), isbn: clip(q.isbn, 17).replace(/[^0-9Xx]/g, ""),
    asin: clip(q.asin, 10), price: clip(q.price, 12), currency: clip(q.currency, 3).toUpperCase(), shop: clip(q.shop, 40),
  };
  const page = h("div", { class: "page capture-page" },
    PageHead({ title: "Confirmer un prix", subtitle: "Relevé envoyé depuis la page d'une boutique : vérifiez avant d'enregistrer.", back: { href: "#/", label: "Accueil" } }));
  root.append(page);
  if (!given.url && !given.title && !given.text && !given.isbn && !given.price) {
    page.append(Notice({ text: "Aucun prix reçu. Utilisez le favori « Envoyer à MangaTrack » sur la page d'un produit, ou partagez la page vers MangaTrack depuis votre mobile." }),
      BookmarkletCard());
    return () => {};
  }

  // ---- ce qui a été reçu (texte seulement)
  page.append(h("section", { class: "card stack-s capture-received", "aria-label": "Informations reçues" },
    h("h2", { class: "h3", text: "Reçu de la page" }),
    h("dl", { class: "capture-list" },
      received("Titre", given.title), received("Adresse", given.url, { mono: true }), received("Texte partagé", given.text),
      received("ISBN", given.isbn, { mono: true }), received("ASIN", given.asin, { mono: true }),
      received("Prix lu", given.price ? `${given.price} ${given.currency || ""}`.trim() : null)),
    h("p", { class: "muted xs", text: "Ces informations viennent d'une page externe : elles ne sont enregistrées qu'après votre confirmation." })));

  // ---- tome
  const known = given.isbn ? store.byIsbn(given.isbn) : null;
  const knownVolume = known && known.id ? known : null;
  let volumeId = knownVolume?.id || "";
  const tomeSlot = h("div", { class: "stack-s" });
  const seriesSelect = select({ name: "series", "aria-label": "Série" }, [["", "Choisir une série…"],
    ...store.seriesList().slice().sort((a, b) => a.title.localeCompare(b.title, "fr")).map((s) => [s.id, s.title])]);
  const volumeSelect = select({ name: "volume", "aria-label": "Tome" }, []);
  const fillVolumes = () => {
    const s = store.series(seriesSelect.value);
    const options = given.isbn && !knownVolume ? [[ISBN_MODE, `Tome du catalogue avec l'ISBN ${given.isbn}`]] : [["", "Choisir un tome…"]];
    for (const e of s?.editions || []) for (const v of store.volumesOf(e.id)) options.push([v.id, `Tome ${v.number} · ${e.edition}${v.isbn ? ` · ${v.isbn}` : ""}`]);
    volumeSelect.replaceChildren(...options.map(([value, label]) => h("option", { value, text: label })));
  };
  seriesSelect.addEventListener("change", fillVolumes);
  const drawChooser = () => {
    fillVolumes();
    tomeSlot.replaceChildren(
      given.isbn && !knownVolume ? Notice({ tone: "warn", text: `ISBN ${given.isbn} absent de votre collection : choisissez le tome, ou gardez « tome du catalogue » (refusé si l'ISBN est inconnu).` })
        : !given.isbn ? Notice({ text: "Aucun ISBN reconnu sur la page : choisissez la série puis le tome." }) : "",
      h("div", { class: "form-grid" }, Field({ label: "Série", control: seriesSelect }), Field({ label: "Tome", control: volumeSelect })));
  };
  if (knownVolume) {
    const s = store.seriesOfVolume(knownVolume);
    tomeSlot.append(h("div", { class: "capture-volume" },
      icon("check"), h("div", { class: "grow" }, h("strong", { text: `${knownVolume.series} — tome ${knownVolume.number}` }),
        h("small", { class: "muted", text: `${knownVolume.edition || ""} · ISBN ${knownVolume.isbn || given.isbn}` })),
      s ? h("a", { href: href("/serie", s.id, "tome", knownVolume.id), text: "Voir le tome" }) : null),
    Button({ label: "Ce n'est pas ce tome", variant: "ghost", size: "small", onClick: () => { volumeId = ""; drawChooser(); } }));
  } else {
    drawChooser();
  }

  // ---- boutique, prix, état, adresse
  const shops = captureShops();
  const shopSelect = select({ name: "shop" }, [["", "Déduite de l'adresse"], ...shops.map((s) => [s.id, s.name])]);
  if (shops.some((s) => s.id === given.shop)) shopSelect.value = given.shop;
  const priceInput = input({ name: "price", type: "number", min: "0.01", max: "999.99", step: "0.01", inputmode: "decimal", required: true, value: /^\d+(\.\d+)?$/.test(given.price) ? given.price : "" });
  const urlInput = input({ name: "url", type: "url", maxlength: "2000", required: true, placeholder: "https://…", value: isHttps(given.url) ? given.url : "" });
  let condition = (shops.find((s) => s.id === shopSelect.value)?.condition) === "occasion" ? "occasion" : "neuf";
  const conditionPicker = Segmented({ label: "État", value: condition, options: [{ value: "neuf", label: "Neuf" }, { value: "occasion", label: "Occasion" }], onChange: (v) => { condition = v; } });
  const errorBox = h("div", { class: "capture-error", role: "alert", hidden: true });
  const done = h("div", { "aria-live": "polite" });
  const save = Button({ label: "Enregistrer le prix", icon: "check", variant: "primary", type: "submit" });
  const form = h("form", { class: "card stack capture-form", "aria-label": "Prix à confirmer", novalidate: true },
    h("h2", { class: "h3", text: "Tome concerné" }), tomeSlot,
    h("h2", { class: "h3", text: "Prix relevé" }),
    given.currency && given.currency !== "EUR" ? Notice({ tone: "warn", text: `Devise lue sur la page : ${given.currency}. Saisissez le prix en euros.` }) : null,
    h("div", { class: "form-grid" },
      Field({ label: "Boutique", control: shopSelect, help: "Doit correspondre au domaine de l'adresse." }),
      Field({ label: "Prix (€)", control: priceInput }),
      Field({ label: "Adresse de la page produit", full: true, control: urlInput }),
      h("div", { class: "field full" }, h("span", { class: "field-label", text: "État" }), conditionPicker)),
    errorBox,
    h("div", { class: "btn-row" }, save, Button({ label: "Annuler", variant: "ghost", href: "#/" })),
    done);

  const fail = (message) => { errorBox.replaceChildren(Notice({ tone: "warn", text: message })); errorBox.hidden = false; };
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    errorBox.hidden = true;
    const chosen = volumeId || volumeSelect.value;
    const price = Number(String(priceInput.value).replace(",", "."));
    if (!chosen) { fail("Choisissez le tome concerné."); return; }
    if (!(price > 0 && price < 1000)) { priceInput.setAttribute("aria-invalid", "true"); fail("Prix : entre 0,01 et 999,99 €."); return; }
    priceInput.removeAttribute("aria-invalid");
    if (!isHttps(urlInput.value.trim())) { urlInput.setAttribute("aria-invalid", "true"); fail("Adresse : https:// de la page produit attendue."); return; }
    urlInput.removeAttribute("aria-invalid");
    const body = { price, url: urlInput.value.trim(), condition, ...(shopSelect.value ? { shop: shopSelect.value } : {}),
      ...(chosen === ISBN_MODE ? { isbn: given.isbn } : { volume_id: chosen }) };
    let saved = false;
    guard(save, async () => {
      try {
        const result = await send("/api/prices/capture", "POST", body, { noQueue: true });
        const v = store.volume(result.volume_id);
        const s = v ? store.seriesOfVolume(v) : null;
        done.replaceChildren(Notice({ tone: "ok", text: `Prix enregistré : ${eur(result.price)} chez ${result.shop_name} (${result.condition}).` },
          s ? h("p", {}, h("a", { href: href("/serie", s.id, "tome", v.id), text: `Voir ${v.series} — tome ${v.number}` })) : null));
        saved = true;
        toast("Prix enregistré.", { tone: "success" });
      } catch (error) {
        if (error.status === 422 || error.status === 404) { fail(`Refusé : ${error.message}`); return; }
        throw error;
      }
    }).then(() => { if (saved) save.disabled = true; }); // un seul enregistrement par confirmation
  });
  page.append(form, h("details", { class: "card disclosure" }, h("summary", { text: "Installer le favori « Envoyer à MangaTrack »" }), BookmarkletCard({ bare: true })));
  return () => {};
}

/**
 * Section « favori » : lien à glisser dans la barre de favoris (javascript: généré par le serveur
 * pour cette origine), copie du code, aide mobile (partage). `bare` : sans carte ni titre (déjà dans un repli).
 */
export function BookmarkletCard({ bare = false } = {}) {
  useCss("capture");
  const slot = h("div", { class: "stack-s", "aria-live": "polite" }, h("p", { class: "muted small", text: "Chargement du favori…" }));
  const box = h(bare ? "div" : "section", { class: [bare ? "stack-s" : "card stack-s", "bookmarklet"] },
    bare ? null : h("h2", { class: "h3", text: "Favori « Envoyer à MangaTrack »" }),
    h("p", { class: "small", text: "Pour les boutiques qui refusent les relevés automatiques (Amazon, FNAC, Cultura…) : ouvrez la page du produit, cliquez sur le favori, puis confirmez le prix ici. MangaTrack ne lit que la page que vous consultez." }),
    slot,
    h("p", { class: "muted xs", text: "Sur mobile : ouvrez la page du produit, « Partager », puis choisissez MangaTrack (application installée)." }));
  get("/api/capture/bookmarklet", { noQueue: true }).then((info) => {
    if (!/^javascript:/.test(info.bookmarklet || "")) throw new Error("code du favori absent");
    const link = h("a", { class: "bookmarklet-link", href: info.bookmarklet, draggable: "true",
      on: { click: (event) => { event.preventDefault(); toast("Glissez ce bouton dans la barre de favoris (un clic ici ne fait rien).", { tone: "info" }); } } },
    icon("share"), info.name || "Envoyer à MangaTrack");
    slot.replaceChildren(
      h("div", { class: "btn-row" }, link,
        Button({ label: "Copier le code", icon: "copy", variant: "ghost", size: "small", onClick: (event) => guard(event.currentTarget, async () => {
          await navigator.clipboard.writeText(info.bookmarklet);
        }, { success: "Code copié : créez un favori et collez-le comme adresse." }) })),
      h("p", { class: "muted xs", text: info.help || "" }));
  }).catch((error) => slot.replaceChildren(Notice({ tone: "warn", text: `Favori indisponible : ${error.message}` })));
  return box;
}
