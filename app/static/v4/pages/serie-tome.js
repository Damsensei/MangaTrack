/* Panneau tome (contenu du Sheet ouvert par serie.js sur #/serie/<id>/tome/<vid>).
   Actions selon l'état : possédé (lu/non lu, lu jusqu'ici, retirer, Mon exemplaire, Prêter/Rendu,
   Exemplaires et revente) ; manquant (Marquer possédé, Acheter, Ajouter à la liste, prix cible) ;
   à paraître (Précommander, Ajouter à la liste). Pour tous : Où l'acheter, Corriger.
   Les libellés « Prêter » et « Exemplaires » sont cités par Collection › Prêts / Doublons.
   Contrats : POST /api/volumes/{id}/read|read-until, PUT /api/volumes/{id}/owned,
   GET|PUT /api/volumes/{id}/personal, POST /api/loans, POST /api/loans/{id}/return,
   GET /api/volumes/{id}/copies, POST /api/copies, PATCH|DELETE /api/copies/{id},
   POST /api/volumes/{id}/buy, POST /api/todos, GET /api/volumes/{id}/shops, POST /api/prices/check,
   GET /api/volumes/{id}/prices?refresh=0|1 (bloc « Prix et valeur » : valeur retenue, boutiques, Google Books),
   PUT /api/catalog/volume/{id} {field,value}, DELETE /api/catalog/volume/{id}/corrections,
   couverture du tome : PUT …/volume/{id} {field:"image"}, POST|DELETE /api/volumes/{id}/cover (fichier brut). */
import * as store from "../core/store.js";
import { get, request, send } from "../core/api.js";
import { href } from "../core/router.js";
import { Button, Check, Cover, append, Field, Modal, Notice, Skeleton, Tag, confirmDialog, guard, h, icon, input, select, textarea, toast, volumeLabel } from "../core/ui.js";
import { date, dateTime, eur, ranges } from "../core/format.js";
import { PriceCompare, isReleased, moneyInput, preorderVolume, readMoney, sourceLabel, targetDialog, today } from "./achats-common.js";
import { ExternalLink, StatusTag, statusHelp, statusOf, usePrixCss, valueDate, valueSource } from "./prix-common.js";

const enc = encodeURIComponent;
const CONDITIONS = [["", "—"], ["neuf", "Neuf"], ["très bon", "Très bon"], ["bon", "Bon"], ["moyen", "Moyen"], ["abîmé", "Abîmé"]];
const COPY_STATUS = [["possede", "Possédé"], ["a_vendre", "À vendre"], ["vendu", "Vendu"]];
const TODO_STATUS = { a_acheter: "dans votre liste d'achats", commande: "commandé", precommande: "précommandé" };
const text = (value) => String(value ?? "").trim() || null;
const STATE_TONE = { lu: ["read", "check"], possede: ["owned", "books"], manquant: ["missing", "plus"], commande: ["ordered", "package"], precommande: ["ordered", "clock"], "non-paru": ["unreleased", "calendar"] };
/** État du tome en Tag icône + texte (design system §6) ; le prêt a son propre Tag. */
function stateTag(v, st) {
  const [tone, ico] = STATE_TONE[st.state] || STATE_TONE["non-paru"];
  const label = volumeLabel(v, { ...st, loaned: false }).split(" · ").slice(1).join(" · ");
  return Tag(label, { tone, icon: ico, title: volumeLabel(v, st) });
}

let connectorsAt = 0;
let shopsOn = false;
/** Connecteur « Boutiques » actif ? (cache 30 s ; seul le relevé de prix en dépend). */
async function shopsConnector() {
  if (Date.now() - connectorsAt < 30000) return shopsOn;
  const list = await get("/api/connectors").catch(() => []);
  shopsOn = Array.isArray(list) && list.some((c) => c.id === "shops" && c.enabled);
  connectorsAt = Date.now();
  return shopsOn;
}

/** Formulaire qui appelle `onSubmit(form, bouton)` ; le bouton d'envoi est le premier .btn--primary. */
function form(children, onSubmit, attrs = {}) {
  const el = h("form", { class: "stack-s", novalidate: true, ...attrs }, children);
  el.addEventListener("submit", (event) => {
    event.preventDefault();
    const button = event.submitter || el.querySelector("button[type=submit]");
    onSubmit(el, button);
  });
  return el;
}

/**
 * Contenu du panneau d'un tome.
 *   VolumePanel(volume, { open, refresh(openKey) })
 * `open` : rubrique à rouvrir après une écriture ; `refresh` recharge le store puis redessine.
 */
