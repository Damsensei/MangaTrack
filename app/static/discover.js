/* Fiche découverte : une œuvre recommandée, sans quitter l'application — résumé, infos,
   pourquoi elle est proposée, où l'acheter (boutiques des Réglages) et liens externes.
   Données : GET /api/discover/{anilist_id} (connecteurs AniList / Wikipédia). */
"use strict";

const STATUS_JP = { FINISHED: "terminée au Japon", RELEASING: "en cours au Japon", NOT_YET_RELEASED: "pas encore parue", HIATUS: "en pause", CANCELLED: "annulée" };

async function openDiscover(anilistId) {
  openDialog('<div class="dialog-head"><div><h2>Chargement…</h2></div><button class="btn ghost small close" data-close aria-label="Fermer">✕</button></div>');
  let d;
  try { d = await getJSON(`/api/discover/${encodeURIComponent(anilistId)}`); } catch (error) {
    $("#dialog-body").innerHTML = `<div class="dialog-head"><div><h2>Fiche indisponible</h2><p class="muted">${esc(error.message)}</p>
      <p class="muted">Les fiches utilisent le connecteur AniList (et Wikipédia pour le résumé en français) : Réglages → Connecteurs.</p></div>
      <button class="btn ghost small close" data-close aria-label="Fermer">✕</button></div>`;
    $("#dialog-body [data-close]").addEventListener("click", closeDialog);
    return;
  }
  const reco = (S.community?.items || []).find((i) => String(i.anilist_id) === String(anilistId));
  const facts = [d.years.length ? d.years.join(" – ") : "", STATUS_JP[d.status] || "", d.volumes_jp ? `${d.volumes_jp} tomes au Japon` : "", d.score ? `★ ${d.score}/100` : ""].filter(Boolean);
  openDialog(`
    <div class="dialog-head">${cover(d.cover, "")}
      <div><h2>${esc(d.title)}</h2>${d.native ? `<p class="muted">${esc(d.native)}</p>` : ""}
        <p class="muted">${esc(facts.join(" · "))}</p>
        <p>${d.genres.map((g) => `<span class="badge">${esc(g)}</span>`).join(" ")}
          ${d.in_collection ? '<span class="badge good">Dans ma collection</span>' : d.series_id ? '<span class="badge accent">Édité en France</span>' : ""}</p></div>
      <button class="btn ghost small close" data-close aria-label="Fermer">✕</button></div>
    ${reco ? `<p class="reasons">Les fans de <strong>${esc(reco.because.slice(0, 3).join(", "))}</strong> l'adorent.</p>` : ""}
    <h3>Résumé</h3>
    ${d.summary ? `<p class="summary">${esc(d.summary)}</p><p class="muted">Source : ${esc(d.summary_source)}</p>` : '<p class="muted">Pas de résumé disponible (activez Wikipédia dans Réglages → Connecteurs pour un résumé en français).</p>'}
    ${d.tags.length ? `<p class="muted">${esc(d.tags.slice(0, 8).join(" · "))}</p>` : ""}
    <h3 class="mt">Où l'acheter</h3>
    <div class="chips">${d.shops.map((l) => `<a class="chip" href="${esc(l.url)}" target="_blank" rel="noopener noreferrer">${esc(l.name)} · ${esc(l.condition)} ↗</a>`).join("")}</div>
    <h3 class="mt">En savoir plus</h3>
    <div class="chips">${d.links.map((l) => `<a class="chip" href="${esc(l.url)}" target="_blank" rel="noopener noreferrer">${esc(l.name)} ↗</a>`).join("")}
      ${d.series_id && mcOn() ? `<a class="chip" href="${mcLink("series", d.series_id)}" target="_blank" rel="noopener">MangaCollec ↗</a>` : ""}</div>
    <div class="toolbar mt">
      ${d.in_collection ? `<button class="btn primary" type="button" data-discover-open="${esc(d.series_id)}">Ouvrir ma série</button>`
        : `<button class="btn primary" type="button" data-discover-add>＋ Ajouter à ma collection</button>
           <button class="btn" type="button" data-discover-todo>＋ À la liste d'envies</button>`}
    </div>`);
  const body = $("#dialog-body");
  $("[data-discover-open]", body)?.addEventListener("click", (e) => openSeries(e.target.dataset.discoverOpen));
  $("[data-discover-add]", body)?.addEventListener("click", () => { closeDialog(); Library.openAddSeries({ query: d.title }); });
  $("[data-discover-todo]", body)?.addEventListener("click", (e) => guarded(e.target, async () => {
    await send("/api/todos", "POST", { kind: d.series_id ? "suggestion" : "libre", ref_id: d.series_id || null, label: `${d.title} (découverte)`, priority: 3,
      note: reco ? `Les fans de ${reco.because.join(", ")} l'adorent` : "Découvrir" });
    await reloadTodos(); toast("Ajouté à la liste d'envies.");
  }));
}

document.addEventListener("click", (e) => {
  const trigger = e.target.closest("[data-discover]");
  if (!trigger) return;
  e.preventDefault();
  openDiscover(trigger.dataset.discover);
});
