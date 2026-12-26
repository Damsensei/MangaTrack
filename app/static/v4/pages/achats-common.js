/* Achats — outils partagés par les onglets d'Achats, le mode magasin et l'ajout (lot L5).
   Trois prix à ne jamais confondre (exigence 7) :
   - prix public : relevé chez une boutique ou saisi pour l'édition (source affichée) ;
   - prix estimé : moyenne éditeur/type/défaut ou « édition spéciale » (toujours marqué « estimé ») ;
   - payé : ligne du registre des dépenses (/api/ledger), seule source de « payé ». */

import * as store from "../core/store.js";
import { get, send } from "../core/api.js";
import { Button, Field, Modal, Notice, Segmented, Tag, guard, h, icon, input } from "../core/ui.js";
import { date, eur } from "../core/format.js";

/** Charge une feuille de page une seule fois (servie par /assets/v4/css/pages/<nom>.css). */
export function ensureCss(name) {
  const hrefCss = `/assets/v4/css/pages/${name}.css`;
  if (document.querySelector(`link[data-page-css="${name}"]`)) return;
  document.head.append(h("link", { rel: "stylesheet", href: hrefCss, dataset: { pageCss: name } }));
}

export const today = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
export const thisMonth = () => today().slice(0, 7);

/** Le prix d'un tome est-il une estimation (moyenne) ? Même règle que le serveur (purchases.py). */
export const isEstimated = (source) => /^prix moyen/i.test(source || "") || source === "édition spéciale";

/** Libellé de la source d'un prix public/estimé. */
export function sourceLabel(source) {
  if (!source) return "source inconnue";
  if (source === "manuel") return "prix saisi pour l'édition";
  if (source === "édition spéciale") return "estimé : édition spéciale";
  if (/^prix moyen/i.test(source)) return `estimé : ${source}`;
  if (source === "editeur:bnf") return "prix éditeur officiel (BnF)";
  if (/^tarif BnF /.test(source)) return `tarif éditeur BnF · ${source.slice(10)}`;
  if (source === "googlebooks") return "prix catalogue Google Books";
  const shop = (store.settings().shops || []).find((s) => s.id === source);
  return `relevé ${shop?.name || source}`;
}

/** Prix « catalogue » d'un tome : { value, estimated, text } (jamais un montant payé). */
export function catalogPrice(v) {
  if (!v || v.price_new === null || v.price_new === undefined) return null;
  const estimated = isEstimated(v.price_source);
  return { value: Number(v.price_new), estimated, source: v.price_source, text: `${estimated ? "Prix estimé" : "Prix public"} ${eur(v.price_new)} · ${sourceLabel(v.price_source)}` };
}

/** Tag de prix : « 7,20 € estimé » / « 7,20 € public ». */
export function PriceTag(v) {
  const p = catalogPrice(v);
  if (!p) return Tag("Prix inconnu", { tone: "unreleased", icon: "info" });
  return h("span", { class: ["price-tag", p.estimated && "is-estimated"], title: p.text },
    h("b", { class: "num", text: eur(p.value) }), " ", p.estimated ? "estimé" : "public");
}

/** Nombre décimal saisi (« 7,5 » accepté) ; null si vide, NaN si illisible. */
export function toNumber(value) {
  const s = String(value ?? "").trim().replace(",", ".").replace(/\s/g, "");
  if (!s) return null;
  const n = Number(s);
  return Number.isFinite(n) ? n : NaN;
}

export const moneyInput = (name, value, attrs = {}) => input({ name, type: "text", inputmode: "decimal", autocomplete: "off", value: value ?? "", placeholder: "0,00", ...attrs });

/** Lit un formulaire de montants ; lève une erreur lisible si un montant est illisible. */
export function readMoney(form, name, label) {
  const n = toNumber(form.elements[name]?.value);
  if (Number.isNaN(n) || (n !== null && n < 0)) throw new Error(`${label} : montant invalide.`);
  return n;
}

/** Recharge liste d'achats + données (possession, états) après une écriture. */
export async function refreshAll() {
  await store.reloadTodos().catch(() => {});
  store.revalidate({ delay: 0 });
}