export function VolumePanel(v, { open = null, refresh } = {}) {
  const st = store.volumeState(v);
  const id = enc(v.id);
  const todo = store.todos().find((t) => t.kind === "volume" && t.ref_id === v.id && ["a_acheter", "commande", "precommande"].includes(t.status)) || null;
  const act = (key, run, success) => (event) => guard(event.currentTarget, async () => {
    const done = await run();
    if (done === false) return;
    await refresh(key);
  }, { success });

  // ---------------------------------------------------------------- actions principales
  const primary = h("div", { class: "btn-row tome-primary" });
  const notices = [];
  if (st.owned) {
    append(primary, [
      Button({ label: st.read ? "Marquer non lu" : "Marquer lu", icon: "check", variant: st.read ? "secondary" : "primary",
        onClick: act(null, () => send(`/api/volumes/${id}/read`, "POST", { read: !st.read }, { noQueue: true })) }),
      !st.read && Number.isInteger(v.number) && v.number > 1
        ? Button({ label: `Lu jusqu'ici (t.1 → ${v.number})`, icon: "book-open", onClick: act(null, async () => {
          const result = await send(`/api/volumes/${id}/read-until`, "POST", { read: true }, { noQueue: true });
          toast(`${result.changed} tome(s) marqué(s) lu(s).`, { tone: "success" });
        }) }) : null,
      Button({ label: "Retirer de la collection", variant: "ghost", onClick: act(null, () => send(`/api/volumes/${id}/owned`, "PUT", { owned: false }, { noQueue: true })) })]);
    if (st.loaned) {
      notices.push(Notice({ tone: "warn", text: `Prêté à ${v.loaned_to}.` },
        h("div", { class: "btn-row" }, Button({ label: "Rendu", icon: "check", size: "small", onClick: act(null, async () => {
          const info = await get(`/api/volumes/${id}/personal`, { noQueue: true });
          const loan = (info.loans || []).find((l) => !l.returned_at);
          if (!loan) throw new Error("Aucun prêt en cours pour ce tome.");
          await send(`/api/loans/${enc(loan.id)}/return`, "POST", {}, { noQueue: true });
        }, "Prêt rendu.") }))));
    }
  } else if (isReleased(v)) {
    const ordered = Boolean(todo && todo.status !== "a_acheter");
    append(primary, [
      Button({ label: "Marquer possédé", icon: "check", variant: ordered ? "secondary" : "primary",
        onClick: act(null, () => send(`/api/volumes/${id}/owned`, "PUT", { owned: true }, { noQueue: true })) }),
      Button({ label: "Acheter", icon: "euro", onClick: () => buyDialog(v, refresh) }),
      todo ? null : Button({ label: "Ajouter à la liste", icon: "cart", onClick: act(null, () => addToTodo(v), "Ajouté à la liste d'achats.") }),
      todo?.status === "a_acheter" ? Button({ label: todo.target_price != null ? `Prix cible ${eur(todo.target_price)}` : "Prix cible", variant: "ghost",
        onClick: () => targetDialog(todo, { onDone: () => refresh(null) }) }) : null]);
  } else {
    notices.push(Notice({ text: v.release_date ? `À paraître le ${date(v.release_date)}.` : "À paraître : date de sortie inconnue." }));
    const ordered = (todo && todo.status !== "a_acheter") || Boolean(v.order_status);
    if (!ordered) {
      append(primary, [
        Button({ label: "Précommander", icon: "clock", variant: "primary", onClick: act(null, () => preorderVolume(v), "Précommande enregistrée.") }),
        todo ? null : Button({ label: "Ajouter à la liste", icon: "cart", onClick: act(null, () => addToTodo(v), "Ajouté à la liste d'achats.") }),
        todo?.status === "a_acheter" ? Button({ label: todo.target_price != null ? `Prix cible ${eur(todo.target_price)}` : "Prix cible", variant: "ghost",
          onClick: () => targetDialog(todo, { onDone: () => refresh(null) }) }) : null]);
    }
  }
  if (todo && !st.owned) {
    const status = todo.status === "commande" && !isReleased(v) ? "precommande" : todo.status;
    notices.push(Notice({ tone: "ok", text: `Ce tome est ${TODO_STATUS[status] || "dans votre liste d'achats"}${todo.price != null ? ` (${eur(todo.price)})` : ""}.` },
      h("p", {}, h("a", { href: "#/achats", text: "Voir mes achats" }))));
  }

  // Tomes précédents encore manquants (« Marquer ce tome et les précédents »).
  const released = (volume) => volume.state === "manquant" || (volume.release_date && volume.release_date <= store.data()?.today);
  const earlier = st.owned || !isReleased(v) ? [] : store.volumesOf(v.edition_id).filter((volume) => Number.isInteger(volume.number) && volume.number > 0
    && volume.number < v.number && released(volume) && !["lu", "possede", "commande", "precommande"].includes(store.volumeState(volume).state) && !store.todoFor(volume.id));
  const covered = ranges([...earlier.map((volume) => volume.number), v.number]);
  const fill = Number.isInteger(v.number) && earlier.length && covered.length <= 500
    ? h("div", { class: "stack-s" },
      h("p", { text: `Marquer aussi les tomes précédents comme possédés ? ${ranges(earlier.map((volume) => volume.number))}` }),
      h("div", { class: "btn-row" }, Button({ label: "Marquer ce tome et les précédents",
        onClick: act(null, () => send(`/api/editions/${enc(v.edition_id)}/owned-range`, "POST", { numbers: covered, owned: true }, { noQueue: true })) })))
    : null;

  // ---------------------------------------------------------------- rubriques repliables
  const defs = [
    st.owned && { key: "exemplaire", label: "Mon exemplaire", icon: "edit", build: () => personalPane(v, refresh) },
    st.owned && !st.loaned && { key: "pret", label: "Prêter", icon: "arrow-out", build: () => loanPane(v, refresh) },
    st.owned && { key: "copies", label: "Exemplaires", icon: "copy", build: () => copiesPane(v, refresh) },
    { key: "acheter", label: "Où l'acheter", icon: "store", build: () => shopsPane(v) },
    { key: "couverture", label: "Changer la couverture", icon: "upload", build: () => coverPane(v, refresh) },
    { key: "corriger", label: "Corriger", icon: "edit", build: () => fixPane(v, refresh) },
  ].filter(Boolean);
  const panes = h("div", { class: "stack tome-panes" });
  const tools = h("div", { class: "btn-row tome-tools", role: "group", "aria-label": "Outils du tome" });
  for (const def of defs) {
    const pane = h("section", { class: "card stack-s tome-pane", hidden: true, id: `tome-pane-${def.key}`, "aria-label": def.label, dataset: { pane: def.key } });
    let built = false;
    const button = Button({ label: def.label, icon: def.icon, variant: "ghost", attrs: { "aria-expanded": "false", "aria-controls": pane.id } });
    const toggle = (show) => {
      pane.hidden = !show;
      button.setAttribute("aria-expanded", String(show));
      if (!show || built) return;
      built = true;
      pane.replaceChildren(Skeleton({ kind: "lines", count: 3 }));
      Promise.resolve().then(def.build).then((node) => { if (pane.isConnected || !pane.hidden) pane.replaceChildren(h("h3", { class: "h3", text: def.label }), node); })
        .catch((error) => { built = false; pane.replaceChildren(Notice({ tone: "warn", text: `${def.label} : ${error.message}` })); });
    };
    button.addEventListener("click", () => toggle(pane.hidden));
    tools.append(button);
    panes.append(pane);
    if (open === def.key) toggle(true);
  }

  const st2 = st.loaned ? Tag(`Prêté à ${v.loaned_to}`, { tone: "loan", icon: "arrow-out" }) : null;
  return h("div", { class: "stack tome-panel", dataset: { volumeId: v.id, state: st.state } },
    h("div", { class: "row tome-head" }, h("div", { class: "thumb thumb--m" }, Cover({ src: v.image || store.edition(v.edition_id)?.cover || null, title: v.series, number: v.number })),
      h("div", { class: "stack-s grow" }, h("div", { class: "row tome-state" }, stateTag(v, st)), h("p", { class: "muted small", text: `${v.edition} · ${v.publisher}` }),
        v.title ? h("p", { class: "small", text: v.title }) : null, st2)),
    h("dl", { class: "kv" }, h("dt", { text: "Sortie" }), h("dd", { dataset: { testid: "tome-sortie" }, text: v.release_date ? date(v.release_date) : "date inconnue" }),
      v.isbn ? [h("dt", { text: "ISBN" }), h("dd", { class: "tome-isbn" }, h("span", { class: "num", dataset: { testid: "tome-isbn" }, text: v.isbn }), copyButton(v.isbn, "ISBN"))] : null,
      h("dt", { text: "Prix neuf" }), h("dd", { text: v.price_new != null ? `${eur(v.price_new)} · ${sourceLabel(v.price_source)}` : "—" }),
      typeof v.paid === "number" ? [h("dt", { text: "Payé" }), h("dd", { text: eur(v.paid) })] : null),
    PriceValue(v),
    notices, primary.childElementCount ? primary : null, fill, tools, panes);
}

