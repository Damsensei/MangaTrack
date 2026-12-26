# Extension « Envoyer le prix à MangaTrack » — POC Manifest V3 (facultative)

Même rôle que le favori existant, en un clic sur l'icône. Aucune modification de MangaTrack : elle ouvre
la route existante `/capture?…` (app/capture.py), qui prépare un formulaire ; rien n'est enregistré sans
confirmation dans MangaTrack.

- Permissions minimales : `activeTab` (seulement l'onglet affiché, seulement après un clic), `scripting`,
  `storage` (adresse de MangaTrack). Aucune permission d'hôte, aucune lecture en arrière-plan, aucune requête
  vers les boutiques, aucune ouverture automatique de pages.
- Lecture : JSON-LD schema.org (Product/Book/Offer/AggregateOffer, `@graph`), microdonnées `itemprop=price`,
  OpenGraph `product:price:amount`, puis prix affiché (Amazon, FNAC…), ISBN-13 dans le texte.
- Chrome/Edge : `chrome://extensions` → mode développeur → « Charger l'extension non empaquetée » → ce dossier.
  Firefox : `about:debugging` → « Charger un module temporaire » → `manifest.json`.

Testé : `lire-page.js` sur 4 pages simulées (JSON-LD → 7,30 € + ISBN ; microdonnées ; prix affiché Amazon
6,95 € ; page sans prix → rien). Non testé : chargement réel dans Chrome/Firefox, pages réelles des boutiques.
