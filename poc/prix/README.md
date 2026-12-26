# POC — comparaison de prix à la demande (isolé de l'application)

Rien ici n'est importé par MangaTrack. Aucune modification du code de production avant validation.

## Règles communes
- Déclenchement manuel uniquement ; aucun planificateur.
- User-Agent honnête : `MangaTrack-POC/0.1 (comparaison de prix personnelle, à la demande)`.
- robots.txt lu avant toute page d'une boutique ; refus, 401/403/429/503, CAPTCHA ou défi anti-robot :
  on note et on n'insiste pas (pas de nouvel essai avec un autre en-tête, pas de proxy, pas de navigateur automatisé).
- Au moins 3 s entre deux requêtes vers un même hôte ; volume minimal.
- Aucun prix inventé : un prix non trouvé reste `null`.
- Une offre n'est associée à un tome que si l'ISBN correspond, ou si série + tome + édition sont sans ambiguïté
  (sinon `confiance: "faible"` et exclue des comptes de réussite).

## Jeu de test
`isbns.json` : 20 ISBN réels (notices BnF, prix éditeur au dépôt légal), récents, anciens, épuisés, deluxe,
collector, 978 et 979. Ils ne viennent pas de la base personnelle MangaTrack (non disponible sur ce poste).

## Format d'une offre (`offers.jsonl`, une ligne JSON par offre)
```json
{"isbn13": "...", "titre": "...", "tome": "...", "edition": "...", "vendeur": "...", "prix": 7.3,
 "devise": "EUR", "frais_livraison": null, "prix_total": null, "etat": "neuf|occasion|inconnu",
 "disponibilite": "en_stock|epuise|inconnu", "url": "...", "source": "bdfugue|searxng:moteur|...",
 "methode": "editeur|page_marchande|index_moteur|archive|capture_navigateur|flux",
 "type_prix": "prix_editeur|prix_marchand_verifie|prix_indexe_possiblement_obsolete|prix_capture_navigateur",
 "date_collecte": "ISO 8601", "date_source": "ISO 8601|null", "confiance": "haute|moyenne|faible",
 "preuve": "extrait court ou champ JSON-LD"}
```

## Journal de requêtes (`requests.jsonl`)
`{"source", "url", "status_http", "duree_ms", "resultat": "ok|refus_robots|bloque|captcha|erreur|vide", "note"}`

## Dossiers
- `phase1/` : étude des projets open source.
- `searxng/` : métamoteur auto-hébergé et prix des résultats indexés.
- `connecteurs/` : accès directs autorisés, données structurées, flux publics, par source.
- `archives/` : Common Crawl, Wayback Machine.
- `extension/` : squelette Manifest V3 (capture des pages consultées par l'utilisateur).