/** Bouton « Copier » (presse-papiers ; à défaut, sélection du texte voisin pour Ctrl+C). */
function copyButton(value, label) {
  return Button({ label: `Copier l'${label}`, icon: "copy", iconOnly: true, variant: "ghost", size: "small", onClick: async (event) => {
    try {
      await navigator.clipboard.writeText(value);
      toast(`${label} copié.`, { tone: "success" });
    } catch {
      const range = document.createRange();
      range.selectNodeContents(event.currentTarget.previousElementSibling);
      const sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
      toast(`${label} sélectionné : Ctrl+C pour copier.`);
    }
  } });
}

// ------------------------------------------------------------------ prix et valeur
/** Bloc « Prix et valeur » : valeur retenue (source, date, estimation ?), relevés par boutique,
 *  fiche Google Books. Lecture du cache seulement (aucun réseau) ; « Relever les prix » = refresh=1. */
function PriceValue(v) {
  usePrixCss();
  const host = h("section", { class: "card stack-s tome-value", "aria-label": "Prix et valeur", dataset: { testid: "prix-valeur" } },
    h("h3", { class: "h3", text: "Prix et valeur" }), Skeleton({ kind: "lines", count: 3 }));
  const load = async (refresh = false) => {
    const data = await get(`/api/volumes/${enc(v.id)}/prices${refresh ? "?refresh=1" : ""}`, { noQueue: true });
    draw(data);
    return data;
  };
  const draw = (data) => {
    const val = data.valuation || {};
    const on = data.connectors || {};
    const relever = Button({ label: "Relever les prix", icon: "refresh", size: "small",
      attrs: { disabled: !(on.shops || on.googlebooks), title: on.shops || on.googlebooks ? null : "Connecteurs « Boutiques » et « Google Books » désactivés" },
      onClick: (event) => guard(event.currentTarget, () => load(true), { success: "Prix relevés." }) });
    const shops = data.shops || [];
    host.replaceChildren(...[
      h("h3", { class: "h3", text: "Prix et valeur" }),
      h("div", { class: "value-head" },
        h("span", { class: "value-amount num", dataset: { testid: "valeur-tome" }, text: val.price != null ? eur(val.price) : "—" }),
        val.estimated ? Tag("estimation", { tone: "unreleased", icon: "info" }) : Tag("prix observé", { tone: "owned", icon: "check" })),
      h("p", { class: "small value-source" }, h("span", { text: valueSource(val) }), " · ", h("span", { class: "muted", text: valueDate(val) }),
        val.url ? [" · ", ExternalLink(val.url, "voir", { srLabel: " (nouvel onglet)" })] : null),
      h("p", { class: "muted xs", text: data.owned
        ? "Valeur actuelle estimée au prix public neuf : jamais additionnée à ce que vous avez payé."
        : "Valeur indicative : ce tome n'est pas possédé, il ne compte pas dans la valeur de la collection." }),
      h("h4", { class: "value-sub", text: "Boutiques" }),
      shops.length
        ? h("ul", { class: "value-shops" }, shops.map((r) => h("li", { class: "value-shop", dataset: { shop: r.shop, status: r.status } },
          h("div", { class: "value-shop-main" },
            h("span", { class: "value-shop-name", text: r.name || r.shop }), StatusTag(r.status),
            r.price != null ? h("b", { class: "num", text: eur(r.price) }) : null,
            r.in_stock === 0 || r.in_stock === false ? h("small", { class: "muted", text: "indisponible" }) : null),
          h("small", { class: "muted", text: r.status === "ok" ? (r.checked_at ? `relevé le ${dateTime(r.checked_at)}${r.cached ? " (cache)" : ""}` : "") : statusHelp(r.status, r.detail) }),
          r.url ? ExternalLink(r.url, r.status === "ok" ? "Ouvrir" : "Voir sur le site", { cls: "value-shop-link", srLabel: ` ${r.name || r.shop} (nouvel onglet)` }) : null)))
        : h("p", { class: "muted small", text: "Aucune boutique neuve relevable (Paramètres › Budget, prix et boutiques)." }),
      googleCard(data.googlebooks || {}),
      data.bareme ? h("p", { class: "muted xs", text: `Barème ${data.bareme.label} : ${eur(data.bareme.price)} (estimation${data.bareme.date ? ` du ${date(data.bareme.date)}` : ", modifiée"}), utilisé faute de prix observé.` }) : null,
      h("div", { class: "btn-row" }, relever,
        on.shops || on.googlebooks ? null : h("small", { class: "muted" }, "Relevés coupés : ", h("a", { href: href("/parametres", "connecteurs"), text: "activer les connecteurs" }), "."))].filter(Boolean));
  };
  load().catch((error) => host.replaceChildren(h("h3", { class: "h3", text: "Prix et valeur" }),
    Notice({ tone: "warn", text: `Prix indisponibles : ${error.message}` })));
  return host;
}

