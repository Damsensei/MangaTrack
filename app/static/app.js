/* MangaTrack — interface (vanilla JS, sans build). */
"use strict";

const S = {
  data: null, todos: [], status: null, view: "accueil", tokens: [],
  sort: {}, limits: {}, tables: {}, selected: new Set(),
  collMode: "grille", collFilter: "suivie", collState: "tous", buyTab: "manquants", hub: false,
  evo: { grain: "mois", metric: "tomes", hideBulk: false }, journalDays: 15, onlyNew: false,
  shopSearch: { input: "", volume_id: null, data: null, loading: false, pending: false },
  facets: {}, filtersOpen: false,
  missMode: "groupe", missSort: "peu", home: { rep: "publisher", rank: "top" }, ideaTab: "communaute", suggCats: new Set(["auteur", "univers"]),
  withUpcoming: false, hideAdult: true, polling: null,
};
const $ = (sel, root = document) => root.querySelector(sel);
const esc = Charts.esc;
const fmtN = (v) => (v ?? 0).toLocaleString("fr-FR");
const eur = (v) => (v == null || v === "" ? "—" : Number(v).toLocaleString("fr-FR", { style: "currency", currency: "EUR" }));
const dfr = (iso) => (iso ? new Date(iso.slice(0, 10) + "T00:00:00").toLocaleDateString("fr-FR") : "—");
const monthFr = (ym) => new Date(ym + "-01T00:00:00").toLocaleDateString("fr-FR", { month: "short", year: "2-digit" });
const norm = (s) => String(s ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();
const STATE_LABEL = { possede: "Possédé", manquant: "Manquant", a_paraitre: "À paraître", date_inconnue: "Date inconnue", non_suivi: "Non suivi" };
const TODO_LABEL = { a_acheter: "À acheter", commande: "Commandé", achete: "Acheté", abandonne: "Abandonné" };
const CAT_LABEL = { auteur: "Mêmes auteurs", univers: "Même univers", liee: "Éditions liées", edition: "Autres éditions" };

// ---------------------------------------------------------------- API
async function api(path, options = {}) {
  const init = { ...options, headers: { "X-Requested-With": "fetch", ...(options.headers || {}) } };
  // Objets simples en JSON ; fichiers binaires (ArrayBuffer, Blob) envoyés tels quels.
  const binary = init.body instanceof ArrayBuffer || init.body instanceof Blob;
  if (init.body !== undefined && typeof init.body !== "string" && !binary) {
    init.body = JSON.stringify(init.body);
    init.headers["Content-Type"] = "application/json";
  }
  const response = await fetch(path, init);
  if (response.status === 401) { location.href = "/login"; throw new Error("Session expirée"); }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const detail = typeof body.detail === "string" ? body.detail : body.detail?.[0]?.msg;
    throw new Error(detail || `Erreur ${response.status}`);
  }
  return response;
}
const getJSON = (path) => api(path).then((r) => r.json());
const send = (path, method, body) => api(path, { method, body }).then((r) => r.json());

function toast(message) {
  const el = $("#toast");
  el.textContent = message;
  el.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.remove("show"), 3200);
}
async function guarded(button, action) {
  if (button) button.disabled = true;
  try { await action(); } catch (error) { toast(error.message); } finally { if (button) button.disabled = false; }
}

// ---------------------------------------------------------------- recherche
const FIELDS = {
  editeur: "publisher", ed: "publisher", auteur: "authors", a: "authors", genre: "kinds", g: "kinds",
  type: "type", t: "type", statut: "status", s: "status", suivi: "following", annee: "year", an: "year",
  isbn: "isbn", prix: "price", tome: "number", serie: "series", categorie: "category", cat: "category", etat: "state",
  lu: "reading", lecture: "reading", note: "rating", prete: "loaned", pret: "loaned",
};
const READING_LABEL = { lu: "Lue", en_cours: "En cours de lecture", non_commence: "Pas commencée" };
function parseQuery(query) {
  const raw = query.match(/-?[\p{L}]+[:<>]"[^"]*"|-?"[^"]*"|\S+/gu) || [];
  return raw.map((token) => {
    let neg = false;
    if (token.startsWith("-") && token.length > 1) { neg = true; token = token.slice(1); }
    const m = token.match(/^([\p{L}]+)([:<>])(.*)$/u);
    if (m && FIELDS[norm(m[1])]) return { neg, field: FIELDS[norm(m[1])], op: m[2], value: norm(m[3].replace(/"/g, "")) };
    return { neg, field: null, op: ":", value: norm(token.replace(/"/g, "")) };
  }).filter((t) => t.value !== "");
}
function matches(index, tokens) {
  return tokens.every((t) => {
    let ok;
    if (!t.field) ok = index.text.includes(t.value);
    else {
      const v = index[t.field];
      if (v === undefined || v === null) ok = false;
      else if (t.op === ":") ok = norm(Array.isArray(v) ? v.join(" | ") : v).includes(t.value);
      else {
        const a = Number(v), b = Number(t.value.replace(",", "."));
        ok = !Number.isNaN(a) && !Number.isNaN(b) && (t.op === "<" ? a < b : a > b);
      }
    }
    return t.neg ? !ok : ok;
  });
}
const filtered = (items) => (S.tokens.length ? items.filter((i) => matches(i._s, S.tokens)) : items);

// ---------------------------------------------------------------- briques d'interface communes
// Chaque page : en-tête (titre, résumé, actions) · recherche + filtres · contenu.
// Dans le hub « Achats », le titre est porté par les onglets : seul le résumé reste.
function pageHead(title, subtitle = "", actions = "") {
  const heading = S.hub ? "" : `<h1>${title}</h1>`;
  return `<header class="page-head${S.hub ? " compact" : ""}"><div>${heading}${subtitle ? `<p class="muted">${subtitle}</p>` : ""}</div>
    ${actions ? `<div class="page-actions">${actions}</div>` : ""}</header>`;
}
// Exports rangés dans un menu « ⋯ » : présents, mais pas au premier plan.
const exportButtons = (id) => `<details class="menu"><summary class="btn small ghost" aria-label="Exporter">⤓ Exporter</summary>
  <div class="menu-list"><button class="btn ghost small" data-export="${id}">Fichier Excel</button><button class="btn ghost small" data-mail="${id}">Envoyer par e-mail</button></div></details>`;
const segmented = (name, options, current) => `<div class="segmented" role="group">${options.map(([k, l]) =>
  `<button type="button" data-${name}="${k}" aria-pressed="${current === k}">${l}</button>`).join("")}</div>`;

// Filtres « listes » : mêmes critères que la syntaxe editeur:/genre:/… sans rien taper.
const FACETS = [
  { key: "publisher", label: "Éditeur", get: (x) => x._s.publisher },
  { key: "kinds", label: "Genre", get: (x) => x._s.kinds },
  { key: "type", label: "Type", get: (x) => x._s.type },
  { key: "status", label: "Parution", get: (x) => x._s.status },
  { key: "authors", label: "Auteur", get: (x) => x._s.authors },
  { key: "reading", label: "Lecture", get: (x) => x._s.reading },
];
const facetHas = (f, x, value) => { const v = f.get(x); return Array.isArray(v) ? v.includes(value) : v === value; };
const facetMatch = (x, except) => Object.entries(S.facets).every(([k, v]) => k === except || facetHas(FACETS.find((f) => f.key === k), x, v));

/* items : éléments déjà filtrés par la recherche (pas par les listes) ; les compteurs de
   chaque liste tiennent compte des autres listes actives. extra : contrôles propres à la page. */
function facetPanel(items, extra = "") {
  const selects = FACETS.map((f) => {
    const counts = new Map();
    items.filter((x) => facetMatch(x, f.key)).forEach((x) => {
      const v = f.get(x);
      (Array.isArray(v) ? v : [v]).forEach((y) => { if (y && !["?", "—", "Éditeur inconnu"].includes(y)) counts.set(y, (counts.get(y) || 0) + 1); });
    });
    const options = [...counts.entries()].sort((a, b) => a[0].localeCompare(b[0], "fr"));
    if (!options.length && !S.facets[f.key]) return "";
    return `<label class="facet"><span>${f.label}</span><select data-facet="${f.key}"><option value="">Tous</option>${options.map(([v, n]) =>
      `<option value="${esc(v)}" ${S.facets[f.key] === v ? "selected" : ""}>${esc(v)} (${n})</option>`).join("")}</select></label>`;
  }).join("");
  const active = Object.entries(S.facets);
  return `<div class="search-slot"></div>
    <details class="filters" ${S.filtersOpen ? "open" : ""}><summary>Filtres${active.length ? ` <span class="badge accent">${active.length}</span>` : ""}</summary>
      <div class="facet-grid">${extra}${selects}</div></details>
    ${active.length ? `<div class="chips active-filters">${active.map(([k, v]) => `<button class="chip active-filter" data-clear-facet="${k}" aria-label="Retirer le filtre">${esc(FACETS.find((f) => f.key === k).label)} : ${esc(v)} ✕</button>`).join("")}
      <button class="chip" data-clear-facets>Tout effacer</button></div>` : ""}`;
}
function bindFacets(root) {
  root.querySelectorAll("[data-facet]").forEach((s) => s.addEventListener("change", () => {
    if (s.value) S.facets[s.dataset.facet] = s.value; else delete S.facets[s.dataset.facet];
    S.limits = {}; render();
  }));
  root.querySelectorAll("[data-clear-facet]").forEach((b) => b.addEventListener("click", () => { delete S.facets[b.dataset.clearFacet]; render(); }));
  $("[data-clear-facets]", root)?.addEventListener("click", () => { S.facets = {}; render(); });
  $("details.filters", root)?.addEventListener("toggle", (e) => { S.filtersOpen = e.target.open; });
}

// Grille de tomes d'une édition : possédé (plein), manquant (pointillés rouges), à paraître.
function volGrid(editionId, compact = true) {
  const vols = S.data.volumesByEdition[editionId] || [];
  if (!vols.length) return '<p class="muted">Tomes non connus (synchronisation complète nécessaire).</p>';
  return `<div class="vol-grid${compact ? " compact" : ""}">${vols.map((v) =>
    `<button class="vol ${v.state}${v.read ? " read" : ""}" data-vol="${v.id}" title="Tome ${v.number ?? "?"} — ${STATE_LABEL[v.state]}${v.read ? " — lu" : ""} — ${dfr(v.release_date)}">${v.number ?? "?"}</button>`).join("")}</div>`;
}
const legend = () => `<div class="legend"><span class="vol possede">1</span> possédé <span class="vol manquant">2</span> manquant <span class="vol a_paraitre">3</span> à paraître <span class="vol date_inconnue">4</span> date inconnue <span class="vol possede read">5</span> lu</div>`;

// État de collection, du point de vue du collectionneur :
// complète = série finie (terminée, arrêtée, inachevée) et tous les tomes parus possédés ;
// à jour = série en cours, rien ne manque ; incomplète = au moins un tome paru manquant.
// Au niveau série, « collection complète » exige aussi tout l'univers : databooks, guides,
// hors-séries, fanbooks, séries dérivées (séries MangaCollec partageant le nom de la franchise).
const COLL = {
  integrale: { cls: "gold", label: "★ Collection complète", rank: -1 },
  complete: { cls: "good", label: "✓ Série complète", rank: 0 },
  a_jour: { cls: "info", label: "↻ À jour", rank: 1 },
  incomplete: { cls: "accent", label: "◌ Incomplète", rank: 2 },
};
const collState = (e) => (e.missing > 0 ? "incomplete" : e.status === "en_cours" ? "a_jour" : "complete");
const plural = (n, word) => `${n} ${word}${n > 1 ? "s" : ""}`;
function collBadge(state, missing, extrasMissing = 0) {
  let detail = "";
  if (state === "incomplete") detail = ` · ${plural(missing, "manquant")}`;
  else if (state === "complete" && extrasMissing) detail = ` · ${plural(extrasMissing, "extra")} à trouver`;
  return `<span class="badge ${COLL[state].cls}">${COLL[state].label}${detail}</span>`;
}
const collSort = (row) => COLL[row.coll].rank * 10000 + (row.missing || 0);

function indexData(data) {
  const editions = Object.fromEntries(data.editions.map((e) => [e.id, e]));
  for (const e of data.editions) {
    e.coll = collState(e);
    e._s = {
      series: e.series, publisher: e.publisher, authors: e.authors, kinds: e.kinds, type: e.type,
      status: e.status_label, following: e.following, price: e.unit_price, number: e.owned, state: COLL[e.coll].label,
      reading: READING_LABEL[e.reading_state] || "Pas commencée", rating: e.rating,
      text: norm([e.series, e.edition, e.publisher, e.type, e.status_label, e.following, COLL[e.coll].label, READING_LABEL[e.reading_state] || "", ...e.authors, ...e.kinds].join(" ")),
    };
  }
  for (const v of data.volumes) {
    const e = editions[v.edition_id] || { authors: [], kinds: [] };
    v.status_label = e.status_label;
    v._s = {
      series: v.series, publisher: v.publisher, authors: e.authors, kinds: e.kinds, type: v.type,
      status: e.status_label, following: e.following, year: (v.release_date || "").slice(0, 4), isbn: v.isbn,
      price: v.price_new, number: v.number, state: STATE_LABEL[v.state],
      reading: v.read ? "oui lu" : "non", loaned: v.loaned_to ? `oui ${v.loaned_to}` : "non", rating: e.rating,
      text: norm([v.series, v.edition, v.publisher, v.type, `t${v.number}`, `tome ${v.number}`, v.isbn, ...e.authors, ...e.kinds].join(" ")),
    };
  }
  for (const s of data.suggestions) {
    s._s = {
      series: s.series, publisher: s.publisher, authors: s.authors, kinds: s.kinds, type: s.type,
      status: s.status_label, category: CAT_LABEL[s.category], price: s.cost, number: s.total,
      text: norm([s.series, s.edition, s.publisher, s.type, ...s.authors, ...s.kinds, ...s.reasons].join(" ")),
    };
  }
  data.editionsById = editions;
  data.volumesByEdition = {};
  for (const v of data.volumes) (data.volumesByEdition[v.edition_id] ||= []).push(v);
  Object.values(data.volumesByEdition).forEach((list) => list.sort((a, b) => (a.number ?? 0) - (b.number ?? 0)));
  data.volumesById = Object.fromEntries(data.volumes.map((v) => [v.id, v]));
}
function indexTodos() {
  for (const t of S.todos) t._s = { price: t.price, status: TODO_LABEL[t.status], text: norm([t.label, t.shop, t.note, TODO_LABEL[t.status]].join(" ")) };
}

// ---------------------------------------------------------------- tableaux
function cellValue(col, row) { return col.value ? col.value(row) : row[col.key]; }

function renderTable(container, spec) {
  const { id, columns, title } = spec;
  const sort = S.sort[id] || spec.defaultSort || { key: columns.find((c) => !c.nosort)?.key, dir: 1 };
  S.sort[id] = sort;
  const col = columns.find((c) => c.key === sort.key);
  const rows = [...spec.rows];
  if (col) {
    rows.sort((a, b) => {
      const x = cellValue(col, a), y = cellValue(col, b);
      if (x == null && y == null) return 0;
      if (x == null) return 1;
      if (y == null) return -1;
      return (typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), "fr", { numeric: true })) * sort.dir;
    });
  }
  S.tables[id] = { title, columns, rows };
  const limit = S.limits[id] || 150;
  const shown = rows.slice(0, limit);
  const selectable = !!spec.selectable;
  const head = (selectable ? `<th class="select-cell"><input type="checkbox" data-all aria-label="Tout sélectionner"></th>` : "") +
    columns.map((c) => c.nosort ? `<th>${esc(c.label)}</th>` : `<th data-key="${c.key}"${c.key === sort.key ? `aria-sort="${sort.dir > 0 ? "ascending" : "descending"}"` : ""}>${esc(c.label)}</th>`).join("");
  const body = shown.map((row) => {
    const key = row[spec.rowKey || "id"];
    const cells = columns.map((c) => {
      const html = c.render ? c.render(row) : esc(cellValue(c, row) ?? "—");
      const cls = [c.cover ? "cover-cell" : "", c.primary ? "primary" : "", c.num ? "num" : ""].join(" ").trim();
      return `<td data-label="${esc(c.label)}" class="${cls}">${html}</td>`;
    }).join("");
    const check = selectable ? `<td class="select-cell"><input type="checkbox" data-id="${esc(key)}" ${S.selected.has(key) ? "checked" : ""} aria-label="Sélectionner"></td>` : "";
    return `<tr data-id="${esc(key)}" class="${spec.onRow ? "clickable" : ""} ${spec.rowClass ? spec.rowClass(row) : ""}">${check}${cells}</tr>`;
  }).join("");
  container.innerHTML = rows.length
    ? `<div class="table-wrap"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>
       ${rows.length > limit ? `<div class="more"><button class="btn" data-more>Afficher plus (${fmtN(rows.length - limit)} restants)</button></div>` : ""}`
    : `<p class="empty">${esc(spec.empty || "Aucun résultat.")}</p>`;
  Charts.applyWidths(container);
  container.querySelectorAll("th[data-key]").forEach((th) => th.addEventListener("click", () => {
    const key = th.dataset.key;
    S.sort[id] = { key, dir: sort.key === key ? -sort.dir : 1 };
    renderTable(container, spec);
  }));
  $("[data-more]", container)?.addEventListener("click", () => { S.limits[id] = limit + 300; renderTable(container, spec); });
  container.querySelectorAll("tbody input[data-id]").forEach((box) => box.addEventListener("click", (e) => {
    e.stopPropagation();
    box.checked ? S.selected.add(box.dataset.id) : S.selected.delete(box.dataset.id);
    spec.onSelect?.();
  }));
  $("[data-all]", container)?.addEventListener("change", (e) => {
    rows.forEach((r) => (e.target.checked ? S.selected.add(r[spec.rowKey || "id"]) : S.selected.delete(r[spec.rowKey || "id"])));
    renderTable(container, spec);
    spec.onSelect?.();
  });
  if (spec.onRow) {
    container.querySelectorAll("tbody tr").forEach((tr) => tr.addEventListener("click", (e) => {
      if (e.target.closest("button, a, input, select, textarea")) return;
      spec.onRow(tr.dataset.id);
    }));
  }
  spec.after?.(container);
}

function exportColumns(columns) {
  return columns.filter((c) => !c.noexport).map((c) => ({ key: c.key, label: c.label, type: c.money ? "money" : c.num ? "number" : "text" }));
}
function sheetOf(id) {
  const table = S.tables[id];
  if (!table) throw new Error("Rien à exporter.");
  const columns = table.columns.filter((c) => !c.noexport);
  return {
    title: table.title,
    columns: exportColumns(table.columns),
    rows: table.rows.map((r) => columns.map((c) => { const v = c.exportValue ? c.exportValue(r) : cellValue(c, r); return Array.isArray(v) ? v.join(", ") : v ?? ""; })),
  };
}
async function download(response, fallback) {
  const blob = await response.blob();
  const name = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") || "")?.[1] || fallback;
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
async function exportTable(id) { await download(await api("/api/export", { method: "POST", body: sheetOf(id) }), "export.xlsx"); }

function mailDialog(id) {
  const sheet = id ? sheetOf(id) : null;
  if (!S.status?.mail) {
    toast("SMTP non configuré : l'export Excel est téléchargé pour l'envoyer vous-même.");
    return id ? exportTable(id) : api("/api/export/workbook.xlsx").then((r) => download(r, "collection.xlsx"));
  }
  openDialog(`
    <div class="dialog-head"><div><h2>Envoyer par e-mail</h2><p class="muted">${esc(sheet ? `${sheet.title} — ${sheet.rows.length} lignes` : "Classeur complet")} en pièce jointe Excel.</p></div>
      <button class="btn ghost small close" data-close>✕</button></div>
    <form id="mail-form" class="form-grid">
      <label>Destinataires (séparés par des virgules)<input name="to" required value="${esc(S.status.mail_default_to || "")}"></label>
      <label>Objet<input name="subject" value="${esc(sheet ? `Mangas — ${sheet.title}` : "Ma collection de mangas")}"></label>
      <label class="full">Message<textarea name="message" rows="4">Coucou,\n\nVoici la liste : ${esc(sheet ? sheet.title : "ma collection")}.\n</textarea></label>
      <div><button class="btn primary" type="submit">Envoyer</button></div>
    </form>`);
  $("#mail-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    guarded(e.submitter, async () => {
      await send("/api/mail", "POST", {
        to: f.get("to").split(/[,;\s]+/).filter(Boolean), subject: f.get("subject"), message: f.get("message"), sheet,
      });
      closeDialog(); toast("E-mail envoyé.");
    });
  });
}

function bindTableActions(root) {
  root.querySelectorAll("[data-export]").forEach((b) => b.addEventListener("click", () => guarded(b, () => exportTable(b.dataset.export))));
  root.querySelectorAll("[data-mail]").forEach((b) => b.addEventListener("click", () => guarded(b, () => mailDialog(b.dataset.mail))));
}

// ---------------------------------------------------------------- dialogues
function openDialog(html) {
  const dialog = $("#dialog");
  $("#dialog-body").innerHTML = html;
  Charts.applyWidths(dialog);
  dialog.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", closeDialog));
  if (!dialog.open) dialog.showModal();
}
function closeDialog() { $("#dialog").close(); }
$("#dialog").addEventListener("click", (e) => { if (e.target.id === "dialog") closeDialog(); });

const ownedBadge = (inCollection, owned) => (inCollection
  ? `<span class="badge good">✓ Dans la collection${owned ? ` · ${fmtN(owned)} tome${owned > 1 ? "s" : ""}` : ""}</span>`
  : '<span class="badge warn">Pas dans la collection</span>');

function relatedSection(e) {
  if (!e.related?.length) return "";
  return `<h3 class="mt">Mangas liés</h3><div class="sub-list">${e.related.map((r) => {
    const target = r.in_collection ? S.data.editions.find((x) => x.series_id === r.series_id && x.following === "suivie")
      || S.data.editions.find((x) => x.series_id === r.series_id) : null;
    const inner = `<span class="sub-text"><strong>${esc(r.title)}</strong><br><span class="muted">${esc(r.via.join(", "))}</span></span>${ownedBadge(r.in_collection, r.owned)}`;
    return target ? `<button class="sub-item rel" data-related-edition="${target.id}">${inner}</button>`
      : `<a class="sub-item rel" href="${mcLink("series", r.series_id)}" target="_blank" rel="noopener">${inner}</a>`;
  }).join("")}</div>`;
}

const cover = (url, cls = "cover") => (url ? `<img class="${cls}" src="${esc(url)}" alt="" loading="lazy" referrerpolicy="no-referrer">` : `<span class="${cls}"></span>`);
const mcOn = () => Boolean(S.data?.sources?.mangacollec); // connecteur MangaCollec actif
const mcLink = (kind, id) => `https://www.mangacollec.com/${kind}/${encodeURIComponent(id)}`;

function openEdition(id) {
  const e = S.data.editionsById[id];
  if (!e) return;
  const vols = S.data.volumes.filter((v) => v.edition_id === id).sort((a, b) => (a.number ?? 0) - (b.number ?? 0));
  const missing = vols.filter((v) => v.state === "manquant");
  openDialog(`
    <div class="dialog-head">${cover(e.cover, "")}
      <div><h2>${esc(e.series)}</h2>
        <p class="muted">${esc(e.edition)} · ${esc(e.publisher)} · ${esc(e.type)}<br>${esc(e.authors.join(", "))}</p>
        <p>${(() => {
          const s = seriesRows(S.data.editions.filter((x) => x.series_id === e.series_id))[0];
          return s ? collBadge(s.coll, s.missing, s.extras_missing) : collBadge(e.coll, e.missing);
        })()} <span class="badge">${esc(e.status_label)}</span> <span class="badge">${e.owned}/${e.released} possédés</span>
           ${e.upcoming ? `<span class="badge warn">${e.upcoming} à paraître</span>` : ""}</p></div>
      <button class="btn ghost small close" data-close aria-label="Fermer">✕</button></div>
    <div class="progress"><span data-w="${e.completion}"></span></div>
    <div class="vol-grid">${vols.map((v) => `<button class="vol ${v.state}${v.read ? " read" : ""}" data-vol="${v.id}" title="${esc(STATE_LABEL[v.state])}${v.read ? " — lu" : ""} — ${dfr(v.release_date)}">${v.number ?? "?"}</button>`).join("")}</div>
    <p class="muted">${esc(e.kinds.join(" · "))}</p>
    <div class="tiles">
      <div class="tile"><div class="label">Valeur neuf</div><div class="value">${eur(e.value_new)}</div><div class="sub">occasion ≈ ${eur(e.value_used)}</div></div>
      <div class="tile"><div class="label">Pour compléter</div><div class="value">${eur(e.missing_cost)}</div><div class="sub">${e.missing} tome(s)</div></div>
      ${e.id.startsWith("local-") || !mcOn() ? "" : `<div class="tile"><div class="label">Popularité</div><div class="value">${fmtN(e.popularity)}</div><div class="sub">collectionneurs MangaCollec</div></div>`}
    </div>
    <form id="price-form" class="toolbar">
      <label>Prix unitaire (${esc(e.unit_price_source)})<input name="price" type="number" step="0.01" min="0" value="${e.unit_price}"></label>
      <button class="btn small" type="submit">Enregistrer</button>
      <button class="btn small ghost" type="button" data-reset-price>Prix par défaut</button>
    </form>
    <form id="reading-form" class="toolbar">
      <label>Lu jusqu'au tome${e.read_upto != null ? ` <span class="badge ${e.to_read ? "warn" : "good"}">${e.to_read ? `${e.to_read} à lire` : "à jour"}</span>` : ""}
        <input name="upto" type="number" min="0" step="1" value="${e.read_upto ?? ""}" placeholder="non suivi"></label>
      <button class="btn small" type="submit">Enregistrer</button>
      <button class="btn small ghost" type="button" data-read-all>Tout lu</button>
      ${e.read_upto != null ? '<button class="btn small ghost" type="button" data-read-clear>Ne pas suivre</button>' : ""}
    </form>
    <div class="toolbar">
      <button class="btn ghost" data-open-series="${e.series_id}">← Série et univers</button>
      ${missing.length ? `<button class="btn primary" data-add-missing>＋ ${missing.length} manquant(s) à la liste</button>` : ""}
      ${e.id.startsWith("local-") || !mcOn() ? "" : `<a class="btn" href="${mcLink("editions", e.id)}" target="_blank" rel="noopener">Voir sur MangaCollec ↗</a>`}
    </div>
    ${universeList(e.universe)}
    ${relatedSection(e)}`);
  document.querySelectorAll("#dialog .universe [data-edition]").forEach((b) => b.addEventListener("click", () => openEdition(b.dataset.edition)));
  document.querySelectorAll("[data-vol]").forEach((b) => b.addEventListener("click", () => openVolume(b.dataset.vol)));
  document.querySelectorAll("[data-related-edition]").forEach((b) => b.addEventListener("click", () => openEdition(b.dataset.relatedEdition)));
  $("#price-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    guarded(ev.submitter, async () => {
      await send(`/api/editions/${id}/price`, "PUT", { unit_price: Number(new FormData(ev.target).get("price")) });
      await reload(); openEdition(id); toast("Prix enregistré.");
    });
  });
  $("[data-reset-price]").addEventListener("click", (ev) => guarded(ev.target, async () => {
    await send(`/api/editions/${id}/price`, "PUT", { unit_price: null });
    await reload(); openEdition(id);
  }));
  $("[data-add-missing]")?.addEventListener("click", (ev) => guarded(ev.target, () => addVolumesToTodo(missing.map((v) => v.id))));
  $("[data-open-series]").addEventListener("click", () => openSeries(e.series_id));
  const saveReading = (target, upto) => guarded(target, async () => {
    await send(`/api/editions/${id}/reading`, "PUT", { read_upto: upto });
    await reload(); openEdition(id); toast("Lecture enregistrée.");
  });
  $("#reading-form").addEventListener("submit", (ev) => {
    ev.preventDefault();
    const raw = new FormData(ev.target).get("upto");
    saveReading(ev.submitter, raw === "" ? null : Number(raw));
  });
  $("[data-read-all]").addEventListener("click", (ev) => {
    const owned = vols.filter((v) => v.state === "possede").map((v) => v.number ?? 0);
    saveReading(ev.target, owned.length ? Math.max(...owned) : 0);
  });
  $("[data-read-clear]")?.addEventListener("click", (ev) => saveReading(ev.target, null));
}

