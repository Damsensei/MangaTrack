/* MangaCollec Addon — fonctions « collectionneur » v2.
   Chargé avant app.js ; n'utilise les fonctions d'app.js (S, $, esc, eur, send…) qu'à l'exécution. */
"use strict";

const Features = (() => {
  const JP_STATUS = { FINISHED: "terminée au Japon", RELEASING: "en cours au Japon", HIATUS: "en pause au Japon",
    CANCELLED: "arrêtée au Japon", NOT_YET_RELEASED: "pas encore parue au Japon" };
  const SPECIALS = ["Édition originale (EO)", "Collector", "Dédicacé", "Ex-libris", "Coffret", "Édition limitée", "Variant"];
  const ownedSeriesNames = () => new Set(S.data.editions.map((e) => norm(e.series)));

  // ---------------------------------------------------------------- fiche série : infos
  async function loadSeriesInfo(seriesId, el, refresh = false) {
    if (!el) return;
    let info;
    try {
      info = await getJSON(`/api/series/${seriesId}/info${refresh ? "?refresh=true" : ""}`);
    } catch (error) { el.innerHTML = `<p class="muted">Infos indisponibles : ${esc(error.message)}</p>`; return; }
    if (!el.isConnected) return; // fiche fermée entre-temps
    const a = info.anilist, w = info.wiki, p = info.personal || {};
    const eds = S.data.editions.filter((e) => e.series_id === seriesId);
    const frReleased = Math.max(0, ...eds.flatMap((e) => (S.data.volumesByEdition[e.id] || [])
      .filter((v) => v.state !== "a_paraitre").map((v) => v.number || 0)));
    const owned = ownedSeriesNames();
    const uncertain = a && a.match < 0.75 && !info.manual;
    el.innerHTML = `
      ${a ? `<div class="info-facts">
          ${a.score ? `<span class="score" title="Note moyenne AniList">★ ${a.score}<small>/100</small></span>` : ""}
          <span>${fmtN(a.popularity || 0)} lecteurs AniList</span>
          ${a.status ? `<span>${esc(JP_STATUS[a.status] || a.status)}</span>` : ""}
          ${a.volumes ? `<span>Japon : <strong>${a.volumes}</strong> tomes${frReleased ? ` · France : <strong>${frReleased}</strong> parus${a.volumes > frReleased ? ` → <strong class="accent">${a.volumes - frReleased} à venir</strong>` : ""}` : ""}</span>` : ""}
          ${a.years?.[0] ? `<span>${a.years[0]}${a.years[1] && a.years[1] !== a.years[0] ? `–${a.years[1]}` : ""}</span>` : ""}
        </div>
        <div class="chips">${[...a.genres, ...a.tags.slice(0, 6)].map((g) => `<span class="badge">${esc(g)}</span>`).join(" ")}</div>
        ${uncertain ? `<p class="warn">Correspondance AniList incertaine (« ${esc(a.title)} ») : vérifier ou corriger ci-dessous.</p>` : ""}` : '<p class="muted">Aucune correspondance AniList trouvée : la coller ci-dessous si vous la connaissez.</p>'}
      ${w?.extract ? `<p class="synopsis">${esc(w.extract)} <a href="${esc(w.url)}" target="_blank" rel="noopener">Wikipédia ↗</a></p>`
        : a?.description_en ? `<details class="synopsis"><summary>Résumé (anglais, AniList)</summary><p>${esc(a.description_en)}</p></details>` : ""}
      <form class="personal-form" data-personal>
        <label>Ma note <select name="rating"><option value="">—</option>${Array.from({ length: 11 }, (_, i) => `<option value="${i}" ${p.rating === i ? "selected" : ""}>${i}/10${i === 10 ? " ♥" : ""}</option>`).join("")}</select></label>
        <label class="grow">Mon avis <input name="note" maxlength="4000" value="${esc(p.note || "")}" placeholder="Pourquoi j'aime (ou pas)…"></label>
        <button class="btn small">Enregistrer</button></form>
      ${a?.recommendations?.length ? `<h3 class="mt">Les fans de cette série aiment aussi</h3>
        <div class="reco-strip">${a.recommendations.slice(0, 8).map((r) => {
          const has = r.titles.some((t) => owned.has(norm(t)));
          return `<a class="reco" href="${esc(r.url)}" target="_blank" rel="noopener">
            ${r.cover ? `<img src="${esc(r.cover)}" alt="" loading="lazy" referrerpolicy="no-referrer">` : '<span class="shop-noimg"></span>'}
            <span class="shop-title">${esc(r.title)}</span>
            <span class="muted">${r.score ? `★ ${r.score}` : ""} · ${r.rating} votes</span>
            ${has ? '<span class="badge good">✓ dans la collection</span>' : ""}</a>`;
        }).join("")}</div>` : ""}
      <details class="mt-s"><summary class="muted">Sources et correction</summary>
        <form class="toolbar" data-anilist>
          <input name="url" placeholder="Lien AniList correct (https://anilist.co/manga/…)" value="${a && info.manual ? esc(a.url) : ""}">
          <button class="btn small">Corriger</button>
          ${info.manual ? '<button class="btn small ghost" type="button" data-anilist-auto>Recherche automatique</button>' : ""}
          <button class="btn small ghost" type="button" data-info-refresh>Actualiser</button>
          ${a ? `<a class="btn small ghost" href="${esc(a.url)}" target="_blank" rel="noopener">AniList ↗</a>` : ""}
        </form>
        ${info.errors?.length ? `<p class="muted">${esc(info.errors.join(" · "))}</p>` : ""}
        <p class="muted">Données : AniList (communauté internationale) et Wikipédia FR, mises en cache 30 jours.</p></details>`;
    $("[data-personal]", el).addEventListener("submit", (e) => {
      e.preventDefault();
      const f = new FormData(e.target);
      guarded(e.submitter, async () => {
        await send(`/api/series/${seriesId}/personal`, "PUT", { rating: f.get("rating") === "" ? null : Number(f.get("rating")), note: f.get("note") || null });
        await reload(); toast("Note enregistrée.");
      });
    });
    $("[data-anilist]", el).addEventListener("submit", (e) => {
      e.preventDefault();
      const url = new FormData(e.target).get("url").trim();
      guarded(e.submitter, async () => { await send(`/api/series/${seriesId}/anilist`, "PUT", { url: url || null }); loadSeriesInfo(seriesId, el); });
    });
    $("[data-anilist-auto]", el)?.addEventListener("click", (e) => guarded(e.target, async () => {
      await send(`/api/series/${seriesId}/anilist`, "PUT", { anilist_id: null }); loadSeriesInfo(seriesId, el);
    }));
    $("[data-info-refresh]", el).addEventListener("click", () => { el.innerHTML = '<p class="muted">Actualisation…</p>'; loadSeriesInfo(seriesId, el, true); });
  }

  // ---------------------------------------------------------------- tome : mon exemplaire
  async function loadVolumePersonal(volumeId, v, el) {
    if (!el) return;
    const data = await getJSON(`/api/volumes/${volumeId}/personal`).catch(() => null);
    if (!data || !el.isConnected) return;
    const n = data.notes || {};
    const loan = data.loans.find((l) => !l.returned_at);
    const best = data.price_history.reduce((m, h) => (m == null || h.price < m.price ? h : m), null);
    const owned = v.state === "possede";
    el.innerHTML = `
      <h3 class="mt">Mon exemplaire</h3>
      <div class="toolbar">
        <span class="badge ${owned ? "good" : "accent"}">${owned ? "✓ Possédé" : "Non possédé"}${data.local_owned !== null ? " (saisi ici)" : ""}</span>
        ${owned ? '<button class="btn small" data-own="false">Je ne l\'ai plus</button>' : '<button class="btn small primary" data-own="true">✓ Je l\'ai</button>'}
        ${data.local_owned !== null ? '<button class="btn small ghost" data-own="reset">↺ Comme MangaCollec</button>' : ""}
      </div>
      <form class="form-grid" data-notes>
        <label>Prix payé (€)<input name="paid_price" type="number" step="0.01" min="0" value="${n.paid_price ?? ""}"></label>
        <label>Date d'achat<input name="purchase_date" type="date" value="${esc(n.purchase_date || "")}"></label>
        <label>Acheté chez<input name="shop" maxlength="100" value="${esc(n.shop || "")}" list="shop-names"></label>
        <label>État<select name="condition">${["", "neuf", "très bon", "bon", "moyen", "abîmé"].map((c) => `<option ${n.condition === c ? "selected" : ""} value="${c}">${c || "—"}</option>`).join("")}</select></label>
        <label>Particularités<input name="special" maxlength="200" value="${esc(n.special || "")}" list="specials" placeholder="EO, collector, dédicace…"></label>
        <label>Emplacement<input name="location" maxlength="100" value="${esc(n.location || "")}" placeholder="Étagère 3, carton B…"></label>
        <label class="full">Note<input name="note" maxlength="2000" value="${esc(n.note || "")}"></label>
        <div><button class="btn small primary">Enregistrer</button></div>
        <datalist id="specials">${SPECIALS.map((s) => `<option value="${esc(s)}">`).join("")}</datalist>
        <datalist id="shop-names">${S.data.settings.shops.map((s) => `<option value="${esc(s.name)}">`).join("")}<option value="Librairie"><option value="Convention / salon"></datalist>
      </form>
      ${owned ? `<h3 class="mt">Prêt</h3>${loan
        ? `<div class="toolbar"><span>📕 Prêté à <strong>${esc(loan.borrower)}</strong> depuis le ${dfr(loan.lent_at)}</span><button class="btn small" data-return="${loan.id}">Rendu</button></div>`
        : `<form class="toolbar" data-lend><input name="borrower" maxlength="100" placeholder="Prêter à…" required><button class="btn small">Prêter</button>
            <button class="btn small ghost" type="button" data-lend-series title="Prêter tous les tomes possédés de cette édition">Toute l'édition</button></form>`}` : ""}
      ${data.price_history.length ? `<h3 class="mt">Historique des prix</h3>
        <p class="muted">Meilleur prix vu : <strong>${eur(best.price)}</strong> (${esc(best.shop)}, ${dfr(best.fetched_at)})</p>
        <div class="price-history">${data.price_history.slice(0, 10).map((h) => `<span>${dfr(h.fetched_at)} · ${esc(h.shop)} · <strong>${eur(h.price)}</strong></span>`).join("")}</div>` : ""}`;
    el.querySelectorAll("[data-own]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
      const value = b.dataset.own === "reset" ? null : b.dataset.own === "true";
      await send(`/api/volumes/${volumeId}/owned`, "PUT", { owned: value });
      await reload(); openVolume(volumeId); toast("Collection mise à jour (dans l'addon).");
    })));
    $("[data-notes]", el).addEventListener("submit", (e) => {
      e.preventDefault();
      const f = Object.fromEntries(new FormData(e.target));
      f.paid_price = f.paid_price === "" ? null : Number(f.paid_price);
      guarded(e.submitter, async () => { await send(`/api/volumes/${volumeId}/personal`, "PUT", f); await reload(); toast("Exemplaire enregistré."); });
    });
    $("[data-return]", el)?.addEventListener("click", (e) => guarded(e.target, async () => {
      await send(`/api/loans/${e.target.dataset.return}/return`, "POST", {}); await reload(); openVolume(volumeId);
    }));
    const lend = (ids, borrower, button) => guarded(button, async () => {
      const r = await send("/api/loans", "POST", { borrower, volume_ids: ids });
      await reload(); openVolume(volumeId); toast(`${plural(r.added, "tome")} prêté${r.added > 1 ? "s" : ""}.`);
    });
    $("[data-lend]", el)?.addEventListener("submit", (e) => { e.preventDefault(); lend([volumeId], new FormData(e.target).get("borrower"), e.submitter); });
    $("[data-lend-series]", el)?.addEventListener("click", (e) => {
      const borrower = $("[data-lend] input", el).value.trim();
      if (!borrower) { toast("Indiquer à qui."); return; }
      lend((S.data.volumesByEdition[v.edition_id] || []).filter((x) => x.state === "possede").map((x) => x.id), borrower, e.target);
    });
  }

  // ---------------------------------------------------------------- idées : communauté
  async function renderCommunity(root) {
    root.innerHTML = `
      ${pageHead("Idées", "Ce que recommandent les lecteurs qui aiment les mêmes séries que vous (votes de la communauté AniList).")}
      <div class="view-controls">${segmented("ideatab", IDEA_TABS, S.ideaTab)}
        <label class="facet check"><input type="checkbox" data-only-fr ${S.onlyFr ? "checked" : ""}> Seulement les séries trouvées sur MangaCollec</label></div>
      <div id="community"><p class="empty">Chargement…</p></div>`;
    root.querySelectorAll("[data-ideatab]").forEach((b) => b.addEventListener("click", () => { S.ideaTab = b.dataset.ideatab; render(); }));
    $("[data-only-fr]", root).addEventListener("change", (e) => { S.onlyFr = e.target.checked; render(); });
    const box = $("#community", root);
    let data, state;
    try {
      [data, state] = await Promise.all([S.community || getJSON("/api/recommendations"), getJSON("/api/enrich")]);
    } catch (error) { box.innerHTML = `<p class="empty">${esc(error.message)}</p>`; return; }
    S.community = data;
    const items = data.items.filter((i) => !S.onlyFr || i.in_mangacollec);
    const t = data.taste;
    box.innerHTML = `
      <section class="card">
        <div class="card-head"><h3>Votre profil de lecteur</h3>
          <button class="btn small" data-enrich ${state.running ? "disabled" : ""}>${state.running ? `Analyse ${state.done}/${state.total}…` : "Analyser ma collection"}</button></div>
        <p class="muted">${fmtN(t.enriched)} série(s) analysée(s) sur ${fmtN(t.collection)}. Notez vos séries (fiche série → Ma note) : une série notée 8-10 pèse plus, 0 l'exclut.</p>
        <div class="chips">${t.genres.map((g) => `<span class="badge accent">${esc(g.label)}</span>`).join(" ")}${t.tags.slice(0, 8).map((g) => `<span class="badge">${esc(g.label)}</span>`).join(" ")}</div>
      </section>
      ${items.length ? `<div class="cards mt">${items.slice(0, S.limits.reco || 48).map((i) => `
        <article class="card sugg">${i.cover ? `<img src="${esc(i.cover)}" alt="" loading="lazy" referrerpolicy="no-referrer">` : '<span class="cover"></span>'}
          <div><div class="title">${esc(i.title)}</div>
            <div class="muted">${i.score ? `★ ${i.score}/100 · ` : ""}${esc(i.genres.slice(0, 3).join(", "))}${i.country && i.country !== "JP" ? ` · ${esc({ KR: "manhwa", CN: "manhua" }[i.country] || i.country)}` : ""}</div>
            <p class="reasons">Les fans de <strong>${esc(i.because.slice(0, 3).join(", "))}</strong>${i.because.length > 3 ? ` et ${i.because.length - 3} autre(s)` : ""} l'adorent.</p>
            ${i.in_mangacollec ? '<span class="badge good">Édité en France (MangaCollec)</span>' : '<span class="badge">Pas trouvé dans le catalogue local</span>'}</div>
          <div class="actions">
            ${i.series_id ? `<button class="btn small primary" data-reco-todo="${i.anilist_id}">＋ À la liste</button>
              <a class="btn small" href="${mcLink("series", i.series_id)}" target="_blank" rel="noopener">MangaCollec ↗</a>`
              : `<a class="btn small" href="https://www.google.com/search?${new URLSearchParams({ q: `site:mangacollec.com ${i.title}` })}" target="_blank" rel="noopener">Chercher en France ↗</a>`}
            <a class="btn small ghost" href="${esc(i.url)}" target="_blank" rel="noopener">AniList ↗</a></div></article>`).join("")}</div>
        ${items.length > (S.limits.reco || 48) ? '<div class="more"><button class="btn" data-more-reco>Afficher plus</button></div>' : ""}`
        : '<p class="empty">Pas encore de recommandations : lancez « Analyser ma collection » (≈ 1 série par seconde).</p>'}`;
    $("[data-enrich]", box).addEventListener("click", (e) => guarded(e.target, async () => {
      await send("/api/enrich", "POST", {});
      toast("Analyse lancée ; les recommandations s'affinent au fur et à mesure.");
      const poll = setInterval(async () => {
        const s = await getJSON("/api/enrich").catch(() => ({ running: false }));
        if (!s.running) { clearInterval(poll); S.community = null; if (S.view === "suggestions") render(); }
        else if (e.target.isConnected) e.target.textContent = `Analyse ${s.done}/${s.total}…`;
      }, 2500);
    }));
    $("[data-more-reco]", box)?.addEventListener("click", () => { S.limits.reco = (S.limits.reco || 48) + 48; render(); });
    box.querySelectorAll("[data-reco-todo]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
      const i = data.items.find((x) => String(x.anilist_id) === b.dataset.recoTodo);
      await send("/api/todos", "POST", { kind: "suggestion", ref_id: i.series_id, label: `${i.title} (recommandé)`, priority: 3,
        note: `Les fans de ${i.because.join(", ")} l'adorent` });
      await reloadTodos(); b.disabled = true; b.textContent = "Dans la liste";
    })));
  }

  // ---------------------------------------------------------------- scanner ISBN
  async function startScan() {
    const supported = "BarcodeDetector" in window && navigator.mediaDevices?.getUserMedia;
    openDialog(`
      <div class="dialog-head"><div><h2>Scanner un tome</h2><p class="muted">Visez le code-barres (EAN / ISBN) au dos du livre.</p></div>
        <button class="btn ghost small close" data-close aria-label="Fermer">✕</button></div>
      ${supported ? '<video class="scan-video" playsinline muted></video>' : '<p class="warn">Scanner non pris en charge par ce navigateur (Chrome/Edge sur Android recommandés) : saisir l\'ISBN.</p>'}
      <form class="toolbar mt" data-isbn><input name="isbn" inputmode="numeric" placeholder="ISBN (13 chiffres)" required><button class="btn primary">Vérifier</button></form>
      <div id="scan-result" class="mt"></div>`);
    const dialog = $("#dialog");
    let stream = null, timer = null;
    const stop = () => { clearInterval(timer); stream?.getTracks().forEach((t) => t.stop()); stream = null; };
    dialog.addEventListener("close", stop, { once: true });
    $("[data-isbn]").addEventListener("submit", (e) => { e.preventDefault(); lookup(new FormData(e.target).get("isbn")); });
    if (!supported) return;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
      const video = $(".scan-video");
      video.srcObject = stream;
      await video.play();
      const detector = new BarcodeDetector({ formats: ["ean_13", "ean_8", "upc_a"] });
      timer = setInterval(async () => {
        const codes = await detector.detect(video).catch(() => []);
        const isbn = codes.map((c) => c.rawValue).find((c) => /^97[89]\d{10}$/.test(c));
        if (isbn) { stop(); video.remove(); lookup(isbn); }
      }, 350);
    } catch (error) {
      $("#scan-result").innerHTML = `<p class="warn">Caméra indisponible (${esc(error.message)}). Autoriser la caméra (HTTPS requis) ou saisir l'ISBN.</p>`;
    }
  }

  async function lookup(raw) {
    const out = $("#scan-result");
    if (!out) return;
    out.innerHTML = '<p class="muted">Recherche…</p>';
    const r = await getJSON(`/api/isbn/${encodeURIComponent(raw)}`).catch((e) => ({ error: e.message }));
    if (r.error) { out.innerHTML = `<p class="warn">${esc(r.error)}</p>`; return; }
    if (!r.found) {
      out.innerHTML = `<div class="scan-card unknown"><strong>ISBN ${esc(r.isbn)}</strong><p>Inconnu de votre catalogue (série non suivie ou hors MangaCollec).</p>
        <div class="toolbar"><button class="btn primary" data-scan-prices>⌕ Comparer les prix</button>
        <a class="btn" href="https://www.google.com/search?${new URLSearchParams({ q: `site:mangacollec.com ${r.isbn}` })}" target="_blank" rel="noopener">Chercher la série ↗</a></div></div>`;
      $("[data-scan-prices]").addEventListener("click", () => {
        closeDialog(); Object.assign(S.shopSearch, { input: r.isbn, volume_id: null, data: null, pending: true }); location.hash = "boutiques"; if (S.view === "boutiques") render();
      });
      return;
    }
    const v = r.volume;
    const verdict = { possede: ["good", "✓ Vous l'avez déjà !"], manquant: ["accent", "Il vous manque : à prendre !"],
      a_paraitre: ["warn", "Pas encore sorti chez vous (à paraître)"], non_suivi: ["", "Série connue, édition non suivie"] }[v.state];
    out.innerHTML = `<div class="scan-card ${v.state}">${cover(v.image)}
      <div><span class="badge ${verdict[0]}">${verdict[1]}</span><br><strong>${esc(v.series)}</strong> t.${v.number ?? "?"}
        <span class="muted">${esc(v.edition)} · ${esc(v.publisher)} · ${eur(v.price_new)}</span>${v.loaned_to ? `<br>📕 prêté à ${esc(v.loaned_to)}` : ""}</div></div>
      <div class="toolbar mt">
        ${v.state !== "possede" ? '<button class="btn primary" data-scan-own>✓ Je viens de l\'acheter</button><button class="btn" data-scan-todo>＋ À la liste</button>' : ""}
        <button class="btn" data-scan-series>Fiche série</button><button class="btn ghost" data-scan-again>Scanner un autre</button></div>`;
    $("[data-scan-own]")?.addEventListener("click", (e) => guarded(e.target, async () => {
      await send(`/api/volumes/${v.id}/owned`, "PUT", { owned: true }); await reload(); toast("Ajouté à la collection."); lookup(raw);
    }));
    $("[data-scan-todo]")?.addEventListener("click", (e) => guarded(e.target, () => addVolumesToTodo([v.id])));
    $("[data-scan-series]").addEventListener("click", () => openSeries(r.series_id));
    $("[data-scan-again]").addEventListener("click", () => startScan());
  }

  // ---------------------------------------------------------------- liste cadeaux
  async function renderGiftCard(el) {
    if (!el) return;
    const g = await getJSON("/api/gift").catch(() => ({}));
    if (!el.isConnected) return;
    const url = g.token ? `${location.origin}/gift/${g.token}` : "";
    const count = S.todos.filter((t) => t.status === "a_acheter" && t.gift).length;
    el.innerHTML = `<div class="card-head"><h3>🎁 Liste cadeaux à partager</h3></div>
      <p class="muted">Une page en lecture seule, sans connexion, pour la famille et les amis : les éléments « À acheter » cochés 🎁 dans la liste (${plural(count, "idée")} actuellement), avec prix indicatif, ISBN et liens boutiques.</p>
      ${g.token ? `<form class="toolbar" data-gift-title><input name="title" maxlength="120" value="${esc(g.title)}" placeholder="Titre (ex. Idées cadeaux de Dams)"><button class="btn small">Renommer</button></form>
        <input class="full-input" readonly value="${esc(url)}" aria-label="Adresse de la liste cadeaux">
        <div class="toolbar mt"><button class="btn primary" data-gift-share>Partager</button><a class="btn" href="${esc(url)}" target="_blank" rel="noopener">Aperçu ↗</a>
          <button class="btn ghost" data-gift-action="create">Nouvelle adresse</button><button class="btn ghost" data-gift-action="disable">Désactiver</button></div>
        <p class="muted">Accessible à qui a le lien, sur le même réseau que le serveur (ou via votre accès distant).</p>`
        : '<button class="btn primary" data-gift-action="create">Créer la liste cadeaux</button>'}`;
    el.querySelectorAll("[data-gift-action]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
      await send("/api/gift", "POST", { action: b.dataset.giftAction }); renderGiftCard(el);
    })));
    $("[data-gift-title]", el)?.addEventListener("submit", (e) => {
      e.preventDefault();
      guarded(e.submitter, async () => { await send("/api/gift", "POST", { action: "title", title: new FormData(e.target).get("title") }); toast("Titre enregistré."); });
    });
    $("[data-gift-share]", el)?.addEventListener("click", async () => {
      if (navigator.share) { try { await navigator.share({ title: g.title || "Idées cadeaux mangas", url }); } catch { /* annulé */ } return; }
      try { await navigator.clipboard.writeText(url); toast("Lien copié."); } catch { $("input[readonly]", el).select(); }
    });
  }

  // ---------------------------------------------------------------- réglages
  async function renderSettingsCards(root) {
    const local = $("#local-card", root), enrichCard = $("#enrich-card", root), backupCard = $("#backup-card", root);
    const t = S.data.stats.totals;
    local.innerHTML = `<h2>Mode local (sans MangaCollec)</h2>
      <p class="muted">Suivre une série et cocher ses tomes directement ici : ces choix priment sur MangaCollec (${plural(t.local_changes, "saisie locale")}).
        Sans pseudo MangaCollec, l'addon fonctionne en 100 % local : seules les pages publiques des séries sont lues (tomes, dates, ISBN).</p>
      <form class="toolbar" data-add-series><input name="reference" placeholder="Lien MangaCollec d'une série (…/series/…)" required><button class="btn primary">Suivre cette série</button></form>
      <h3 class="mt">Prêts</h3><div id="loans-list"><p class="muted">Chargement…</p></div>`;
    $("[data-add-series]", local).addEventListener("submit", (e) => {
      e.preventDefault();
      guarded(e.submitter, async () => {
        const r = await send("/api/local/series", "POST", { reference: new FormData(e.target).get("reference").trim() });
        await reload(); toast(`« ${r.title} » suivie.`); openSeries(r.series_id);
      });
    });
    getJSON("/api/loans").then((loans) => {
      const active = loans.filter((l) => !l.returned_at);
      $("#loans-list", local).innerHTML = active.length ? `<div class="shop-list">${active.map((l) => `<div class="shop-row"><span><strong>${esc(l.label)}</strong> → ${esc(l.borrower)}</span>
        <span class="muted">depuis le ${dfr(l.lent_at)}</span><button class="btn small" data-return-loan="${l.id}">Rendu</button></div>`).join("")}</div>`
        : '<p class="muted">Aucun prêt en cours (prêter depuis la fiche d\'un tome).</p>';
      local.querySelectorAll("[data-return-loan]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
        await send(`/api/loans/${b.dataset.returnLoan}/return`, "POST", {}); await reload();
      })));
    }).catch(() => {});

    const state = await getJSON("/api/enrich").catch(() => ({}));
    enrichCard.innerHTML = `<h2>Infos et recommandations</h2>
      <p class="muted">Note, popularité, statut au Japon, genres et recommandations de la communauté (AniList), résumé (Wikipédia FR).
        Enrichissement automatique chaque nuit par lots de 40 séries ; ou tout de suite :</p>
      <button class="btn" data-enrich-now ${state.running ? "disabled" : ""}>${state.running ? `En cours ${state.done}/${state.total}` : "Analyser ma collection maintenant"}</button>`;
    $("[data-enrich-now]", enrichCard).addEventListener("click", (e) => guarded(e.target, async () => {
      await send("/api/enrich", "POST", {}); e.target.disabled = true; e.target.textContent = "Lancé…"; S.community = null;
    }));

    backupCard.innerHTML = `<h2>Sauvegardes</h2>
      <p class="muted">Tout ce qui est à vous (liste d'achats, notes, exemplaires, prêts, mode local, réglages) tient dans la sauvegarde personnelle.
        À ranger où vous voulez (Drive, NAS…). Sauvegarde automatique chaque nuit si un dossier <code>BACKUP_DIR</code> est monté.</p>
      <div class="toolbar"><button class="btn" data-bk="personal">⤓ Sauvegarde personnelle (.json)</button><button class="btn" data-bk="full">⤓ Base complète (.db)</button></div>
      <label class="mt">Restaurer une sauvegarde personnelle<input type="file" accept="application/json,.json" data-restore-file></label>`;
    backupCard.querySelectorAll("[data-bk]").forEach((b) => b.addEventListener("click", () => guarded(b, async () => {
      const path = b.dataset.bk === "full" ? "/api/backup/full.sqlite" : "/api/backup/personal.json";
      await download(await api(path), b.dataset.bk === "full" ? "mangacollec-addon.db" : "mangacollec-addon-perso.json");
    })));
    $("[data-restore-file]", backupCard).addEventListener("change", (e) => guarded(null, async () => {
      const file = e.target.files[0];
      if (!file || !confirm("Remplacer vos données personnelles par celles de ce fichier ?")) return;
      const r = await api("/api/backup/restore", { method: "POST", body: await file.text(), headers: { "Content-Type": "application/json" } }).then((x) => x.json());
      await Promise.all([reload(), reloadTodos()]);
      toast(`Restauré : ${Object.entries(r.restored).filter(([, n]) => n).map(([k, n]) => `${k} ${n}`).join(", ") || "rien"}.`);
    }));
  }

  return { loadSeriesInfo, loadVolumePersonal, renderCommunity, startScan, renderGiftCard, renderSettingsCards };
})();
