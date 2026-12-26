/* Fiche série façon BetaSeries (besoins D2, D3, D6, D7, C3) : note de référence, statut VO,
   démographie corrigeable, description dépliable, « Où l'acheter » (pastilles locales par boutique),
   « Sur d'autres sites » et concordance MangaCollec.
   Contrats : GET /api/series/{id}/reference (note MangaUpdates, repli AniList ; crédit affiché, jamais
   mélangée à la note personnelle), GET /api/series/{id}/concordance, GET /api/series/{id}/external-links,
   GET /api/volumes/{id}/shops (liens construits depuis l'ISBN : buy_url, sinon url),
   PUT /api/catalog/series/{id} {field:"demographic", value} (value "" = retour à la détection).
   Tout est chargé après le premier affichage (squelettes), aucun appel ne bloque la grille des tomes. */
import * as store from "../core/store.js";
import { get, send } from "../core/api.js";
import { href } from "../core/router.js";
import { Menu, Skeleton, Tag, guard, h, icon } from "../core/ui.js";
import { eur, num, plural } from "../core/format.js";

const enc = encodeURIComponent;
const isHttps = (url) => /^https:\/\/[^\s]+$/.test(url || "");

/** Démographies (mêmes codes que /api/stats et la fiche) ; null = détection automatique. */
export const DEMOGRAPHICS = [["shonen", "Shōnen"], ["seinen", "Seinen"], ["shojo", "Shōjo"], ["josei", "Josei"], ["kodomo", "Kodomo"], ["autre", "Autre"]];
export const demographicLabel = (code) => DEMOGRAPHICS.find(([c]) => c === code)?.[1] || "Inconnu";

// ------------------------------------------------------------------ cache court (une requête par fiche)
const cache = new Map();
/** GET mémorisé 60 s par adresse : l'en-tête et l'onglet Infos partagent la même réponse. */
export function cached(path) {
  const hit = cache.get(path);
  if (hit && Date.now() - hit.at < 60000) return hit.promise;
  const promise = get(path, { noQueue: true });
  cache.set(path, { at: Date.now(), promise });
  promise.catch(() => cache.delete(path));
  return promise;
}
const later = (fn) => requestAnimationFrame(() => setTimeout(fn, 0)); // après le premier affichage

const external = (url, ...children) => (isHttps(url)
  ? h("a", { class: "ext-link", href: url, target: "_blank", rel: "noopener noreferrer" }, ...children, icon("external", "ico-s")) : null);