/* Fiche série : tout ce qu'on possède et ce qui manque, d'un coup d'œil —
   éditions (grilles de tomes), puis l'univers (extras et séries liées) avec leurs grilles. */
function openSeries(seriesId) {
  const eds = S.data.editions.filter((e) => e.series_id === seriesId);
  if (!eds.length) return;
  const s = seriesRows(eds)[0];
  const members = (s.universe || []).map((u) => ({ u, eds: S.data.editions.filter((x) => x.series_id === u.series_id) }));
  const ownedMembers = members.filter((m) => m.eds.length), toFind = members.filter((m) => !m.eds.length);
  const editionBlock = (e, title = e.edition) => `<div class="ed-block">
      <div class="ed-head"><strong>${esc(title)}</strong>
        <span class="muted">${esc(e.publisher)} · ${esc(e.status_label)}${e.following !== "suivie" ? ` · ${esc(e.following)}` : ""}</span>
        ${collBadge(e.coll, e.missing)}<span class="spacer"></span>
        ${e.following !== "suivie" ? `<button class="btn small" data-follow-ed="${e.id}" title="Suivre cette édition">＋ Suivre</button>` : ""}
        <button class="btn small ghost" data-edition="${e.id}">Fiche ›</button></div>
      ${volGrid(e.id)}</div>`;
  openDialog(`
    <div class="dialog-head">${cover(s.cover, "")}
      <div><h2>${esc(s.series)}</h2>
        <p class="muted">${esc(s.authors.join(", "))}${s.kinds.length ? `<br>${esc(s.kinds.join(" · "))}` : ""}</p>
        <p>${collBadge(s.coll, s.missing, s.extras_missing)}</p></div>
      <button class="btn ghost small close" data-close aria-label="Fermer">✕</button></div>
    <div class="mini-stats">
      <span><strong>${s.owned}</strong>/${s.released} possédés</span>
      <span><strong>${s.missing}</strong> manquant${s.missing > 1 ? "s" : ""}${s.missing ? ` · ${eur(s.missing_cost)}` : ""}</span>
      <span><strong>${s.upcoming}</strong> à paraître</span>
      <span>Valeur <strong>${eur(s.value_new)}</strong></span></div>
    ${legend()}
    <h3>${plural(s.editions.length, "édition")}</h3>
    ${s.editions.map((e) => editionBlock(e)).join("")}
    ${members.length ? `<h3 class="mt">Univers · ${members.filter((m) => m.u.complete).length}/${members.length} complets</h3>
      ${ownedMembers.map((m) => m.eds.map((e) => editionBlock(e, `${m.u.title}${e.edition !== "Édition simple" ? ` — ${e.edition}` : ""}`)
        .replace('<span class="spacer"></span>', `<span class="badge">${esc(m.u.kind)}</span><span class="spacer"></span>`)).join("")).join("")}
      ${toFind.length ? `<div class="to-find"><span class="muted">À trouver :</span>
        ${toFind.map((m) => `<a class="extra todo" href="${mcLink("series", m.u.series_id)}" target="_blank" rel="noopener">○ ${esc(m.u.title)} <span class="muted">(${esc(m.u.kind)})</span></a>`).join("")}</div>` : ""}` : ""}
    <div class="toolbar mt">
      ${s.missing ? `<button class="btn primary" data-series-missing>＋ ${plural(s.missing, "manquant")} à la liste</button>` : ""}
      ${seriesId.startsWith("local-") || !mcOn() ? "" : `<a class="btn" href="${mcLink("series", seriesId)}" target="_blank" rel="noopener">MangaCollec ↗</a>`}</div>
    <h3 class="mt">À propos</h3>
    <div id="series-info" class="series-info"><p class="muted">Chargement des infos (AniList, Wikipédia)…</p></div>
    <div id="series-actions"></div>`);
  const body = $("#dialog-body");
  body.querySelectorAll("[data-vol]").forEach((b) => b.addEventListener("click", () => openVolume(b.dataset.vol)));
  body.querySelectorAll("[data-edition]").forEach((b) => b.addEventListener("click", () => openEdition(b.dataset.edition)));
  $("[data-series-missing]", body)?.addEventListener("click", (e) => guarded(e.target, () =>
    addVolumesToTodo(S.data.volumes.filter((v) => v.state === "manquant" && s.editions.some((x) => x.id === v.edition_id)).map((v) => v.id))));
  body.querySelectorAll("[data-follow-ed]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
    await send(`/api/editions/${b.dataset.followEd}/follow`, "PUT", { following: true });
    await reload(); openSeries(seriesId); toast("Édition suivie (mode local).");
  })));
  Library.renderSeriesActions(seriesId, $("#series-actions"));
  Features.loadSeriesInfo(seriesId, $("#series-info"));
}

