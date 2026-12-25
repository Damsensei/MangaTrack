/* Mode magasin (lot L5) — pensé pour le téléphone en librairie.
   « Je l'ai déjà ? » : ISBN (saisi ou scanné) ou titre → réponse immédiate depuis le store
   (Déjà possédé · Il vous manque · Déjà commandé · Pas encore paru).
   « Ça rentre dans mon budget ? » : panier du jour, total, port, budget restant (POST /api/plan {cart}).
   « J'ai acheté » : POST /api/volumes/{id}/buy avec le prix réellement payé (registre + possession).
   Titre avec numéro (« Boruto tome 4 », core/search.js › parse) : réponse directe pour ce tome ;
   plusieurs éditions → choix du tome. Encadré « Comment ça marche ? » ouvert à la première visite.
   « En boutique » : GET /api/shops/search (recherche directe sur les sites configurés, aussi hors
   collection), chargée après le verdict sans le bloquer ; un refus du site = lien « Voir sur le site ».
   Le panier est gardé sur l'appareil dans IndexedDB « manga-offline-panier » : la déconnexion
   (core/offline.js › purge) efface toutes les bases « manga-offline-* », donc le panier aussi. */

import * as store from "../core/store.js";
import { get, send } from "../core/api.js";
import { href } from "../core/router.js";
import { asIsbn, globalSearch } from "../core/search.js";
import {
  Button, Cover, EmptyState, Field, Modal, Notice, PageHead, Switch, Tag, VolumeTile, guard, h, icon, input, toast,
} from "../core/ui.js";
import { date, eur, plural, ranges } from "../core/format.js";
import { PriceTag, ShoppingSearch, catalogPrice, ensureCss, fetchOverview, moneyInput, readMoney, refreshAll, toNumber, today } from "./achats-common.js";
import { ExternalLink, StatusTag, statusHelp, usePrixCss } from "./prix-common.js";