/** Note sur 10 en français : 8,4 (une décimale). */
const score = (value) => Number(value).toLocaleString("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

// ------------------------------------------------------------------ en-tête : note, statut, démographie
/**
 * Ligne de référence de l'en-tête. `demographic` : code local (store / fiche) ; `onDemographic(code)`
 * après correction. Renvoie un élément avec `setDemographic(code, label)` (fiche chargée plus tard).
 */
export function ReferenceHead(seriesId, { demographic = null, demographicText = null, onDemographic } = {}) {
  const rating = h("div", { class: "ref-rating", "aria-live": "polite" }, h("span", { class: "skeleton skeleton--line ref-skel", "aria-hidden": "true" }));
  const vo = h("span", { class: "ref-vo" });
  let code = demographic || null;
  let label = demographicText || demographicLabel(code);
  const demoBtn = h("button", { type: "button", class: "demo-badge", "aria-haspopup": "menu", dataset: { demo: code || "inconnu" },
    on: { click: (event) => chooseDemographic(event.currentTarget) } });
  const drawDemo = () => {
    demoBtn.dataset.demo = code || "inconnu";
    demoBtn.title = "Corriger la démographie (public visé)";
    demoBtn.setAttribute("aria-label", `Démographie : ${label}. Corriger`);
    demoBtn.replaceChildren(h("span", { class: "demo-badge-label", text: code ? label : "Démographie ?" }), icon("edit", "ico-s"));
  };
  drawDemo();

  function chooseDemographic(anchor) {
    const pick = (value) => guard(demoBtn, async () => {
      await send(`/api/catalog/series/${enc(seriesId)}`, "PUT", { field: "demographic", value: value || "" }, { noQueue: true });
      code = value || null;
      label = value ? demographicLabel(value) : "détection automatique";
      drawDemo();
      onDemographic?.(code);
      store.revalidate?.();
    }, { success: value ? `Démographie : ${demographicLabel(value)}.` : "Démographie : retour à la détection automatique." });
    Menu(anchor, [
      ...DEMOGRAPHICS.map(([c, l]) => ({ label: l, icon: c === code ? "check" : undefined, onClick: () => pick(c) })),
      "sep",
      { label: "Détection automatique", hint: "Genres et sources", icon: "refresh", onClick: () => pick("") },
    ]);
  }

  function draw(ref) {
    if (!ref?.available || ref.rating === null || ref.rating === undefined) {
      const off = /aucune source/i.test(ref?.reason || "");
      rating.replaceChildren(h("span", { class: "ref-none" }, "Note de référence : ",
        off ? h("a", { href: href("/parametres", "connecteurs"), text: "activer MangaUpdates ou AniList" }) : (ref?.reason ? "introuvable" : "indisponible")));
      rating.title = ref?.reason || "";
    } else {
      rating.replaceChildren(
        h("span", { class: "ref-score", "aria-label": `Note de référence ${score(ref.rating)} sur ${ref.scale || 10}` },
          icon("star"), h("strong", { class: "num", text: score(ref.rating) }), h("span", { class: "ref-scale", text: `/${ref.scale || 10}` })),
        h("span", { class: "ref-meta" },
          ref.votes ? h("span", { class: "num", text: plural(ref.votes, "vote") }) : null,
          ref.votes ? " · " : null,
          isHttps(ref.url) ? external(ref.url, ref.credit || "Source") : h("span", { text: ref.credit || "" })));
    }
    vo.replaceChildren(ref?.status_label ? Tag(`VO : ${ref.status_label}`, { icon: "info", title: ref.status_detail || null }) : "");
  }

  const el = h("div", { class: "serie-ref", "aria-label": "Note de référence, statut et démographie" }, rating, vo, demoBtn);
  el.setDemographic = (value, text) => { code = value || null; label = text || demographicLabel(code); drawDemo(); };
  later(() => cached(`/api/series/${enc(seriesId)}/reference`).then((ref) => { if (el.isConnected) draw(ref); })
    .catch(() => { if (el.isConnected) draw(null); }));
  return el;
}

// ------------------------------------------------------------------ description courte dépliable
/** Description de la série (fiche), repliée à 4 lignes avec « Lire la suite ». */
export function Description({ text, source, lang } = {}) {
  if (!text) return null;
  const body = h("p", { class: "serie-desc-text", lang: lang || null, text });
  const long = text.length > 260;
  const box = h("div", { class: "serie-desc", dataset: { open: long ? "0" : "1" } }, body);
  if (long) {
    const toggle = h("button", { type: "button", class: "serie-desc-toggle", "aria-expanded": "false", text: "Lire la suite",
      on: { click: () => {
        const open = box.dataset.open !== "1";
        box.dataset.open = open ? "1" : "0";
        toggle.setAttribute("aria-expanded", String(open));
        toggle.textContent = open ? "Réduire" : "Lire la suite";
      } } });
    box.append(toggle);
  }
  if (source) box.append(h("p", { class: "muted xs serie-desc-src", text: `Source : ${source}` }));
  return box;
}

// ------------------------------------------------------------------ où l'acheter
/** Monogramme local d'une boutique (pas d'image de marque tierce) : « FN », « AM », « BD »… */
export function shopMonogram(name) {
  const words = String(name || "?").replace(/[^\p{L}\p{N} ]/gu, " ").split(/\s+/).filter(Boolean);
  const text = words.length > 1 ? words.slice(0, 2).map((w) => w[0]).join("") : (words[0] || "?").slice(0, 2);
  return h("span", { class: "shop-mono", "aria-hidden": "true", text: text.toUpperCase() });
}

/** Tome de référence pour « Où l'acheter » : premier manquant, sinon prochain à paraître, sinon dernier. */
export function buyTarget(series) {
  const main = series.main || series.editions?.[0];
  const volumes = main ? store.volumesOf(main.id) : [];
  const states = volumes.map((v) => [v, store.volumeState(v).state]);
  return (states.find(([, st]) => st === "manquant") || states.find(([, st]) => st === "non-paru" || st === "precommande")
    || states[states.length - 1] || [null])[0];
}

/** « Où l'acheter » : pastilles vers les boutiques configurées pour un tome (lien produit sinon recherche ISBN). */
export function WhereToBuy(volume, { title = "Où l'acheter" } = {}) {
  if (!volume) return null;
  const list = h("div", { class: "shop-strip", "aria-live": "polite" }, h("span", { class: "skeleton skeleton--line ref-skel", "aria-hidden": "true" }));
  const box = h("section", { class: "serie-buy", "aria-label": title },
    h("div", { class: "serie-buy-head" }, h("h2", { class: "serie-buy-title", text: title }),
      h("span", { class: "muted xs", text: `Tome ${volume.number}${volume.isbn ? ` · ISBN ${volume.isbn}` : ""}` })),
    list);
  later(() => cached(`/api/volumes/${enc(volume.id)}/shops`).then((info) => {
    if (!box.isConnected) return;
    const prices = new Map((info.prices || []).filter((p) => p.status === "ok" && p.price).map((p) => [p.shop, p.price]));
    const links = (info.links || []).filter((l) => l.id !== "mangacollec" && isHttps(l.buy_url || l.url) && !/google\.[a-z.]+\/search/.test(l.url || ""));
    if (!links.length) {
      list.replaceChildren(h("p", { class: "muted small" }, "Aucune boutique configurée : ", h("a", { href: href("/parametres", "prix"), text: "Paramètres › Prix et boutiques" }), "."));
      return;
    }
    list.replaceChildren(...links.map((l) => h("a", { class: "shop-pill", href: l.buy_url || l.url, target: "_blank", rel: "noopener noreferrer",
      title: l.buy_url ? `Fiche produit chez ${l.name}` : `Rechercher l'ISBN chez ${l.name}`, dataset: { shop: l.id, condition: l.condition || "neuf" } },
    shopMonogram(l.name),
    h("span", { class: "shop-pill-text" }, h("span", { class: "shop-pill-name", text: l.name }),
      h("small", { class: "shop-pill-meta", text: [l.condition === "occasion" ? "occasion" : "neuf", prices.has(l.id) ? eur(prices.get(l.id)) : null, l.buy_url ? null : "recherche"].filter(Boolean).join(" · ") })),
    icon("external", "ico-s"))));
  }).catch(() => { if (box.isConnected) list.replaceChildren(h("p", { class: "muted small", text: "Liens des boutiques indisponibles (hors ligne ?)." })); }));
  return box;
}

// ------------------------------------------------------------------ concordance MangaCollec
const WHERE = (f) => (f.entity === "volume" ? `${f.edition ? `${f.edition} · ` : ""}tome ${f.number ?? "?"}` : f.entity === "edition" ? (f.edition || "édition") : "série");
const shown = (value) => (value === null || value === undefined || value === "" ? "—" : String(value));

/** Badge court pour l'en-tête : « Identique à MangaCollec » / « N écarts avec MangaCollec » ; rien si indisponible. */
export function ConcordanceBadge(seriesId, { infosHref } = {}) {
  const slot = h("span", { class: "concord-slot" });
  later(() => cached(`/api/series/${enc(seriesId)}/concordance`).then((c) => {
    if (!slot.isConnected || !c?.available) return;
    const tag = c.identical ? Tag("Identique à MangaCollec", { icon: "check" }) : Tag(`${plural(c.differences, "écart")} avec MangaCollec`, { tone: "loan", icon: "alert" });
    slot.replaceChildren(infosHref ? h("a", { class: "concord-link", href: infosHref }, tag) : tag);
  }).catch(() => {}));
  return slot;
}

/** Détail de la concordance (onglet Infos) : identique, liste des écarts local / MangaCollec, ou raison. */
export function Concordance(seriesId) {
  const box = h("section", { class: "card stack-s concord", "aria-live": "polite" }, h("h2", { class: "h3", text: "Comparaison avec MangaCollec" }), Skeleton({ kind: "lines", count: 2 }));
  later(() => cached(`/api/series/${enc(seriesId)}/concordance`).then((c) => {
    if (!box.isConnected) return;
    const headTitle = box.firstChild;
    if (!c?.available) {
      box.replaceChildren(headTitle, h("p", { class: "muted small", text: c?.reason || "Comparaison indisponible." }));
      return;
    }
    if (c.identical) {
      box.replaceChildren(headTitle, h("p", { class: "concord-ok" }, Tag("Identique à MangaCollec", { icon: "check" }),
        h("span", { class: "muted small", text: ` ${plural((c.fields || []).length, "champ comparé", "champs comparés")} (titre, éditeur, tomes, dates, ISBN).` })));
      return;
    }
    const diffs = (c.fields || []).filter((f) => !f.same);
    box.replaceChildren(headTitle,
      h("p", {}, Tag(`${plural(c.differences ?? diffs.length, "écart")} avec MangaCollec`, { tone: "loan", icon: "alert" })),
      h("div", { class: "table-wrap" }, h("table", { class: "table concord-table" },
        h("thead", {}, h("tr", {}, h("th", { scope: "col", text: "Champ" }), h("th", { scope: "col", text: "Où" }),
          h("th", { scope: "col", text: "Ici (MangaTrack)" }), h("th", { scope: "col", text: "MangaCollec" }))),
        h("tbody", {}, diffs.slice(0, 60).map((f) => h("tr", {},
          h("td", { text: f.label || f.field }), h("td", { class: "muted", text: WHERE(f) }),
          h("td", { text: shown(f.local) }), h("td", { text: f.remote === null && (f.field === "edition" || f.field === "volume") ? "absent (ajout local)" : shown(f.remote) })))))),
      diffs.length > 60 ? h("p", { class: "muted xs", text: `… et ${num(diffs.length - 60)} autres écarts.` }) : "",
      h("p", { class: "muted xs", text: "Ici = valeur affichée (vos corrections comprises) ; MangaCollec = dernière synchronisation, sans appel réseau." }));
  }).catch((error) => { if (box.isConnected) box.replaceChildren(box.firstChild, h("p", { class: "muted small", text: `Comparaison indisponible : ${error.message}` })); }));
  return box;
}

// ------------------------------------------------------------------ sur d'autres sites
/** « Sur d'autres sites » : fiches ou recherches (aucune page tierce n'est lue par MangaTrack). */
export function OtherSites(seriesId) {
  const list = h("ul", { class: "site-list" }, h("li", {}, Skeleton({ kind: "lines", count: 2 })));
  const box = h("section", { class: "card stack-s other-sites" }, h("h2", { class: "h3", text: "Sur d'autres sites" }), list);
  later(() => cached(`/api/series/${enc(seriesId)}/external-links`).then((data) => {
    if (!box.isConnected) return;
    const links = (data.links || []).filter((l) => isHttps(l.url));
    list.replaceChildren(...links.map((l) => h("li", { class: "site-row", dataset: { site: l.id } },
      shopMonogram(l.name),
      h("div", { class: "site-main" },
        h("a", { href: l.url, target: "_blank", rel: "noopener noreferrer" }, l.name, icon("external", "ico-s")),
        h("small", { class: "muted", text: l.kind === "fiche" ? "fiche de la série" : "recherche" }),
        l.note ? h("small", { class: "muted site-note", text: l.note }) : null))));
    if (!links.length) list.replaceChildren(h("li", { class: "muted small", text: "Aucun lien." }));
  }).catch((error) => { if (box.isConnected) list.replaceChildren(h("li", { class: "muted small", text: `Liens indisponibles : ${error.message}` })); }));
  return box;
}

/** Bloc « sources » de l'onglet Infos : concordance puis autres sites. */
export function SourcesBlock(seriesId) {
  return h("div", { class: "serie-sources" }, Concordance(seriesId), OtherSites(seriesId));
}