const volumeLabel = (v) => `${v.series}${v.edition !== "Édition simple" ? ` (${v.edition})` : ""} — tome ${v.number ?? "?"}`;
async function addVolumesToTodo(ids) {
  const items = ids.map((id) => S.data.volumesById[id]).filter(Boolean).map((v) => ({
    kind: "volume", ref_id: v.id, label: volumeLabel(v), price: v.price_new, priority: v.state === "a_paraitre" ? 3 : 2,
  }));
  if (!items.length) return;
  const result = await send("/api/todos/bulk", "POST", { items });
  await reloadTodos();
  toast(`${result.added} ajouté(s) à la liste${result.added < items.length ? ` (${items.length - result.added} déjà présents)` : ""}.`);
}

async function openVolume(id) {
  const info = await getJSON(`/api/volumes/${id}/shops`);
  const v = info.volume;
  const shopName = Object.fromEntries(info.links.map((l) => [l.id, l.name]));
  const prices = (list) => list.length ? list.map((p) => `
      <div class="shop-row"><span><strong>${esc(shopName[p.shop] || p.shop)}</strong> <span class="badge">${esc(p.condition)}</span></span>
      <span>${p.status === "ok" ? `<strong>${eur(p.price)}</strong> ${p.in_stock === 1 ? '<span class="badge good">en stock</span>' : p.in_stock === 0 ? '<span class="badge warn">rupture</span>' : ""}` : `<span class="muted">${esc({ bloque: "bloqué (anti-robot)", introuvable: "non trouvé", injoignable: "injoignable" }[p.status] || p.status)}</span>`}
      <span class="muted">${dfr(p.fetched_at)}</span></span></div>`).join("") : '<p class="muted">Aucun relevé pour ce tome.</p>';
  openDialog(`
    <div class="dialog-head">${cover(v.image, "")}
      <div><h2>${esc(v.series)} — tome ${v.number ?? "?"}</h2>
      <p class="muted">${esc(v.edition)} · ${esc(v.publisher)} · sortie ${dfr(v.release_date)}<br>ISBN ${esc(v.isbn || "—")}</p>
      <p><span class="badge accent">${esc(STATE_LABEL[v.state])}</span> <span class="badge">${eur(v.price_new)} (${esc(v.price_source)})</span></p></div>
      <button class="btn ghost small close" data-close aria-label="Fermer">✕</button></div>
    <h3>Où l'acheter</h3>
    ${info.links.some((l) => l.buy_url) ? `<div class="toolbar">${info.links.filter((l) => l.buy_url).map((l) =>
      `<a class="btn primary small" href="${esc(l.buy_url)}" target="_blank" rel="noopener noreferrer" title="Fiche produit par ISBN">Acheter sur ${esc(l.name)} ↗</a>`).join("")}</div>` : ""}
    <div class="chips">${info.links.map((l) => `<a class="chip" href="${esc(l.url)}" target="_blank" rel="noopener noreferrer">${esc(l.name)} · ${esc(l.condition)} ↗</a>`).join("")}</div>
    <h3 class="mt">Prix relevés</h3>
    <div class="shop-list" id="price-list">${prices(info.prices)}</div>
    <div class="toolbar mt">
      <button class="btn" data-check>⟳ Relever les prix</button>
      <button class="btn" data-compare>⌕ Comparer les boutiques</button>
      ${v.state !== "possede" ? `<button class="btn primary" data-todo>＋ À la liste</button>` : ""}
      <button class="btn ghost" data-back>← Édition</button>
    </div>
    <p class="muted">Relevé automatique uniquement sur les boutiques cochées « auto » dans Réglages ; les sites protégés par un anti-robot restent accessibles par les liens.</p>
    <div id="volume-personal"></div>`);
  Features.loadVolumePersonal(id, v, $("#volume-personal"));
  $("[data-check]").addEventListener("click", (e) => guarded(e.target, async () => {
    const result = await send("/api/prices/check", "POST", { volume_ids: [id] });
    $("#price-list").innerHTML = prices(result[id] || []);
    await reload();
  }));
  $("[data-todo]")?.addEventListener("click", (e) => guarded(e.target, () => addVolumesToTodo([id])));
  $("[data-compare]").addEventListener("click", () => {
    closeDialog();
    Object.assign(S.shopSearch, { input: volumeLabel(S.data.volumesById[id] || v), volume_id: id, data: null, pending: true });
    location.hash = "boutiques";
    if (S.view === "boutiques") render();
  });
  $("[data-back]").addEventListener("click", () => openEdition(v.edition_id));
}

// ---------------------------------------------------------------- vues
const VIEWS = {};

VIEWS.accueil = (root) => {
  const st = S.data.stats, t = st.totals;
  const collSeries = foldExtras(seriesRows(S.data.editions.filter((e) => e.following === "suivie")));
  const collCounts = { total: collSeries.length, integrale: 0, complete: 0, a_jour: 0, incomplete: 0 };
  collSeries.forEach((s) => collCounts[s.coll]++);
  const upcoming = S.data.volumes.filter((v) => v.state === "a_paraitre" && v.status_label && S.data.editionsById[v.edition_id]?.following === "suivie")
    .sort((a, b) => (a.release_date || "").localeCompare(b.release_date || "")).slice(0, 5);
  // Les séries qu'un ou deux achats suffiraient à compléter : l'action la plus gratifiante.
  const close = collSeries.filter((s) => s.coll === "incomplete").sort((a, b) => a.missing - b.missing || a.missing_cost - b.missing_cost).slice(0, 5);
  const missingOf = (s) => S.data.volumes.filter((v) => v.state === "manquant" && s.editions.some((e) => e.id === v.edition_id));
  const recent = S.data.volumes.filter((v) => v.state === "possede" && v.acquired_at)
    .sort((a, b) => b.acquired_at.localeCompare(a.acquired_at)).slice(0, 12);
  const budget = budgetState();
  const done = collCounts.integrale + collCounts.complete;
  const day = (iso) => new Date(iso + "T00:00:00");
  root.innerHTML = `
    <header class="hello"><h1>Bonjour${S.status?.user ? ` ${esc(S.status.user)}` : ""}</h1>
      <p class="muted">${fmtN(t.volumes)} tomes · ${fmtN(collCounts.total)} séries${S.data.last_sync ? ` · à jour du ${dfr(S.data.last_sync)}` : ""}</p></header>
    <div class="tiles four">
      <div class="tile hero"><div class="label">Valeur de la collection</div><div class="value">${eur(t.value_new)}</div><div class="sub">≈ ${eur(t.value_used)} en occasion</div></div>
      <a class="tile tile-link" href="#collection"><div class="label">Séries complètes</div><div class="value">${fmtN(done)}<small> / ${fmtN(collCounts.total)}</small></div>
        <div class="progress"><span data-w="${collCounts.total ? Math.round((100 * done) / collCounts.total) : 0}"></span></div></a>
      <a class="tile tile-link" href="#manquants"><div class="label">À compléter</div><div class="value">${fmtN(t.missing)}<small> tomes</small></div><div class="sub">${eur(t.missing_cost)} au prix neuf</div></a>
      <a class="tile tile-link ${budget.remaining < 0 ? "over" : ""}" href="#todo" data-home-budget><div class="label">Budget du mois</div><div class="value">${eur(budget.remaining)}</div>
        <div class="sub">${budget.budget ? `restant sur ${eur(budget.budget)}` : "à définir"}</div></a>
    </div>
    <div class="grid two">
      <section class="card"><div class="card-head"><h3>Bientôt en rayon</h3><a href="#sorties">Tout voir</a></div>
        ${upcoming.length ? upcoming.map((v) => `<button class="row-item" data-vol="${v.id}">
          <span class="date-pill">${day(v.release_date).getDate()}<small>${day(v.release_date).toLocaleDateString("fr-FR", { month: "short" })}</small></span>
          ${cover(v.image)}<span class="row-text"><strong>${esc(v.series)}</strong> <span class="muted">t.${v.number}</span></span><span class="num muted">${eur(v.price_new)}</span></button>`).join("")
          : '<p class="empty">Aucune sortie annoncée pour vos séries.</p>'}</section>
      <section class="card"><div class="card-head"><h3>Presque complètes</h3><a href="#manquants">Tout voir</a></div>
        ${close.length ? close.map((s) => `<button class="row-item" data-series="${s.id}">${cover(s.cover)}
          <span class="row-text"><strong>${esc(s.series)}</strong><br><span class="muted">il manque t. ${esc(ranges(missingOf(s).map((v) => v.number)))}</span></span>
          <span class="num muted">${eur(s.missing_cost)}</span></button>`).join("")
          : '<p class="empty">Toutes vos séries sont complètes 🎉</p>'}</section>
      ${recent.length ? `<section class="card wide"><div class="card-head"><h3>Derniers ajouts</h3><a href="#collection">Ma collection</a></div>
        <div class="cover-strip">${recent.map((v) => `<button class="strip-item" data-vol="${v.id}" title="${esc(v.series)} t.${v.number ?? "?"}">${cover(v.image, "strip-cover")}<span>${esc(v.series)}</span><small class="muted">t.${v.number ?? "?"}</small></button>`).join("")}</div></section>` : ""}
    </div>
    <div class="toolbar"><a class="btn ghost" href="#stats">Statistiques par auteur, série, année →</a><a class="btn ghost" href="#lecture">Ma lecture →</a></div>
    <details class="more-stats" ${S.home.open ? "open" : ""}><summary>Statistiques détaillées</summary>
      <div class="tiles">
        <div class="tile"><div class="label">Complétion</div><div class="value">${t.completion} %</div><div class="sub">${fmtN(t.missing)} manquants</div></div>
        <div class="tile"><div class="label">À paraître</div><div class="value">${fmtN(t.upcoming)}</div><div class="sub">${eur(t.upcoming_cost)}</div></div>
        <div class="tile"><div class="label">Rythme</div><div class="value">${String(t.pace_12m).replace(".", ",")}</div><div class="sub">tomes/mois${t.best_month?.[0] ? ` · record ${monthFr(t.best_month[0])} (${t.best_month[1]})` : ""}</div></div>
        <div class="tile"><div class="label">Étagère</div><div class="value">≈ ${fmtN(Math.round(t.shelf_cm / 100))} m</div><div class="sub">${fmtN(t.boxes)} coffret(s) · ${fmtN(t.publishers)} éditeurs</div></div>
        <a class="tile tile-link" href="#lecture"><div class="label">Pile à lire</div><div class="value">${t.reading_tracked ? fmtN(t.to_read) : "—"}</div>
          <div class="sub">${t.reading_tracked ? eur(t.to_read_value) : "voir Lecture"}</div></a>
        <div class="tile"><div class="label">Payé réel</div><div class="value">${t.paid_volumes ? eur(t.paid_total) : "—"}</div>
          <div class="sub">${t.paid_volumes ? `${fmtN(t.paid_volumes)} tome(s) renseigné(s)` : "à saisir sur un tome"}</div></div>
        <div class="tile"><div class="label">Prêts</div><div class="value">${fmtN(t.loans)}</div><div class="sub">${t.loans ? "en cours" : "aucun tome prêté"}</div></div>
      </div>
      <div class="grid two">
        <section class="card wide" id="evolution"></section>
        <section class="card" id="home-rep"></section>
        <section class="card" id="home-rank"></section>
        <section class="card wide" id="journal"></section>
      </div>
    </details>`;
  renderEvolution($("#evolution"));
  renderJournal($("#journal"));
  renderHomeCharts();
  $("details.more-stats", root).addEventListener("toggle", (e) => { S.home.open = e.target.open; });
  root.querySelectorAll(".row-item[data-vol], .strip-item[data-vol]").forEach((el) => el.addEventListener("click", () =>
    openSeries(S.data.editionsById[S.data.volumesById[el.dataset.vol].edition_id].series_id)));
  root.querySelectorAll(".row-item[data-series]").forEach((el) => el.addEventListener("click", () => openSeries(el.dataset.series)));
};

// Deux cartes à sélecteur au lieu de douze graphiques : une question à la fois.
function renderHomeCharts() {
  const st = S.data.stats;
  const vols = (v) => `${fmtN(v)} tome${v > 1 ? "s" : ""}`;
  const REP = {
    publisher: ["Éditeurs (tomes)", () => Charts.hbars($("#rep-chart"), st.by_publisher, { fmt: vols, extra: (r) => eur(r.value) })],
    publisher_value: ["Éditeurs (valeur)", () => Charts.hbars($("#rep-chart"), [...st.by_publisher].map((r) => ({ ...r, count: r.value })).sort((a, b) => b.count - a.count), { fmt: eur })],
    kind: ["Genres", () => Charts.hbars($("#rep-chart"), st.by_kind, { fmt: vols })],
    type: ["Types", () => Charts.hbars($("#rep-chart"), st.by_type, { fmt: vols, extra: (r) => eur(r.value) })],
    author: ["Auteurs", () => Charts.hbars($("#rep-chart"), st.by_author, { fmt: vols })],
    status: ["Statut de parution", () => Charts.hbars($("#rep-chart"), st.by_status, { fmt: (v) => `${v} édition(s)` })],
    years: ["Année de parution", () => Charts.columns($("#rep-chart"), st.release_years, { fmt: vols })],
  };
  const RANK = {
    top: ["Plus grosses séries", st.top_series, vols],
    value: ["Plus valorisées", st.top_value, eur],
    close: ["Presque complètes", st.closest_to_complete, (v) => plural(v, "manquant")],
    popular: ["Plus populaires", st.most_popular, (v) => `${fmtN(v)} suivis`],
    rare: ["Plus confidentielles", st.least_popular, (v) => `${fmtN(v)} suivis`],
  };
  const card = (id, title, options, current, attr) => {
    $(id).innerHTML = `<div class="card-head"><h3>${title}</h3><select ${attr} aria-label="${title}">${Object.entries(options).map(([k, v]) =>
      `<option value="${k}" ${current === k ? "selected" : ""}>${v[0]}</option>`).join("")}</select></div><div id="${attr.replace("data-", "")}-chart"></div>`;
  };
  card("#home-rep", "Répartition", REP, S.home.rep, "data-rep");
  card("#home-rank", "Classements", RANK, S.home.rank, "data-rank");
  REP[S.home.rep][1]();
  const [, items, fmt] = RANK[S.home.rank];
  Charts.hbars($("#rank-chart"), items, { fmt, limit: 10 });
  $("[data-rep]").addEventListener("change", (e) => { S.home.rep = e.target.value; renderHomeCharts(); });
  $("[data-rank]").addEventListener("change", (e) => { S.home.rank = e.target.value; renderHomeCharts(); });
}

// ---------------------------------------------------------------- évolution des achats
// Date d'ajout = date d'ajout du tome sur MangaCollec (pas forcément la date d'achat).
const BULK_DAY = 40; // au-delà : import en masse (saisie initiale), masquable
const GRAINS = { jour: "Jour", semaine: "Semaine", mois: "Mois", annee: "Année" };

function periodKey(date, grain) {
  if (grain === "jour") return date;
  if (grain === "mois") return date.slice(0, 7);
  if (grain === "annee") return date.slice(0, 4);
  const d = new Date(date + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7)); // lundi
  return d.toISOString().slice(0, 10);
}
function nextPeriod(key, grain) {
  if (grain === "annee") return String(+key + 1);
  if (grain === "mois") {
    let [y, m] = key.split("-").map(Number);
    if (++m > 12) { m = 1; y += 1; }
    return `${y}-${String(m).padStart(2, "0")}`;
  }
  const d = new Date(key + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() + (grain === "jour" ? 1 : 7));
  return d.toISOString().slice(0, 10);
}
function periodLabel(key, grain) {
  return grain === "jour" ? dfr(key) : grain === "semaine" ? `sem. du ${dfr(key)}` : grain === "mois" ? monthFr(key) : key;
}
function ownedWithDate() { return S.data.volumes.filter((v) => v.state === "possede" && v.acquired_at); }
function bulkDays(vols) {
  const perDay = {};
  vols.forEach((v) => (perDay[v.acquired_at] = (perDay[v.acquired_at] || 0) + 1));
  return new Set(Object.keys(perDay).filter((d) => perDay[d] >= BULK_DAY));
}

