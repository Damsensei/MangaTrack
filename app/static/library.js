/* MangaTrack — collection locale : ajout/retrait de séries, connecteurs, import/export,
   propagation assistée (« À reporter » sur les autres outils). Chargé avant app.js. */
"use strict";

const Library = (() => {
  const STATUS = [["en_cours", "En cours"], ["terminee", "Terminée"], ["arret", "Arrêt de commercialisation"]];
  const TYPES = ["Manga", "Global Manga", "Manhwa", "Manhua", "Roman", "BD", "Anime Comics", "Guidebook"];

  // ---------------------------------------------------------------- ajouter une série
  let lastPrefill = {};
  let lastImportReport = "";
  function openAddSeries(prefill = {}) {
    lastPrefill = prefill;
    openDialog(`
      <div class="dialog-head"><div><h2>Ajouter une série</h2>
        <p class="muted">Cherchez d'abord dans le catalogue connu ; sinon AniList (si activé) ou une création manuelle.</p></div>
        <button class="btn ghost small close" data-close aria-label="Fermer">✕</button></div>
      <form class="toolbar" data-search><input name="q" value="${esc(prefill.query || "")}" placeholder="Titre de la série…" required autofocus>
        <button class="btn primary">Rechercher</button></form>
      <div id="add-results"></div>
      <details class="mt" ${mcOn() ? "" : "hidden"}><summary>Coller un lien MangaCollec (connecteur)</summary>
        <form class="toolbar mt-s" data-link><input name="ref" placeholder="https://www.mangacollec.com/series/…" required><button class="btn">Suivre</button></form></details>
      <details class="mt" ${prefill.manual ? "open" : ""}><summary>Créer la série à la main</summary><div id="manual-form" class="mt-s"></div></details>`);
    const body = $("#dialog-body");
    renderManualForm($("#manual-form", body), prefill);
    $("[data-search]", body).addEventListener("submit", (e) => { e.preventDefault(); search(new FormData(e.target).get("q").trim()); });
    $("[data-link]", body).addEventListener("submit", (e) => {
      e.preventDefault();
      guarded(e.submitter, async () => {
        const r = await send("/api/local/series", "POST", { reference: new FormData(e.target).get("ref").trim() });
        await afterChange(`« ${r.title} » ajoutée.`, r.series_id);
      });
    });
    if (prefill.query) search(prefill.query);
  }

  async function search(query) {
    const out = $("#add-results");
    if (!out || !query) return;
    out.innerHTML = '<p class="muted">Recherche…</p>';
    const { local } = await getJSON(`/api/catalog/search?q=${encodeURIComponent(query)}`);
    out.innerHTML = `${local.length ? `<div class="shop-list mt-s">${local.map((r) => `
        <div class="shop-row"><span><strong>${esc(r.title)}</strong> <span class="muted">${esc(r.publisher || "")}${r.volumes ? ` · ${r.volumes} tomes` : ""}${r.editions > 1 ? ` · ${r.editions} éditions` : ""}</span>
          ${r.local ? '<span class="badge">créée ici</span>' : ""}</span>
          ${r.in_collection ? `<button class="btn small" data-open="${esc(r.series_id)}">✓ Dans la collection ›</button>`
            : `<button class="btn small primary" data-follow="${esc(r.series_id)}">＋ Suivre</button>`}</div>`).join("")}</div>`
      : '<p class="muted">Rien dans le catalogue connu.</p>'}
      <div class="toolbar mt-s"><button class="btn" data-anilist>Chercher « ${esc(query)} » sur AniList</button>
        <button class="btn ghost" data-manual>Créer « ${esc(query)} » à la main</button></div>
      <div id="anilist-result"></div>`;
    out.querySelectorAll("[data-open]").forEach((b) => b.addEventListener("click", () => openSeries(b.dataset.open)));
    out.querySelectorAll("[data-follow]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
      await send(`/api/catalog/series/${b.dataset.follow}/follow`, "POST", {});
      await afterChange("Série ajoutée à la collection.", b.dataset.follow);
    })));
    $("[data-manual]", out).addEventListener("click", () => {
      const details = $("#manual-form").closest("details");
      details.open = true;
      renderManualForm($("#manual-form"), { ...lastPrefill, title: query });
      details.scrollIntoView({ behavior: "smooth" });
    });
    $("[data-anilist]", out).addEventListener("click", (e) => guarded(e.target, async () => {
      const { result: a } = await getJSON(`/api/catalog/anilist?q=${encodeURIComponent(query)}`);
      $("#anilist-result").innerHTML = a ? `<div class="scan-card mt-s">${a.cover ? `<img class="cover" src="${esc(a.cover)}" alt="" referrerpolicy="no-referrer">` : ""}
          <div><strong>${esc(a.title_en || a.title)}</strong> <span class="muted">${esc(a.title)}${a.years?.[0] ? ` · ${a.years[0]}` : ""}</span><br>
          <span class="muted">${a.volumes ? `${a.volumes} tomes au Japon · ` : ""}${a.score ? `★ ${a.score}/100 · ` : ""}${esc(a.genres.join(", "))}</span>
          ${a.match < 0.75 ? '<br><span class="warn">Correspondance incertaine : vérifier.</span>' : ""}</div></div>
          <div class="toolbar mt-s"><button class="btn primary" data-from-anilist>Créer à partir de cette fiche</button><a class="btn ghost" href="${esc(a.url)}" target="_blank" rel="noopener">AniList ↗</a></div>`
        : '<p class="muted">Rien trouvé sur AniList.</p>';
      $("[data-from-anilist]")?.addEventListener("click", () => {
        const details = $("#manual-form").closest("details");
        details.open = true;
        renderManualForm($("#manual-form"), { ...lastPrefill, title: query, cover: lastPrefill.cover || a.cover, released: a.volumes || 1,
          status: a.status === "FINISHED" ? "terminee" : "en_cours", type: "Manga" });
        details.scrollIntoView({ behavior: "smooth" });
      });
    }));
  }

  function renderManualForm(el, p = {}) {
    el.innerHTML = `<form class="form-grid" data-create>
      <label class="full">Titre<input name="title" required maxlength="200" value="${esc(p.title || "")}"></label>
      <label>Auteur(s)<input name="authors" maxlength="300" value="${esc(p.authors || "")}" placeholder="ex. Eiichirō Oda" list="author-names"></label>
      <label>Éditeur (France)<input name="publisher" maxlength="100" value="${esc(p.publisher || "")}" list="publisher-names"></label>
      <label>Type<select name="type_name">${TYPES.map((t) => `<option ${t === (p.type || "Manga") ? "selected" : ""}>${t}</option>`).join("")}</select></label>
      <label>Statut<select name="status">${STATUS.map(([k, l]) => `<option value="${k}" ${k === (p.status || "en_cours") ? "selected" : ""}>${l}</option>`).join("")}</select></label>
      <label>Tomes parus en France<input name="released" type="number" min="0" max="1000" value="${p.released ?? 1}" required></label>
      <label>Tomes possédés<input name="owned" maxlength="500" value="${esc(p.owned || "")}" placeholder="ex. 1-5, 7"></label>
      <label>ISBN du tome 1<input name="isbn_first" maxlength="20" value="${esc(p.isbn || "")}" inputmode="numeric"></label>
      <label class="full">Couverture (lien https, facultatif)<input name="cover" maxlength="500" value="${esc(p.cover || "")}"></label>
      <div><button class="btn primary">Créer la série</button></div>
      <datalist id="author-names">${[...new Set(S.data?.editions.flatMap((e) => e.authors) || [])].sort().map((x) => `<option value="${esc(x)}">`).join("")}</datalist>
      <datalist id="publisher-names">${[...new Set(S.data?.editions.map((e) => e.publisher).filter((x) => x && x !== "Éditeur inconnu"))].sort().map((x) => `<option value="${esc(x)}">`).join("")}</datalist>
    </form>
    <p class="muted">La série est gérée dans l'addon (indépendante de tout site). Les nouveaux tomes s'ajoutent depuis sa fiche.</p>`;
    $("[data-create]", el).addEventListener("submit", (e) => {
      e.preventDefault();
      const f = Object.fromEntries(new FormData(e.target));
      f.released = Number(f.released || 0);
      if (!f.cover) delete f.cover;
      if (!f.isbn_first) delete f.isbn_first;
      guarded(e.submitter, async () => {
        const r = await send("/api/local/series/create", "POST", f);
        await afterChange(`« ${f.title} » créée (${plural(r.volumes, "tome")}).`, r.series_id);
      });
    });
  }

  async function afterChange(message, seriesId) {
    await reload();
    refreshOutbox();
    toast(message);
    if (seriesId && S.data.editions.some((e) => e.series_id === seriesId)) openSeries(seriesId);
    else closeDialog();
  }

  // ---------------------------------------------------------------- actions de la fiche série
  function renderSeriesActions(seriesId, el) {
    if (!el) return;
    const local = seriesId.startsWith("local-");
    const edition = S.data.editions.find((e) => e.series_id === seriesId);
    el.innerHTML = `<details class="mt"><summary class="muted">Gérer la série</summary><div class="toolbar mt-s">
      ${local ? `<form class="toolbar" data-add-volume><input name="isbn" maxlength="20" placeholder="ISBN (facultatif)" inputmode="numeric">
          <input name="release_date" type="date" aria-label="Date de sortie">
          <label class="facet check"><input type="checkbox" name="owned" checked> possédé</label>
          <button class="btn small primary">＋ Nouveau tome</button></form>` : ""}
      <button class="btn small" data-remove>Retirer de ma collection</button>
      ${local ? '<button class="btn small ghost danger" data-delete>Supprimer la série</button>' : ""}</div>
      <p class="muted">${local ? "Série créée ici." : "Série issue d'une source externe : le retrait est local et survit aux synchronisations."}</p></details>`;
    $("[data-add-volume]", el)?.addEventListener("submit", (e) => {
      e.preventDefault();
      const f = new FormData(e.target);
      guarded(e.submitter, async () => {
        const r = await send(`/api/local/editions/${edition.id}/volumes`, "POST", {
          isbn: f.get("isbn") || null, release_date: f.get("release_date") || null, owned: f.get("owned") === "on" });
        await afterChange(`Tome ${r.number} ajouté.`, seriesId);
      });
    });
    $("[data-remove]", el).addEventListener("click", (e) => guarded(e.target, async () => {
      if (!confirm("Retirer cette série (et ses tomes) de votre collection ?")) return;
      await send(`/api/series/${seriesId}/remove`, "POST", {});
      await reload(); refreshOutbox();
      openDialog(`<h2>Série retirée</h2><p class="muted">Elle n'apparaît plus dans votre collection. À reporter sur vos autres outils : voir ⇄ en haut.</p>
        <div class="toolbar"><button class="btn primary" data-undo>Annuler</button><button class="btn" data-close>Fermer</button></div>`);
      $("[data-undo]").addEventListener("click", (ev) => guarded(ev.target, async () => {
        await send(`/api/series/${seriesId}/restore`, "POST", {}); await afterChange("Retrait annulé.", seriesId);
      }));
    }));
    $("[data-delete]", el)?.addEventListener("click", (e) => guarded(e.target, async () => {
      if (!confirm("Supprimer définitivement cette série, ses tomes et vos notes associées ?")) return;
      await send(`/api/local/series/${seriesId}`, "DELETE");
      await afterChange("Série supprimée.");
    }));
  }

  // ---------------------------------------------------------------- « À reporter » (propagation assistée)
  async function refreshOutbox() {
    const chip = $("#outbox-chip");
    if (!chip) return;
    const items = await getJSON("/api/outbox").catch(() => []);
    chip.hidden = !items.length;
    chip.textContent = `⇄ ${items.length}`;
    chip.title = `${plural(items.length, "changement")} à reporter sur vos autres outils`;
  }

  async function openOutbox() {
    const items = await getJSON("/api/outbox");
    openDialog(`
      <div class="dialog-head"><div><h2>À reporter sur vos autres outils</h2>
        <p class="muted">Changements faits dans MangaTrack. Ouvrez chaque outil, reportez, puis cochez ✓.</p></div>
        <button class="btn ghost small close" data-close aria-label="Fermer">✕</button></div>
      ${items.length ? `<div class="outbox">${items.map((i) => `<div class="outbox-item">
          <div><span class="badge accent">${esc(i.action_label)}</span> <strong>${esc(i.label)}</strong>${i.detail ? ` <span class="muted">· ${esc(i.detail)}</span>` : ""}
            <br><span class="muted">${dfr(i.created_at)}${i.done.length ? ` · déjà fait : ${esc(i.done.join(", "))}` : ""}</span></div>
          <div class="toolbar">${i.links.map((l) => `<span class="split"><a class="btn small" href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.name)} ↗</a><button class="btn small ghost" data-done="${i.id}" data-tool="${esc(l.tool)}" title="Reporté sur ${esc(l.name)}">✓</button></span>`).join("")}
            <button class="btn small ghost" data-done="${i.id}" title="Tout marquer comme fait">Tout fait</button></div></div>`).join("")}</div>`
        : '<p class="empty">Rien à reporter. 🎉</p>'}
      <p class="muted">Outils listés : Réglages → Sources et connecteurs.</p>`);
    $("#dialog-body").querySelectorAll("[data-done]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
      await send(`/api/outbox/${b.dataset.done}/done`, "POST", { tool: b.dataset.tool || null });
      await refreshOutbox(); openOutbox();
    })));
  }

  // ---------------------------------------------------------------- réglages : sources et connecteurs
  async function renderSourcesCard(el) {
    if (!el) return;
    const s = await getJSON("/api/sources").catch(() => null);
    if (!s || !el.isConnected) return;
    const mc = s.mangacollec, c = s.counts;
    const tools = S.data.settings.tools || [];
    el.innerHTML = `<h2>Import et export</h2>
      <p class="muted">MangaTrack est la référence de votre collection ; les autres sites sont des connecteurs facultatifs.
        Saisies locales : ${plural(c.local_follows, "édition suivie")}, ${plural(c.local_possessions, "tome possédé")}, ${plural(c.local_series, "série créée")}.</p>
      <div class="source-row" ${mc.enabled || c.mangacollec_possessions ? "" : "hidden"}><div><strong>Connecteur MangaCollec</strong> ${mc.enabled ? '<span class="badge good">actif</span>' : '<span class="badge">désactivé</span>'}
          <br><span class="muted">${mc.user ? `profil ${esc(mc.user)}` : "pas de profil"} · ${plural(c.mangacollec_possessions, "tome")} · synchro ${dfr(mc.last_sync)}</span></div>
        <div class="toolbar">${mc.enabled ? '<button class="btn small" data-mc="false">Désactiver</button>' : '<button class="btn small" data-mc="true">Activer</button>'}
          <button class="btn small primary" data-adopt title="Copie suivis et possessions dans la collection locale">Adopter en local</button></div></div>
      <p class="muted" ${mc.enabled || c.mangacollec_possessions ? "" : "hidden"}>« Adopter » copie tout en local : vous pouvez ensuite désactiver MangaCollec sans rien perdre (le catalogue public des séries reste utilisé pour les nouveaux tomes).</p>
      <h3 class="mt">Importer</h3>
      <div class="toolbar"><label class="btn small">Fichier CSV / Excel<input type="file" accept=".csv,.txt,.xlsx" data-import-file hidden></label>
        <label class="facet check"><input type="checkbox" data-import-create checked> créer les séries inconnues</label></div>
      <p class="muted">Colonnes reconnues : Série, Tome, ISBN, Possédé (oui/non), Éditeur — par exemple un export d'un autre site ou votre tableur.</p>
      <form class="toolbar" data-import-isbn><textarea name="text" rows="2" placeholder="Liste d'ISBN (un par ligne) : tomes possédés"></textarea><button class="btn small">Importer les ISBN</button></form>
      <div id="import-report">${lastImportReport}</div>
      <div class="toolbar mt"><button class="btn small" data-export-csv>⤓ Exporter toute la collection (CSV réimportable)</button></div>
      ${s.imports.length ? `<details class="mt-s"><summary class="muted">Historique (${s.imports.length})</summary>${s.imports.map((i) => `<p class="muted">${dfr(i.at)} · ${esc(i.label)} : ${esc(i.summary)}</p>`).join("")}</details>` : ""}
      <h3 class="mt">Autres outils où reporter vos changements</h3>
      <form data-tools>${tools.map((t, i) => `<div class="tool-row" data-tool-row="${i}">
          <label class="facet check"><input type="checkbox" name="active" ${t.active ? "checked" : ""}></label>
          <input name="name" value="${esc(t.name)}" maxlength="60" aria-label="Nom"><input name="url" value="${esc(t.url)}" maxlength="500" aria-label="Lien ({query} = titre)">
          <input name="id" value="${esc(t.id)}" type="hidden"></div>`).join("")}
        <div class="toolbar"><button class="btn small" type="button" data-add-tool>＋ Outil</button><button class="btn small primary">Enregistrer</button></div>
        <p class="muted"><code>{query}</code> = titre de la série (lien de recherche de l'outil) ; <code>{mangacollec}</code> = page MangaCollec de la série.</p></form>`;
    el.querySelectorAll("[data-mc]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
      if (b.dataset.mc === "false" && !confirm("Désactiver MangaCollec ? Sans « Adopter » au préalable, ses tomes disparaissent de la collection (réversible).")) return;
      await send("/api/sources/mangacollec", "PUT", { enabled: b.dataset.mc === "true" });
      await reload(); renderSourcesCard(el);
    })));
    $("[data-adopt]", el).addEventListener("click", (e) => guarded(e.target, async () => {
      const r = await send("/api/sources/mangacollec/adopt", "POST", {});
      toast(`Adopté : ${r.summary}.`); await reload(); renderSourcesCard(el);
    }));
    const report = (r) => {
      // Conservé : le rechargement qui suit l'import redessine cette rubrique.
      lastImportReport = `<p class="${r.unmatched_count || r.conflicts_count ? "warn" : "good"}">${esc(r.summary)}${r.created.length ? ` · créées : ${esc(r.created.slice(0, 8).join(", "))}` : ""}</p>
        ${r.unmatched.length ? `<p class="muted">Non reconnus : ${esc(r.unmatched.slice(0, 15).join(" · "))}</p>` : ""}
        ${r.conflicts?.length ? `<p class="muted">Conflits non appliqués : ${esc(r.conflicts.slice(0, 15).join(" · "))}</p>` : ""}`;
      $("#import-report", el).innerHTML = lastImportReport;
    };
    // Aperçu d'abord (aucune écriture), puis confirmation explicite.
    const previewThen = (r, apply) => {
      const box = $("#import-report", el);
      box.innerHTML = `<div class="card import-preview"><h3>Aperçu de l'import — rien n'est encore enregistré</h3>
        <ul class="plain">
          <li><strong>${r.added}</strong> tome(s) deviendront possédés · ${r.already} déjà possédé(s)</li>
          ${r.to_create?.length ? `<li><strong>${r.to_create.length}</strong> série(s) créée(s) : ${esc(r.to_create.slice(0, 8).map((c) => `${c.title} (${c.volumes} t., dont ${c.owned} possédé${c.owned > 1 ? "s" : ""})`).join(", "))}</li>` : ""}
          ${r.unmatched_count ? `<li class="warn">${r.unmatched_count} ligne(s) non reconnue(s) : ${esc(r.unmatched.slice(0, 10).join(" · "))}</li>` : ""}
          ${r.conflicts_count ? `<li class="warn">${r.conflicts_count} conflit(s) : ${esc(r.conflicts.slice(0, 10).join(" · "))}</li>` : ""}
        </ul>
        ${r.conflicts_count ? `<label class="check"><input type="checkbox" data-unown> Appliquer aussi les ${r.conflicts_count} « non possédé » (retire ces tomes de la collection)</label>` : ""}
        <div class="toolbar"><button class="btn primary" type="button" data-import-apply>Importer</button><button class="btn ghost" type="button" data-import-cancel>Annuler</button></div></div>`;
      $("[data-import-cancel]", box).addEventListener("click", () => { box.innerHTML = ""; });
      $("[data-import-apply]", box).addEventListener("click", (e) => guarded(e.target, async () => {
        report(await apply(Boolean($("[data-unown]", box)?.checked))); await reload(); refreshOutbox();
      }));
    };
    $("[data-import-file]", el).addEventListener("change", (e) => guarded(null, async () => {
      const file = e.target.files[0];
      if (!file) return;
      const create = $("[data-import-create]", el).checked;
      const xlsx = file.name.toLowerCase().endsWith(".xlsx");
      const body = xlsx ? await file.arrayBuffer() : await file.text();
      const run = (extra) => api(`/api/import/${xlsx ? "xlsx" : "csv"}?create=${create}&name=${encodeURIComponent(file.name)}${extra}`, {
        method: "POST", body, headers: { "Content-Type": xlsx ? "application/octet-stream" : "text/csv" } }).then((x) => x.json());
      previewThen(await run("&preview=true"), (unown) => run(unown ? "&allow_unown=true" : ""));
      e.target.value = "";
    }));
    $("[data-import-isbn]", el).addEventListener("submit", (e) => {
      e.preventDefault();
      const text = new FormData(e.target).get("text");
      guarded(e.submitter, async () => {
        previewThen(await send("/api/import/isbn?preview=true", "POST", { text }), () => send("/api/import/isbn", "POST", { text }));
      });
    });
    $("[data-export-csv]", el).addEventListener("click", (e) => guarded(e.target, async () => download(await api("/api/export/collection.csv"), "collection.csv")));
    $("[data-add-tool]", el).addEventListener("click", () => {
      S.data.settings.tools = [...tools, { id: `outil${tools.length + 1}`, name: "Nouvel outil", url: "https://", active: true }];
      renderSourcesCard(el);
    });
    $("[data-tools]", el).addEventListener("submit", (e) => {
      e.preventDefault();
      const list = [...el.querySelectorAll("[data-tool-row]")].map((row) => ({
        id: $("[name=id]", row).value, name: $("[name=name]", row).value.trim(), url: $("[name=url]", row).value.trim(),
        active: $("[name=active]", row).checked })).filter((t) => t.name && t.url.length > 8);
      guarded(e.submitter, async () => {
        S.data.settings = await send("/api/settings", "PUT", { tools: list });
        toast("Outils enregistrés."); refreshOutbox();
      });
    });
  }

  // ---------------------------------------------------------------- scan d'un ISBN inconnu
  async function identifyAndCreate(isbn) {
    toast("Identification de l'ISBN…");
    const { result } = await getJSON(`/api/isbn/${encodeURIComponent(isbn)}/identify`);
    if (!result) { openAddSeries({ manual: true, isbn }); toast("ISBN inconnu des bases publiques : saisie manuelle."); return; }
    openAddSeries({ query: result.series_guess, isbn, publisher: result.publisher, cover: result.cover });
  }

  return { openAddSeries, renderSeriesActions, refreshOutbox, openOutbox, renderSourcesCard, identifyAndCreate };
})();