/** Carte Google Books (« résumé Google ») : titre, éditeur, date, résumé ; sinon statut lisible. */
function googleCard(book) {
  const head = h("div", { class: "value-shop-main" }, h("h4", { class: "value-sub", text: "Google Books" }), StatusTag(book.status));
  if (book.status !== "ok") {
    const why = book.status === "refuse" ? "Google Books indisponible (quota atteint ou accès refusé) : le barème prend le relais."
      : book.status === "desactive" ? "Connecteur « Google Books » désactivé : pas de résumé ni de prix catalogue."
        : book.status === "introuvable" ? "ISBN inconnu de Google Books." : statusOf(book.status).label;
    return h("div", { class: "value-google is-empty", dataset: { status: book.status || "" } }, head, h("p", { class: "muted small", text: why }),
      book.detail && book.status !== "desactive" ? h("p", { class: "muted xs", text: book.detail }) : null);
  }
  const meta = [book.publisher, book.published ? `paru ${String(book.published).length === 10 ? date(book.published) : book.published}` : null, book.pages ? `${book.pages} p.` : null].filter(Boolean).join(" · ");
  return h("div", { class: "value-google", dataset: { status: "ok" } }, head,
    book.title ? h("p", { class: "value-google-title", text: book.title }) : null,
    meta ? h("p", { class: "muted small", text: meta }) : null,
    book.price != null ? h("p", { class: "small" }, h("b", { class: "num", text: eur(book.price) }), ` ${book.currency || ""} · ${book.price_kind === "retailPrice" ? "prix de vente" : "prix catalogue"}`) : null,
    book.description ? h("details", { class: "disclosure value-google-desc" }, h("summary", { text: "Résumé" }), h("p", { class: "small", text: book.description })) : null,
    h("p", { class: "muted xs" }, book.checked_at ? `Lu le ${dateTime(book.checked_at)}${book.cached ? " (cache)" : ""}` : "", book.url ? [" · ", ExternalLink(book.url, "Google Books", { srLabel: " (nouvel onglet)" })] : null));
}

