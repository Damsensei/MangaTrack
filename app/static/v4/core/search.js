/* Recherche unifiée : UNE implémentation pour toutes les vues (REFONTE-PLAN §7).
   Syntaxe :
     mots libres (tous requis, sans accents ni casse)   one piece
     "expression exacte"                                 "l'attaque des titans"
     exclusion                                           -abandon
     champ:valeur  champ>nombre  champ<nombre            editeur:kana  note>7  tome<5
   Champs : editeur (ed), auteur (a), genre (g), type (t), statut (s), suivi, serie, edition,
     etat, lu, lecture, pret, coffret, note, prix, tome, annee (an), isbn, categorie (cat).
   Un ISBN seul (10 ou 13 chiffres, tirets admis) est reconnu automatiquement.
   Numéro de tome en langage courant : « boruto tome 4 », « t4 », « t. 4 », « vol. 4 », « volume 4 »,
   « n°4 », « #4 » ou un nombre en fin de saisie (« boruto 4 »). Il n'est décodé que si la saisie
   entière n'est pas déjà un titre connu (« Kaiju n°8 », « Mob Psycho 100 » restent des titres) ;
   le nombre seul exige en plus que le reste désigne une série. parse(q).volume = numéro décodé,
   parse(q).title = reste de la saisie (à envoyer aux recherches en ligne).
   Valeurs communes à toutes les vues (séries, éditions, tomes) : etat:manquant|possede|lu|commande|
   precommande|non paru|complete, lu:oui|non|lue, lecture:en_cours, suivi:oui|non, coffret:oui|non.
   Un champ inconnu (« foo:bar ») reste cherché comme texte (ex. « Re:Zero ») et est signalé
   (parse(q).unknown, unknownFieldsMessage). */

import * as store from "./store.js";
import { get } from "./api.js";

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
  ["boruto tome 4 · naruto t12 · vol. 3", "un tome précis d'une série"],
];

const READING = { lu: "lue oui", en_cours: "en cours non", non_commence: "pas commencee non" };
const VOLUME_STATE = { possede: "possede", manquant: "manquant", a_paraitre: "a paraitre non paru", date_inconnue: "date inconnue non paru", non_suivi: "non suivi" };

/** Minuscules sans accents ni espaces superflus ; « _ » vaut une espace (lecture:en_cours). */
export function normalize(value) {
  return String(value ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/_/g, " ").toLowerCase().trim();
}

/** Noms de champs proposés à l'utilisateur (sans les alias courts). */
export const FIELD_NAMES = ["editeur", "auteur", "genre", "type", "statut", "suivi", "serie", "edition", "etat", "lu", "lecture", "pret", "coffret", "note", "prix", "tome", "annee", "isbn", "categorie"];

/** « Champ inconnu : foo. Champs : … » (null si tous les champs sont connus). */
export function unknownFieldsMessage(query) {
  const parsed = typeof query === "string" ? parse(query) : query;
  if (!parsed?.unknown?.length) return null;
  return `Champ inconnu : ${parsed.unknown.join(", ")} (cherché comme texte). Champs : ${FIELD_NAMES.join(", ")}.`;
}

/** ISBN normalisé si `value` en est un (10 ou 13 caractères), sinon null. */
export function asIsbn(value) {
  const raw = String(value ?? "").trim();
  if (!/^[0-9Xx][0-9Xx\s-]{8,20}$/.test(raw)) return null;
  const digits = raw.replace(/[\s-]/g, "").toUpperCase();
  return /^(\d{9}[\dX]|\d{13})$/.test(digits) ? digits : null;
}

