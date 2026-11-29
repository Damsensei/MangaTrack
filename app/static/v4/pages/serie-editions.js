/* Outils d'édition de la fiche série (appelés par serie.js) :
   - EditionTools(édition) dans chaque bloc d'édition : suivre / ne plus suivre, prix unitaire,
     plage « 3-12 » possédés ou non, coffrets (liste, posséder, créer), nouveau tome (édition locale) ;
   - SeriesEditions() sous les grilles : autres éditions à suivre, créer une autre édition,
     supprimer définitivement une série locale.
   Les coffrets et les éditions non suivies viennent de GET /api/series/{id}/sheet (fourni par ctx.sheet()).
   Contrats : PUT /api/editions/{id}/follow {following}, PUT /api/editions/{id}/price {unit_price},
   POST /api/editions/{id}/owned-range {numbers, owned}, GET|POST /api/boxes, PUT /api/boxes/{id}/owned {owned},
   POST /api/local/editions/{id}/volumes {number?, release_date?, isbn?, owned}, POST /api/series/{id}/editions,
   DELETE /api/local/series/{id}. */
import * as store from "../core/store.js";
import { send } from "../core/api.js";
import { Button, Check, Field, Notice, Tag, confirmDialog, guard, h, input, select, toast } from "../core/ui.js";
import { eur, ranges } from "../core/format.js";
import { moneyInput, readMoney, sourceLabel } from "./achats-common.js";

const enc = encodeURIComponent;
const RANGE = /^\d+(-\d+)?(,\d+(-\d+)?)*$/;
const isLocal = (id) => String(id || "").startsWith("local-");
/** « 3 - 12 ; 15 » → « 3-12,15 » (le serveur découpe aussi sur les espaces). */
const cleanRange = (value) => String(value || "").trim().replace(/\s*[-–]\s*/g, "-").replace(/\s*[,;]\s*|\s+/g, ",");

function form(label, children, onSubmit) {
  const el = h("form", { class: "stack-s", novalidate: true, "aria-label": label }, children);
  el.addEventListener("submit", (event) => {
    event.preventDefault();
    onSubmit(el, event.submitter || el.querySelector("button[type=submit]"));
  });
  return el;
}

function readRange(control, label = "Tomes") {
  const value = cleanRange(control.value);
  if (!RANGE.test(value)) {
    control.setAttribute("aria-invalid", "true");
    control.focus();
    throw new Error(`${label} : format « 3-12, 15 ».`);
  }
  control.removeAttribute("aria-invalid");
  return value;
}

/**
 * Outils d'une édition : EditionTools(édition, { sheet: () => /sheet|null, reload: async () => {} }).
 * L'élément expose `refresh()` (valeurs affichées, coffrets) sans toucher aux saisies en cours.
 */