function renderEvolution(el) {
  const ev = S.evo, all = ownedWithDate(), bulk = bulkDays(all);
  let vols = ev.hideBulk ? all.filter((v) => !bulk.has(v.acquired_at)) : all;
  if (ev.grain === "jour") {
    const since = new Date(Date.now() - 180 * 864e5).toISOString().slice(0, 10);
    vols = vols.filter((v) => v.acquired_at >= since);
  }
  const measure = ev.metric === "tomes" ? () => 1 : (v) => v.price_new;
  const fmt = ev.metric === "tomes" ? (n) => `${fmtN(n)} tome${n > 1 ? "s" : ""}` : eur;
  const totals = {};
  vols.forEach((v) => { const k = periodKey(v.acquired_at, ev.grain); totals[k] = (totals[k] || 0) + measure(v); });
  const keys = Object.keys(totals).sort();
  const series = [];
  if (keys.length) {
    const last = periodKey(S.data.today, ev.grain);
    for (let k = keys[0]; k <= last; k = nextPeriod(k, ev.grain)) series.push({ label: k, count: Math.round((totals[k] || 0) * 100) / 100 });
  }
  let running = 0;
  const cumul = series.map((p) => ({ label: p.label, count: Math.round((running += p.count) * 100) / 100 }));
  const total = series.reduce((a, p) => a + p.count, 0);
  const best = series.reduce((a, p) => (p.count > a.count ? p : a), { count: 0 });
  el.innerHTML = `
    <h3>Évolution des achats</h3>
    <div class="toolbar">
      <div class="chips">${Object.entries(GRAINS).map(([k, l]) => `<button class="chip" data-grain="${k}" aria-pressed="${ev.grain === k}">${l}</button>`).join("")}</div>
      <div class="chips"><button class="chip" data-metric="tomes" aria-pressed="${ev.metric === "tomes"}">Tomes</button>
        <button class="chip" data-metric="euros" aria-pressed="${ev.metric === "euros"}">Valeur €</button></div>
      ${bulk.size ? `<button class="chip" data-bulk aria-pressed="${ev.hideBulk}">Masquer les imports en masse (${bulk.size} jour${bulk.size > 1 ? "s" : ""} ≥ ${BULK_DAY} tomes)</button>` : ""}
    </div>
    <p class="muted">${fmt(total)} sur ${series.length} période(s)${ev.grain === "jour" ? " (180 derniers jours)" : ""} · moyenne ${fmt(Math.round((total / (series.length || 1)) * 100) / 100)} · record ${best.label ? `${periodLabel(best.label, ev.grain)} (${fmt(best.count)})` : "—"}</p>
    <div class="grid two"><div><h3>Ajouts par ${GRAINS[ev.grain].toLowerCase()}</h3><div id="evo-bars"></div></div>
      <div><h3>Cumul</h3><div id="evo-line"></div></div></div>`;
  const labelFmt = (k) => periodLabel(k, ev.grain);
  Charts.columns($("#evo-bars", el), series, { fmt, labelFmt });
  Charts.line($("#evo-line", el), cumul, { fmt, labelFmt });
  el.querySelectorAll("[data-grain]").forEach((b) => b.addEventListener("click", () => { ev.grain = b.dataset.grain; renderEvolution(el); }));
  el.querySelectorAll("[data-metric]").forEach((b) => b.addEventListener("click", () => { ev.metric = b.dataset.metric; renderEvolution(el); }));
  $("[data-bulk]", el)?.addEventListener("click", () => { ev.hideBulk = !ev.hideBulk; renderEvolution(el); });
}

// « 1, 2, 3, 5 » -> « 1–3, 5 »
function ranges(numbers) {
  const sorted = [...new Set(numbers.filter((n) => n != null))].sort((a, b) => a - b);
  const parts = [];
  for (let i = 0; i < sorted.length; i++) {
    let j = i;
    while (j + 1 < sorted.length && sorted[j + 1] === sorted[j] + 1) j++;
    parts.push(i === j ? `${sorted[i]}` : `${sorted[i]}–${sorted[j]}`);
    i = j;
  }
  return parts.join(", ");
}

function renderJournal(el) {
  const all = ownedWithDate(), bulk = bulkDays(all);
  const days = {};
  all.forEach((v) => (days[v.acquired_at] ||= []).push(v));
  const dates = Object.keys(days).sort().reverse();
  const shown = dates.slice(0, S.journalDays);
  el.innerHTML = `<h3>Journal des ajouts</h3>
    ${shown.map((d) => {
      const list = days[d], byEdition = {};
      list.forEach((v) => (byEdition[v.edition_id] ||= []).push(v));
      return `<div class="journal-day"><div class="journal-date"><strong>${new Date(d + "T00:00:00").toLocaleDateString("fr-FR", { weekday: "short", day: "numeric", month: "short", year: "numeric" })}</strong>
          <span class="muted">${list.length} tome${list.length > 1 ? "s" : ""} · ${eur(list.reduce((a, v) => a + v.price_new, 0))}</span>
          ${bulk.has(d) ? '<span class="badge">import en masse</span>' : ""}</div>
        <div class="journal-items">${Object.entries(byEdition).slice(0, bulk.has(d) ? 8 : 50).map(([eid, vs]) => `
          <button class="journal-item" data-edition="${eid}">${cover(vs[0].image)}<span><strong>${esc(vs[0].series)}</strong>${vs[0].edition !== "Édition simple" ? ` <span class="muted">${esc(vs[0].edition)}</span>` : ""}<br>
            <span class="muted">t. ${esc(ranges(vs.map((v) => v.number)))}</span></span></button>`).join("")}
          ${bulk.has(d) && Object.keys(byEdition).length > 8 ? `<span class="muted">… et ${Object.keys(byEdition).length - 8} autres séries</span>` : ""}</div></div>`;
    }).join("") || '<p class="empty">Aucune date d\'ajout disponible.</p>'}
    ${dates.length > shown.length ? `<div class="more"><button class="btn" data-more-days>Jours précédents (${dates.length - shown.length})</button></div>` : ""}`;
  el.querySelectorAll("[data-edition]").forEach((b) => b.addEventListener("click", () => openEdition(b.dataset.edition)));
  $("[data-more-days]", el)?.addEventListener("click", () => { S.journalDays += 15; renderJournal(el); });
}

const editionColumns = [
  { key: "cover", label: "", cover: true, nosort: true, noexport: true, render: (e) => cover(e.cover) },
  { key: "series", label: "Série", primary: true, render: (e) => `${esc(e.series)}${e.edition !== "Édition simple" ? ` <span class="muted">· ${esc(e.edition)}</span>` : ""}`, exportValue: (e) => e.series },
  { key: "edition", label: "Édition", noshow: true },
  { key: "publisher", label: "Éditeur" },
  { key: "type", label: "Type" },
  { key: "coll", label: "Collection", value: collSort, render: (e) => collBadge(e.coll, e.missing), exportValue: (e) => COLL[e.coll].label.slice(2) },
  { key: "status_label", label: "Statut", render: (e) => `<span class="badge">${esc(e.status_label)}</span>` },
  { key: "owned", label: "Possédés", num: true, render: (e) => `${e.owned}/${e.released}${e.upcoming ? ` <span class="muted">+${e.upcoming}</span>` : ""}`, exportValue: (e) => e.owned },
  { key: "completion", label: "Complétion", num: true, render: (e) => `<div class="progress" title="${e.completion} %"><span data-w="${e.completion}"></span></div>`, exportValue: (e) => e.completion },
  { key: "value_new", label: "Valeur", num: true, money: true, render: (e) => eur(e.value_new) },
  { key: "missing_cost", label: "Pour compléter", num: true, money: true, render: (e) => (e.missing ? eur(e.missing_cost) : "—") },
  { key: "last_acquired", label: "Dernier ajout", render: (e) => dfr(e.last_acquired) },
  { key: "authors", label: "Auteurs", noshow: true, exportValue: (e) => e.authors.join(", ") },
  { key: "kinds", label: "Genres", noshow: true, exportValue: (e) => e.kinds.join(", ") },
];
const volumeColumns = [
  { key: "image", label: "", cover: true, nosort: true, noexport: true, render: (v) => cover(v.image) },
  { key: "series", label: "Série", primary: true, render: (v) => `${esc(v.series)}${v.edition !== "Édition simple" ? ` <span class="muted">· ${esc(v.edition)}</span>` : ""}`, exportValue: (v) => v.series },
  { key: "edition", label: "Édition", noshow: true },
  { key: "number", label: "Tome", num: true },
  { key: "publisher", label: "Éditeur" },
  { key: "release_date", label: "Sortie", render: (v) => dfr(v.release_date) },
  { key: "state", label: "État", render: (v) => `<span class="badge ${v.state === "possede" ? "good" : v.state === "manquant" ? "accent" : "warn"}">${STATE_LABEL[v.state]}</span>${
      v.state === "manquant" && S.data.editionsById[v.edition_id]?.status === "arret" ? ' <span class="badge warn" title="Édition en arrêt de commercialisation : stock qui se raréfie">⚠ épuisement</span>' : ""}`,
    exportValue: (v) => STATE_LABEL[v.state] + (v.state === "manquant" && S.data.editionsById[v.edition_id]?.status === "arret" ? " (risque d'épuisement)" : "") },
  { key: "price_new", label: "Prix neuf", num: true, money: true, render: (v) => `${eur(v.price_new)}${v.price_source && !v.price_source.startsWith("prix") && v.price_source !== "manuel" && v.price_source !== "édition spéciale" ? ` <span class="badge good">${esc(v.price_source)}</span>` : ""}` },
  { key: "price_used", label: "Occasion", num: true, money: true, render: (v) => eur(v.price_used) },
  { key: "isbn", label: "ISBN" },
  { key: "acquired_at", label: "Ajouté le", render: (v) => dfr(v.acquired_at) },
];
const visible = (cols) => cols.filter((c) => !c.noshow);
const withHidden = (cols) => cols; // les colonnes noshow restent exportées

// Une ligne par série (éditions regroupées) ; le détail se déplie sous la ligne.
function seriesRows(editions) {
  const groups = new Map();
  for (const e of editions) {
    let g = groups.get(e.series_id);
    if (!g) {
      g = { id: e.series_id, series: e.series, editions: [], owned: 0, released: 0, upcoming: 0, missing: 0, read: 0,
            value_new: 0, missing_cost: 0, cover: e.cover, publishers: new Set(), statuses: new Set(),
            type: e.type, authors: e.authors, kinds: e.kinds, last_acquired: null };
      groups.set(e.series_id, g);
    }
    g.editions.push(e);
    g.owned += e.owned; g.released += e.released; g.upcoming += e.upcoming; g.missing += e.missing; g.read += e.read_count || 0;
    g.value_new += e.value_new; g.missing_cost += e.missing_cost;
    g.publishers.add(e.publisher); g.statuses.add(e.status_label);
    g.cover ||= e.cover;
    if (e.last_acquired && (!g.last_acquired || e.last_acquired > g.last_acquired)) g.last_acquired = e.last_acquired;
  }
  return [...groups.values()].map((g) => ({
    ...g, publisher: [...g.publishers].join(", "), status_label: [...g.statuses].join(", "),
    completion: g.released ? Math.round((100 * g.owned) / g.released) : 0, count: g.editions.length,
  })).map((g) => {
    // Une série est incomplète si une de ses éditions l'est, complète si toutes le sont ;
    // « collection complète » si en plus tous les extras de l'univers sont possédés.
    const universe = g.editions[0].universe || [];
    const extrasMissing = universe.filter((u) => !u.complete);
    let coll = g.editions.some((e) => e.coll === "incomplete") ? "incomplete"
      : g.editions.every((e) => e.coll === "complete") ? "complete" : "a_jour";
    if (coll === "complete" && !extrasMissing.length) coll = "integrale";
    return { ...g, coll, universe, extras_missing: extrasMissing.length, rating: g.editions[0].rating };
  });
}

// Range les extras (databook, hors-série, guide…) sous leur série principale quand celle-ci
// est affichée : une seule ligne par univers ; l'extra reste visible dans la ligne dépliée.
function foldExtras(rows) {
  const byId = new Map(rows.map((r) => [r.id, r]));
  const top = [];
  for (const r of rows) {
    const parent = (r.universe || []).find((u) => u.kind === "Série principale" && u.series_id !== r.id && byId.has(u.series_id));
    if (parent) (byId.get(parent.series_id).extra_rows ||= []).push(r);
    else top.push(r);
  }
  return top;
}
const withExtras = (rows) => rows.flatMap((r) => [r, ...(r.extra_rows || [])]);

const seriesColumns = [
  { key: "cover", label: "", cover: true, nosort: true, noexport: true, render: (s) => cover(s.cover) },
  { key: "series", label: "Série", primary: true, render: (s) =>
      `${esc(s.series)}${s.count > 1 ? ` <span class="badge">${s.count} éditions</span>` : ""}${
        s.extra_rows?.length ? ` <span class="badge gold">+${plural(s.extra_rows.length, "extra")}</span>` : ""}${
        s.rating != null ? ` <span class="badge" title="Ma note">★ ${s.rating}/10</span>` : ""}` },
  { key: "rating", label: "Ma note", num: true, noshow: true },
  { key: "coll", label: "Collection", value: (s) => collSort(s) + s.extras_missing, render: (s) => collBadge(s.coll, s.missing, s.extras_missing),
    exportValue: (s) => COLL[s.coll].label.slice(2) + (s.coll === "complete" && s.extras_missing ? ` (${plural(s.extras_missing, "extra")} à trouver)` : "") },
  { key: "publisher", label: "Éditeur" },
  { key: "status_label", label: "Statut", render: (s) => [...s.statuses].map((x) => `<span class="badge">${esc(x)}</span>`).join(" ") },
  { key: "owned", label: "Possédés", num: true, render: (s) => `${s.owned}/${s.released}${s.upcoming ? ` <span class="muted">+${s.upcoming}</span>` : ""}`, exportValue: (s) => s.owned },
  { key: "completion", label: "Complétion", num: true, render: (s) => `<div class="progress" title="${s.completion} %"><span data-w="${s.completion}"></span></div>`, exportValue: (s) => s.completion },
  { key: "value_new", label: "Valeur", num: true, money: true, render: (s) => eur(s.value_new) },
  { key: "missing_cost", label: "Pour compléter", num: true, money: true, render: (s) => (s.missing ? eur(s.missing_cost) : "—") },
  { key: "last_acquired", label: "Dernier ajout", render: (s) => dfr(s.last_acquired) },
  { key: "count", label: "Éditions", noshow: true },
  { key: "authors", label: "Auteurs", noshow: true, exportValue: (s) => s.authors.join(", ") },
];

// Extras de l'univers : possédés (ouvre la fiche) ou à trouver (page MangaCollec).
function universeList(universe) {
  if (!universe?.length) return "";
  const done = universe.filter((u) => u.complete).length;
  return `<div class="universe"><span class="muted">Univers · ${done}/${universe.length} extras :</span>
    ${universe.map((u) => {
      const target = S.data.editions.find((x) => x.series_id === u.series_id);
      const label = `${u.complete ? "✓" : u.owned ? "◐" : "○"} ${esc(u.title)} <span class="muted">(${esc(u.kind)}${u.owned && !u.complete ? `, ${u.owned} t.` : ""})</span>`;
      const cls = `extra ${u.complete ? "done" : "todo"}`;
      return target ? `<button class="${cls}" data-edition="${target.id}">${label}</button>`
        : `<a class="${cls}" href="${mcLink("series", u.series_id)}" target="_blank" rel="noopener">${label}</a>`;
    }).join("")}</div>`;
}

const followSelect = () => `<label class="facet"><span>Afficher</span><select data-follow>
  ${[["suivie", "Ma collection"], ["abandonnée", "Séries abandonnées"], ["tous", "Tout"]].map(([k, l]) => `<option value="${k}" ${S.collFilter === k ? "selected" : ""}>${l}</option>`).join("")}</select></label>`;
const bindFollow = (root) => $("[data-follow]", root)?.addEventListener("change", (e) => { S.collFilter = e.target.value; render(); });

// Mur de couvertures : une vignette par série, l'état se lit à la couleur du liseré.
const COLL_SHORT = { integrale: "★ Intégrale", complete: "✓ Complète", a_jour: "↻ À jour", incomplete: "À compléter" };
function renderShelf(el, rows) {
  const limit = S.limits.shelf || 120;
  el.innerHTML = rows.length ? `<div class="shelf">${rows.slice(0, limit).map((s) => `
    <button class="shelf-item coll-${s.coll}" data-series="${s.id}">
      <span class="shelf-cover">${cover(s.cover, "shelf-img")}<span class="shelf-flag">${s.coll === "incomplete" ? `Manque ${s.missing}` : esc(COLL_SHORT[s.coll])}</span>
        ${s.read ? `<span class="shelf-read ${s.read >= s.owned && s.owned ? "done" : ""}" title="Tomes lus">${s.read >= s.owned && s.owned ? "Lu" : `Lus ${s.read}`}</span>` : ""}</span>
      <span class="shelf-title">${esc(s.series)}</span>
      <span class="shelf-meta"><span class="progress"><span data-w="${s.completion}"></span></span><small>${s.owned}/${s.released}${s.upcoming ? ` · +${s.upcoming}` : ""}</small></span>
    </button>`).join("")}</div>
    ${rows.length > limit ? `<div class="more"><button class="btn" data-more-shelf>Afficher plus (${fmtN(rows.length - limit)})</button></div>` : ""}`
    : '<p class="empty">Aucune série ne correspond.</p>';
  Charts.applyWidths(el);
  el.querySelectorAll("[data-series]").forEach((b) => b.addEventListener("click", () => openSeries(b.dataset.series)));
  $("[data-more-shelf]", el)?.addEventListener("click", () => { S.limits.shelf = limit + 240; renderShelf(el, rows); });
}