/** Tome lié à une ligne de liste (ou null pour un article libre). */
export const todoVolume = (t) => (t.kind === "volume" && t.ref_id ? store.volume(t.ref_id) : null);

/** Le tome est-il paru ? (précommande sinon) */
export function isReleased(v) {
  if (!v) return true;
  if (v.state === "possede" || v.state === "manquant") return true;
  return Boolean(v.release_date) && v.release_date <= today();
}

// ------------------------------------------------------------------ comparateur de prix (replié)
/**
 * Comparateur multi-boutiques (GET /api/shops/search, même chemin poli que le mode magasin :
 * robots.txt, délai par domaine), affiché dans un <details> : n'appelle le serveur qu'à l'ouverture.
 * Les boutiques sans recherche directe (ou connecteur coupé) donnent un lien seulement.
 */
export function ShoppingSearch({ query, volume, compare = true } = {}) {
  const label = volume ? `${volume.series} — tome ${volume.number}` : query.trim();
  const item = volume ? { kind: "volume", ref_id: volume.id, label } : { kind: "libre", label };
  const actions = h("div", { class: "btn-row" });
  const showList = () => actions.replaceChildren(Button({ label: "Voir la liste d’achats", href: "#/achats" }));
  const saved = store.todos().some((row) => ["a_acheter", "commande", "precommande"].includes(row.status)
    && (volume ? row.kind === "volume" && row.ref_id === volume.id : row.kind === "libre" && row.label === label));
  if (saved) showList();
  else actions.append(Button({ label: "Ajouter à la liste d’achats", icon: "plus", onClick: (event) =>
    guard(event.currentTarget, async () => {
      await send("/api/todos", "POST", item, { noQueue: true });
      showList();
      await store.reloadTodos().catch(() => {});
    }, { success: "Liste d’achats mise à jour." }),
  }));
  // compare: false → le mode magasin a sa propre recherche directe (« En boutique ») : pas de doublon.
  return h("section", { class: "card stack-s" }, h("h2", { text: label }), actions,
    compare ? PriceCompare({ volume, query: volume ? undefined : query }) : null);
}

export function PriceCompare({ volume, query } = {}) {
  const body = h("div", { class: "stack-s compare-body" });
  const details = h("details", { class: "compare" }, h("summary", {}, icon("euro"), "Comparer les prix en boutique"), body);
  let loaded = false;
  const load = async (refresh = false) => {
    body.replaceChildren(h("p", { class: "muted small", text: "Recherche dans les boutiques…" }));
    try {
      const isbn = volume?.isbn || "";
      const text = query || (volume ? `${volume.series} ${volume.number ?? ""}`.trim() : "");
      const params = new URLSearchParams(isbn ? { isbn } : { q: text });
      if (refresh) params.set("refresh", "1");
      const res = await get(`/api/shops/search?${params}`, { noQueue: true });
      body.replaceChildren(...compareRows(res, { isbn, text }), h("div", { class: "btn-row" }, Button({ label: "Relancer", icon: "refresh", size: "small", variant: "ghost", onClick: () => load(true) })));
    } catch (error) {
      body.replaceChildren(Notice({ tone: "warn", text: error.message }));
    }
  };
  details.addEventListener("toggle", () => { if (details.open && !loaded) { loaded = true; load(); } });
  return details;
}

const COMPARE_STATUS = { ok: "aucun prix lisible", introuvable: "aucun résultat", refuse: "lecture refusée (lien seulement)", desactive: "lien seulement", erreur: "indisponible" };

/** Boutiques sans recherche directe : lien seulement, jamais lues (comme en mode magasin). */
function linkOnlyShops(done, { isbn, text }) {
  return (store.settings().shops || []).filter((s) => !done.has(s.id) && s.url && !/mangacollec/i.test(s.url)).map((s) => {
    if (/\{isbn10?\}/.test(s.url) && !isbn) return null;
    const url = s.url.replace("{isbn10}", encodeURIComponent(isbn)).replace("{isbn}", encodeURIComponent(isbn)).replace("{query}", encodeURIComponent(text));
    return h("li", {}, h("a", { href: url, target: "_blank", rel: "noopener noreferrer", text: s.name }));
  }).filter(Boolean);
}

