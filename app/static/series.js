/* Fiches série et édition : une même grille de tomes montre la possession (remplissage)
   et la lecture (coche). Mode « Collection » : un clic ouvre la fiche du tome. Mode
   « Lecture » (façon « vu jusqu'ici ») : un clic sur le tome N marque 1→N lus ; un clic
   sur un tome déjà lu le marque non lu, ainsi que les suivants. Chargé après app.js. */
"use strict";

S.gridMode = S.gridMode || "collection";
S.sheet = null; // dernière fiche ouverte, rouverte après une action

function gridModeBar(stats) {
  return `<div class="grid-mode" role="group" aria-label="Mode de la grille">
    <div class="segmented"><button type="button" data-grid-mode="collection" aria-pressed="${S.gridMode === "collection"}">Collection</button>
      <button type="button" data-grid-mode="lecture" aria-pressed="${S.gridMode === "lecture"}">Lecture</button></div>
    <span class="muted hint">${S.gridMode === "lecture"
      ? "Touchez le dernier tome lu : les précédents sont marqués lus. Retouchez un tome lu pour l'annuler."
      : "Touchez un tome pour sa fiche."}</span>
    ${stats ? `<span class="badge">${stats}</span>` : ""}</div>`;
}

function decorateSheet(stats) {
  const body = $("#dialog-body");
  if (!body || $(".grid-mode", body)) return;
  const anchor = $(".legend", body) || $(".vol-grid", body);
  if (!anchor) return;
  anchor.insertAdjacentHTML("beforebegin", gridModeBar(stats));
  body.querySelectorAll(".vol-grid").forEach((g) => g.classList.toggle("reading-mode", S.gridMode === "lecture"));
  body.querySelectorAll("[data-grid-mode]").forEach((b) => b.addEventListener("click", () => {
    S.gridMode = b.dataset.gridMode;
    reopenSheet();
  }));
}

function reopenSheet() {
  if (!S.sheet) return;
  if (S.sheet.type === "series") openSeries(S.sheet.id); else openEdition(S.sheet.id);
}

// « to_read » = tomes possédés non lus (null si aucune lecture saisie : tous à lire).
const readStats = (editions) => {
  const read = editions.reduce((a, e) => a + (e.read_count || 0), 0);
  const toRead = editions.reduce((a, e) => a + (e.to_read ?? e.owned), 0);
  return `${read} lu${read > 1 ? "s" : ""} · ${toRead} à lire`;
};

const _openSeriesV2 = openSeries;
openSeries = function openSeriesV3(seriesId) { // eslint-disable-line no-global-assign
  S.sheet = { type: "series", id: seriesId };
  _openSeriesV2(seriesId);
  decorateSheet(readStats(S.data.editions.filter((e) => e.series_id === seriesId)));
};

const _openEditionV3 = openEdition;
openEdition = function openEditionGrid(id) { // eslint-disable-line no-global-assign
  S.sheet = { type: "edition", id };
  _openEditionV3(id);
  const e = S.data.editionsById[id];
  if (e) decorateSheet(readStats([e]));
};

// Clic sur un tome en mode Lecture : intercepté avant l'ouverture de la fiche du tome.
document.addEventListener("click", (event) => {
  const button = event.target.closest("#dialog .vol-grid.reading-mode [data-vol]");
  if (!button) return;
  event.preventDefault();
  event.stopImmediatePropagation();
  const v = S.data.volumesById[button.dataset.vol];
  if (!v) return;
  guarded(button, async () => {
    const read = !v.read;
    const r = await send(`/api/volumes/${encodeURIComponent(v.id)}/read-until`, "POST", { read });
    toast(read ? `Lu jusqu'au tome ${v.number} (${r.changed} marqué${r.changed > 1 ? "s" : ""})` : `Tome ${v.number} et suivants : non lus`);
    await reload();
    reopenSheet();
  });
}, true);