VIEWS.collection = (root) => {
  const keep = (following) => S.collFilter === "tous" || following === S.collFilter;
  const bySeries = S.collMode === "series" || S.collMode === "grille";
  // Recherche puis listes ; compteurs par état sur la granularité affichée (séries ou éditions).
  const searched = filtered(S.data.editions.filter((e) => keep(e.following)));
  const base = searched.filter((e) => facetMatch(e));
  const units = bySeries ? foldExtras(seriesRows(base)) : base;
  const counts = { tous: units.length };
  units.forEach((u) => (counts[u.coll] = (counts[u.coll] || 0) + 1));
  const states = [["tous", "Toutes", ""], ["incomplete", "À compléter", "accent"], ["a_jour", "À jour", "info"],
    ["complete", "Complètes", "good"], ...(bySeries ? [["integrale", "★ Intégrales", "gold"]] : [])];
  if (!bySeries && S.collState === "integrale") S.collState = "complete";
  root.innerHTML = `
    ${pageHead("Ma collection", "", exportButtons("collection"))}
    <div class="toolbar-row">
      <div class="chips coll-chips">${states.map(([k, l, cls]) => `<button class="chip coll-chip ${cls}" data-coll="${k}" aria-pressed="${S.collState === k}">${l} <strong>${fmtN(counts[k] || 0)}</strong></button>`).join("")}</div>
      ${segmented("mode", [["grille", "Couvertures"], ["series", "Liste"], ["editions", "Éditions"], ["volumes", "Tomes"]], S.collMode)}
    </div>
    ${facetPanel(searched, followSelect())}
    <p class="muted small" id="coll-summary"></p>
    <div id="coll-table"></div>`;
  root.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => { S.collMode = b.dataset.mode; render(); }));
  root.querySelectorAll("[data-coll]").forEach((b) => b.addEventListener("click", () => { S.collState = b.dataset.coll; render(); }));
  bindFacets(root);
  bindFollow(root);
  bindTableActions(root);
  const stateOk = (coll) => S.collState === "tous" || coll === S.collState;
  const rowClass = (row) => `coll-${row.coll}`;
  if (S.collMode === "grille") {
    // Tri du mur : choix mémorisé pendant la session.
    const SORTS = {
      titre: (a, b) => a.series.localeCompare(b.series, "fr"),
      ajout: (a, b) => (b.last_acquired || "").localeCompare(a.last_acquired || ""),
      manquants: (a, b) => b.missing - a.missing,
      a_lire: (a, b) => (b.owned - b.read) - (a.owned - a.read),
      valeur: (a, b) => b.value_new - a.value_new,
    };
    const rows = units.filter((s) => stateOk(s.coll)).sort((a, b) => (SORTS[S.shelfSort || "titre"])(a, b) || a.series.localeCompare(b.series, "fr"));
    $("#coll-table").insertAdjacentHTML("beforebegin", `<label class="facet shelf-sort"><span>Trier</span><select data-shelf-sort>${[["titre", "Titre"], ["ajout", "Derniers ajouts"],
      ["manquants", "Plus de manquants"], ["a_lire", "Plus à lire"], ["valeur", "Valeur"]].map(([k, l]) => `<option value="${k}" ${k === (S.shelfSort || "titre") ? "selected" : ""}>${l}</option>`).join("")}</select></label>`);
    $("[data-shelf-sort]").addEventListener("change", (e) => { S.shelfSort = e.target.value; render(); });
    const all = withExtras(rows);
    $("#coll-summary").textContent = `${plural(rows.length, "série")} · ${fmtN(all.reduce((a, s) => a + s.owned, 0))} tomes · ${eur(all.reduce((a, s) => a + s.value_new, 0))}`;
    S.tables.collection = { title: "Collection — séries", columns: withHidden(seriesColumns), rows };
    renderShelf($("#coll-table"), rows);
  } else if (S.collMode === "series") {
    const rows = units.filter((s) => stateOk(s.coll));
    const all = withExtras(rows);
    $("#coll-summary").textContent = `${plural(rows.length, "série")} · ${fmtN(all.reduce((a, s) => a + s.owned, 0))} tomes · ${eur(all.reduce((a, s) => a + s.value_new, 0))}`;
    renderTable($("#coll-table"), {
      id: "collection", title: "Collection — séries", rows, columns: visible(seriesColumns),
      defaultSort: { key: "series", dir: 1 }, rowClass, onRow: openSeries,
    });
    S.tables.collection.columns = withHidden(seriesColumns);
  } else if (S.collMode === "editions") {
    const rows = units.filter((e) => stateOk(e.coll));
    $("#coll-summary").textContent = `${fmtN(rows.length)} éditions · ${fmtN(rows.reduce((a, e) => a + e.owned, 0))} tomes · ${eur(rows.reduce((a, e) => a + e.value_new, 0))}`;
    renderTable($("#coll-table"), {
      id: "collection", title: "Collection — éditions", rows, columns: visible(editionColumns),
      onRow: openEdition, defaultSort: { key: "series", dir: 1 }, rowClass,
    });
    S.tables.collection.columns = withHidden(editionColumns);
  } else {
    const rows = filtered(S.data.volumes.filter((v) => {
      const e = S.data.editionsById[v.edition_id];
      return v.state === "possede" && e && keep(e.following) && stateOk(e.coll);
    })).filter((v) => facetMatch(v));
    $("#coll-summary").textContent = `${fmtN(rows.length)} tomes · ${eur(rows.reduce((a, v) => a + v.price_new, 0))}`;
    renderTable($("#coll-table"), {
      id: "collection", title: "Collection — tomes", rows, columns: visible(volumeColumns), onRow: openVolume,
      defaultSort: { key: "acquired_at", dir: -1 },
    });
    S.tables.collection.columns = withHidden(volumeColumns);
  }
};

const MISS_SORTS = {
  peu: ["Les plus proches d'être complètes", (a, b) => a.list.length - b.list.length],
  cout: ["Coût décroissant", (a, b) => b.cost - a.cost],
  epuisement: ["Risque d'épuisement d'abord", (a, b) => (b.e.status === "arret") - (a.e.status === "arret") || a.list.length - b.list.length],
  alpha: ["Ordre alphabétique", (a, b) => a.e.series.localeCompare(b.e.series, "fr")],
};

function missingGroups(rows) {
  const groups = new Map();
  rows.forEach((v) => {
    const g = groups.get(v.edition_id) || { e: S.data.editionsById[v.edition_id], list: [], cost: 0 };
    g.list.push(v); g.cost += v.price_new;
    groups.set(v.edition_id, g);
  });
  return [...groups.values()].filter((g) => g.e).sort(MISS_SORTS[S.missSort][1]);
}

function renderMissingGroups(el, rows) {
  const groups = missingGroups(rows);
  el.innerHTML = groups.length ? `${legend()}<div class="miss-groups">${groups.slice(0, S.limits.miss || 40).map((g) => {
    const e = g.e, numbers = g.list.map((v) => v.number);
    return `<article class="card miss-group coll-${e.coll}">
      <div class="mg-head">${cover(e.cover)}
        <div class="mg-title"><button class="linklike" data-series="${e.series_id}"><strong>${esc(e.series)}</strong></button>
          ${e.edition !== "Édition simple" ? `<span class="muted">· ${esc(e.edition)}</span>` : ""}<br>
          <span class="muted">${esc(e.publisher)} · ${esc(e.status_label)} · ${e.owned}/${e.released} possédés</span>
          ${e.status === "arret" ? ' <span class="badge warn">⚠ épuisement</span>' : ""}</div>
        <div class="mg-cost"><strong>${plural(g.list.length, "tome")}</strong><br>${eur(g.cost)}</div></div>
      <p class="mg-numbers">Manquent : <strong>t. ${esc(ranges(numbers))}</strong></p>
      ${volGrid(e.id)}
      <div class="mg-actions">
        <button class="btn small primary" data-group-add="${e.id}">＋ ${g.list.length > 1 ? "Tous à la liste" : "À la liste"}</button>
        <button class="btn small" data-group-compare="${g.list[0].id}">⌕ Prix du t.${g.list[0].number ?? "?"}</button></div>
    </article>`;
  }).join("")}</div>
    ${groups.length > (S.limits.miss || 40) ? '<div class="more"><button class="btn" data-more-miss>Afficher plus</button></div>' : ""}`
    : '<p class="empty">Aucun tome manquant dans les éditions suivies. 🎉</p>';
  el.querySelectorAll("[data-vol]").forEach((b) => b.addEventListener("click", () => openVolume(b.dataset.vol)));
  el.querySelectorAll("[data-series]").forEach((b) => b.addEventListener("click", () => openSeries(b.dataset.series)));
  el.querySelectorAll("[data-group-add]").forEach((b) => b.addEventListener("click", () => guarded(b, () =>
    addVolumesToTodo(rows.filter((v) => v.edition_id === b.dataset.groupAdd).map((v) => v.id)))));
  el.querySelectorAll("[data-group-compare]").forEach((b) => b.addEventListener("click", () => {
    const v = S.data.volumesById[b.dataset.groupCompare];
    Object.assign(S.shopSearch, { input: volumeLabel(v), volume_id: v.id, data: null, pending: true });
    location.hash = "boutiques";
  }));
  $("[data-more-miss]", el)?.addEventListener("click", () => { S.limits.miss = (S.limits.miss || 40) + 40; renderMissingGroups(el, rows); });
}

