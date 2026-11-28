/* Lecture : ce qu'il reste à lire, ma liste de lecture ordonnée, statistiques de lecture.
   Chargé après app.js et v3.js (mêmes globales). Données : GET /api/reading. */
"use strict";

const collectionNav = (active) => `<nav class="subnav" aria-label="Collection">
  <a href="#collection" class="${active === "collection" ? "active" : ""}">Mes séries</a>
  <a href="#lecture" class="${active === "lecture" ? "active" : ""}">Lecture</a>
  <a href="#stats" class="${active === "stats" ? "active" : ""}">Statistiques</a></nav>`;

const _collectionV2 = VIEWS.collection;
VIEWS.collection = (root) => {
  _collectionV2(root);
  root.insertAdjacentHTML("afterbegin", collectionNav("collection"));
};

VIEWS.lecture = (root) => {
  root.innerHTML = `${collectionNav("lecture")}${pageHead("Lecture", "Ce qu'il vous reste à lire, dans votre ordre, et ce que vous avez déjà lu.")}
    <div id="reading-body"><p class="muted">Chargement…</p></div>`;
  renderReading($("#reading-body", root));
};

function readingCard(x, mode) {
  const pct = x.owned ? Math.round((100 * x.read) / x.owned) : 0;
  const detail = x.unread
    ? `${x.unread} à lire${x.next ? ` · prochain : t.${x.next.number ?? "?"}` : ""}${x.pages_left ? ` · ≈ ${fmtN(x.pages_left)} p.` : ""}`
    : "terminé";
  let actions = x.next ? `<button class="btn small primary" type="button" data-read="${esc(x.next.id)}">✓ Lu t.${x.next.number ?? "?"}</button>` : "";
  if (mode === "queue") {
    actions += `<button class="btn small ghost" type="button" data-up="${esc(x.edition_id)}" aria-label="Monter dans la liste">↑</button>
      <button class="btn small ghost" type="button" data-unqueue="${esc(x.edition_id)}" aria-label="Retirer de la liste">✕</button>`;
  } else if (x.unread) {
    actions += `<button class="btn small ghost" type="button" data-queue="${esc(x.edition_id)}" title="Ajouter à ma liste de lecture">＋ Liste</button>`;
  }
  return `<div class="read-item" data-edition="${esc(x.edition_id)}">
    ${cover(x.next?.image || x.cover)}
    <div class="read-text"><strong>${esc(x.series)}${x.edition !== "Édition simple" ? ` <span class="muted">${esc(x.edition)}</span>` : ""}</strong>
      <div class="progress"><span data-w="${pct}"></span></div>
      <span class="muted">${x.read}/${x.owned} lus · ${detail}</span></div>
    <div class="read-actions">${actions}</div></div>`;
}

function readingSection(title, items, mode, empty, limit = 100) {
  const shown = items.slice(0, limit);
  return `<section class="card"><h3>${title} <span class="muted">· ${items.length}</span></h3>
    ${items.length ? `<div class="read-list">${shown.map((x) => readingCard(x, mode)).join("")}</div>
      ${items.length > limit ? `<p class="muted">… et ${items.length - limit} autre(s).</p>` : ""}` : `<p class="empty">${empty}</p>`}</section>`;
}

