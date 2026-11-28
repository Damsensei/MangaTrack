/* Statistiques détaillées (Collection → Statistiques) : par auteur, série, éditeur, genre,
   type et par année. Une question par carte, un sélecteur par carte ; tableaux triables
   et exportables (renderTable). Données : GET /api/stats. Chargé après reading.js. */
"use strict";

S.statsGroup = S.statsGroup || "by_author";
S.statsYearMetric = S.statsYearMetric || "read";
const STATS_GROUPS = { by_author: "Auteur", by_series: "Série", by_publisher: "Éditeur", by_kind: "Genre", by_type: "Type" };
const YEAR_METRICS = { read: "Tomes lus", acquired: "Tomes ajoutés", spent: "Dépenses", pages_read: "Pages lues", released_owned: "Parutions possédées" };

VIEWS.stats = (root) => {
  root.innerHTML = `${collectionNav("stats")}${pageHead("Statistiques", "Ce que vous possédez, lisez et dépensez — par auteur, série, éditeur, genre et année.")}
    <div id="stats-body"><p class="muted">Calcul…</p></div>`;
  renderStats($("#stats-body", root));
};

async function renderStats(el) {
  let data;
  try { data = S.statsData = await getJSON("/api/stats"); } catch (error) { el.innerHTML = `<p class="empty">${esc(error.message)}</p>`; return; }
  const select = (name, options, current) => `<select data-${name} aria-label="Choisir">${Object.entries(options).map(([k, l]) =>
    `<option value="${k}" ${k === current ? "selected" : ""}>${l}</option>`).join("")}</select>`;
  el.innerHTML = `
    <section class="card"><div class="card-head"><h3>Par ${esc(STATS_GROUPS[S.statsGroup].toLowerCase())}</h3>${select("stats-group", STATS_GROUPS, S.statsGroup)}</div>
      <p class="muted">Possédés, lus, reste à lire et manquants. Touchez une série pour sa fiche. Triez par colonne, exportez avec ⤓.</p>
      <div id="stats-table"></div></section>
    <section class="card mt"><div class="card-head"><h3>Par année</h3>${select("year-metric", YEAR_METRICS, S.statsYearMetric)}</div>
      <div id="year-chart"></div><div id="year-table" class="mt"></div></section>`;
  $("[data-stats-group]", el).addEventListener("change", (e) => { S.statsGroup = e.target.value; renderStats(el); });
  $("[data-year-metric]", el).addEventListener("change", (e) => { S.statsYearMetric = e.target.value; renderStats(el); });

  const label = STATS_GROUPS[S.statsGroup];
  renderTable($("#stats-table", el), {
    id: `stats-${S.statsGroup}`, title: `Statistiques par ${label.toLowerCase()}`, rows: data[S.statsGroup], defaultSort: { key: "owned", dir: -1 },
    columns: [
      { key: "name", label, primary: true, render: (r) => (r.series_id ? `<a href="#" data-open-series="${esc(r.series_id)}">${esc(r.name)}</a>` : esc(r.name)) },
      ...(S.statsGroup === "by_series" ? [] : [{ key: "series_count", label: "Séries", num: true }]),
      { key: "owned", label: "Possédés", num: true },
      { key: "read", label: "Lus", num: true },
      { key: "to_read", label: "À lire", num: true },
      { key: "read_rate", label: "% lu", num: true, render: (r) => `${r.read_rate} %` },
      { key: "missing", label: "Manquants", num: true },
      { key: "upcoming", label: "À paraître", num: true },
      { key: "value", label: "Valeur", money: true, num: true, render: (r) => eur(r.value) },
      { key: "paid", label: "Payé", money: true, num: true, render: (r) => (r.paid ? eur(r.paid) : "—") },
    ],
    empty: "Aucune donnée.",
    after: (c) => c.querySelectorAll("[data-open-series]").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); openSeries(a.dataset.openSeries); })),
  });

  const years = [...data.by_year].sort((a, b) => a.year.localeCompare(b.year));
  const metric = S.statsYearMetric;
  if (years.length >= 2 && years.some((y) => y[metric])) {
    Charts.columns($("#year-chart", el), years.map((y) => ({ label: y.year, count: y[metric] })), metric === "spent" ? { fmt: eur } : {});
  } else {
    $("#year-chart", el).innerHTML = years.length === 1
      ? `<p class="muted">Une seule année de données (${esc(years[0].year)}) : le graphique apparaîtra dès la deuxième.</p>`
      : `<p class="muted">Pas encore de données datées pour « ${esc(YEAR_METRICS[metric])} ».</p>`;
  }
  renderTable($("#year-table", el), {
    id: "stats-years", title: "Statistiques par année", rows: data.by_year, defaultSort: { key: "year", dir: -1 },
    columns: [
      { key: "year", label: "Année", primary: true },
      { key: "acquired", label: "Ajoutés", num: true },
      { key: "read", label: "Lus", num: true },
      { key: "pages_read", label: "Pages lues", num: true },
      { key: "spent", label: "Dépensé", money: true, num: true, render: (r) => eur(r.spent) },
      { key: "released_owned", label: "Parus (possédés)", num: true },
    ],
    empty: "Aucune donnée datée.",
  });
}