// ------------------------------------------------------------------ numéro de tome en langage courant
const VOLUME_WORDS = new Set(["t", "t.", "tome", "tomes", "vol", "vol.", "volume", "volumes", "n°", "no", "no.", "numero", "num", "num.", "#"]);
const VOLUME_JOINED = /^(?:t|tome|vol|volume|n°|no|#)\.?(\d{1,4})$/; // t4, t.4, tome4, vol.4, n°4, #4
const NUMBER = /^\d{1,4}$/;
const isFree = (token) => !/^-|"|[:<>]/.test(token);

/** Titres normalisés des séries connues (vide si les données ne sont pas encore chargées). */
function knownTitles() {
  try { return store.seriesList().map((s) => indexOf(s, "series").title); } catch { return []; }
}

/**
 * Repère un numéro de tome dans les jetons bruts (le dernier trouvé) : { number, start, count } ou null.
 * Rien n'est décodé si la saisie entière figure déjà dans un titre connu.
 */
function findVolume(raw) {
  const free = raw.map((t) => normalize(t));
  if (raw.filter(isFree).length < 2) return null; // il faut un titre en plus du numéro (« t4 » seul reste tel quel)
  const plain = free.join(" ");
  const titles = knownTitles();
  if (titles.some((title) => title.includes(plain))) return null;
  for (let i = raw.length - 1; i >= 0; i -= 1) {
    if (!isFree(raw[i])) continue;
    if (i + 1 < raw.length && VOLUME_WORDS.has(free[i]) && NUMBER.test(free[i + 1])) return { number: Number(free[i + 1]), start: i, count: 2 };
    const joined = free[i].match(VOLUME_JOINED);
    if (joined) return { number: Number(joined[1]), start: i, count: 1 };
  }
  // Nombre seul en fin de saisie : seulement si le reste désigne une série connue.
  const last = raw.length - 1;
  if (last >= 1 && isFree(raw[last]) && NUMBER.test(free[last]) && !VOLUME_WORDS.has(free[last - 1])) {
    const rest = free.slice(0, last).join(" ");
    if (rest && titles.some((title) => title.includes(rest))) return { number: Number(free[last]), start: last, count: 1 };
  }
  return null;
}

/**
 * Analyse une requête. Renvoie { tokens, isbn, empty, unknown, volume, title } où chaque jeton vaut
 * { neg, field|null, op: ":"|"<"|">"|"=", value }. volume : numéro de tome décodé (ou null) ;
 * title : saisie sans ce numéro.
 */
export function parse(query) {
  const text = String(query ?? "").trim();
  const isbn = asIsbn(text);
  if (isbn) return { tokens: [{ neg: false, field: "isbn", op: ":", value: isbn.toLowerCase() }], isbn, empty: false, unknown: [], volume: null, title: "" };
  let raw = text.match(/-?[\p{L}]+[:<>]"[^"]*"|-?"[^"]*"|\S+/gu) || [];
  const found = findVolume(raw);
  if (found) raw = [...raw.slice(0, found.start), ...raw.slice(found.start + found.count)];
  const unknown = [];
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
    if (m && m[2] === ":" && m[3] && !/^\/\//.test(m[3])) unknown.push(normalize(m[1]));
    return { neg, field: null, op: ":", value: normalize(token.replace(/"/g, "")) };
  }).filter((t) => t.value !== "");
  // Tome décodé : filtre exact sur le numéro des tomes ; sans effet sur les séries et éditions.
  if (found) tokens.push({ neg: false, field: "volume", op: "=", value: String(found.number) });
  return { tokens, isbn: null, empty: tokens.length === 0, unknown: [...new Set(unknown)],
    volume: found ? found.number : null, title: raw.join(" ").replace(/"/g, "").trim() };
}

// ------------------------------------------------------------------ index (mis en cache, invalidé à chaque changement du store)
let cache = new WeakMap();
store.subscribe(() => { cache = new WeakMap(); scheduleBoxes(); });
store.subscribe(() => { cache = new WeakMap(); }, "todos");

// Coffrets possédés (absents de /api/data) : GET /api/boxes, rechargé après un changement de données.
// edition_id → numéros contenus ; alimente coffret:oui|non pour toutes les vues.
let boxes = new Map();
let boxTimer = null;
function scheduleBoxes(delay = 1500) {
  clearTimeout(boxTimer);
  boxTimer = setTimeout(async () => {
    try {
      const list = await get("/api/boxes", { noQueue: true });
      const next = new Map();
      for (const b of list || []) {
        if (!b.owned || !b.edition_id) continue;
        const set = next.get(b.edition_id) || new Set();
        for (const n of b.numbers || []) set.add(String(n));
        next.set(b.edition_id, set);
      }
      boxes = next;
      cache = new WeakMap();
    } catch { /* hors ligne : coffret:oui ne trouve que ce qui est déjà connu */ }
  }, delay);
}
scheduleBoxes(0);

const yesNo = (flag, extra = "") => (flag ? `oui ${extra}` : "non");
const stateWords = (v) => `${VOLUME_STATE[v.state] || v.state} ${store.STATE_LABELS[store.volumeState(v).state] || ""}`;
// Champs à valeurs « mots » : comparés au début d'un mot (etat:commande ≠ précommandé ; lu:non ≠ « non commencé »).
const WORD_FIELDS = new Set(["state", "read", "reading", "following", "box", "loaned"]);

function volumeIndex(v) {
  const e = store.edition(v.edition_id) || { authors: [], kinds: [] };
  const st = store.volumeState(v);
  return {
    series: v.series, edition: v.edition, publisher: v.publisher, authors: e.authors || [], kinds: e.kinds || [], type: v.type,
    status: e.status_label, following: e.following, year: (v.release_date || "").slice(0, 4),
    isbn: String(v.isbn || "").replace(/[\s-]/g, "").toLowerCase(), price: v.price_new, number: v.number, volume: v.number,
    state: stateWords(v),
    // lu:non ne concerne que les tomes possédés (un tome manquant n'est ni lu ni « à lire »)
    read: v.read ? "oui lu lue" : st.owned ? "non" : "", reading: v.read ? "lu lue" : st.owned ? "non lu" : "",
    following: e.following === "suivie" ? "oui suivie" : `non ${e.following || ""}`,
    loaned: yesNo(v.loaned_to, v.loaned_to || ""),
    box: yesNo(v.box || v.box_id || boxes.get(v.edition_id)?.has(String(v.number))), rating: e.rating,
    text: normalize([v.series, v.edition, v.publisher, v.type, `t${v.number}`, `tome ${v.number}`, v.title, v.isbn, ...(e.authors || []), ...(e.kinds || [])].join(" ")),
  };
}

function editionIndex(e) {
  const vols = store.volumesOf(e.id);
  const loans = vols.filter((v) => v.loaned_to).map((v) => v.loaned_to);
  return {
    series: e.series, edition: e.edition, publisher: e.publisher, authors: e.authors || [], kinds: e.kinds || [], type: e.type,
    status: e.status_label, following: e.following === "suivie" ? "oui suivie" : `non ${e.following || ""}`,
    price: e.unit_price, number: e.owned, rating: e.rating,
    // état de l'édition + états de ses tomes : etat:manquant trouve aussi les séries/éditions incomplètes
    state: [e.complete ? "complete" : e.missing ? "a completer incomplete" : "a jour", ...new Set(vols.map(stateWords))].join(" "),
    read: READING[e.reading_state] || "pas commencee non", reading: READING[e.reading_state] || "pas commencee",
    loaned: yesNo(loans.length, loans.join(" ")), box: yesNo(e.boxes?.length || e.has_box || boxes.has(e.id)),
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
    status: s.statusLabel, following: s.following ? "oui suivie" : "non non suivie", price: s.main?.unit_price, number: s.owned,
    rating: s.rating, state: join("state"), read: join("read"), reading: join("reading"), loaned: join("loaned"),
    box: join("box"), isbn: join("isbn"), year: join("year"),
    title: normalize(s.title), // classement de la recherche globale (évite de renormaliser à chaque frappe)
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
  if (t.field === "volume") return index.volume === undefined || Number(index.volume) === Number(t.value);
  const v = index[t.field];
  if (v === undefined || v === null || v === "") return false;
  if (t.op === ":") {
    const hay = normalize(Array.isArray(v) ? v.join(" | ") : v);
    if (t.field === "isbn") return hay.split(/\s+/).some((x) => x && x.includes(t.value));
    if (WORD_FIELDS.has(t.field) && !t.value.includes(" ")) return hay.split(/[\s|]+/).some((w) => w.startsWith(t.value));
    return hay.includes(t.value);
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

const collator = new Intl.Collator("fr"); // bien plus rapide que localeCompare() appelé à chaque comparaison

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
  const free = parsed.tokens.filter((t) => t.field !== "volume");
  const plain = free.length && free.every((t) => !t.field && !t.neg) ? normalize(parsed.title) : null;
  const scored = [];
  for (const s of store.seriesList()) {
    if (!matches(s, parsed, "series")) continue;
    const title = indexOf(s, "series").title;
    const score = plain ? (title.startsWith(plain) ? 0 : title.includes(` ${plain}`) ? 1 : title.includes(plain) ? 2 : 3) : 1;
    scored.push([score, s]);
  }
  scored.sort((a, b) => a[0] - b[0] || collator.compare(a[1].title, b[1].title));
  out.series = scored.slice(0, limit).map(([, s]) => s);
  // Tomes : seulement si la requête vise un tome (champ isbn/tome ou « t12 »).
  const wantsVolume = parsed.tokens.some((t) => t.field === "isbn" || t.field === "number" || t.field === "volume" || /^t\d+$/.test(t.value));
  if (wantsVolume) {
    // Tomes rangés dans l'ordre des séries trouvées (« naruto 4 » : Naruto avant Boruto).
    const rank = new Map(scored.map(([, s], i) => [s.title, i]));
    out.volumes = filter(store.volumes(), parsed, "volume")
      .sort((a, b) => (rank.get(a.series) ?? Infinity) - (rank.get(b.series) ?? Infinity)).slice(0, limit);
  }
  return out;
}