function compareRows(res, ctx) {
  const rows = [];
  const offers = [];
  for (const shop of res.results || []) {
    const best = (shop.results || []).filter((r) => r.price && r.match !== false).sort((a, b) => a.price - b.price)[0];
    offers.push({ shop, best });
  }
  offers.sort((a, b) => (a.best ? a.best.price : 1e9) - (b.best ? b.best.price : 1e9));
  for (const { shop, best } of offers) {
    const status = best ? null : (COMPARE_STATUS[shop.status] || "indisponible");
    rows.push(h("li", { class: "compare-row" },
      h("span", { class: "grow" }, h("span", { text: shop.name }), " ", Tag(shop.condition === "occasion" ? "occasion" : "neuf", { tone: shop.condition === "occasion" ? "loan" : "owned" })),
      best ? h("b", { class: "num", text: eur(best.price) }) : h("small", { class: "muted", text: status }),
      h("a", { class: "btn btn--ghost btn--small", href: best?.url || shop.url_recherche, target: "_blank", rel: "noopener noreferrer" }, icon("external"), h("span", { class: "sr-only", text: `Ouvrir ${shop.name}` }))));
  }
  const others = linkOnlyShops(new Set((res.results || []).map((s) => s.shop)), ctx);
  return [
    h("p", { class: "muted xs", text: "Prix affichés par les boutiques (prix public relevé maintenant), à vérifier sur le site. Rien n'est enregistré comme payé." }),
    rows.length ? h("ul", { class: "compare-list" }, rows) : h("p", { class: "muted small", text: "Aucune boutique n'a de recherche directe (Paramètres › Prix et boutiques)." }),
    others.length ? h("div", { class: "stack-s" }, h("p", { class: "muted xs", text: "Autres boutiques (lien seulement) :" }), h("ul", {}, others)) : null,
  ].filter(Boolean);
}

// ------------------------------------------------------------------ dialogues d'achat
function dialogForm(fields, onSubmit) {
  const form = h("form", { class: "form-grid form-grid--compact", novalidate: true }, fields);
  form.addEventListener("submit", (e) => { e.preventDefault(); onSubmit(); });
  return form;
}