export function EditionTools(edition, ctx) {
  const eid = enc(edition.id);
  const follow = h("div", { class: "row-between serie-tool-row" });
  const price = h("p", { class: "small" });
  const boxes = h("div", { class: "stack-s" });
  const current = () => store.edition(edition.id) || edition;

  function refresh() {
    const e = current();
    const following = e.following === "suivie";
    follow.replaceChildren(
      h("p", { class: "small grow", text: following ? "Édition suivie : sorties, manquants et alertes." : "Édition non suivie : ses sorties ne sont pas signalées." }),
      Button({ label: following ? "Ne plus suivre l'édition" : "Suivre l'édition", icon: following ? null : "star", size: "small", variant: following ? "ghost" : "primary",
        onClick: (event) => guard(event.currentTarget, async () => {
          await send(`/api/editions/${eid}/follow`, "PUT", { following: !following }, { noQueue: true });
          await ctx.reload();
        }, { success: following ? "Édition plus suivie." : "Édition suivie." }) }));
    price.textContent = e.unit_price != null ? `Prix unitaire : ${eur(e.unit_price)} (${sourceLabel(e.unit_price_source)})` : "Prix unitaire : inconnu";
    drawBoxes();
  }

  function drawBoxes() {
    const info = ctx.sheet();
    const list = info ? (info.editions.find((x) => x.id === edition.id)?.boxes || []) : null;
    if (!list) { boxes.replaceChildren(h("p", { class: "muted small", text: "Chargement des coffrets…" })); return; }
    boxes.replaceChildren(list.length
      ? h("ul", { class: "list card" }, list.map((box) => h("li", { class: "list-row serie-box", dataset: { boxId: box.id } },
        h("div", { class: "list-row-main" }, h("span", { text: box.title }),
          h("small", { text: [box.numbers?.length ? `t. ${ranges(box.numbers)}` : null, box.price != null ? eur(box.price) : null].filter(Boolean).join(" · ") || "contenu non détaillé" })),
        box.owned ? Tag("Possédé", { tone: "owned", icon: "check" }) : null,
        Button({ label: box.owned ? "Je ne l'ai plus" : "J'ai ce coffret", size: "small", variant: box.owned ? "ghost" : "secondary",
          onClick: (event) => guard(event.currentTarget, async () => {
            const result = await send(`/api/boxes/${enc(box.id)}/owned`, "PUT", { owned: !box.owned }, { noQueue: true });
            toast(box.owned ? "Coffret retiré (ses tomes restent possédés)." : `Coffret possédé : ${result.volumes_marked || 0} tome(s) marqué(s) possédé(s).`, { tone: "success" });
            await ctx.reload();
          }) }))))
      : h("p", { class: "muted small", text: "Aucun coffret pour cette édition." }));
  }

  // Prix unitaire.
  const unit = moneyInput("unit_price", current().unit_price_source === "manuel" && current().unit_price != null ? String(current().unit_price).replace(".", ",") : "", { "aria-label": "Prix unitaire (€)" });
  const priceForm = form("Prix unitaire de l'édition", [
    price,
    h("div", { class: "row serie-inline" }, Field({ label: "Prix unitaire (€)", control: unit }),
      Button({ label: "Enregistrer le prix", variant: "primary", size: "small", type: "submit" }),
      Button({ label: "Prix par défaut", variant: "ghost", size: "small", onClick: (event) => guard(event.currentTarget, async () => {
        await send(`/api/editions/${eid}/price`, "PUT", { unit_price: null }, { noQueue: true });
        unit.value = "";
        await ctx.reload();
      }, { success: "Prix par défaut rétabli." }) })),
  ], (el, button) => guard(button, async () => {
    const value = readMoney(el, "unit_price", "Prix unitaire");
    if (value === null) throw new Error("Prix unitaire : indiquez un montant (ou « Prix par défaut »).");
    await send(`/api/editions/${eid}/price`, "PUT", { unit_price: value }, { noQueue: true });
    await ctx.reload();
  }, { success: "Prix unitaire enregistré." }));

  // Plage de tomes possédés.
  const numbers = input({ name: "numbers", placeholder: "3-12", maxlength: "200", inputmode: "numeric", autocomplete: "off" });
  const range = async (button, owned) => guard(button, async () => {
    const result = await send(`/api/editions/${eid}/owned-range`, "POST", { numbers: readRange(numbers), owned }, { noQueue: true });
    const unknown = (result.missing_numbers || []).length ? ` (inconnus : ${result.missing_numbers.join(", ")})` : "";
    toast(`${result.changed} tome(s) ${owned ? "marqué(s) possédé(s)" : "retiré(s) de la collection"}${unknown}.`, { tone: "success" });
    await ctx.reload();
  });
  const rangeForm = form("Plage de tomes", [
    h("div", { class: "row serie-inline" }, Field({ label: "Tomes (ex. 3-12, 15)", control: numbers }),
      Button({ label: "Je les ai", icon: "check", size: "small", variant: "primary", type: "submit" }),
      Button({ label: "Je ne les ai plus", size: "small", variant: "ghost", onClick: (event) => range(event.currentTarget, false) })),
  ], (el, button) => range(button, true));

  // Nouveau coffret.
  const box = {
    title: input({ name: "title", maxlength: "200", required: true, autocomplete: "off", placeholder: "Coffret tomes 1 à 4" }),
    numbers: input({ name: "numbers", maxlength: "200", placeholder: "1-4", inputmode: "numeric", autocomplete: "off" }),
    price: moneyInput("price", ""),
  };
  let boxOwned = false;
  const boxForm = form("Nouveau coffret", [
    h("div", { class: "form-grid form-grid--compact" },
      Field({ label: "Titre du coffret", control: box.title }), Field({ label: "Tomes contenus", control: box.numbers }),
      Field({ label: "Prix public (€)", control: box.price })),
    Check({ label: "Je l'ai (ses tomes deviennent possédés)", name: "owned", onChange: (on) => { boxOwned = on; } }),
    h("div", { class: "btn-row" }, Button({ label: "Créer le coffret", icon: "package", size: "small", type: "submit" })),
  ], (el, button) => guard(button, async () => {
    const title = box.title.value.trim();
    if (!title) { box.title.setAttribute("aria-invalid", "true"); box.title.focus(); throw new Error("Titre du coffret : obligatoire."); }
    const content = box.numbers.value.trim() ? readRange(box.numbers, "Tomes contenus") : "";
    await send("/api/boxes", "POST", { edition_id: edition.id, title, numbers: content, price: readMoney(el, "price", "Prix public"), owned: boxOwned }, { noQueue: true });
    el.reset();
    boxOwned = false;
    await ctx.reload();
  }, { success: "Coffret créé." }));

  // Nouveau tome (édition locale seulement : les autres suivent leur source).
  let volumeForm = null;
  if (isLocal(edition.id)) {
    const last = Math.max(0, ...store.volumesOf(edition.id).map((v) => Number(v.number) || 0));
    const vol = {
      number: input({ name: "number", type: "number", min: "0", max: "10000", inputmode: "numeric", placeholder: String(last + 1) }),
      day: input({ name: "release_date", type: "date" }),
      isbn: input({ name: "isbn", maxlength: "20", inputmode: "numeric", autocomplete: "off" }),
    };
    let owned = false;
    volumeForm = form("Nouveau tome", [
      h("div", { class: "form-grid form-grid--compact" },
        Field({ label: "Numéro", control: vol.number, help: `Vide : tome ${last + 1}.` }), Field({ label: "Date de sortie", control: vol.day, help: "Vide : aujourd'hui (paru)." }),
        Field({ label: "ISBN", control: vol.isbn })),
      Check({ label: "Je l'ai", name: "owned", onChange: (on) => { owned = on; } }),
      h("div", { class: "btn-row" }, Button({ label: "Ajouter le tome", icon: "plus", size: "small", type: "submit" })),
    ], (el, button) => guard(button, async () => {
      const number = vol.number.value.trim() ? Number(vol.number.value) : null;
      if (number !== null && (!Number.isInteger(number) || number < 0)) throw new Error("Numéro : nombre entier attendu.");
      const result = await send(`/api/local/editions/${eid}/volumes`, "POST", { number, release_date: vol.day.value || null, isbn: vol.isbn.value.trim() || null, owned }, { noQueue: true });
      toast(`Tome ${result.number} ajouté${owned ? " (possédé)" : ""}.`, { tone: "success" });
      await ctx.reload();
    }));
  }

  const section = (title, ...children) => h("section", { class: "stack-s serie-tool" }, h("h4", { class: "small serie-tool-title", text: title }), ...children);
  const el = h("details", { class: "disclosure edition-tools", dataset: { editionId: edition.id } },
    h("summary", { text: "Outils de l'édition" }),
    h("div", { class: "stack serie-tools-body" },
      section("Suivi", follow),
      section("Prix", priceForm),
      section("Possession par plage", rangeForm),
      section("Coffrets", boxes, h("details", { class: "disclosure" }, h("summary", { text: "Créer un coffret" }), boxForm)),
      volumeForm ? section("Nouveau tome", volumeForm) : null));
  el.refresh = refresh;
  refresh();
  return el;
}