// ------------------------------------------------------------------ liste d'achats et achat direct
async function addToTodo(v) {
  await send("/api/todos", "POST", { kind: "volume", ref_id: v.id, label: `${v.series} t.${v.number ?? "?"}`, price: v.price_new ?? null }, { noQueue: true });
  await store.reloadTodos().catch(() => {});
}

/** Achat direct (en boutique, hors liste) : possession + registre en une action. */
function buyDialog(v, refresh) {
  const price = moneyInput("price", v.price_new != null ? String(v.price_new).replace(".", ",") : "");
  const fields = h("div", { class: "form-grid form-grid--compact" },
    Field({ label: "Prix payé (€)", control: price, help: "Entre au registre des dépenses." }),
    Field({ label: "Date d'achat", control: input({ name: "purchased_at", type: "date", value: today(), max: today() }) }),
    Field({ label: "Boutique", control: input({ name: "shop", maxlength: "100", autocomplete: "off" }) }),
    Field({ label: "État", control: select({ name: "condition", value: "neuf" }, CONDITIONS.slice(1)) }));
  let modal;
  const submit = () => guard(modal.foot.querySelector(".btn--primary"), async () => {
    const el = modal.body.querySelector("form");
    const body = { price: readMoney(el, "price", "Prix payé"), purchased_at: el.elements.purchased_at.value || null,
      shop: text(el.elements.shop.value), condition: el.elements.condition.value || null };
    const result = await send(`/api/volumes/${enc(v.id)}/buy`, "POST", body, { noQueue: true });
    modal.close(true);
    toast(result.mode === "liste" ? "Acheté : l'article de votre liste est reçu." : "Acheté : ajouté à la collection et au registre.", { tone: "success" });
    await refresh(null);
  });
  modal = Modal({
    title: `Acheter ${v.series} t.${v.number ?? "?"}`,
    content: form(fields, () => submit()),
    actions: [{ label: "Annuler", variant: "ghost", value: false }, { label: "Enregistrer l'achat", variant: "primary", icon: "check", onClick: () => submit() }],
  });
  price.focus();
  return modal;
}

// ------------------------------------------------------------------ Mon exemplaire
async function personalPane(v, refresh) {
  const info = await get(`/api/volumes/${enc(v.id)}/personal`, { noQueue: true });
  const n = info.notes || {};
  const fromList = info.paid_source === "liste";
  const f = {
    paid: moneyInput("paid_price", n.paid_price != null ? String(n.paid_price).replace(".", ",") : ""),
    day: input({ name: "purchase_date", type: "date", value: n.purchase_date || "", max: today() }),
    shop: input({ name: "shop", maxlength: "100", value: n.shop || "", autocomplete: "off" }),
    condition: select({ name: "condition", value: n.condition || "" }, CONDITIONS),
    special: input({ name: "special", maxlength: "200", value: n.special || "", placeholder: "collector, dédicace, ex-libris…" }),
    location: input({ name: "location", maxlength: "100", value: n.location || "", placeholder: "étagère, carton…" }),
    note: textarea({ name: "note", maxlength: "2000", rows: "2" }),
  };
  f.note.value = n.note || "";
  return form([
    h("div", { class: "form-grid form-grid--compact" },
      Field({ label: "Prix payé (€)", control: f.paid, help: fromList ? "Achat de la liste : le modifier corrige cette dépense (aucun double comptage)." : null }),
      Field({ label: "Date d'achat", control: f.day }),
      Field({ label: "Boutique", control: f.shop }),
      Field({ label: "État", control: f.condition }),
      Field({ label: "Particularités", control: f.special }),
      Field({ label: "Emplacement", control: f.location }),
      Field({ label: "Note", control: f.note, full: true })),
    h("div", { class: "btn-row" }, Button({ label: "Enregistrer mon exemplaire", icon: "check", variant: "primary", type: "submit" })),
  ], (el, button) => guard(button, async () => {
    await send(`/api/volumes/${enc(v.id)}/personal`, "PUT", {
      paid_price: readMoney(el, "paid_price", "Prix payé"), purchase_date: f.day.value || null, shop: text(f.shop.value),
      condition: f.condition.value, special: text(f.special.value), location: text(f.location.value), note: text(f.note.value),
    }, { noQueue: true });
    await refresh("exemplaire");
  }, { success: "Exemplaire enregistré." }), { "aria-label": "Mon exemplaire" });
}

