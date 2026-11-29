/* Recherche unifiée : UNE implémentation pour toutes les vues (REFONTE-PLAN §7).
   Syntaxe :
     mots libres (tous requis, sans accents ni casse)   one piece
     "expression exacte"                                 "l'attaque des titans"
     exclusion                                           -abandon
     champ:valeur  champ>nombre  champ<nombre            editeur:kana  note>7  tome<5
   Champs : editeur (ed), auteur (a), genre (g), type (t), statut (s), suivi, serie, edition,
     etat, lu, lecture, pret, coffret, note, prix, tome, annee (an), isbn, categorie (cat).
   Un ISBN seul (10 ou 13 chiffres, tirets admis) est reconnu automatiquement. */

import * as store from "./store.js";

export const FIELDS = {
  editeur: "publisher", ed: "publisher", auteur: "authors", a: "authors", genre: "kinds", g: "kinds",
  type: "type", t: "type", statut: "status", s: "status", suivi: "following", serie: "series", edition: "edition",
  etat: "state", lu: "read", lecture: "reading", pret: "loaned", prete: "loaned", coffret: "box",
  note: "rating", prix: "price", tome: "number", annee: "year", an: "year", isbn: "isbn",
  categorie: "category", cat: "category",
};

/** Aide affichable (syntaxe → explication). */
export const HELP = [
  ["one piece", "tous les mots, dans n'importe quel ordre"],
  ['"expression exacte"', "mots consécutifs"],
  ["-mot", "exclut un mot"],
  ["isbn:978… ou l'ISBN seul", "trouve le tome"],
  ["editeur:kana · auteur:oda · genre:seinen", "par éditeur, auteur, genre"],
  ["lu:oui · lu:non · pret:oui", "lecture et prêts"],
  ["edition:collector · coffret:oui", "éditions et coffrets"],
  ["note>7 · prix<8 · tome<5 · annee:2025", "comparaisons"],
];

const READING = { lu: "lue oui", en_cours: "en cours non", non_commence: "pas commencee non" };
const VOLUME_STATE = { possede: "possede", manquant: "manquant", a_paraitre: "a paraitre non paru", date_inconnue: "date inconnue non paru", non_suivi: "non suivi" };