VIEWS.manquants = (root) => {
  const followed = (v) => S.data.editionsById[v.edition_id]?.following === "suivie";
  const searched = filtered(S.data.volumes.filter((v) => (v.state === "manquant" || (S.withUpcoming && v.state === "a_paraitre")) && followed(v)));
  const rows = searched.filter((v) => facetMatch(v));
  const cost = rows.reduce((a, v) => a + v.price_new, 0);
  const editions = new Set(rows.map((v) => v.edition_id)).size;
  const extra = `<label class="facet"><span>Tri des séries</span><select data-miss-sort ${S.missMode === "liste" ? "disabled" : ""}>
      ${Object.entries(MISS_SORTS).map(([k, [l]]) => `<option value="${k}" ${S.missSort === k ? "selected" : ""}>${l}</option>`).join("")}</select></label>
    <label class="facet check"><input type="checkbox" data-upcoming ${S.withUpcoming ? "checked" : ""}> Inclure les tomes à paraître</label>`;
  root.innerHTML = `
    ${pageHead("À compléter", `${fmtN(rows.length)} tomes manquants dans ${plural(editions, "série")} · ${eur(cost)} neuf · ≈ ${eur(rows.reduce((a, v) => a + v.price_used, 0))} d'occasion`, exportButtons("manquants"))}
    <div class="view-controls">${segmented("missmode", [["groupe", "Par série"], ["liste", "Liste"]], S.missMode)}
      ${S.missMode === "liste" ? `<button class="btn small primary" data-add disabled>＋ Ajouter à la liste</button>
        <button class="btn small" data-prices disabled>⟳ Relever les prix (≤ 15)</button>` : ""}</div>
    ${facetPanel(searched, extra)}
    <div id="miss-table"></div>`;
  bindFacets(root);
  bindTableActions(root);
  root.querySelectorAll("[data-missmode]").forEach((b) => b.addEventListener("click", () => { S.missMode = b.dataset.missmode; render(); }));
  $("[data-miss-sort]").addEventListener("change", (e) => { S.missSort = e.target.value; render(); });
  $("[data-upcoming]").addEventListener("change", (e) => { S.withUpcoming = e.target.checked; render(); });
  // Export : toujours la liste des tomes, quel que soit l'affichage.
  const columns = visible(volumeColumns).filter((c) => c.key !== "acquired_at");
  if (S.missMode === "groupe") {
    const ordered = missingGroups(rows).flatMap((g) => g.list);
    S.tables.manquants = { title: "Tomes manquants", columns, rows: ordered };
    renderMissingGroups($("#miss-table"), rows);
    return;
  }
  const update = () => {
    const n = [...S.selected].filter((id) => S.data.volumesById[id]).length;
    $("[data-add]").disabled = !n;
    $("[data-prices]").disabled = !n || n > 15;
    $("[data-add]").textContent = n ? `＋ Ajouter ${n} à la liste` : "＋ Ajouter à la liste";
  };
  $("[data-add]").addEventListener("click", (e) => guarded(e.target, async () => {
    await addVolumesToTodo([...S.selected].filter((id) => S.data.volumesById[id]));
    S.selected.clear(); render();
  }));
  $("[data-prices]").addEventListener("click", (e) => guarded(e.target, async () => {
    toast("Relevé en cours…");
    await send("/api/prices/check", "POST", { volume_ids: [...S.selected].filter((id) => S.data.volumesById[id]) });
    await reload(); toast("Prix mis à jour.");
  }));
  renderTable($("#miss-table"), {
    id: "manquants", title: "Tomes manquants", rows, columns,
    selectable: true, onSelect: update, onRow: openVolume, defaultSort: { key: "series", dir: 1 },
    empty: "Aucun tome manquant dans les éditions suivies. 🎉",
  });
  update();
};

VIEWS.sorties = (root) => {
  const horizon = new Date(Date.now() + S.data.settings.upcoming_days * 864e5).toISOString().slice(0, 10);
  const searched = filtered(S.data.volumes.filter((v) => v.state === "a_paraitre" && S.data.editionsById[v.edition_id]?.following === "suivie" && v.release_date && v.release_date <= horizon));
  const rows = searched.filter((v) => facetMatch(v)).sort((a, b) => a.release_date.localeCompare(b.release_date));
  const months = {};
  rows.forEach((v) => (months[v.release_date.slice(0, 7)] ||= []).push(v));
  root.innerHTML = `
    ${pageHead("Sorties", `${fmtN(rows.length)} tomes à paraître dans vos séries · ${eur(rows.reduce((a, v) => a + v.price_new, 0))}`,
      `<button class="btn small" data-digest ${S.status?.discord ? "" : "disabled title='Webhook Discord non configuré'"}>Discord</button>${exportButtons("sorties")}`)}
    ${facetPanel(searched)}
    ${Object.entries(months).map(([m, list]) => `<section class="card month"><h3>${new Date(m + "-01T00:00:00").toLocaleDateString("fr-FR", { month: "long", year: "numeric" })} · ${eur(list.reduce((a, v) => a + v.price_new, 0))}</h3>
      ${list.map((v) => `<div class="release"><div class="day">${new Date(v.release_date + "T00:00:00").getDate()}<small>${new Date(v.release_date + "T00:00:00").toLocaleDateString("fr-FR", { weekday: "short" })}</small></div>
        ${cover(v.image)}<div><a href="#" data-vol="${v.id}"><strong>${esc(v.series)}</strong> t.${v.number}</a><br><span class="muted">${esc(v.edition !== "Édition simple" ? v.edition + " · " : "")}${esc(v.publisher)} · ${eur(v.price_new)}</span></div>
        <button class="btn small" data-todo="${v.id}" ${S.todos.some((t) => t.kind === "volume" && t.ref_id === v.id) ? "disabled" : ""}>＋</button></div>`).join("")}</section>`).join("") || '<p class="empty">Aucune sortie annoncée pour vos éditions suivies.</p>'}`;
  S.tables.sorties = { title: "Prochaines sorties", columns: volumeColumns.filter((c) => !["acquired_at", "state"].includes(c.key)), rows };
  bindTableActions(root);
  bindFacets(root);
  root.querySelectorAll("[data-vol]").forEach((a) => a.addEventListener("click", (e) => {
    e.preventDefault();
    openSeries(S.data.editionsById[S.data.volumesById[a.dataset.vol].edition_id].series_id);
  }));
  root.querySelectorAll("[data-todo]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => { await addVolumesToTodo([b.dataset.todo]); b.disabled = true; })));
  $("[data-digest]").addEventListener("click", (e) => guarded(e.target, async () => {
    const r = await send("/api/notify/digest", "POST", {});
    toast(`Planning envoyé (${r.sent} tomes).`);
  }));
};

const IDEA_TABS = [["communaute", "Pour vous"], ["auteurs", "Mêmes auteurs & univers"]];

VIEWS.suggestions = (root) => {
  if (S.ideaTab === "communaute") { Features.renderCommunity(root); return; }
  const all = S.data.suggestions.filter((s) => S.suggCats.has(s.category) && !(S.hideAdult && s.adult) && !(S.onlyNew && s.in_collection));
  const rows = filtered(all);
  const counts = {};
  S.data.suggestions.forEach((s) => (counts[s.category] = (counts[s.category] || 0) + 1));
  root.innerHTML = `
    ${pageHead("Découvrir", "Les autres séries de vos auteurs et de vos univers préférés.", exportButtons("suggestions"))}
    <div class="view-controls">${segmented("ideatab", IDEA_TABS, S.ideaTab)}</div>
    <div class="search-slot"></div>
    <div class="chips mt-s">${Object.entries(CAT_LABEL).map(([k, l]) => `<button class="chip" data-cat="${k}" aria-pressed="${S.suggCats.has(k)}">${l} (${counts[k] || 0})</button>`).join("")}
      <button class="chip" data-adult aria-pressed="${S.hideAdult}">Masquer adulte</button>
      <button class="chip" data-onlynew aria-pressed="${S.onlyNew}">Seulement les séries non commencées</button></div>
    <p class="muted">${plural(rows.length, "idée")}</p>
    <div class="cards">${rows.slice(0, S.limits.sugg || 60).map((s) => `
      <article class="card sugg">${cover(s.cover, "")}
        <div><div class="title">${esc(s.series)}</div>
          <div class="muted">${esc(s.publisher)} · ${s.total} tome(s) · ${esc(s.status_label)}</div>
          <div><span class="badge accent">${esc(CAT_LABEL[s.category])}</span> <span class="badge">${eur(s.cost)}</span> <span class="badge">${fmtN(s.popularity)} suivis</span></div>
          <div class="mt-s">${ownedBadge(s.in_collection, s.owned_in_series)}</div>
          <ul class="reasons">${s.reasons.slice(0, 3).map((r) => `<li>${esc(r)}</li>`).join("")}</ul></div>
        <div class="actions">
          <button class="btn small primary" data-sugg-todo="${s.id}" ${s.in_todo ? "disabled" : ""}>${s.in_todo ? "Dans la liste" : "＋ À la liste"}</button>
          ${mcOn() ? `<a class="btn small" href="${mcLink(["edition", "liee"].includes(s.category) ? "editions" : "series", s.id)}" target="_blank" rel="noopener">MangaCollec ↗</a>` : ""}
          <button class="btn small ghost" data-dismiss="${s.id}">Pas intéressé</button>
        </div></article>`).join("") || '<p class="empty">Aucune suggestion : lancez une synchronisation complète (les pages auteurs alimentent les idées).</p>'}</div>
    ${rows.length > (S.limits.sugg || 60) ? '<div class="more"><button class="btn" data-more-sugg>Afficher plus</button></div>' : ""}`;
  S.tables.suggestions = {
    title: "Suggestions", rows, columns: [
      { key: "series", label: "Série" }, { key: "edition", label: "Édition" }, { key: "publisher", label: "Éditeur" },
      { key: "category", label: "Catégorie", value: (s) => CAT_LABEL[s.category] }, { key: "total", label: "Tomes", num: true },
      { key: "status_label", label: "Statut" }, { key: "cost", label: "Coût estimé", money: true },
      { key: "owned_in_series", label: "Déjà possédés (série)", num: true },
      { key: "reasons", label: "Pourquoi", value: (s) => s.reasons.join(" ; ") },
    ],
  };
  bindTableActions(root);
  root.querySelectorAll("[data-cat]").forEach((b) => b.addEventListener("click", () => {
    S.suggCats.has(b.dataset.cat) ? S.suggCats.delete(b.dataset.cat) : S.suggCats.add(b.dataset.cat); render();
  }));
  $("[data-adult]").addEventListener("click", () => { S.hideAdult = !S.hideAdult; render(); });
  $("[data-onlynew]").addEventListener("click", () => { S.onlyNew = !S.onlyNew; render(); });
  root.querySelectorAll("[data-ideatab]").forEach((b) => b.addEventListener("click", () => { S.ideaTab = b.dataset.ideatab; render(); }));
  $("[data-more-sugg]")?.addEventListener("click", () => { S.limits.sugg = (S.limits.sugg || 60) + 60; render(); });
  root.querySelectorAll("[data-sugg-todo]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
    const s = S.data.suggestions.find((x) => x.id === b.dataset.suggTodo);
    await send("/api/todos", "POST", { kind: "suggestion", ref_id: s.id, label: `${s.series} (${s.publisher}, ${s.total} tomes)`, price: s.cost, priority: 3, note: s.reasons.join(" ; ").slice(0, 2000) });
    s.in_todo = true; await reloadTodos(); render(); toast("Ajouté à la liste.");
  })));
  root.querySelectorAll("[data-dismiss]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
    await send(`/api/suggestions/${encodeURIComponent(b.dataset.dismiss)}/dismiss`, "POST", {});
    S.data.suggestions = S.data.suggestions.filter((s) => s.id !== b.dataset.dismiss); render();
  })));
};

// ---------------------------------------------------------------- boutiques
const SHOP_STATUS = {
  ok: ["good", "résultats"], moteur: ["accent", "via moteur de recherche"], aucun: ["", "aucun résultat"], lien: ["", "lien direct"],
  bloque: ["warn", "bloqué par le site"], injoignable: ["warn", "injoignable"],
};

// Propositions : tomes manquants / à paraître (avec ISBN) puis séries de la collection et des idées.
function shopSuggestions() {
  const map = new Map();
  const wanted = S.data.volumes.filter((v) => (v.state === "manquant" || v.state === "a_paraitre") && S.data.editionsById[v.edition_id]?.following === "suivie")
    .sort((a, b) => (a.release_date || "").localeCompare(b.release_date || ""));
  wanted.forEach((v) => map.set(volumeLabel(v), { volume_id: v.id }));
  [...new Set(S.data.editions.map((e) => e.series))].sort((a, b) => a.localeCompare(b, "fr")).forEach((s) => map.has(s) || map.set(s, {}));
  S.data.suggestions.forEach((s) => map.has(s.series) || map.set(s.series, {}));
  return map;
}

async function runShopSearch(refresh = false) {
  const st = S.shopSearch, text = st.input.trim();
  if (!text && !st.volume_id) return;
  const body = { query: text, refresh };
  if (st.volume_id) body.volume_id = st.volume_id;
  else if (/^[0-9Xx-]{10,17}$/.test(text)) { body.isbn = text; body.query = ""; }
  st.loading = true; render();
  try {
    st.data = await send("/api/search", "POST", body);
    if (st.volume_id) reload().catch(() => {}); // un prix neuf a pu être relevé
  } catch (error) { toast(error.message); } finally { st.loading = false; render(); }
}

function shopBlock(r) {
  const [cls, label] = SHOP_STATUS[r.status] || ["warn", r.status];
  const matching = r.results.filter((x) => x.match !== false).length;
  const n = r.results.length;
  const count = r.status === "ok" || r.status === "moteur"
    ? `${matching}${matching !== n ? `/${n}` : ""} ${label.replace("résultats", matching > 1 ? "résultats" : "résultat")}`
    : label;
  const ordered = [...r.results].sort((a, b) => (b.match !== false) - (a.match !== false));
  // Résumé façon comparateur : « 3 offres dès 4,50 € » (offres du bon tome seulement).
  const priced = r.results.filter((x) => x.match !== false && x.price != null);
  const best = priced.length ? Math.min(...priced.map((x) => x.price)) : null;
  const summary = best != null ? `<span class="badge good">${priced.length > 1 ? `${priced.length} offres dès ` : ""}${eur(best)}</span>` : "";
  const body = n
    ? `<div class="shop-results">${ordered.map((x) => `
        <a class="shop-card${x.match === false ? " dim" : ""}" href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">
          ${x.image ? `<img src="${esc(x.image)}" alt="" loading="lazy" referrerpolicy="no-referrer">` : '<span class="shop-noimg"></span>'}
          ${x.match === false ? '<span class="badge warn">autre tome ?</span>' : ""}
          <span class="shop-title">${esc(x.title)}</span>
          <span class="muted">${esc(x.condition || "")}${x.in_stock === 0 ? " · rupture" : x.in_stock === 1 && r.condition === "neuf" ? " · en stock" : ""}</span>
          ${x.snippet ? `<span class="shop-snippet muted">${esc(x.snippet)}</span>` : ""}
          <strong>${x.price != null ? eur(x.price) : x.snippet ? "prix sur le site" : "—"}${x.total ? ` <span class="muted">(${eur(x.total)} avec frais)</span>` : ""}</strong>
        </a>`).join("")}</div>`
    : ["lien", "bloque"].includes(r.status)
      ? `<div class="shop-direct"><a class="btn primary" href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">Voir les offres sur ${esc(r.name)} ↗</a>
          <span class="muted">Ce site n'autorise pas la lecture automatique des prix : la page s'ouvre directement sur la bonne recherche.</span></div>`
      : `<p class="muted">${{ aucun: "Aucun résultat sur ce site.", injoignable: "Site injoignable pour le moment." }[r.status] || ""}</p>`;
  return `<section class="card shop-block">
    <div class="shop-head"><strong>${esc(r.name)}</strong> <span class="badge">${esc(r.condition)}</span>
      ${["lien", "bloque"].includes(r.status) ? '<span class="badge">lien direct</span>' : `<span class="badge ${cls}">${esc(count)}</span>`}${summary}${r.cached ? '<span class="badge" title="Résultat de moins de 6 h">cache</span>' : ""}
      <span class="spacer"></span>
      ${r.google_url ? `<a class="btn small ghost" href="${esc(r.google_url)}" target="_blank" rel="noopener noreferrer" title="site: + ISBN ou tome, dans votre navigateur">Chercher via Google ↗</a>` : ""}
      <a class="btn small" href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">Ouvrir sur le site ↗</a></div>
    ${body}</section>`;
}

function engineBanner(engine) {
  if (engine.status === "ok") {
    return `<p class="muted">Sites bloqués interrogés via Brave Search : <code>${esc(engine.query)}</code> — ${engine.matches} résultat(s) retenu(s) après filtre ISBN / tome${engine.cached ? " (cache)" : ""}.</p>`;
  }
  if (engine.status === "desactive") {
    return '<p class="muted">Repli moteur désactivé pour les sites bloqués : ajoutez une clé Brave Search dans Réglages → Compte et intégrations. Le bouton « Chercher via Google » reste disponible.</p>';
  }
  if (engine.status === "erreur") return `<p class="warn">Repli moteur indisponible : ${esc(engine.detail)}.</p>`;
  return "";
}

VIEWS.boutiques = (root) => {
  const st = S.shopSearch, options = shopSuggestions();
  const quick = [...options.entries()].filter(([, o]) => o.volume_id).slice(0, 6);
  const data = st.data;
  const ordered = data ? [...data.results].sort((a, b) => (b.results.length > 0) - (a.results.length > 0)) : [];
  // « Moins cher » : uniquement les résultats conformes (bon ISBN ou bon tome).
  const best = data ? data.results.flatMap((r) => r.results.filter((x) => x.price != null && x.match !== false).map((x) => ({ ...x, shop: r.name }))) : [];
  const cheapest = best.length ? best.reduce((a, b) => ((b.total || b.price) < (a.total || a.price) ? b : a)) : null;
  root.innerHTML = `
    ${pageHead("Comparer les prix", "Tapez un titre et un numéro (« One Piece 112 ») ou un ISBN.")}
    <form id="shop-form" class="shop-form">
      <input id="shop-q" list="shop-suggest" value="${esc(st.input)}" placeholder="Titre, « One Piece tome 112 » ou ISBN" autocomplete="off" enterkeyhint="search">
      <datalist id="shop-suggest">${[...options.keys()].slice(0, 600).map((k) => `<option value="${esc(k)}"></option>`).join("")}</datalist>
      <button class="btn primary" type="submit" ${st.loading ? "disabled" : ""}>Rechercher</button>
      <button class="btn" type="button" data-scan title="Scanner le code-barres d'un tome avec la caméra">📷 Scanner</button>
      ${data ? `<button class="btn ghost" type="button" data-refresh ${st.loading ? "disabled" : ""}>Actualiser</button>` : ""}
    </form>
    ${quick.length ? `<div class="chips mt-s"><span class="muted">À acheter :</span>${quick.map(([label, o]) => `<button class="chip" data-quick="${esc(o.volume_id)}">${esc(label)}</button>`).join("")}</div>` : ""}
    <p class="muted">Aperçu direct pour les sites qui l'autorisent ; liens pour les autres. Résultats gardés 6 h.${st.volume_id ? " Tome de la collection : l'ISBN est utilisé et le prix neuf trouvé est enregistré." : ""}</p>
    ${st.loading ? `<p class="empty">Recherche en cours…</p>` : ""}
    ${!st.loading && data?.engine ? engineBanner(data.engine) : ""}
    ${!st.loading && cheapest ? `<div class="tile hero"><div class="label">Moins cher trouvé</div><div class="value">${eur(cheapest.total || cheapest.price)}</div>
       <div class="sub">${esc(cheapest.shop)} · ${esc(cheapest.title)}${cheapest.total ? " (frais inclus)" : ""}</div></div>` : ""}
    <div class="shop-list-blocks">${!st.loading ? ordered.map(shopBlock).join("") : ""}</div>`;
  const input = $("#shop-q");
  $("#shop-form").addEventListener("submit", (e) => {
    e.preventDefault();
    st.input = input.value;
    st.volume_id = options.get(input.value.trim())?.volume_id || null;
    runShopSearch();
  });
  $("[data-refresh]")?.addEventListener("click", () => runShopSearch(true));
  $("[data-scan]").addEventListener("click", () => Features.startScan());
  root.querySelectorAll("[data-quick]").forEach((b) => b.addEventListener("click", () => {
    Object.assign(st, { input: b.textContent, volume_id: b.dataset.quick });
    runShopSearch();
  }));
  if (st.pending) { st.pending = false; runShopSearch(); }
};

// ---------------------------------------------------------------- budget et plan d'achat
const monthKey = (offset = 0) => {
  const [y, m] = S.data.today.split("-").map(Number);
  const index = y * 12 + (m - 1) + offset;
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}`;
};
const monthLong = (ym) => new Date(ym + "-01T00:00:00").toLocaleDateString("fr-FR", { month: "long", year: "numeric" });

function budgetState() {
  const budget = Number(S.data.settings.monthly_budget) || 0;
  const month = monthKey();
  const todoVolume = (status) => new Set(S.todos.filter((t) => t.kind === "volume" && status.includes(t.status)).map((t) => t.ref_id));
  const handled = todoVolume(["commande", "achete"]); // déjà commandés ou achetés : hors prévision
  const followed = (v) => S.data.editionsById[v.edition_id]?.following === "suivie";
  const cost = (t) => (t.price || 0) + (t.shipping || 0); // même règle que purchases.overview (serveur)
  const spentIn = (m) => S.todos.filter((t) => t.status === "achete" && (t.purchased_at || "").startsWith(m)).reduce((a, t) => a + cost(t) - (t.refund || 0), 0);
  const releasesIn = (m) => S.data.volumes.filter((v) => (v.state === "a_paraitre" || v.state === "manquant") && followed(v)
    && (v.release_date || "").startsWith(m) && !handled.has(v.id));
  const committed = S.todos.filter((t) => t.status === "commande").reduce((a, t) => a + cost(t), 0);
  const spent = spentIn(month);
  const monthReleases = releasesIn(month);
  const releasesCost = monthReleases.reduce((a, v) => a + v.price_new, 0);
  return { budget, month, handled, followed, spentIn, releasesIn, committed, spent, monthReleases, releasesCost,
           remaining: budget - spent - committed - releasesCost, available: budget - spent - committed };
}

/* Plan d'achat : remplit le budget disponible du mois par priorité —
   1. sorties du mois (ne pas décrocher), 2. risque d'épuisement (arrêt de commercialisation),
   3. éditions les plus proches d'être complètes, puis rattrapage. Dans une édition, l'ordre
   des tomes est respecté : un tome trop cher bloque les suivants de la même édition. */
function purchasePlan(state) {
  const candidates = [];
  const seen = new Set();
  const push = (v, reason, cls) => { if (!seen.has(v.id)) { seen.add(v.id); candidates.push({ v, reason, cls }); } };
  state.monthReleases.sort((a, b) => a.release_date.localeCompare(b.release_date)).forEach((v) => push(v, "Sortie du mois", "accent"));
  const missing = S.data.volumes.filter((v) => v.state === "manquant" && state.followed(v) && !state.handled.has(v.id));
  const editionOf = (v) => S.data.editionsById[v.edition_id];
  missing.filter((v) => editionOf(v)?.status === "arret")
    .sort((a, b) => a.series.localeCompare(b.series, "fr") || (a.number ?? 0) - (b.number ?? 0))
    .forEach((v) => push(v, "Risque d'épuisement", "warn"));
  missing.sort((a, b) => (editionOf(a).missing - editionOf(b).missing) || a.series.localeCompare(b.series, "fr") || (a.number ?? 0) - (b.number ?? 0))
    .forEach((v) => push(v, editionOf(v).missing <= 3 ? `Presque complète (${editionOf(v).missing} manquant${editionOf(v).missing > 1 ? "s" : ""})` : "Rattrapage", ""));
  let left = state.available;
  const blocked = new Set(), plan = [];
  for (const c of candidates) {
    if (plan.length >= 40 || left <= 0) break;
    if (blocked.has(c.v.edition_id)) continue;
    if (c.v.price_new <= left) { plan.push(c); left -= c.v.price_new; } else blocked.add(c.v.edition_id);
  }
  return { plan, total: state.available - left, left };
}