// ------------------------------------------------------------------ prêt
function loanPane(v, refresh) {
  const who = input({ name: "borrower", maxlength: "100", required: true, autocomplete: "off", placeholder: "Prénom" });
  const others = store.volumesOf(v.edition_id).filter((x) => x.id !== v.id && x.state === "possede" && !x.loaned_to);
  let whole = false;
  return form([
    Field({ label: "Prêté à", control: who }),
    others.length ? Check({ label: `Toute l'édition (${others.length + 1} tomes possédés)`, name: "whole", onChange: (on) => { whole = on; } }) : null,
    h("div", { class: "btn-row" }, Button({ label: "Enregistrer le prêt", icon: "arrow-out", variant: "primary", type: "submit" })),
  ], (el, button) => guard(button, async () => {
    const borrower = who.value.trim();
    if (!borrower) { who.setAttribute("aria-invalid", "true"); who.focus(); throw new Error("Prêté à : indiquez un nom."); }
    const ids = [v.id, ...(whole ? others.map((x) => x.id) : [])];
    const result = await send("/api/loans", "POST", { borrower, volume_ids: ids }, { noQueue: true });
    toast(`Prêté à ${borrower} : ${result.added} tome(s)${result.already_lent ? ` (${result.already_lent} déjà prêté(s))` : ""}.`, { tone: "success" });
    await refresh(null);
  }), { "aria-label": "Prêter ce tome" });
}

// ------------------------------------------------------------------ exemplaires supplémentaires, revente
async function copiesPane(v, refresh) {
  const data = await get(`/api/volumes/${enc(v.id)}/copies`, { noQueue: true });
  const rows = data.extra.map((c) => {
    const status = select({ name: "status", value: c.status, "aria-label": "Statut de l'exemplaire" }, COPY_STATUS);
    status.addEventListener("change", () => {
      if (status.value === "vendu") return soldDialog(c, refresh, () => { status.value = c.status; });
      guard(status, async () => {
        await send(`/api/copies/${enc(c.id)}`, "PATCH", { status: status.value }, { noQueue: true });
        await refresh("copies");
      }, { success: status.value === "a_vendre" ? "Exemplaire mis en vente." : "Statut mis à jour." });
    });
    const describe = [c.condition || "état ?", c.location, c.paid_price != null ? `payé ${eur(c.paid_price)}` : null, c.shop,
      c.status === "vendu" && c.sold_price != null ? `vendu ${eur(c.sold_price)}` : null].filter(Boolean).join(" · ");
    return h("li", { class: "list-row tome-copy", dataset: { copyId: String(c.id) } },
      h("div", { class: "list-row-main" }, h("span", { text: `Exemplaire n° ${c.id}` }), h("small", { text: describe })),
      status,
      Button({ label: "Supprimer l'exemplaire", icon: "trash", variant: "ghost", iconOnly: true, onClick: async (event) => {
        const button = event.currentTarget;
        if (!await confirmDialog({ title: "Supprimer cet exemplaire ?", text: "Son prix payé est retiré du registre.", confirmLabel: "Supprimer", danger: true })) return;
        await guard(button, async () => {
          await send(`/api/copies/${enc(c.id)}`, "DELETE", {}, { noQueue: true });
          await refresh("copies");
        }, { success: "Exemplaire supprimé." });
      } }));
  });
  const f = {
    condition: select({ name: "condition", value: "" }, CONDITIONS),
    location: input({ name: "location", maxlength: "120", autocomplete: "off" }),
    paid: moneyInput("paid_price", ""),
    day: input({ name: "purchase_date", type: "date", max: today() }),
    shop: input({ name: "shop", maxlength: "100", autocomplete: "off" }),
  };
  return h("div", { class: "stack-s" },
    h("p", { class: "small", text: `${data.count} exemplaire(s) en votre possession${data.extra.length ? `, dont ${data.extra.filter((c) => c.status !== "vendu").length} supplémentaire(s)` : ""}.` }),
    rows.length ? h("ul", { class: "list card" }, rows) : h("p", { class: "muted small", text: "Aucun exemplaire supplémentaire. Le premier exemplaire se décrit dans « Mon exemplaire »." }),
    form([
      h("h4", { class: "small", text: "Ajouter un exemplaire (doublon, lecture, revente…)" }),
      h("div", { class: "form-grid form-grid--compact" },
        Field({ label: "État", control: f.condition }), Field({ label: "Emplacement", control: f.location }),
        Field({ label: "Prix payé (€)", control: f.paid }), Field({ label: "Date d'achat", control: f.day }),
        Field({ label: "Boutique", control: f.shop })),
      h("div", { class: "btn-row" }, Button({ label: "Ajouter l'exemplaire", icon: "plus", variant: "primary", type: "submit" })),
    ], (el, button) => guard(button, async () => {
      const result = await send("/api/copies", "POST", {
        volume_id: v.id, condition: f.condition.value || null, location: text(f.location.value),
        paid_price: readMoney(el, "paid_price", "Prix payé"), purchase_date: f.day.value || null, shop: text(f.shop.value),
      }, { noQueue: true });
      toast(result.mode === "premier" ? "Ajouté à la collection." : "Exemplaire supplémentaire ajouté.", { tone: "success" });
      await refresh("copies");
    }), { "aria-label": "Ajouter un exemplaire" }));
}

