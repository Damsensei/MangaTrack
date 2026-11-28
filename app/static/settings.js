/* Réglages : 5 rubriques nommées au lieu de 14 cartes à plat. Chaque réglage n'apparaît
   qu'à un seul endroit. Les cartes existantes sont rangées par leur titre (ou id) ; une
   carte inconnue va dans « Compte et appareil ». Chargé en dernier (enveloppe les autres). */
"use strict";

const SETTINGS_GROUPS = [
  { id: "collection", title: "Ma collection", hint: "Importer, exporter, sauvegarder, partager.",
    cards: ["sources-card", "Import et export", "backup-card", "Sauvegardes", "Données", "calendar-card", "Calendrier des sorties", "local-card", "Prêts"] },
  { id: "prix", title: "Prix et boutiques", hint: "Comment sont estimés vos tomes et où les acheter.",
    cards: ["Valorisation", "publisher-prices-card", "Prix par éditeur", "Boutiques"] },
  { id: "alertes", title: "Alertes", hint: "Sorties, nouveaux tomes, récapitulatif du budget.",
    cards: ["Alertes Discord"] },
  { id: "connecteurs", title: "Connecteurs", hint: "Sites et services externes, tous facultatifs.",
    cards: ["connectors-card", "Connecteurs externes", "Connecteur MangaCollec : synchronisation", "enrich-card", "Infos et recommandations"] },
  { id: "compte", title: "Compte et appareil", hint: "Mot de passe, intégrations, application mobile, apparence.",
    cards: ["Compte et intégrations", "install-card", "Application mobile", "appearance-card", "about-card"] },
];

const _reglagesGroups = VIEWS.reglages;
VIEWS.reglages = (root) => {
  _reglagesGroups(root);
  const grid = $(".grid", root);
  if (!grid) return;
  appendAppearanceCard(grid);
  appendAboutCard(grid);
  const cards = [...grid.querySelectorAll(":scope > section.card")];
  const groupOf = (card) => {
    const title = $(":scope > h2", card)?.textContent.trim();
    return SETTINGS_GROUPS.find((g) => g.cards.includes(card.id) || g.cards.includes(title)) || SETTINGS_GROUPS[4];
  };
  const nav = `<nav class="settings-nav" aria-label="Rubriques des réglages">${SETTINGS_GROUPS.map((g) =>
    `<a href="#reglages" data-settings-jump="${g.id}">${esc(g.title)}</a>`).join("")}</nav>`;
  const wrapper = document.createElement("div");
  wrapper.className = "settings-groups";
  for (const group of SETTINGS_GROUPS) {
    const section = document.createElement("section");
    section.className = "settings-group";
    section.id = `settings-${group.id}`;
    section.innerHTML = `<header><h2 class="group-title">${esc(group.title)}</h2><p class="muted">${esc(group.hint)}</p></header><div class="grid two settings"></div>`;
    const target = $(".grid", section);
    cards.filter((card) => groupOf(card) === group)
      .sort((a, b) => indexIn(group, a) - indexIn(group, b))
      .forEach((card) => target.append(card));
    if (target.children.length) wrapper.append(section);
  }
  grid.replaceWith(wrapper);
  wrapper.insertAdjacentHTML("beforebegin", nav);
  root.querySelectorAll("[data-settings-jump]").forEach((a) => a.addEventListener("click", (e) => {
    e.preventDefault();
    $(`#settings-${a.dataset.settingsJump}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
  }));
};

function indexIn(group, card) {
  const title = $(":scope > h2", card)?.textContent.trim();
  const i = group.cards.findIndex((k) => k === card.id || k === title);
  return i < 0 ? 99 : i;
}

function appendAboutCard(grid) {
  const card = document.createElement("section");
  card.className = "card";
  card.id = "about-card";
  const version = document.querySelector('meta[name="app-version"]')?.content || "?";
  card.innerHTML = `<h2>À propos</h2><p>MangaTrack <strong>${esc(version)}</strong></p>
    <p class="muted">Si une nouveauté n'apparaît pas après une mise à jour, comparez ce numéro avec celui de la page de connexion, puis rechargez (Ctrl+F5).</p>`;
  grid.append(card);
}

function appendAppearanceCard(grid) {
  const card = document.createElement("section");
  card.className = "card";
  card.id = "appearance-card";
  const current = window.Theme ? Theme.get() : "auto";
  card.innerHTML = `<h2>Apparence</h2>
    <p class="muted">Aussi accessible par le bouton de thème en haut de l'écran. Choix mémorisé sur cet appareil.</p>
    <div class="segmented" role="group" aria-label="Thème">${[["auto", "Automatique"], ["light", "Clair"], ["dark", "Sombre"]].map(([k, l]) =>
      `<button type="button" data-theme-set="${k}" aria-pressed="${current === k}">${l}</button>`).join("")}</div>`;
  grid.append(card);
  card.querySelectorAll("[data-theme-set]").forEach((b) => b.addEventListener("click", () => {
    Theme.set(b.dataset.themeSet);
    card.querySelectorAll("[data-theme-set]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
  }));
}