function renderBudget(el) {
  const st = budgetState();
  const { plan, total, left } = purchasePlan(st);
  const forecast = [0, 1, 2, 3, 4, 5].map((i) => {
    const m = monthKey(i), list = st.releasesIn(m);
    return { m, count: list.length, cost: list.reduce((a, v) => a + v.price_new, 0) };
  });
  const history = Array.from({ length: 12 }, (_, i) => monthKey(i - 11)).map((m) => ({ label: m, count: Math.round(st.spentIn(m) * 100) / 100 }));
  const hasHistory = history.some((h) => h.count > 0);
  el.innerHTML = `
    <div class="tiles">
      <div class="tile ${st.remaining < 0 ? "over" : "hero"}"><div class="label">Reste ${monthLong(st.month)}</div><div class="value">${eur(st.remaining)}</div>
        <div class="sub">${st.remaining < 0 ? "dépassement prévu" : "après sorties prévues"}</div></div>
      <div class="tile"><div class="label">Budget mensuel</div>
        <form id="budget-form" class="inline-form"><input name="budget" type="number" min="0" step="5" value="${st.budget}" aria-label="Budget mensuel"><button class="btn small">OK</button></form></div>
      <div class="tile"><div class="label">Dépensé ce mois</div><div class="value">${eur(st.spent)}</div><div class="sub">+ ${eur(st.committed)} commandé</div></div>
      <div class="tile"><div class="label">Sorties du mois</div><div class="value">${eur(st.releasesCost)}</div><div class="sub">${st.monthReleases.length} tome(s) suivi(s) non acheté(s)</div></div>
    </div>
    <div class="grid two">
      <section class="card"><h3>Plan d'achat · ${monthLong(st.month)}</h3>
        ${plan.length ? `<p class="muted">${plan.length} tome(s) pour ${eur(total)} — reste ${eur(left)} sur le disponible.</p>
          <div class="plan">${plan.map((c) => `<div class="plan-item">
            ${cover(c.v.image)}<span><strong>${esc(c.v.series)}</strong> t.${c.v.number ?? "?"}${c.v.edition !== "Édition simple" ? ` <span class="muted">${esc(c.v.edition)}</span>` : ""}<br>
              <span class="badge ${c.cls}">${esc(c.reason)}</span> <span class="muted">${c.v.release_date ? dfr(c.v.release_date) : ""}</span></span>
            <span class="num">${eur(c.v.price_new)}</span>
            <button class="btn small ghost" data-compare-plan="${c.v.id}" title="Comparer les boutiques">⌕</button></div>`).join("")}</div>
          <div class="toolbar mt"><button class="btn primary" data-plan-add>＋ Ajouter le plan à la liste</button></div>`
        : `<p class="empty">${st.available <= 0 ? "Budget du mois déjà engagé." : "Rien à acheter : collection à jour 🎉"}</p>`}
      </section>
      <section class="card"><h3>Prévisionnel des sorties suivies</h3>
        <div class="forecast">${forecast.map((f) => `<div class="forecast-row ${f.cost > st.budget ? "over" : ""}">
          <span class="name">${esc(monthLong(f.m))}</span>
          <span class="track"><span class="fill" data-w="${st.budget ? Math.min(100, (100 * f.cost) / st.budget) : 0}"></span></span>
          <span class="val">${eur(f.cost)} <span class="muted">· ${f.count} t.</span></span></div>`).join("")}</div>
        <p class="muted">Barre pleine = budget mensuel (${eur(st.budget)}). En rouge : mois où les seules sorties dépassent le budget.</p>
        <h3 class="mt">Dépenses réelles (12 mois)</h3>
        ${hasHistory ? '<div id="spend-chart"></div>' : '<p class="muted">Passez vos achats en « Acheté » avec le prix payé pour suivre vos dépenses réelles.</p>'}
      </section>
    </div>`;
  Charts.applyWidths(el);
  if (hasHistory) Charts.columns($("#spend-chart", el), history, { fmt: eur, labelFmt: monthFr });
  $("#budget-form", el).addEventListener("submit", (e) => {
    e.preventDefault();
    guarded(e.submitter, async () => {
      S.data.settings = await send("/api/settings", "PUT", { monthly_budget: Number(new FormData(e.target).get("budget")) || 0 });
      render(); toast("Budget enregistré.");
    });
  });
  $("[data-plan-add]", el)?.addEventListener("click", (e) => guarded(e.target, async () => {
    const items = plan.map((c) => ({ kind: "volume", ref_id: c.v.id, label: volumeLabel(c.v), price: c.v.price_new, priority: 1, note: c.reason }));
    const result = await send("/api/todos/bulk", "POST", { items });
    await reloadTodos(); render();
    toast(`${result.added} ajouté(s) à la liste${result.added < items.length ? ` (${items.length - result.added} déjà présents)` : ""}.`);
  }));
  el.querySelectorAll("[data-compare-plan]").forEach((b) => b.addEventListener("click", () => {
    const v = S.data.volumesById[b.dataset.comparePlan];
    Object.assign(S.shopSearch, { input: volumeLabel(v), volume_id: v.id, data: null, pending: true });
    location.hash = "boutiques";
  }));
}

VIEWS.todo = (root) => {
  const rows = filtered(S.todos);
  const open = S.todos.filter((t) => t.status === "a_acheter" || t.status === "commande");
  root.innerHTML = `
    ${pageHead("Liste & budget", "Ce que vous pouvez dépenser ce mois-ci, et quoi acheter en premier.")}
    <div id="budget"></div>
    <section class="card mt" id="gift-card"></section>
    <div class="section-head mt"><h2>Liste d'achats <span class="muted">· ${fmtN(open.length)} en cours · ${eur(open.reduce((a, t) => a + (t.price || 0), 0))}</span></h2>
      <div class="page-actions">${exportButtons("todo")}</div></div>
    <p class="muted">« Commander » engage le montant ; « Reçu » rend le tome possédé (une seule fois) et compte la dépense à la date d'achat. Un remboursement se saisit sur l'article reçu.</p>
    <div class="search-slot"></div>
    <form id="todo-form" class="toolbar">
      <input name="label" placeholder="Ajouter un élément libre (ex : coffret One Piece)" required maxlength="300">
      <input name="price" type="number" step="0.01" min="0" placeholder="Prix" aria-label="Prix">
      <button class="btn primary" type="submit">Ajouter</button>
    </form>
    <div id="todo-table"></div>`;
  bindTableActions(root);
  renderBudget($("#budget"));
  Features.renderGiftCard($("#gift-card"));
  $("#todo-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    guarded(e.submitter, async () => {
      await send("/api/todos", "POST", { kind: "libre", label: f.get("label"), price: f.get("price") ? Number(f.get("price")) : null });
      await reloadTodos(); render();
    });
  });
  const select = (t, field, options) => `<select data-field="${field}" data-id="${t.id}">${Object.entries(options).map(([k, l]) => `<option value="${k}" ${String(t[field]) === k ? "selected" : ""}>${l}</option>`).join("")}</select>`;
  renderTable($("#todo-table"), {
    id: "todo", title: "Liste d'achats", rows, defaultSort: { key: "priority", dir: 1 },
    columns: [
      { key: "label", label: "Libellé", primary: true, render: (t) => (t.kind === "volume" && S.data.volumesById[t.ref_id] ? `<a href="#" data-open-vol="${esc(t.ref_id)}">${esc(t.label)}</a>` : esc(t.label)) },
      { key: "status", label: "Statut", render: (t) => select(t, "status", TODO_LABEL), exportValue: (t) => TODO_LABEL[t.status] },
      { key: "suivi", label: "Suivi", nosort: true, noexport: true, render: (t) => (typeof todoActions === "function" ? todoActions(t) : "") },
      { key: "priority", label: "Priorité", num: true, render: (t) => select(t, "priority", { 1: "Haute", 2: "Normale", 3: "Basse" }), exportValue: (t) => ({ 1: "Haute", 2: "Normale", 3: "Basse" }[t.priority]) },
      { key: "price", label: "Prix", money: true, num: true, render: (t) => `<input type="number" step="0.01" min="0" data-field="price" data-id="${t.id}" value="${t.price ?? ""}" aria-label="Prix">` },
      { key: "shop", label: "Boutique", render: (t) => `<input data-field="shop" data-id="${t.id}" value="${esc(t.shop || "")}" maxlength="100" aria-label="Boutique">` },
      { key: "note", label: "Note", render: (t) => `<input data-field="note" data-id="${t.id}" value="${esc(t.note || "")}" maxlength="2000" aria-label="Note">` },
      { key: "gift", label: "🎁", num: true, render: (t) => `<input type="checkbox" data-gift="${t.id}" ${t.gift ? "checked" : ""} title="Visible dans la liste cadeaux partagée" aria-label="Liste cadeaux">`,
        exportValue: (t) => (t.gift ? "oui" : "non") },
      { key: "purchased_at", label: "Acheté le", render: (t) => (t.status === "achete"
          ? `<input type="date" data-field="purchased_at" data-id="${t.id}" value="${esc(t.purchased_at || "")}" aria-label="Date d'achat">` : "—") },
      { key: "created_at", label: "Ajouté", render: (t) => dfr(t.created_at) },
      { key: "actions", label: "", nosort: true, noexport: true, render: (t) => `<button class="btn small ghost" data-del="${t.id}" aria-label="Supprimer">🗑</button>` },
    ],
    empty: "Liste vide : ajoutez des tomes depuis « À compléter », « Sorties » ou « Découvrir ».",
    after: (c) => {
      c.querySelectorAll("[data-field]").forEach((input) => input.addEventListener("change", () => guarded(null, async () => {
        const field = input.dataset.field;
        let value = input.value;
        if (field === "priority") value = Number(value);
        if (field === "price") value = value === "" ? null : Number(value);
        if (field === "purchased_at" && value === "") return;
        await send(`/api/todos/${input.dataset.id}`, "PATCH", { [field]: value });
        await reloadTodos();
        if (["status", "priority", "price", "purchased_at"].includes(field)) render(); // budget recalculé
      })));
      c.querySelectorAll("[data-gift]").forEach((box) => box.addEventListener("change", () => guarded(null, async () => {
        await send(`/api/todos/${box.dataset.gift}`, "PATCH", { gift: box.checked });
        await reloadTodos();
      })));
      c.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
        await send(`/api/todos/${b.dataset.del}`, "DELETE"); await reloadTodos(); render();
      })));
      c.querySelectorAll("[data-open-vol]").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); openVolume(a.dataset.openVol); }));
    },
  });
};

async function renderCalendarCard(el, known) {
  const token = known !== undefined ? known : (await getJSON("/api/calendar").catch(() => ({}))).token;
  const url = token ? `${location.origin}/calendar/${token}.ics` : "";
  el.innerHTML = `<h2>Calendrier des sorties</h2>
    <p class="muted">Abonnez votre agenda (téléphone, Google Agenda, Outlook) aux sorties des éditions suivies : mis à jour automatiquement.</p>
    ${token ? `<input class="full-input" readonly value="${esc(url)}" aria-label="Adresse du calendrier">
      <div class="toolbar mt"><button class="btn primary" data-cal-copy>Copier l'adresse</button>
        <a class="btn" href="${esc(url.replace(/^https?:/, "webcal:"))}">S'abonner</a>
        <button class="btn ghost" data-cal-new>Nouvelle adresse</button><button class="btn ghost" data-cal-off>Désactiver</button></div>
      <p class="muted">Adresse secrète : la partager donne accès au planning (rien d'autre). « Nouvelle adresse » invalide l'ancienne.
        Le certificat HTTPS étant local, installez sa racine sur le téléphone pour que l'agenda accepte l'abonnement.</p>`
      : '<button class="btn primary" data-cal-new>Créer l\'adresse d\'abonnement</button>'}`;
  const action = (body) => async (e) => guarded(e.target, async () => renderCalendarCard(el, (await send("/api/calendar", "POST", body)).token));
  $("[data-cal-new]", el)?.addEventListener("click", action({}));
  $("[data-cal-off]", el)?.addEventListener("click", action({ action: "disable" }));
  $("[data-cal-copy]", el)?.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(url); toast("Adresse copiée."); } catch { $("input", el).select(); }
  });
}