function soldDialog(copy, refresh, cancel) {
  const price = moneyInput("sold_price", copy.sold_price != null ? String(copy.sold_price).replace(".", ",") : "");
  let modal;
  let saved = false;
  const submit = () => guard(modal.foot.querySelector(".btn--primary"), async () => {
    const el = modal.body.querySelector("form");
    await send(`/api/copies/${enc(copy.id)}`, "PATCH", { status: "vendu", sold_price: readMoney(el, "sold_price", "Prix de vente"),
      sold_at: el.elements.sold_at.value || null }, { noQueue: true });
    saved = true;
    modal.close(true);
    toast("Vente enregistrée (revente au registre).", { tone: "success" });
    await refresh("copies");
  });
  modal = Modal({
    title: "Exemplaire vendu",
    content: form(h("div", { class: "form-grid form-grid--compact" },
      Field({ label: "Prix de vente (€)", control: price }),
      Field({ label: "Date de vente", control: input({ name: "sold_at", type: "date", value: today(), max: today() }) })), () => submit()),
    actions: [{ label: "Annuler", variant: "ghost", value: false }, { label: "Enregistrer la vente", variant: "primary", onClick: () => submit() }],
    onClose: () => { if (!saved) cancel?.(); },
  });
  price.focus();
}

// ------------------------------------------------------------------ où l'acheter
async function shopsPane(v) {
  const [info, active] = await Promise.all([get(`/api/volumes/${enc(v.id)}/shops`, { noQueue: true }), shopsConnector()]);
  const host = h("div", { class: "stack-s" });
  const draw = (data) => {
    const prices = data.prices || [];
    const best = new Map();
    for (const p of prices) if (p.price != null && (!best.has(p.shop) || p.price < best.get(p.shop).price)) best.set(p.shop, p);
    const buy = (data.links || []).filter((l) => l.buy_url);
    const external = (url, cls, ...children) => h("a", { class: cls, href: url, target: "_blank", rel: "noopener noreferrer" }, ...children);
    const check = active
      ? Button({ label: "Relever les prix", icon: "refresh", size: "small", onClick: (event) => guard(event.currentTarget, async () => {
        await send("/api/prices/check", "POST", { volume_ids: [v.id] }, { noQueue: true });
        draw(await get(`/api/volumes/${enc(v.id)}/shops`, { noQueue: true }));
      }, { success: "Prix relevés." }) })
      : h("p", { class: "muted xs" }, "Relevé automatique des prix : activez le connecteur Boutiques (",
        h("a", { href: href("/parametres", "connecteurs"), text: "Paramètres › Connecteurs" }), ").");
    host.replaceChildren();
    append(host, [
      buy.length ? h("div", { class: "btn-row" }, buy.map((l) => external(l.buy_url, "btn btn--primary", icon("cart"), `Acheter sur ${l.name}`, icon("external", "ico-s")))) : null,
      (data.links || []).length
        ? h("ul", { class: "list card tome-shops" }, data.links.map((l) => {
          const p = best.get(l.id) || best.get(l.name);
          return h("li", { class: "list-row" },
            h("div", { class: "list-row-main" }, h("span", {}, l.name, " ", Tag(l.condition === "occasion" ? "occasion" : "neuf", { tone: l.condition === "occasion" ? "loan" : "owned" })),
              p ? h("small", { text: `${eur(p.price)}${p.in_stock === 0 ? " · indisponible" : ""} · relevé ${dateTime(p.fetched_at)}` }) : null),
            external(l.url, "btn btn--ghost btn--small", icon("external"), h("span", { class: "sr-only", text: `Chercher sur ${l.name}` })));
        }))
        : h("p", { class: "muted small", text: "Aucune boutique configurée (Paramètres › Budget, prix et boutiques)." }),
      prices.length ? h("p", { class: "muted xs", text: `Prix relevés : ${prices.length} · meilleur ${eur(Math.min(...prices.filter((p) => p.price != null).map((p) => p.price)))}` }) : null,
      h("div", { class: "btn-row" }, check),
      PriceCompare({ volume: v })]);
  };
  draw(info);
  return host;
}