/** Commander (ou précommander) un ou plusieurs articles : prix, port, boutique, réf./lot. */
export function orderDialog(todos, { onDone } = {}) {
  const list = Array.isArray(todos) ? todos : [todos];
  const single = list.length === 1 ? list[0] : null;
  const vol = single ? todoVolume(single) : null;
  const preorders = list.filter((t) => !isReleased(todoVolume(t))).length;
  const defaultPrice = single ? (single.price ?? vol?.price_new ?? "") : "";
  let condition = single?.condition || "neuf";
  const fields = [
    single ? Field({ label: "Prix du tome (€)", control: moneyInput("price", defaultPrice !== "" ? String(defaultPrice).replace(".", ",") : ""), help: vol ? catalogPrice(vol)?.text : "Laisser vide si inconnu" }) : null,
    Field({ label: list.length > 1 ? "Frais de port du lot (€)" : "Frais de port (€)", control: moneyInput("shipping", single?.shipping ?? ""), help: list.length > 1 ? "Comptés une seule fois, sur le premier article." : null }),
    Field({ label: "Boutique", control: input({ name: "shop", value: single?.shop || "", maxlength: "100", autocomplete: "off" }) }),
    Field({ label: "Réf. de commande / lot", control: input({ name: "ref", value: single?.order_ref || "", maxlength: "100", autocomplete: "off" }) }),
    Field({ label: "Date de commande", control: input({ name: "ordered_at", type: "date", value: today(), max: today() }) }),
    h("div", { class: "field" }, h("span", { class: "field-label", text: "État" }),
      Segmented({ label: "État", value: condition, options: [{ value: "neuf", label: "Neuf" }, { value: "occasion", label: "Occasion" }], onChange: (v) => { condition = v; } })),
    preorders ? h("div", { class: "full" }, Notice({ text: `${preorders > 1 ? `${preorders} tomes ne sont` : "Ce tome n'est"} pas encore paru${preorders > 1 ? "s" : ""} : précommande. Le montant est engagé au mois de sortie et payé à la réception, jamais deux fois.` })) : null,
  ];
  let modal;
  const submit = async () => {
    const form = modal.body.querySelector("form");
    const btn = modal.foot.querySelector(".btn--primary");
    await guard(btn, async () => {
      const shipping = readMoney(form, "shipping", "Frais de port");
      const price = single ? readMoney(form, "price", "Prix") : null;
      const base = { shop: form.elements.shop.value.trim() || null, order_ref: form.elements.ref.value.trim() || null, ordered_at: form.elements.ordered_at.value || null, condition };
      let made = 0;
      for (const [i, t] of list.entries()) {
        await send(`/api/todos/${t.id}/order`, "POST", { ...base, price: single ? price : null, shipping: i === 0 ? shipping : null });
        made += 1;
      }
      modal.close(true);
      await refreshAll();
      onDone?.(made);
    }, { success: list.length > 1 ? `${list.length} articles commandés` : (preorders ? "Précommande enregistrée" : "Commande enregistrée") });
  };
  modal = Modal({
    title: list.length > 1 ? `Commander ${list.length} articles` : (preorders ? `Précommander ${single.label}` : `Commander ${single.label}`),
    content: dialogForm(fields, () => submit()),
    actions: [{ label: "Annuler", variant: "ghost", value: false }, { label: preorders && single ? "Précommander" : "Commander", variant: "primary", icon: "package", onClick: () => submit() }],
  });
  return modal;
}

/** Réception : le prix payé réel (défaut : prix de la commande) entre au registre une seule fois. */
export function receiveDialog(todos, { onDone } = {}) {
  const list = Array.isArray(todos) ? todos : [todos];
  const single = list.length === 1 ? list[0] : null;
  const fields = [
    single ? Field({ label: "Prix payé (€)", control: moneyInput("price", single.price != null ? String(single.price).replace(".", ",") : ""), help: "Prix réellement payé (port compris à part)." }) : null,
    Field({ label: "Date de réception", control: input({ name: "received_at", type: "date", value: today(), max: today() }) }),
    h("div", { class: "full" }, Notice({ text: single?.status === "precommande" || list.some((t) => t.status === "precommande")
      ? "Précommande : la dépense est imputée à la date de réception."
      : "Commande : la dépense est imputée à la date de commande ; le tome devient possédé." })),
  ];
  let modal;
  const submit = async () => {
    const form = modal.body.querySelector("form");
    const btn = modal.foot.querySelector(".btn--primary");
    await guard(btn, async () => {
      const price = single ? readMoney(form, "price", "Prix payé") : null;
      for (const t of list) await send(`/api/todos/${t.id}/receive`, "POST", { received_at: form.elements.received_at.value || null, price: single ? price : null });
      modal.close(true);
      await refreshAll();
      onDone?.(list.length);
    }, { success: list.length > 1 ? `${list.length} articles reçus` : "Reçu : ajouté à la collection" });
  };
  modal = Modal({ title: list.length > 1 ? `Réception de ${list.length} articles` : `Réception — ${single.label}`, content: dialogForm(fields, () => submit()),
    actions: [{ label: "Annuler", variant: "ghost", value: false }, { label: "Marquer reçu", variant: "primary", icon: "check", onClick: () => submit() }] });
  return modal;
}