// ------------------------------------------------------------------ panier (IndexedDB)
const DB_NAME = "manga-offline-panier";
function openCartDb() {
  return new Promise((resolve, reject) => {
    if (!("indexedDB" in window)) { reject(new Error("indisponible")); return; }
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => req.result.createObjectStore("kv");
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}
async function cartRead() {
  try {
    const db = await openCartDb();
    const value = await new Promise((resolve) => {
      const r = db.transaction("kv").objectStore("kv").get("cart");
      r.onsuccess = () => resolve(r.result || null);
      r.onerror = () => resolve(null);
    });
    db.close();
    const user = store.status()?.account?.username || null;
    // Panier d'un autre compte (navigateur partagé sans purge) : ignoré.
    if (!value || (value.user && user && value.user !== user)) return { lines: [], shop: "", shipping: false };
    return value;
  } catch { return { lines: [], shop: "", shipping: false }; }
}
async function cartWrite(cart) {
  try {
    const db = await openCartDb();
    await new Promise((resolve) => {
      const t = db.transaction("kv", "readwrite");
      t.objectStore("kv").put({ ...cart, user: store.status()?.account?.username || null, at: Date.now() }, "cart");
      t.oncomplete = t.onerror = () => resolve();
    });
    db.close();
  } catch { /* stockage indisponible : panier gardé en mémoire seulement */ }
}

// ------------------------------------------------------------------ aide
const HELP_SEEN = "mt4:magasin-aide-vue";
function helpSeen() { try { return localStorage.getItem(HELP_SEEN) === "1"; } catch { return true; } }

/** « Comment ça marche ? » : repliable, ouvert tant que l'utilisateur ne l'a pas refermé une fois. */
function HelpCard() {
  const steps = [
    ["Cherchez le livre", "scannez le code-barres au dos (ISBN) ou tapez le titre, avec le numéro si vous voulez un tome précis : « Boruto tome 4 », « Naruto t12 »."],
    ["Lisez la réponse", "Déjà possédé, Il vous manque, Déjà commandé ou Pas encore paru. Pour une série, la liste des tomes manquants."],
    ["Ajoutez au panier", "le total, le port et ce qu'il reste de votre budget du mois s'affichent au fur et à mesure."],
    ["À la caisse, « J'ai acheté »", "le tome entre dans votre collection avec le prix payé, et la dépense est comptée dans le budget."],
  ];
  const box = h("details", { class: "card disclosure", open: !helpSeen(), on: { toggle: (e) => {
    if (!e.target.open) { try { localStorage.setItem(HELP_SEEN, "1"); } catch { /* indisponible */ } }
  } } },
  h("summary", { text: "Comment ça marche ?" }),
  h("div", { class: "stack-s" },
    h("p", { class: "small", text: "À utiliser en librairie, en convention ou sur un salon : savoir en quelques secondes si vous avez déjà un tome, et si l'achat rentre dans votre budget." }),
    h("ol", { class: "stack-s" }, steps.map(([title, text]) => h("li", { class: "small" }, h("strong", { text: `${title} : ` }), text))),
    h("p", { class: "muted xs", text: "« En boutique » montre les prix trouvés sur les sites configurés (Paramètres › Budget, prix et boutiques). Le panier reste sur ce téléphone, même sans réseau, et il est effacé à la déconnexion." })));
  return box;
}

// ------------------------------------------------------------------ verdict
const VERDICT = {
  lu: { label: "Déjà possédé", sub: "et lu", tone: "read", icon: "check" },
  possede: { label: "Déjà possédé", sub: "pas encore lu", tone: "owned", icon: "check" },
  commande: { label: "Déjà commandé", sub: "en attente de réception", tone: "ordered", icon: "package" },
  precommande: { label: "Déjà précommandé", sub: "en attente de la sortie", tone: "ordered", icon: "clock" },
  manquant: { label: "Il vous manque", sub: "paru, pas dans votre collection", tone: "missing", icon: "plus" },
  "non-paru": { label: "Pas encore paru", sub: "", tone: "unreleased", icon: "calendar" },
};

export async function render(root, params, ctx) {
  ensureCss("achats"); // champ de recherche large, tags de prix, comparateur (partagés avec Achats)
  ensureCss("magasin");
  usePrixCss();
  ctx.setTitle("Mode magasin");
  let cart = await cartRead();
  let planRes = null;
  let planToken = 0;
  let monthOverview = null; // « disponible ce mois », affiché même panier vide

  const field = input({ name: "q", type: "search", maxlength: 200, placeholder: "ISBN ou titre (ex. Boruto tome 4)", autocomplete: "off", enterkeyhint: "search", "aria-label": "ISBN ou titre", value: params.query?.isbn || params.query?.q || "" });
  const canScan = "BarcodeDetector" in window && Boolean(navigator.mediaDevices?.getUserMedia);
  const form = h("form", { class: "shop-search", role: "search" },
    icon("search", "shop-search-ico"), field,
    Button({ label: "Chercher", type: "submit", variant: "primary" }),
    Button({ label: h("span", { class: "shop-btn-label", text: "Scanner" }), icon: "scan", onClick: () => scan(), attrs: { disabled: !canScan, title: canScan ? "Scanner un code-barres" : "Scan caméra indisponible sur ce navigateur" } }));
  const answer = h("section", { class: "shop-answer", "aria-live": "polite" });
  const online = h("section", { class: "shop-online", "aria-label": "En boutique" });
  const cartEl = h("section", { class: "card stack-s shop-cart", "aria-label": "Panier du jour" });
  // Résumé du panier collé en bas de l'écran sur mobile : « ça rentre dans mon budget ? » reste visible
  // pendant la lecture du verdict ; un toucher descend au panier. Masqué ≥ 1024 px (panier à droite).
  const cartBar = h("button", { class: "shop-cartbar", type: "button", hidden: true, on: { click: () => cartEl.scrollIntoView({ behavior: "smooth", block: "start" }) } });
  function drawBar(text, over = false) {
    cartBar.hidden = !text;
    cartBar.classList.toggle("is-over", over);
    cartBar.replaceChildren(icon("cart"), h("span", { class: "grow", text: text || "" }), icon("chevron-down"));
  }

  root.append(h("div", { class: "page magasin" },
    PageHead({ title: "Mode magasin", subtitle: "« Je l'ai déjà ? » et « ça rentre dans mon budget ? »" }),
    HelpCard(),
    form,
    canScan ? null : h("p", { class: "muted xs", text: "Le scan caméra n'est pas pris en charge par ce navigateur : saisissez l'ISBN (13 chiffres sous le code-barres) ou le titre." }),
    h("div", { class: "shop-main" }, answer, online), cartBar, cartEl));

  form.addEventListener("submit", (e) => { e.preventDefault(); lookup(field.value); });

  // ---------------------------------------------------------------- recherche
  async function lookup(raw) {
    const q = String(raw || "").trim();
    if (!q) { answer.replaceChildren(); online.replaceChildren(); onlineKey = ""; return; }
    const isbn = asIsbn(q);
    if (isbn) {
      const v = store.byIsbn(isbn);
      searchShops({ isbn, volume: v || null });
      if (v) { showVolume(v, { fromPick: false }); return; }
      answer.replaceChildren(h("p", { class: "muted", text: `Recherche de l'ISBN ${isbn}…` }));
      try {
        const res = await get(`/api/isbn/${isbn}`);
        if (res.found) { showCatalogVolume(res); return; }
      } catch { /* hors ligne : réponse locale seulement */ }
      showUnknownIsbn(isbn);
      return;
    }
    const res = globalSearch(q, { limit: 6 });
    const wanted = res.parsed.volume;
    if (wanted != null && res.volumes.length === 1) { showVolume(res.volumes[0]); return; } // « Boruto tome 4 »
    searchShops({ q: (wanted != null ? `${res.parsed.title} ${wanted}` : q).slice(0, 200) });
    if (wanted != null && res.volumes.length > 1) { pickVolume(res.volumes, wanted); return; }
    if (!res.series.length) {
      answer.replaceChildren(EmptyState({ icon: "search", title: "Pas dans votre collection", action: { label: "Ajouter cette série", icon: "plus", href: href("/ajout", { q }) } }),
        ShoppingSearch({ query: q.slice(0, 200), compare: false }));
      return;
    }
    if (res.series.length === 1) { showSeries(res.series[0], { missingNumber: wanted }); return; }
    answer.replaceChildren(h("div", { class: "card stack-s" }, h("h2", { text: "Quelle série ?" }),
      h("ul", { class: "list" }, res.series.map((s) => h("li", {}, h("button", { class: "list-row shop-pick", type: "button", on: { click: () => showSeries(s) } },
        h("span", { class: "thumb" }, Cover({ src: s.cover, title: s.title })),
        h("span", { class: "list-row-main" }, h("span", { text: s.title }), h("small", { text: `${s.owned}/${s.total} possédés · ${s.publishers.join(", ")}` })),
        icon("chevron-right")))))));
  }

  function ownedText(s) {
    const owned = s.editions.flatMap((e) => store.volumesOf(e.id)).filter((v) => v.state === "possede").map((v) => Number(v.number)).filter(Number.isFinite);
    return owned.length ? `Vous avez t. ${ranges(owned)} (${owned.length}/${s.total})` : "Vous n'avez encore aucun tome.";
  }

  /** Même numéro dans plusieurs éditions ou séries : choisir le bon tome. */
  function pickVolume(volumes, number) {
    answer.replaceChildren(h("div", { class: "card stack-s" }, h("h2", { text: `Quel tome ${number} ?` }),
      h("ul", { class: "list" }, volumes.map((v) => h("li", {}, h("button", { class: "list-row shop-pick", type: "button", on: { click: () => showVolume(v) } },
        h("span", { class: "thumb" }, Cover({ src: v.image, title: v.series, number: v.number })),
        h("span", { class: "list-row-main" }, h("span", { text: `${v.series} — tome ${v.number}` }),
          h("small", { text: `${v.edition || "Édition simple"} · ${store.STATE_LABELS[store.volumeState(v).state] || ""}` })),
        icon("chevron-right")))))));
  }

  function showSeries(s, { missingNumber = null } = {}) {
    const vols = s.editions.flatMap((e) => store.volumesOf(e.id));
    const missing = vols.filter((v) => store.volumeState(v).state === "manquant");
    answer.replaceChildren(h("div", { class: "card stack-s" },
      missingNumber != null ? Notice({ tone: "warn", text: `Pas de tome ${missingNumber} connu pour cette série : voici ses tomes.` }) : null,
      h("div", { class: "row" }, h("span", { class: "thumb" }, Cover({ src: s.cover, title: s.title })),
        h("div", { class: "grow" }, h("h2", { text: s.title }), h("p", { class: "shop-owned", text: ownedText(s) }),
          missing.length ? Tag(`Il vous manque ${plural(missing.length, "tome")} : t. ${ranges(missing.map((v) => Number(v.number)))}`, { tone: "missing", icon: "plus" }) : Tag("Aucun tome paru ne manque", { tone: "read", icon: "check" }))),
      h("p", { class: "muted xs", text: "Touchez un tome pour la réponse détaillée et l'ajouter au panier." }),
      h("div", { class: "vol-grid" }, vols.map((v) => VolumeTile(v, { onClick: () => showVolume(v) })))));
  }

  function showVolume(v, { fromPick = true } = {}) {
    // Tome choisi dans une série : la recherche en boutique vise ce tome (ISBN, sinon titre + numéro).
    if (fromPick) searchShops(v.isbn ? { isbn: v.isbn, volume: v } : { q: `${v.series} ${v.number ?? ""}`.trim(), volume: v });
    const st = store.volumeState(v);
    const verdict = VERDICT[st.state] || VERDICT["non-paru"];
    const s = store.seriesOfVolume(v);
    const todo = store.todoFor(v.id);
    const inCart = cart.lines.some((l) => l.id === v.id);
    const owned = st.owned;
    const sub = st.state === "non-paru" ? (v.release_date ? `sortie le ${date(v.release_date)}` : "date inconnue")
      : st.state === "commande" || st.state === "precommande" ? `${verdict.sub}${todo?.shop ? ` · ${todo.shop}` : ""}${todo?.ordered_at ? ` · le ${date(todo.ordered_at)}` : ""}`
        : owned && v.acquired_at ? `${verdict.sub} · depuis le ${date(v.acquired_at)}` : verdict.sub;
    answer.replaceChildren(h("div", { class: ["card shop-verdict"], dataset: { tone: verdict.tone, verdict: st.state } },
      h("div", { class: "shop-verdict-head" }, icon(verdict.icon, "ico-l"), h("div", {}, h("p", { class: "shop-verdict-label", text: verdict.label }), h("p", { class: "shop-verdict-sub", text: sub }))),
      h("div", { class: "row shop-verdict-body" },
        h("span", { class: "thumb" }, Cover({ src: v.image, title: v.series, number: v.number })),
        h("div", { class: "grow stack-s" },
          h("p", {}, h("b", { text: `${v.series} — tome ${v.number}` }), v.edition && v.edition !== "Édition simple" ? h("small", { class: "muted", text: ` · ${v.edition}` }) : null),
          s ? h("p", { class: "small", text: ownedText(s) }) : null,
          h("div", { class: "todo-tags" }, PriceTag(v), st.loaned ? Tag(`Prêté à ${v.loaned_to}`, { tone: "loan", icon: "arrow-out" }) : null))),
      h("div", { class: "btn-row" },
        !owned ? Button({ label: inCart ? "Dans le panier" : "Ajouter au panier", icon: "cart", variant: inCart ? "secondary" : "primary", attrs: { disabled: inCart }, onClick: () => addToCart(v) }) : null,
        !owned ? Button({ label: "J'ai acheté", icon: "check", onClick: () => buyDialog([v]) }) : Button({ label: "Exemplaire en plus", icon: "plus", variant: "ghost", onClick: () => buyDialog([v], { extra: true }) }),
        s ? Button({ label: "Fiche", icon: "chevron-right", variant: "ghost", href: href("/serie", s.id, "tome", v.id) }) : null)));
  }

  function showCatalogVolume(res) {
    const v = res.volume;
    answer.replaceChildren(h("div", { class: "card shop-verdict", dataset: { tone: "unreleased", verdict: "hors-collection" } },
      h("div", { class: "shop-verdict-head" }, icon("info", "ico-l"), h("div", {}, h("p", { class: "shop-verdict-label", text: "Pas dans votre collection" }), h("p", { class: "shop-verdict-sub", text: "Série connue, non suivie" }))),
      h("div", { class: "row shop-verdict-body" }, h("span", { class: "thumb" }, Cover({ src: v.image, title: v.series, number: v.number })),
        h("div", { class: "grow stack-s" }, h("b", { text: `${v.series} — tome ${v.number}` }), h("div", { class: "todo-tags" }, PriceTag(v)))),
      h("div", { class: "btn-row" }, Button({ label: "Suivre cette série", icon: "plus", variant: "primary", onClick: (e) => guard(e.currentTarget, async () => {
        await send(`/api/catalog/series/${res.series_id}/follow`, "POST", {});
        await store.load({ force: true });
        const mine = store.byIsbn(res.isbn);
        if (mine) showVolume(mine);
      }, { success: "Série ajoutée à votre collection" }) })), Button({ label: "Voir la fiche", href: href("/serie", res.series_id, "tome", v.id) }), ShoppingSearch({ volume: v, compare: false })));
  }

  function showUnknownIsbn(isbn) {
    const box = h("div", { class: "card stack-s shop-verdict", dataset: { tone: "unreleased", verdict: "inconnu" } },
      h("div", { class: "shop-verdict-head" }, icon("info", "ico-l"), h("div", {}, h("p", { class: "shop-verdict-label", text: "Pas dans votre collection" }), h("p", { class: "shop-verdict-sub", text: `ISBN ${isbn} inconnu de votre catalogue` }))));
    const actions = h("div", { class: "btn-row" },
      Button({ label: "Identifier en ligne", icon: "search", onClick: (e) => guard(e.currentTarget, async () => {
        const { result } = await get(`/api/isbn/${isbn}/identify`);
        if (!result) { toast("Introuvable (ou sources en ligne désactivées dans Paramètres › Connecteurs)."); return; }
        actions.before(h("p", {}, h("b", { text: result.title }), h("small", { class: "muted", text: ` · ${result.publisher || "éditeur inconnu"} · source ${result.source}` })));
        actions.replaceChildren(Button({ label: `Ajouter « ${result.series_guess} »`, icon: "plus", variant: "primary", href: href("/ajout", { q: result.series_guess }) }));
      }) }),
      Button({ label: "Ajouter la série", icon: "plus", variant: "ghost", href: "#/ajout" }));
    box.append(actions);
    answer.replaceChildren(box);
  }

  // ---------------------------------------------------------------- en boutique (GET /api/shops/search)
  // État de la recherche en cours : clé (dédoublonnage), tome visé (panier), réponse ou erreur.
  let onlineKey = "";
  let onlineToken = 0;
  let onlineCtx = { volume: null, res: null, error: null, label: "" };

  function searchShops({ q = "", isbn = "", volume = null }) {
    const key = isbn ? `isbn:${isbn}` : `q:${q.toLowerCase()}`;
    if (key === onlineKey) { onlineCtx.volume = volume || onlineCtx.volume; drawOnline(); return; }
    onlineKey = key;
    const mine = ++onlineToken;
    onlineCtx = { volume, res: null, error: null, label: isbn ? `ISBN ${isbn}` : `« ${q} »`, params: { q, isbn, volume } };
    drawOnline();
    const query = new URLSearchParams(isbn ? { isbn } : { q });
    get(`/api/shops/search?${query}`, { noQueue: true }).then((res) => {
      if (mine === onlineToken) { onlineCtx.res = res; drawOnline(); }
    }, (error) => {
      if (mine === onlineToken) { onlineCtx.error = error; drawOnline(); }
    });
  }

  function drawOnline() {
    if (!onlineKey) { online.replaceChildren(); return; }
    const { res, error, label, volume } = onlineCtx;
    const head = h("div", { class: "row-between shopres-head" },
      h("h2", {}, icon("store"), " En boutique"), h("span", { class: "muted xs", text: label }));
    if (error) {
      online.replaceChildren(h("div", { class: "card stack-s" }, head,
        Notice({ tone: "warn", text: `Recherche en boutique indisponible : ${error.message}` }),
        h("div", { class: "btn-row" }, Button({ label: "Réessayer", icon: "refresh", size: "small", onClick: () => { onlineKey = ""; searchShops(onlineCtx.params); } }))));
      return;
    }
    if (!res) {
      online.replaceChildren(h("div", { class: "card stack-s", "aria-busy": "true" }, head,
        h("p", { class: "muted small", text: "Recherche directe sur les sites configurés… (quelques secondes au plus)" }),
        h("div", { class: "shopres-skel", "aria-hidden": "true" }, [0, 1, 2].map(() => h("span", { class: "skeleton skeleton--line" })))));
      return;
    }
    const cartable = volume && !store.volumeState(volume).owned ? volume : null;
    const inCart = cartable ? cart.lines.find((l) => l.id === cartable.id) : null;
    const shopsRes = res.results || [];
    const found = shopsRes.reduce((n, s) => n + (s.results || []).length, 0);
    online.replaceChildren(h("div", { class: "card stack-s" }, head,
      shopsRes.length ? h("p", { class: "muted xs", text: `${found ? `${found} résultat${found > 1 ? "s" : ""}` : "Aucun résultat lu"} sur ${shopsRes.length} boutique${shopsRes.length > 1 ? "s" : ""}. Prix affichés par les sites, à vérifier sur place : rien n'est enregistré comme payé.` }) : null,
      shopsRes.length
        ? h("ul", { class: "shopres-list" }, shopsRes.map((shop) => shopBlock(shop, cartable, inCart)))
        : h("p", { class: "small" }, "Aucune boutique n'a de recherche directe. Ajoutez une « adresse de recherche directe » à une boutique dans ",
          h("a", { href: href("/parametres", "prix"), text: "Paramètres › Budget, prix et boutiques" }), "."),
      otherShops(shopsRes, onlineCtx.params)));
  }

  /** Boutiques sans recherche directe (Amazon, FNAC, Leboncoin…) : lien seulement, comme l'ancien comparateur. */
  function otherShops(shopsRes, params = {}) {
    const done = new Set(shopsRes.map((s) => s.shop));
    const isbn = params.isbn || params.volume?.isbn || "";
    const text = params.q || (params.volume ? `${params.volume.series} ${params.volume.number ?? ""}`.trim() : isbn);
    const links = (store.settings().shops || []).filter((s) => !done.has(s.id) && s.url && !/mangacollec/i.test(s.url)).map((s) => {
      if (/\{isbn10?\}/.test(s.url) && !isbn) return null;
      const url = s.url.replace("{isbn10}", encodeURIComponent(isbn)).replace("{isbn}", encodeURIComponent(isbn)).replace("{query}", encodeURIComponent(text));
      return h("li", {}, ExternalLink(url, s.name, { cls: "shopres-other", srLabel: " (nouvel onglet)" }));
    }).filter(Boolean);
    return links.length ? h("div", { class: "stack-s shopres-others" },
      h("p", { class: "muted xs", text: "Autres boutiques (lien seulement, pas de lecture automatique) :" }),
      h("ul", { class: "shopres-others-list" }, links)) : null;
  }

  function shopBlock(shop, cartable, inCart) {
    const items = shop.status === "ok" ? (shop.results || []).slice(0, 5) : [];
    const when = shop.checked_at ? `${shop.cached ? "en cache · " : ""}lu à ${new Date(shop.checked_at).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}` : "";
    return h("li", { class: "shopres", dataset: { shop: shop.shop, status: shop.status } },
      h("div", { class: "shopres-shop" },
        h("b", { class: "shopres-name", text: shop.name }),
        shop.condition ? Tag(shop.condition === "occasion" ? "occasion" : "neuf", { tone: shop.condition === "occasion" ? "loan" : "owned" }) : null,
        StatusTag(shop.status),
        when ? h("small", { class: "muted", text: when }) : null),
      items.length
        ? h("ul", { class: "shopres-items" }, items.map((r) => {
          const stock = r.in_stock === true || r.in_stock === 1 ? "En stock" : r.in_stock === false || r.in_stock === 0 ? "Indisponible" : "";
          const already = inCart && r.price != null && Number(inCart.price) === Number(r.price);
          return h("li", { class: "shopres-item" },
            h("span", { class: "thumb shopres-thumb" }, Cover({ src: r.image || null, title: r.title || shop.name })),
            h("div", { class: "shopres-main" },
              ExternalLink(r.url || shop.url_recherche, r.title || "Voir le produit", { cls: "shopres-title", srLabel: ` (${shop.name}, nouvel onglet)` }),
              h("div", { class: "shopres-meta" },
                r.price != null ? h("b", { class: "num shopres-price", text: eur(r.price) }) : h("small", { class: "muted", text: "prix non lu" }),
                stock ? h("small", { class: ["shopres-stock", stock === "Indisponible" && "is-out"], text: stock }) : null,
                r.condition && r.condition !== shop.condition ? h("small", { class: "muted", text: r.condition }) : null)),
            cartable && r.price != null
              ? Button({ label: already ? "Au panier" : `Au panier · ${eur(r.price)}`, icon: "cart", size: "small", variant: already ? "ghost" : "secondary",
                attrs: { disabled: already, "aria-label": already ? `Déjà au panier à ${eur(r.price)}` : `Ajouter ${cartable.series} t.${cartable.number} au panier à ${eur(r.price)} (${shop.name})` },
                onClick: () => addToCart(cartable, Number(r.price), shop.name) })
              : null);
        }))
        : h("p", { class: "small shopres-help", text: statusHelp(shop.status, shop.detail) }),
      shop.url_recherche
        ? h("div", { class: "btn-row" }, h("a", { class: ["btn btn--small", shop.status === "ok" ? "btn--ghost" : null], href: shop.url_recherche, target: "_blank", rel: "noopener noreferrer" },
          icon("external"), shop.status === "ok" ? "Tous les résultats" : "Voir sur le site", h("span", { class: "sr-only", text: ` ${shop.name} (nouvel onglet)` })))
        : null);
  }

  // ---------------------------------------------------------------- scan
  async function scan() {
    let stream;
    let stopped = false;
    const video = h("video", { class: "scan-video", playsinline: true, muted: true, autoplay: true });
    const modal = Modal({ title: "Scanner un code-barres", content: [video, h("p", { class: "muted small", text: "Visez le code-barres au dos du tome." })], onClose: () => { stopped = true; stream?.getTracks().forEach((t) => t.stop()); } });
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
      video.srcObject = stream;
      await video.play();
      const detector = new window.BarcodeDetector({ formats: ["ean_13", "ean_8", "upc_a"] });
      const tick = async () => {
        if (stopped) return;
        try {
          const codes = await detector.detect(video);
          const code = codes.map((c) => asIsbn(c.rawValue)).find(Boolean);
          if (code) { modal.close("ok"); field.value = code; if (navigator.vibrate) navigator.vibrate(60); lookup(code); return; }
        } catch { /* image non prête */ }
        setTimeout(tick, 250);
      };
      tick();
    } catch (error) {
      modal.close("erreur");
      toast(error?.name === "NotAllowedError" ? "Caméra refusée : autorisez-la ou saisissez l'ISBN." : "Caméra indisponible : saisissez l'ISBN.", { tone: "error" });
    }
  }

  // ---------------------------------------------------------------- panier
  /** `price` : prix trouvé en boutique (sinon prix catalogue) ; remplace le prix d'une ligne déjà au panier. */
  function addToCart(v, price = null, shopName = "") {
    const line = cart.lines.find((l) => l.id === v.id);
    if (line && price === null) return;
    if (line) line.price = price;
    else cart.lines.push({ id: v.id, price: price ?? v.price_new ?? null });
    if (shopName && !cart.shop) cart.shop = shopName;
    cartWrite(cart);
    toast(price !== null ? `${v.series} t.${v.number} au panier à ${eur(price)}` : `${v.series} t.${v.number} ajouté au panier`, { tone: "success" });
    showVolume(v, { fromPick: false });
    drawOnline();
    computeCart();
  }
  function removeFromCart(id) {
    cart.lines = cart.lines.filter((l) => l.id !== id);
    cartWrite(cart);
    computeCart();
  }

  async function computeCart() {
    const mine = ++planToken;
    if (!cart.lines.length) { planRes = null; drawCart(); return; }
    try {
      const result = await send("/api/plan", "POST", { cart: cart.lines.map((l) => l.id), include_shipping: Boolean(cart.shipping), strategy: "equilibre" });
      if (mine === planToken) planRes = result;
    } catch (error) {
      if (mine === planToken) planRes = { error: error.message };
    }
    if (mine === planToken) drawCart();
  }

  function drawCart() {
    if (!cart.lines.length) {
      const a = monthOverview?.available;
      drawBar(monthOverview && monthOverview.budget_configured !== false
        ? (a < 0 ? `Panier vide · budget du mois dépassé de ${eur(-a)}` : `Panier vide · ${eur(a)} disponibles ce mois`) : "", a < 0);
      cartEl.replaceChildren(h("h2", {}, icon("cart"), " Panier du jour"),
        monthOverview && monthOverview.budget_configured === false
          ? h("p", { class: "small" }, "Aucun budget mensuel défini. ", h("a", { href: "#/parametres/prix", text: "Définir mon budget" }))
          : monthOverview ? h("dl", { class: "kv cart-kv" }, h("dt", { text: "Disponible ce mois" }),
            h("dd", { class: ["num cart-remaining", monthOverview.available < 0 && "is-over"], dataset: { testid: "panier-disponible" } }, h("b", { text: eur(monthOverview.available) }))) : null,
        h("p", { class: "muted small", text: "Vide. Cherchez un tome puis « Ajouter au panier » pour savoir si tout rentre dans le budget." }));
      return;
    }
    const byId = new Map((planRes?.cart?.lines || []).map((l) => [l.id, l]));
    const rows = cart.lines.map((line) => {
      const v = store.volume(line.id);
      const server = byId.get(line.id);
      const status = server?.status || "ok";
      const priceInput = moneyInput(`p-${line.id}`, line.price != null ? String(line.price).replace(".", ",") : "", { "aria-label": `Prix payé pour ${v ? `${v.series} t.${v.number}` : line.id}`, class: "input shop-price" });
      priceInput.addEventListener("change", () => { const n = toNumber(priceInput.value); line.price = Number.isNaN(n) ? line.price : n; cartWrite(cart); drawTotals(); });
      return h("li", { class: "cart-line", dataset: { status } },
        h("div", { class: "grow" }, h("b", { text: v ? `${v.series} t.${v.number}` : server?.label || "Tome" }),
          h("div", { class: "todo-tags" },
            status === "deja_possede" ? Tag("Déjà possédé", { tone: "owned", icon: "check" }) : status === "deja_commande" ? Tag("Déjà commandé", { tone: "ordered", icon: "package" }) : null,
            v ? h("small", { class: "muted", text: catalogPrice(v)?.text || "prix inconnu" }) : null)),
        priceInput,
        Button({ label: "Retirer du panier", icon: "x", iconOnly: true, variant: "ghost", size: "small", onClick: () => removeFromCart(line.id) }));
    });
    const totals = h("div", { class: "cart-totals" });
    const shop = input({ name: "shop", value: cart.shop || "", placeholder: "Librairie, convention…", maxlength: "100", on: { change: (e) => { cart.shop = e.target.value.trim(); cartWrite(cart); } } });
    cartEl.replaceChildren(
      h("div", { class: "row-between" }, h("h2", {}, icon("cart"), ` Panier du jour (${cart.lines.length})`),
        Button({ label: "Vider", icon: "trash", variant: "ghost", size: "small", onClick: () => { cart.lines = []; cartWrite(cart); computeCart(); } })),
      h("ul", { class: "cart-list" }, rows),
      h("p", { class: "muted xs", text: "Le prix de chaque ligne est celui que vous payez (modifiable) ; il est enregistré tel quel." }),
      h("div", { class: "form-grid form-grid--compact" },
        Field({ label: "Boutique", control: shop }),
        h("div", { class: "field self-end" }, Switch({ label: "Frais de port", checked: Boolean(cart.shipping), onChange: (on) => { cart.shipping = on; cartWrite(cart); computeCart(); } }))),
      totals,
      Button({ label: "J'ai acheté ces tomes", icon: "check", variant: "primary", block: true, onClick: (e) => buyCart(e.currentTarget) }));
    drawTotals();

    function drawTotals() {
      if (planRes?.error) { drawBar(""); totals.replaceChildren(Notice({ tone: "warn", text: `Budget indisponible : ${planRes.error}` })); return; }
      if (!planRes?.cart) { drawBar(`Panier : ${plural(cart.lines.length, "tome")} · calcul…`); totals.replaceChildren(h("p", { class: "muted small", text: "Calcul…" })); return; }
      const buyable = cart.lines.filter((l) => (byId.get(l.id)?.status || "ok") === "ok");
      const shipping = buyable.length ? planRes.shipping : 0;
      const yours = buyable.reduce((s, l) => s + (Number(l.price) || 0), 0) + shipping;
      const remaining = planRes.available - yours;
      drawBar(`Panier : ${plural(cart.lines.length, "tome")} · ${eur(yours)} · ${remaining < 0 ? `dépasse de ${eur(-remaining)}` : `reste ${eur(remaining)}`}`, remaining < 0);
      totals.replaceChildren(h("dl", { class: "kv cart-kv" },
        h("dt", { text: `Total (${plural(buyable.length, "tome")} à acheter)` }), h("dd", { class: "num", dataset: { testid: "panier-total" }, text: eur(yours) }),
        h("dt", { text: "dont port" }), h("dd", { class: "num", text: eur(shipping) }),
        h("dt", { text: "Disponible ce mois" }), h("dd", { class: "num", text: eur(planRes.available) }),
        h("dt", { text: "Budget restant après" }), h("dd", { class: ["num cart-remaining", remaining < 0 && "is-over"], dataset: { testid: "panier-reste" } }, h("b", { text: eur(remaining) }))),
      remaining < 0 ? Notice({ tone: "warn", text: `Ce panier dépasse le budget du mois de ${eur(-remaining)}.` }) : Notice({ tone: "ok", text: "Ça rentre dans le budget du mois." }));
    }
  }

  async function buyCart(btn) {
    const byId = new Map((planRes?.cart?.lines || []).map((l) => [l.id, l]));
    const lines = cart.lines.filter((l) => (byId.get(l.id)?.status || "ok") !== "deja_possede");
    if (!lines.length) { toast("Aucun tome à acheter dans le panier (déjà possédés)."); return; }
    await guard(btn, async () => {
      let paid = 0;
      const done = [];
      for (const line of lines) {
        const res = await send(`/api/volumes/${line.id}/buy`, "POST", { price: line.price ?? null, shop: cart.shop || null, purchased_at: today() });
        paid += Number(res.paid ?? line.price ?? 0) || 0;
        done.push(line.id);
      }
      cart.lines = cart.lines.filter((l) => !done.includes(l.id));
      await cartWrite(cart);
      await refreshAll();
      computeCart();
      answer.replaceChildren(Notice({ tone: "ok", text: `${plural(done.length, "tome acheté", "tomes achetés")} : ajoutés à la collection, dépense enregistrée au registre.` }));
      return paid;
    }, { success: "Achat enregistré" });
  }

  function buyDialog(volumes, { extra = false } = {}) {
    const v = volumes[0];
    const form = h("form", { class: "form-grid form-grid--compact" },
      Field({ label: "Prix payé (€)", control: moneyInput("price", v.price_new != null ? String(v.price_new).replace(".", ",") : ""), help: catalogPrice(v)?.text }),
      Field({ label: "Boutique", control: input({ name: "shop", value: cart.shop || "", maxlength: "100" }) }),
      Field({ label: "Date", control: input({ name: "date", type: "date", value: today(), max: today() }) }));
    Modal({ title: extra ? `Exemplaire en plus — ${v.series} t.${v.number}` : `J'ai acheté ${v.series} t.${v.number}`, content: form,
      actions: [{ label: "Annuler", variant: "ghost", value: false }, {
        label: "Enregistrer l'achat", variant: "primary", icon: "check", onClick: async (e, m) => {
          await guard(e.currentTarget, async () => {
            await send(`/api/volumes/${v.id}/buy`, "POST", { price: readMoney(form, "price", "Prix payé"), shop: form.elements.shop.value.trim() || null, purchased_at: form.elements.date.value || null, extra_copy: extra });
            m.close(true);
            cart.lines = cart.lines.filter((l) => l.id !== v.id);
            cartWrite(cart);
            await refreshAll();
            await store.load({ force: true }).catch(() => {});
            showVolume(store.volume(v.id) || v, { fromPick: false });
            computeCart();
          }, { success: "Achat enregistré" });
        },
      }] });
  }

  drawCart();
  computeCart();
  fetchOverview().then((o) => { monthOverview = o; if (!cart.lines.length) drawCart(); }, () => {});
  if (params.query?.isbn || params.query?.q) lookup(params.query.isbn || params.query.q);
  if (params.query?.scan && canScan) scan();
  else field.focus({ preventScroll: true });
  const off = store.subscribe(() => { if (cart.lines.length) computeCart(); }, "todos");
  return () => off();
}