// ------------------------------------------------------------------ couverture du tome (besoin D5)
const COVER_MAX = 2 * 1024 * 1024;
const COVER_TYPES = ["image/png", "image/jpeg", "image/webp"];
/** Adresse https ou fichier (PNG, JPEG, WebP ≤ 2 Mo) ; « Retirer » revient à la couverture de la source. */
function coverPane(v, refresh) {
  // Tome local : l'image est écrite directement (pas de surcouche), elle est donc toujours « choisie ».
  const own = Boolean(v.image_custom) || (String(v.id).startsWith("local-") && Boolean(v.image));
  const uploaded = String(v.image || "").startsWith("/api/covers/");
  const url = input({ name: "image", type: "url", maxlength: "2000", placeholder: "https://…/couverture.jpg", autocomplete: "off", value: own && !uploaded ? v.image : "" });
  const file = input({ name: "file", type: "file", accept: COVER_TYPES.join(",") });
  const saveUrl = (event) => guard(event.currentTarget, async () => {
    const value = url.value.trim();
    if (!/^https:\/\/[^\s/]+\/?\S*$/.test(value)) { url.setAttribute("aria-invalid", "true"); throw new Error("Adresse : https://… sans espace."); }
    url.removeAttribute("aria-invalid");
    await send(`/api/catalog/volume/${enc(v.id)}`, "PUT", { field: "image", value }, { noQueue: true });
    await refresh("couverture");
  }, { success: "Couverture enregistrée." });
  const upload = (event) => guard(event.currentTarget, async () => {
    const chosen = file.files?.[0];
    if (!chosen) throw new Error("Choisissez une image (PNG, JPEG ou WebP).");
    if (chosen.size > COVER_MAX) throw new Error("Image trop lourde : 2 Mo au plus.");
    if (chosen.type && !COVER_TYPES.includes(chosen.type)) throw new Error("Format refusé : PNG, JPEG ou WebP seulement.");
    try {
      await request(`/api/volumes/${enc(v.id)}/cover`, { method: "POST", body: chosen, headers: { "Content-Type": chosen.type || "application/octet-stream" }, noQueue: true });
    } catch (error) {
      if (error.status === 413) throw new Error("Image trop lourde : 2 Mo au plus.");
      if (error.status === 415) throw new Error("Format refusé : PNG, JPEG ou WebP seulement (le contenu du fichier ne correspond pas).");
      throw error;
    }
    await refresh("couverture");
  }, { success: "Couverture importée." });
  const remove = (event) => guard(event.currentTarget, async () => {
    // Fichier ou adresse : le serveur retire la surcouche (source) ou vide l'image (tome local).
    await send(`/api/volumes/${enc(v.id)}/cover`, "DELETE", {}, { noQueue: true });
    await refresh("couverture");
  }, { success: "Couverture retirée." });
  return h("div", { class: "stack-s tome-cover-pane" },
    h("div", { class: "row tome-cover-now" }, h("div", { class: "thumb thumb--m" }, Cover({ src: v.image || store.edition(v.edition_id)?.cover || null, title: v.series, number: v.number })),
      h("p", { class: "muted small grow", text: own ? (uploaded ? "Couverture importée depuis un fichier." : "Couverture choisie par adresse.")
        : v.image ? "Couverture de la source." : "Pas de couverture propre : celle de l'édition (ou une couverture typographique) est affichée." })),
    Field({ label: "Adresse de l'image (https)", control: url }),
    h("div", { class: "btn-row" }, Button({ label: "Utiliser cette adresse", icon: "check", size: "small", onClick: saveUrl })),
    Field({ label: "Ou un fichier (PNG, JPEG, WebP, 2 Mo au plus)", control: file }),
    h("div", { class: "btn-row" }, Button({ label: "Importer le fichier", icon: "upload", size: "small", onClick: upload }),
      own ? Button({ label: "Retirer la couverture choisie", icon: "trash", size: "small", variant: "ghost", onClick: remove }) : null));
}

// ------------------------------------------------------------------ corrections du catalogue
function fixPane(v, refresh) {
  const local = String(v.id).startsWith("local-");
  const f = {
    release_date: input({ name: "release_date", type: "date", value: v.release_date || "" }),
    isbn: input({ name: "isbn", maxlength: "20", inputmode: "numeric", value: v.isbn || "", autocomplete: "off" }),
    title: input({ name: "title", maxlength: "200", value: v.title || "" }),
  };
  return form([
    h("p", { class: "muted xs", text: local
      ? "Tome créé dans l'application : la modification est directe."
      : "Correction verrouillée : elle prime sur la source et survit aux synchronisations. « Annuler mes corrections » revient aux valeurs de la source." }),
    h("div", { class: "form-grid form-grid--compact" },
      Field({ label: "Date de sortie", control: f.release_date }), Field({ label: "ISBN", control: f.isbn }), Field({ label: "Titre du tome", control: f.title })),
    h("div", { class: "btn-row" },
      Button({ label: "Enregistrer les corrections", icon: "check", variant: "primary", type: "submit" }),
      local ? null : Button({ label: "Annuler mes corrections", variant: "ghost", onClick: (event) => guard(event.currentTarget, async () => {
        await send(`/api/catalog/volume/${enc(v.id)}/corrections`, "DELETE", {}, { noQueue: true });
        await refresh("corriger");
      }, { success: "Valeurs de la source rétablies." }) })),
  ], (el, button) => guard(button, async () => {
    let changed = 0;
    for (const field of ["release_date", "isbn", "title"]) {
      const value = text(f[field].value);
      if (value === (v[field] || null)) continue;
      await send(`/api/catalog/volume/${enc(v.id)}`, "PUT", { field, value }, { noQueue: true });
      changed += 1;
    }
    if (!changed) { toast("Aucune modification.", { tone: "info" }); return; }
    toast("Informations corrigées.", { tone: "success" });
    await refresh("corriger");
  }), { "aria-label": "Corriger les informations du tome" });
}