/** Remboursement (montant ≤ payé + port) : ligne négative au registre. */
export function refundDialog(todo, { onDone } = {}) {
  const ceiling = (Number(todo.price) || 0) + (Number(todo.shipping) || 0);
  let modal;
  const submit = async () => {
    const form = modal.body.querySelector("form");
    await guard(modal.foot.querySelector(".btn--primary"), async () => {
      const amount = readMoney(form, "amount", "Montant");
      if (amount === null) throw new Error("Montant : obligatoire.");
      await send(`/api/todos/${todo.id}/refund`, "POST", { amount, refunded_at: form.elements.refunded_at.value || null });
      modal.close(true);
      await refreshAll();
      onDone?.();
    }, { success: "Remboursement enregistré" });
  };
  modal = Modal({
    title: `Remboursement — ${todo.label}`,
    content: dialogForm([
      Field({ label: "Montant remboursé (€)", control: moneyInput("amount", todo.refund ?? String(ceiling.toFixed(2)).replace(".", ",")), help: `Au plus ${eur(ceiling)} (prix + port payés).` }),
      Field({ label: "Date du crédit", control: input({ name: "refunded_at", type: "date", value: todo.refunded_at || today() }) }),
    ], () => submit()),
    actions: [{ label: "Annuler", variant: "ghost", value: false }, { label: "Rembourser", variant: "primary", onClick: () => submit() }],
  });
  return modal;
}

/** Prix cible (le plan « Économies » attend qu'il soit atteint). */
export function targetDialog(todo, { onDone } = {}) {
  let modal;
  const submit = async () => {
    const form = modal.body.querySelector("form");
    await guard(modal.foot.querySelector(".btn--primary"), async () => {
      await send(`/api/todos/${todo.id}/target`, "PUT", { target_price: readMoney(form, "target", "Prix cible") });
      modal.close(true);
      await refreshAll();
      onDone?.();
    }, { success: "Prix cible enregistré" });
  };
  modal = Modal({
    title: "Prix cible",
    content: dialogForm([Field({ label: "Acheter si le prix descend à (€)", control: moneyInput("target", todo.target_price ?? ""), help: "Vide = aucun prix cible." })], () => submit()),
    actions: [{ label: "Annuler", variant: "ghost", value: false }, { label: "Enregistrer", variant: "primary", onClick: () => submit() }],
  });
  return modal;
}

/** Ajoute des tomes à la liste « à acheter » (prix = prix catalogue, à titre indicatif). */
export async function addVolumesToList(volumes, { priority = 2 } = {}) {
  const items = volumes.filter(Boolean).map((v) => ({ kind: "volume", ref_id: v.id, label: `${v.series} t.${v.number}`, priority, price: v.price_new ?? null }));
  if (!items.length) return 0;
  let added = 0;
  for (let i = 0; i < items.length; i += 1000) added += (await send("/api/todos/bulk", "POST", { items: items.slice(i, i + 1000) })).added || 0;
  await refreshAll();
  return added;
}

/** Précommande en un geste : met le tome en liste si besoin, puis commande (précommande si non paru). */
export async function preorderVolume(v, { price } = {}) {
  let todo = store.todos().find((t) => t.kind === "volume" && t.ref_id === v.id && t.status !== "achete");
  if (!todo) {
    await send("/api/todos", "POST", { kind: "volume", ref_id: v.id, label: `${v.series} t.${v.number}`, price: price ?? v.price_new ?? null });
    await store.reloadTodos();
    todo = store.todos().find((t) => t.kind === "volume" && t.ref_id === v.id && t.status !== "achete");
  }
  if (!todo) throw new Error("Article introuvable après l'ajout à la liste.");
  const res = await send(`/api/todos/${todo.id}/order`, "POST", { price: price ?? todo.price ?? v.price_new ?? null, ordered_at: today() });
  await refreshAll();
  return res;
}

/** Réglages de budget lus depuis le store (pas d'appel). */
export const budgetSettings = () => {
  const s = store.settings();
  return { monthly: Number(s.monthly_budget) || 0, strict: Boolean(s.budget_strict), carry: Boolean(s.budget_carry_over), shipping: Number(s.shipping_per_order) || 0 };
};

export const fetchOverview = (month) => get(`/api/budget/overview${month ? `?month=${month}` : ""}`);

/** « date courte » ou « date inconnue ». */
export const dateOr = (iso, fallback = "date inconnue") => (iso ? date(iso) : fallback);