/** Minuscules sans accents ni espaces superflus. */
export function normalize(value) {
  return String(value ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();
}

/** ISBN normalisé si `value` en est un (10 ou 13 caractères), sinon null. */
export function asIsbn(value) {
  const raw = String(value ?? "").trim();
  if (!/^[0-9Xx][0-9Xx\s-]{8,20}$/.test(raw)) return null;
  const digits = raw.replace(/[\s-]/g, "").toUpperCase();
  return /^(\d{9}[\dX]|\d{13})$/.test(digits) ? digits : null;
}

/**
 * Analyse une requête. Renvoie { tokens, isbn, empty } où chaque jeton vaut
 * { neg, field|null, op: ":"|"<"|">", value }.
 */
export function parse(query) {
  const text = String(query ?? "").trim();
  const isbn = asIsbn(text);
  if (isbn) return { tokens: [{ neg: false, field: "isbn", op: ":", value: isbn.toLowerCase() }], isbn, empty: false };
  const raw = text.match(/-?[\p{L}]+[:<>]"[^"]*"|-?"[^"]*"|\S+/gu) || [];
  const tokens = raw.map((token) => {
    let neg = false;
    if (token.startsWith("-") && token.length > 1) { neg = true; token = token.slice(1); }
    const m = token.match(/^([\p{L}]+)([:<>])(.*)$/u);
    if (m && FIELDS[normalize(m[1])]) {
      const field = FIELDS[normalize(m[1])];
      let value = normalize(m[3].replace(/"/g, ""));
      if (field === "isbn") value = value.replace(/[\s-]/g, "");
      return { neg, field, op: m[2], value };
    }
    if (FIELDS[normalize(token)] === "box") return { neg, field: "box", op: ":", value: "oui" }; // « coffret » seul
    return { neg, field: null, op: ":", value: normalize(token.replace(/"/g, "")) };
  }).filter((t) => t.value !== "");
  return { tokens, isbn: null, empty: tokens.length === 0 };
}

// ------------------------------------------------------------------ index (mis en cache, invalidé à chaque changement du store)
let cache = new WeakMap();
store.subscribe(() => { cache = new WeakMap(); });
store.subscribe(() => { cache = new WeakMap(); }, "todos");

const yesNo = (flag, extra = "") => (flag ? `oui ${extra}` : "non");

function volumeIndex(v) {
  const e = store.edition(v.edition_id) || { authors: [], kinds: [] };
  const st = store.volumeState(v);
  return {
    series: v.series, edition: v.edition, publisher: v.publisher, authors: e.authors || [], kinds: e.kinds || [], type: v.type,
    status: e.status_label, following: e.following, year: (v.release_date || "").slice(0, 4),
    isbn: String(v.isbn || "").replace(/[\s-]/g, "").toLowerCase(), price: v.price_new, number: v.number,
    state: `${VOLUME_STATE[v.state] || v.state} ${store.STATE_LABELS[st.state] || ""}`,
    read: yesNo(v.read, "lu"), reading: v.read ? "lu" : "non lu", loaned: yesNo(v.loaned_to, v.loaned_to || ""),
    box: yesNo(v.box || v.box_id), rating: e.rating,
    text: normalize([v.series, v.edition, v.publisher, v.type, `t${v.number}`, `tome ${v.number}`, v.title, v.isbn, ...(e.authors || []), ...(e.kinds || [])].join(" ")),
  };
}

function editionIndex(e) {
  const vols = store.volumesOf(e.id);
  const loans = vols.filter((v) => v.loaned_to).map((v) => v.loaned_to);
  return {
    series: e.series, edition: e.edition, publisher: e.publisher, authors: e.authors || [], kinds: e.kinds || [], type: e.type,
    status: e.status_label, following: e.following, price: e.unit_price, number: e.owned, rating: e.rating,
    state: e.complete ? "complete" : e.missing ? "a completer incomplete" : "a jour",
    read: READING[e.reading_state] || "pas commencee non", reading: READING[e.reading_state] || "pas commencee",
    loaned: yesNo(loans.length, loans.join(" ")), box: yesNo(e.boxes?.length || e.has_box),
    isbn: vols.map((v) => String(v.isbn || "").replace(/[\s-]/g, "").toLowerCase()).join(" "),
    year: (e.first_acquired || "").slice(0, 4),
    text: normalize([e.series, e.edition, e.publisher, e.type, e.status_label, ...(e.authors || []), ...(e.kinds || []), ...(e.alt_titles || [])].join(" ")),
  };
}

function seriesIndex(s) {
  const parts = s.editions.map((e) => indexOf(e, "edition"));
  const join = (k) => parts.map((p) => (Array.isArray(p[k]) ? p[k].join(" | ") : p[k] ?? "")).join(" | ");
  return {
    series: s.title, edition: join("edition"), publisher: s.publishers, authors: s.authors, kinds: s.kinds, type: s.type,
    status: s.statusLabel, following: s.following ? "suivie" : "non suivie", price: s.main?.unit_price, number: s.owned,
    rating: s.rating, state: join("state"), read: join("read"), reading: join("reading"), loaned: join("loaned"),
    box: join("box"), isbn: join("isbn"), year: join("year"),
    text: normalize([s.title, ...parts.map((p) => p.text)].join(" ")),
  };
}

function suggestionIndex(x) {
  return {
    series: x.series, publisher: x.publisher, authors: x.authors || [], kinds: x.kinds || [], type: x.type,
    status: x.status_label, category: x.category, price: x.cost, number: x.total,
    text: normalize([x.series, x.edition, x.publisher, x.type, ...(x.authors || []), ...(x.kinds || []), ...(x.reasons || [])].join(" ")),
  };
}

function todoIndex(t) {
  const v = t.ref_id ? store.volume(t.ref_id) : null;
  return {
    series: v?.series, publisher: v?.publisher, price: t.price, status: t.status, isbn: v?.isbn,
    text: normalize([t.label, t.shop, t.note, t.status, v?.series, v?.isbn].join(" ")),
  };
}

const BUILDERS = { volume: volumeIndex, edition: editionIndex, series: seriesIndex, suggestion: suggestionIndex, todo: todoIndex };

/** Index de recherche d'un élément (kind : volume | edition | series | suggestion | todo). */
export function indexOf(item, kind) {
  let idx = cache.get(item);
  if (!idx) { idx = BUILDERS[kind](item); cache.set(item, idx); }
  return idx;
}

function tokenMatches(index, t) {
  if (!t.field) return index.text.includes(t.value);
  const v = index[t.field];
  if (v === undefined || v === null || v === "") return false;
  if (t.op === ":") {
    const hay = normalize(Array.isArray(v) ? v.join(" | ") : v);
    return t.field === "isbn" ? hay.split(/\s+/).some((x) => x && x.includes(t.value)) : hay.includes(t.value);
  }
  const a = Number(v), b = Number(t.value.replace(",", "."));
  return !Number.isNaN(a) && !Number.isNaN(b) && (t.op === "<" ? a < b : a > b);
}

/** Vrai si l'élément correspond à la requête (chaîne ou résultat de parse()). */
export function matches(item, query, kind) {
  const parsed = typeof query === "string" ? parse(query) : query;
  if (!parsed || parsed.empty) return true;
  const index = indexOf(item, kind);
  return parsed.tokens.every((t) => (t.neg ? !tokenMatches(index, t) : tokenMatches(index, t)));
}

/** Filtre une liste. */
export function filter(items, query, kind) {
  const parsed = typeof query === "string" ? parse(query) : query;
  if (!parsed || parsed.empty) return items;
  return items.filter((item) => matches(item, parsed, kind));
}

/**
 * Recherche globale (en-tête) : { isbn, volume (tome trouvé par ISBN), series[], volumes[] }.
 * Séries classées : titre qui commence par la requête > mot du titre > ailleurs.
 */
export function globalSearch(query, { limit = 8 } = {}) {
  const parsed = parse(query);
  const out = { query, parsed, isbn: parsed.isbn, volume: null, series: [], volumes: [] };
  if (parsed.empty) return out;
  if (parsed.isbn) {
    out.volume = store.byIsbn(parsed.isbn);
    if (out.volume) out.volumes = [out.volume];
    return out;
  }
  const plain = parsed.tokens.every((t) => !t.field && !t.neg) ? normalize(query.replace(/"/g, "")) : null;
  const scored = [];
  for (const s of store.seriesList()) {
    if (!matches(s, parsed, "series")) continue;
    const title = normalize(s.title);
    const score = plain ? (title.startsWith(plain) ? 0 : title.split(/\s+/).some((w) => w.startsWith(plain)) ? 1 : title.includes(plain) ? 2 : 3) : 1;
    scored.push([score, s]);
  }
  scored.sort((a, b) => a[0] - b[0] || a[1].title.localeCompare(b[1].title, "fr"));
  out.series = scored.slice(0, limit).map(([, s]) => s);
  // Tomes : seulement si la requête vise un tome (champ isbn/tome ou « t12 »).
  const wantsVolume = parsed.tokens.some((t) => t.field === "isbn" || t.field === "number" || /^t\d+$/.test(t.value));
  if (wantsVolume) out.volumes = filter(store.volumes(), parsed, "volume").slice(0, limit);
  return out;
}