/**
 * Bloc « Éditions » sous les grilles : SeriesEditions({ seriesId, title, publisher, sheet, reload, onDeleted }).
 * L'élément expose `refresh()` (après chargement de /sheet).
 */
export function SeriesEditions(ctx) {
  const others = h("div", { class: "stack-s" });
  function refresh() {
    const info = ctx.sheet();
    const list = info ? info.editions.filter((e) => !e.in_collection) : [];
    others.replaceChildren(...(list.length ? [
      h("h3", { class: "h3", text: "Autres éditions" }),
      h("ul", { class: "list card" }, list.map((e) => h("li", { class: "list-row", dataset: { editionId: e.id } },
        h("div", { class: "list-row-main" }, h("span", { text: e.edition }), h("small", { text: `${e.publisher} · ${e.released} tome(s) paru(s)` })),
        Button({ label: "Suivre cette édition", icon: "star", size: "small", onClick: (event) => guard(event.currentTarget, async () => {
          await send(`/api/editions/${enc(e.id)}/follow`, "PUT", { following: true }, { noQueue: true });
          await ctx.reload();
        }, { success: "Édition suivie." }) })))),
    ] : []));
  }

  const f = {
    title: input({ name: "title", maxlength: "200", required: true, placeholder: "Perfect edition, collector…", autocomplete: "off" }),
    publisher: input({ name: "publisher", maxlength: "120", value: ctx.publisher || "", autocomplete: "off" }),
    released: input({ name: "released", type: "number", min: "0", max: "2000", value: "1", inputmode: "numeric" }),
    total: input({ name: "total", type: "number", min: "0", max: "2000", inputmode: "numeric" }),
    owned: input({ name: "owned", maxlength: "500", placeholder: "1-3", inputmode: "numeric", autocomplete: "off" }),
    status: select({ name: "status", value: "en_cours" }, [["en_cours", "En cours"], ["terminee", "Terminée"], ["arret", "Arrêtée"]]),
  };
  const create = form("Créer une autre édition", [
    h("div", { class: "form-grid form-grid--compact" },
      Field({ label: "Nom de l'édition", control: f.title }), Field({ label: "Éditeur", control: f.publisher }),
      Field({ label: "Tomes parus", control: f.released }), Field({ label: "Tomes prévus", control: f.total }),
      Field({ label: "Tomes possédés", control: f.owned, help: "Ex. 1-3 ; vide : aucun." }), Field({ label: "Statut", control: f.status })),
    h("div", { class: "btn-row" }, Button({ label: "Créer l'édition", icon: "plus", variant: "primary", type: "submit" })),
  ], (el, button) => guard(button, async () => {
    const title = f.title.value.trim();
    if (!title) { f.title.setAttribute("aria-invalid", "true"); f.title.focus(); throw new Error("Nom de l'édition : obligatoire."); }
    const released = Math.max(0, Math.min(2000, parseInt(f.released.value, 10) || 0));
    const total = f.total.value.trim() ? Math.max(0, Math.min(2000, parseInt(f.total.value, 10) || 0)) : null;
    await send(`/api/series/${enc(ctx.seriesId)}/editions`, "POST", {
      title, publisher: f.publisher.value.trim(), released, total, owned: f.owned.value.trim() ? readRange(f.owned, "Tomes possédés") : "", status: f.status.value,
    }, { noQueue: true });
    el.reset();
    f.publisher.value = ctx.publisher || "";
    toast(`Édition « ${title} » créée.`, { tone: "success" });
    await ctx.reload();
  }));

  const remove = isLocal(ctx.seriesId) ? Button({ label: "Supprimer définitivement la série", icon: "trash", variant: "danger", onClick: async (event) => {
    const button = event.currentTarget;
    const ok = await confirmDialog({
      title: "Supprimer définitivement cette série ?",
      text: `« ${ctx.title} », ses éditions, ses tomes, vos notes, prêts et prix saisis sur ses tomes seront effacés. Les achats de la liste restent au registre. Action irréversible.`,
      confirmLabel: "Supprimer définitivement", danger: true,
    });
    if (!ok || !button.isConnected) return;
    await guard(button, async () => {
      await send(`/api/local/series/${enc(ctx.seriesId)}`, "DELETE", {}, { noQueue: true });
      toast("Série supprimée.", { tone: "success" });
      await ctx.onDeleted();
    });
  } }) : null;

  const el = h("section", { class: "card stack-s serie-editions" },
    h("h2", { class: "h3", text: "Éditions" }),
    others,
    h("details", { class: "disclosure" }, h("summary", { text: "Créer une autre édition" }),
      Notice({ text: "Perfect, collector, réédition… La nouvelle édition est suivie ; ses tomes sont créés d'après le nombre de tomes parus." }), create),
    remove ? h("details", { class: "disclosure" }, h("summary", { text: "Supprimer la série" }),
      h("p", { class: "muted small", text: "Série créée dans l'application : vous pouvez l'effacer complètement. Pour la masquer seulement, utilisez « Retirer cette série »." }),
      h("div", { class: "btn-row" }, remove)) : null);
  el.refresh = refresh;
  refresh();
  return el;
}