async function renderReading(el) {
  let data;
  try { data = await getJSON("/api/reading"); } catch (error) { el.innerHTML = `<p class="empty">${esc(error.message)}</p>`; return; }
  const st = data.stats;
  const tops = (list) => list.map(([k, n]) => `${esc(k)} <span class="muted">(${n})</span>`).join(" · ");
  el.innerHTML = `
    <div class="tiles">
      <div class="tile hero"><div class="label">Pile à lire</div><div class="value">${fmtN(st.pile)}<small> tomes</small></div>
        <div class="sub">${eur(st.pile_value)}${st.months_to_clear != null ? ` · ≈ ${st.months_to_clear} mois au rythme actuel` : ""}</div></div>
      <div class="tile"><div class="label">Déjà lus</div><div class="value">${fmtN(st.read_volumes)}</div>
        <div class="sub">${st.percent_read} % de la collection${st.pages_read ? ` · ${fmtN(st.pages_read)} pages` : ""}</div>
        <div class="progress"><span data-w="${st.percent_read}"></span></div></div>
      <div class="tile"><div class="label">Ce mois-ci</div><div class="value">${fmtN(st.this_month)}</div>
        <div class="sub">${fmtN(st.last_12_months)} sur 12 mois · ${st.pace_per_month} / mois</div></div>
      <div class="tile"><div class="label">Séries</div><div class="value">${fmtN(st.series_finished)}<small> lues</small></div>
        <div class="sub">${fmtN(st.series_in_progress)} en cours · ${fmtN(st.series_not_started)} pas commencées</div></div>
    </div>
    <div class="grid two">
      ${readingSection("Ma liste de lecture", data.queue, "queue", "Ajoutez des séries avec « ＋ Liste » pour décider quoi lire ensuite.")}
      ${readingSection("En cours", data.in_progress, "progress", "Aucune lecture en cours.")}
    </div>
    ${readingSection("Pas encore commencées", data.not_started, "not_started", "Tout ce que vous possédez est commencé.", 30)}
    <div class="grid two">
      <section class="card"><h3>Tomes lus par mois</h3><div id="reads-chart"></div>
        ${st.undated_reads ? `<p class="muted">${fmtN(st.undated_reads)} lecture(s) sans date (reprises de « lu jusqu'au tome N ») non comptées dans ce graphique.</p>` : ""}</section>
      <section class="card"><h3>Ce que vous lisez</h3>
        ${st.top_kinds.length ? `<p><strong>Genres</strong> : ${tops(st.top_kinds)}</p>` : ""}
        ${st.top_authors.length ? `<p><strong>Auteurs</strong> : ${tops(st.top_authors)}</p>` : '<p class="muted">Genres et auteurs apparaissent dès les premières lectures.</p>'}
        ${data.finished.length ? `<details><summary>Séries terminées (${data.finished.length})</summary><ul class="plain">${data.finished.map((x) =>
          `<li>${esc(x.series)} <span class="muted">${x.owned} t.${x.last_read ? ` · ${dfr(x.last_read)}` : ""}</span></li>`).join("")}</ul></details>` : ""}
      </section>
    </div>`;
  Charts.applyWidths(el);
  const chart = $("#reads-chart", el);
  if (st.history.some((h) => h.count)) Charts.columns(chart, st.history.map((h) => ({ label: h.month, count: h.count })), { labelFmt: monthFr });
  else chart.innerHTML = '<p class="muted">Marquez vos lectures (« ✓ Lu ») pour voir votre rythme.</p>';

  const after = async (message) => { if (message) toast(message); await reload(); };
  el.querySelectorAll("[data-read]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
    await send(`/api/volumes/${encodeURIComponent(b.dataset.read)}/read`, "POST", {}); await after("Lu ✓");
  })));
  el.querySelectorAll("[data-queue]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
    await send(`/api/reading/queue/${encodeURIComponent(b.dataset.queue)}`, "POST"); await after("Ajouté à la liste de lecture.");
  })));
  el.querySelectorAll("[data-unqueue]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
    await send(`/api/reading/queue/${encodeURIComponent(b.dataset.unqueue)}`, "DELETE"); await after();
  })));
  el.querySelectorAll("[data-up]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
    const ids = data.queue.map((x) => x.edition_id), i = ids.indexOf(b.dataset.up);
    if (i > 0) [ids[i - 1], ids[i]] = [ids[i], ids[i - 1]];
    await send("/api/reading/queue", "PUT", { edition_ids: ids }); await after();
  })));
  el.querySelectorAll(".read-text").forEach((t) => t.addEventListener("click", () => openEdition(t.parentElement.dataset.edition)));
}