VIEWS.reglages = (root) => {
  const st = S.data.settings, status = S.status || {};
  const log = status.log || [];
  const account = status.account || {};
  root.innerHTML = `
    ${pageHead("Réglages", "Touchez une rubrique pour l'ouvrir.")}
    <div class="grid two">
      <section class="card wide" id="sources-card"><h2>Import et export</h2><p class="muted">Chargement…</p></section>
      <section class="card"><h2>Compte et intégrations</h2>
        <p class="muted">Connecté : <strong>${esc(account.username || "")}</strong>${account.source === "secret" ? " · mot de passe géré par le déploiement (MANGACOLLEC_ADMIN_PASSWORD)" : ""}</p>
        ${account.source === "assistant" ? `<form id="password-form" class="form-grid">
          <label>Mot de passe actuel<input name="current" type="password" autocomplete="current-password" required></label>
          <label>Nouveau (10 caractères min.)<input name="new" type="password" autocomplete="new-password" minlength="10" required></label>
          <div><button class="btn" type="submit">Changer le mot de passe</button></div></form>` : ""}
        <form id="integrations-form" class="form-grid mt">
          ${mcOn() ? "" : '<p class="muted">MangaCollec est un connecteur facultatif : activez-le dans « Connecteurs externes » pour importer un profil.</p>'}
          <label ${mcOn() ? "" : "hidden"}>Pseudo MangaCollec (connecteur)<input name="mc" value="${esc(status.user || "")}" ${account.user_locked ? "disabled title='Défini par le déploiement'" : mcOn() ? "required" : ""} pattern="[\\w.\\-]+"></label>
          <label>Webhook Discord<input name="discord" type="url" placeholder="${account.discord_locked ? "Défini par le déploiement" : status.discord ? "Configuré — laisser vide pour conserver" : "https://discord.com/api/webhooks/…"}" ${account.discord_locked ? "disabled" : ""}></label>
          <label>Clé Brave Search (repli des boutiques bloquées)<input name="brave" type="password" autocomplete="off" placeholder="${account.brave_locked ? "Défini par le déploiement" : account.brave ? "Configurée — laisser vide pour conserver" : "facultatif"}" ${account.brave_locked ? "disabled" : ""}></label>
          <div class="toolbar"><button class="btn primary" type="submit">Enregistrer</button>
            ${status.discord && !account.discord_locked ? '<button class="btn ghost" type="button" data-clear-discord>Retirer le webhook</button>' : ""}
            ${account.brave && !account.brave_locked ? '<button class="btn ghost" type="button" data-clear-brave>Retirer la clé Brave</button>' : ""}</div>
        </form>
      </section>
      <section class="card" ${mcOn() ? "" : "hidden"}><h2>Connecteur MangaCollec : synchronisation</h2>
        <p class="muted">Profil public <strong>${esc(status.user || "")}</strong> · collection : ${dfr(S.data.last_sync)} · complète : ${dfr(S.data.last_full_sync)}</p>
        <div class="toolbar">
          <button class="btn" data-sync="rapide">Rapide (collection)</button>
          <button class="btn primary" data-sync="complet">Complète</button>
          <button class="btn ghost" data-sync="force">Tout relire</button>
        </div>
        <p class="muted">Rapide : possessions et suivis. Complète : + séries et auteurs dont le cache est périmé (nouveaux tomes, suggestions). Une synchronisation complète s'exécute chaque nuit.</p>
        <table class="log"><tbody>${log.map((l) => `<tr><td>${dfr(l.started_at)} ${esc((l.started_at || "").slice(11, 16))}</td><td>${esc(l.mode)}</td><td class="${l.status === "ok" ? "good" : l.status === "erreur" ? "bad" : "warn"}">${esc(l.status)}</td><td>${esc(l.detail || "")}</td></tr>`).join("")}</tbody></table>
      </section>
      <section class="card"><h2>Alertes Discord</h2>
        <p>${status.discord ? '<span class="badge good">Webhook configuré</span>' : '<span class="badge warn">Webhook absent</span> — à renseigner dans « Compte et intégrations ».'}</p>
        <form id="notify-form" class="form-grid">
          <label>Rappels (jours avant la sortie)<input name="days" value="${esc(st.notify_days_before.join(", "))}" placeholder="7, 0"></label>
          <label>Horizon du planning (jours)<input name="upcoming" type="number" min="1" max="730" value="${st.upcoming_days}"></label>
          <label><span><input type="checkbox" name="enabled" ${st.notify_enabled ? "checked" : ""}> Alertes de sortie actives</span></label>
          <label><span><input type="checkbox" name="newvol" ${st.notify_new_volumes ? "checked" : ""}> Alerter des nouveaux tomes annoncés</span></label>
          <div class="toolbar"><button class="btn primary" type="submit">Enregistrer</button>
            <button class="btn" type="button" data-notify="test" ${status.discord ? "" : "disabled"}>Tester</button>
            <button class="btn" type="button" data-notify="releases" ${status.discord ? "" : "disabled"}>Envoyer les alertes dues</button>
            <button class="btn" type="button" data-notify="budget" ${status.discord ? "" : "disabled"} title="Envoyé automatiquement le 1er du mois">Récap budget du mois</button></div>
        </form>
      </section>
      <section class="card"><h2>Valorisation</h2>
        <p class="muted">Chaque tome vaut le dernier prix neuf relevé en boutique, sinon le prix unitaire de son édition (modifiable dans la fiche), sinon ces prix moyens.</p>
        <form id="price-settings" class="form-grid">
          ${Object.entries(st.price_by_type).map(([k, v]) => `<label>${esc(k)}<input type="number" step="0.01" min="0" name="type:${esc(k)}" value="${v}"></label>`).join("")}
          <label>Autres types<input type="number" step="0.01" min="0" name="default" value="${st.price_default}"></label>
          <label>Éditions spéciales<input type="number" step="0.01" min="0" name="special" value="${st.price_special}"></label>
          <label>Coefficient occasion<input type="number" step="0.01" min="0" max="2" name="ratio" value="${st.used_ratio}"></label>
          <label class="full">Mots-clés « édition spéciale »<input name="keywords" value="${esc(st.special_keywords.join(", "))}"></label>
          <div><button class="btn primary" type="submit">Enregistrer</button></div>
        </form>
      </section>
      <section class="card"><h2>Boutiques</h2>
        <p class="muted"><code>{isbn}</code> et <code>{query}</code> (série + tome) sont remplacés dans l'URL. « Aperçu » affiche les résultats dans l'onglet Boutiques ; « relevé de prix auto » sert au bouton « Relever les prix ». Les sites anti-robot répondent « bloqué » : le lien reste disponible.</p>
        <form id="shops-form">
          ${st.shops.map((s, i) => `<div class="form-grid" data-shop="${i}">
            <input name="id" value="${esc(s.id)}" aria-label="Identifiant" pattern="[a-z0-9_-]+">
            <input name="name" value="${esc(s.name)}" aria-label="Nom">
            <select name="condition"><option ${s.condition === "neuf" ? "selected" : ""}>neuf</option><option ${s.condition === "occasion" ? "selected" : ""}>occasion</option></select>
            <input name="url" value="${esc(s.url)}" aria-label="URL">
            <select name="preview" aria-label="Aperçu">${[["", "Lien seul"], ["jsonld", "Aperçu : données produit"], ["vinted", "Aperçu : Vinted"]]
              .map(([k, l]) => `<option value="${k}" ${(s.preview || "") === k ? "selected" : ""}>${l}</option>`).join("")}</select>
            <label><span><input type="checkbox" name="auto" ${s.auto ? "checked" : ""}> relevé de prix auto</span></label>
            <label title="Se présenter comme un navigateur : certains sites refusent sinon. À activer en connaissance de cause."><span><input type="checkbox" name="browser_ua" ${s.browser_ua ? "checked" : ""}> UA navigateur</span></label></div>`).join("<hr>")}
          <div class="toolbar"><button class="btn" type="button" data-add-shop>＋ Boutique</button><button class="btn primary" type="submit">Enregistrer</button></div>
        </form>
      </section>
      <section class="card" id="calendar-card"><h2>Calendrier des sorties</h2><p class="muted">Chargement…</p></section>
      <section class="card" id="local-card"></section>
      <section class="card" id="enrich-card"></section>
      <section class="card" id="backup-card"></section>
      <section class="card"><h2>Données</h2>
        <div class="toolbar">
          <button class="btn" data-workbook>⤓ Classeur Excel complet</button>
          <button class="btn" data-mail-all>✉ Envoyer le classeur</button>
          <button class="btn ghost" data-restore>Réafficher les suggestions écartées</button>
          <button class="btn ghost" data-logout>Se déconnecter</button>
        </div>
        <p class="muted">E-mail : ${status.mail ? '<span class="badge good">SMTP configuré</span>' : '<span class="badge">SMTP non configuré — les boutons « E-mail » téléchargent le fichier</span>'}</p>
      </section>
    </div>`;
  $("#password-form")?.addEventListener("submit", (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    guarded(e.submitter, async () => {
      await send("/api/account/password", "POST", { current: f.get("current"), new: f.get("new") });
      e.target.reset(); toast("Mot de passe changé.");
    });
  });
  $("#integrations-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    const body = {};
    if (!account.user_locked && f.get("mc")) body.mangacollec_user = f.get("mc").trim();
    if (!account.discord_locked && f.get("discord")) body.discord_webhook = f.get("discord").trim();
    if (!account.brave_locked && f.get("brave")) body.brave_api_key = f.get("brave").trim();
    guarded(e.submitter, async () => {
      await send("/api/account/integrations", "PUT", body);
      await refreshStatus(); render(); toast("Enregistré.");
    });
  });
  $("[data-clear-discord]")?.addEventListener("click", (e) => guarded(e.target, async () => {
    await send("/api/account/integrations", "PUT", { discord_webhook: "" });
    await refreshStatus(); render(); toast("Webhook retiré.");
  }));
  renderCalendarCard($("#calendar-card"));
  Features.renderSettingsCards(root);
  Library.renderSourcesCard($("#sources-card"));
  $("[data-clear-brave]")?.addEventListener("click", (e) => guarded(e.target, async () => {
    await send("/api/account/integrations", "PUT", { brave_api_key: "" });
    await refreshStatus(); render(); toast("Clé retirée.");
  }));
  root.querySelectorAll("[data-sync]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
    await send("/api/sync", "POST", { mode: b.dataset.sync }); toast("Synchronisation lancée."); await refreshStatus();
  })));
  $("#notify-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    guarded(e.submitter, async () => {
      S.data.settings = await send("/api/settings", "PUT", {
        notify_days_before: f.get("days").split(/[,;\s]+/).filter(Boolean).map(Number),
        upcoming_days: Number(f.get("upcoming")), notify_enabled: f.get("enabled") === "on", notify_new_volumes: f.get("newvol") === "on",
      });
      toast("Enregistré.");
    });
  });
  root.querySelectorAll("[data-notify]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
    const r = await send(`/api/notify/${b.dataset.notify}`, "POST", {}); toast(`${r.sent} message(s) envoyé(s).`);
  })));
  $("#price-settings").addEventListener("submit", (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    const byType = {};
    for (const [k, v] of f.entries()) if (k.startsWith("type:")) byType[k.slice(5)] = Number(v);
    guarded(e.submitter, async () => {
      await send("/api/settings", "PUT", {
        price_by_type: byType, price_default: Number(f.get("default")), price_special: Number(f.get("special")),
        used_ratio: Number(f.get("ratio")), special_keywords: f.get("keywords").split(",").map((s) => s.trim()).filter(Boolean),
      });
      await reload(); toast("Valorisation recalculée.");
    });
  });
  $("[data-add-shop]").addEventListener("click", () => {
    S.data.settings.shops.push({ id: "boutique", name: "Nouvelle boutique", condition: "neuf", url: "https://", auto: false, preview: "", browser_ua: false });
    render();
  });
  $("#shops-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const shops = [...root.querySelectorAll("[data-shop]")].map((row) => ({
      id: $("[name=id]", row).value.trim(), name: $("[name=name]", row).value.trim(), condition: $("[name=condition]", row).value,
      url: $("[name=url]", row).value.trim(), auto: $("[name=auto]", row).checked,
      preview: $("[name=preview]", row).value, browser_ua: $("[name=browser_ua]", row).checked,
    })).filter((s) => s.id && s.url.length > 8);
    guarded(e.submitter, async () => { S.data.settings = await send("/api/settings", "PUT", { shops }); toast("Boutiques enregistrées."); render(); });
  });
  $("[data-workbook]").addEventListener("click", (e) => guarded(e.target, async () => download(await api("/api/export/workbook.xlsx"), "collection.xlsx")));
  $("[data-mail-all]").addEventListener("click", (e) => guarded(e.target, () => mailDialog(null)));
  $("[data-restore]").addEventListener("click", (e) => guarded(e.target, async () => {
    const r = await send("/api/suggestions/restore", "POST", {}); await reload(); toast(`${r.restored} suggestion(s) réaffichée(s).`);
  }));
  $("[data-logout]").addEventListener("click", async () => { await send("/api/logout", "POST", {}); location.href = "/login"; });
};

// ---------------------------------------------------------------- navigation
/* Hub « Achats » : tout ce qui mène à un achat au même endroit. Les anciennes adresses
   (#manquants, #sorties, #todo, #boutiques) restent valables et ouvrent l'onglet voulu. */
const BUY_TABS = [["manquants", "À compléter"], ["sorties", "Sorties"], ["todo", "Liste & budget"], ["boutiques", "Prix"]];
const isBuy = (view) => BUY_TABS.some(([k]) => k === view);
function buyCount(key) {
  const followed = (v) => S.data.editionsById[v.edition_id]?.following === "suivie";
  if (key === "manquants") return S.data.volumes.filter((v) => v.state === "manquant" && followed(v)).length;
  if (key === "sorties") return S.data.volumes.filter((v) => v.state === "a_paraitre" && followed(v)).length;
  if (key === "todo") return S.todos.filter((t) => t.status === "a_acheter" || t.status === "commande").length;
  return 0;
}
function buyNav() {
  return `<header class="page-head"><div><h1>Achats</h1></div></header>
    <nav class="subnav" aria-label="Achats">${BUY_TABS.map(([k, l]) => {
      const n = buyCount(k);
      return `<a href="#${k}" class="${S.view === k ? "active" : ""}">${l}${n ? ` <span class="count">${fmtN(n)}</span>` : ""}</a>`;
    }).join("")}</nav>`;
}

// Bouton « ＋ » : les trois façons d'enrichir la collection, sans chercher dans les menus.
function openQuickAdd() {
  openDialog(`
    <div class="dialog-head"><div><h2>Ajouter</h2><p class="muted">Un tome, une série ou toute une collection.</p></div>
      <button class="btn ghost small close" data-close aria-label="Fermer">✕</button></div>
    <div class="quick-add">
      <button class="quick" data-qa="scan"><span class="qa-ico">📷</span><strong>Scanner un tome</strong><span class="muted">Code-barres au dos du livre</span></button>
      <button class="quick" data-qa="series"><span class="qa-ico">🔎</span><strong>Ajouter une série</strong><span class="muted">Par son titre</span></button>
      <button class="quick" data-qa="store"><span class="qa-ico">🛍</span><strong>Mode magasin</strong><span class="muted">Scan en rafale, panier et budget</span></button>
      <button class="quick" data-qa="import"><span class="qa-ico">⤒</span><strong>Importer</strong><span class="muted">Fichier CSV, Excel ou liste d'ISBN</span></button>
    </div>`);
  const body = $("#dialog-body");
  $("[data-qa=scan]", body).addEventListener("click", () => { closeDialog(); Features.startScan(); });
  $("[data-qa=store]", body).addEventListener("click", () => { closeDialog(); location.hash = "magasin"; });
  // Une recherche sans résultat dans la collection devient le point de départ de l'ajout.
  $("[data-qa=series]", body).addEventListener("click", () => { closeDialog(); Library.openAddSeries({ query: $("#search").value.trim() }); });
  $("[data-qa=import]", body).addEventListener("click", () => {
    closeDialog(); S.openSetting = "sources-card"; location.hash = "reglages"; if (S.view === "reglages") render();
  });
}

// Réglages en accordéon : on ne voit que les titres, on ouvre ce qu'on cherche.
function setupSettingsAccordion(root) {
  // Rubriques ouvertes mémorisées (par titre) : un rechargement des données ne les referme pas.
  S.openCards = S.openCards || new Set();
  const key = (card) => card.id || $(":scope > h2", card)?.textContent.trim();
  const grids = root.querySelectorAll(".grid.settings, .settings-group .grid, :scope > .grid");
  grids.forEach((grid) => {
    grid.classList.add("settings");
    grid.querySelectorAll(":scope > section.card").forEach((card) => {
      if (card.id === S.openSetting) S.openCards.add(key(card));
      card.classList.toggle("open", S.openCards.has(key(card)));
    });
  });
  if (!root.dataset.accordion) {
    root.dataset.accordion = "1";
    root.addEventListener("click", (e) => {
      const title = e.target.closest(".settings > .card > h2");
      if (!title) return;
      const card = title.parentElement;
      card.classList.toggle("open");
      if (card.classList.contains("open")) S.openCards.add(key(card)); else S.openCards.delete(key(card));
    });
  }
  S.openSetting = null;
}

// ---------------------------------------------------------------- cycle de vie
function render() {
  const view = VIEWS[S.view] ? S.view : "accueil";
  const tab = isBuy(view) ? "achats" : ["lecture", "stats"].includes(view) ? "collection" : view;
  document.querySelectorAll("#tabs a, .top-actions a[data-view]").forEach((a) => a.classList.toggle("active", a.dataset.view === tab));
  const root = $("#view");
  // La recherche est mise de côté avant le rendu (innerHTML la détruirait), puis replacée
  // dans l'emplacement .search-slot de la page, en gardant le focus et le curseur.
  const wrap = $("#search-wrap"), input = $("#search");
  const focused = document.activeElement === input, caret = input.selectionStart;
  document.body.append(wrap);
  wrap.hidden = true;
  if (!S.data) { root.innerHTML = '<p class="empty">Chargement…</p>'; return; }
  if (!S.data.volumes.length && view !== "reglages") {
    root.innerHTML = `<div class="empty card"><h2>Votre collection est vide</h2><p>${S.status?.sync?.running
      ? "Synchronisation en cours… les données apparaîtront automatiquement."
      : "Ajoutez une série, scannez un tome ou importez un fichier (Réglages → Import et export)."}</p>
      <div class="toolbar"><button class="btn primary" data-empty-add>＋ Ajouter une série</button><a class="btn" href="#reglages">Sources et import</a></div></div>`;
    $("[data-empty-add]", root).addEventListener("click", () => Library.openAddSeries());
    return;
  }
  S.hub = isBuy(view);
  if (S.hub) {
    S.buyTab = view;
    root.innerHTML = `${buyNav()}<div id="subview"></div>`;
    VIEWS[view]($("#subview", root));
  } else {
    VIEWS[view](root);
  }
  S.hub = false;
  if (view === "reglages") setupSettingsAccordion(root);
  Charts.applyWidths(root);
  const slot = $(".search-slot", root);
  if (slot) {
    slot.append(wrap);
    wrap.hidden = false;
    if (focused) { input.focus(); input.setSelectionRange(caret, caret); }
  }
}

async function reload() {
  S.data = await getJSON("/api/data");
  indexData(S.data);
  render();
  Library.refreshOutbox();
}
async function reloadTodos() {
  S.todos = await getJSON("/api/todos");
  indexTodos();
}
async function refreshStatus() {
  S.status = await getJSON("/api/status");
  const sync = S.status.sync, chip = $("#sync-chip");
  chip.classList.toggle("running", sync.running);
  chip.textContent = sync.running ? `⟳ ${sync.step} ${sync.done}/${sync.total}` : S.data?.last_sync ? `✓ ${dfr(S.data.last_sync)}` : "";
  if (sync.running && !S.polling) {
    S.polling = setInterval(async () => {
      await refreshStatus();
      if (!S.status.sync.running) { clearInterval(S.polling); S.polling = null; await reload(); toast("Synchronisation terminée."); }
    }, 3000);
  }
}

let searchTimer;
$("#search").addEventListener("input", (e) => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { S.tokens = parseQuery(e.target.value); S.limits = {}; render(); }, 120);
});
$("#search-help-btn").addEventListener("click", () => { $("#search-help").hidden = !$("#search-help").hidden; });
$("#outbox-chip").addEventListener("click", () => Library.openOutbox());
$("#add-btn").addEventListener("click", openQuickAdd);
const viewFromHash = () => { const h = location.hash.slice(1) || "accueil"; return h === "achats" ? S.buyTab : h; };
window.addEventListener("hashchange", () => { S.view = viewFromHash(); S.selected.clear(); render(); window.scrollTo(0, 0); });

// Démarrage après le chargement de tous les scripts (v3.js, offline.js étendent ces fonctions).
document.addEventListener("DOMContentLoaded", async () => {
  S.view = viewFromHash();
  render();
  try {
    await Promise.all([reload(), reloadTodos(), refreshStatus()]);
    render();
  } catch (error) { toast(error.message); }
});
