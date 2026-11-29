# Connecteurs

Registre fixe : `app/connectors.py` (aucun plugin tiers, aucune exécution de code externe).
Interface : Réglages → **Connecteurs externes** (activation, capacités, conditions, dernier
succès, dernière erreur). API : `GET /api/connectors`, `PUT /api/connectors/{id}` `{"enabled": bool}`.

## Activation
- Choix explicite de l'utilisateur (`connectors.enabled` = 0/1) : toujours respecté.
- Sans choix : actif **seulement si configuré** (pseudo MangaCollec, webhook Discord, SMTP,
  clé Brave). Les sources publiques sans configuration (AniList, Wikipédia, Open Library,
  Google Books, aperçus boutiques) sont **désactivées** sur une installation neuve.
- Installation existante migrée (v3) : état antérieur conservé pour ne rien casser.
- Désactiver MangaCollec écarte aussi ses données lues (après « Adopter en local », rien n'est perdu).

| Id | Capacités | Point d'appel gardé | Conditions |
| --- | --- | --- | --- |
| `mangacollec` | catalogue, import, sorties, recherche | `mangacollec.Client.page`, `sync.run` | pages publiques, 1 requête à la fois, pause, pas d'API privée ni de jeton |
| `anilist` | recherche, infos, recommandations | `enrich._http_json`, `enrich_collection` | API GraphQL publique, lots limités |
| `wikipedia` | infos | `enrich._http_json` | API REST Wikimedia |
| `openlibrary`, `googlebooks` | ISBN | `library.isbn_lookup` ; `googlebooks` aussi `pricing.googlebooks` (résumé + prix catalogue EUR, cache `book_info` 30 j) | API publiques ; Google Books : API officielle seulement, clé facultative `GOOGLE_BOOKS_API_KEY` (sans clé : quota anonyme, 429 constaté) |
| `shops` | prix, disponibilité | routes `/api/prices/check` (409 si inactif), `/api/search` (liens seuls si inactif) ; `pricing.shop_prices` (`/api/volumes/{id}/prices`, `/api/prices/refresh`) et `pricing.search` (`/api/shops/search`, liens seuls si inactif) | pages publiques, aucun contournement anti-robot ; `pricing` : robots.txt respecté, 2 s par domaine, délai court, jamais MangaCollec ni Google |
| `brave` | prix (repli) | `main._engine_fallback` | API officielle, clé personnelle |
| `discord` | notifications | `notify.post` | webhook fourni |
| `smtp` | envoi d'exports | `exports.send_mail` | serveur de l'utilisateur |

## Garanties vérifiées par les tests
- Installation neuve : tous inactifs ; démarrage, création manuelle, données, budget, plan,
  identification ISBN et synchronisation sans **aucun** appel réseau (`urlopen` et
  `socket.create_connection` remplacés par une erreur) — `test_fresh_install_has_every_connector_disabled_and_no_network`.
- Navigateur : toute requête hors `127.0.0.1` est bloquée et comptée → 0 — `tests/e2e`.
- Un connecteur en panne n'interrompt ni la synchro (statut « partiel »), ni les sauvegardes, ni les notifications.

## Imports (sources fichiers)
CSV / Excel / liste d'ISBN : **aperçu** (`?preview=true`, aucune écriture), puis application.
Idempotent (réimport sans doublon). Une ligne « non possédé » sur un tome possédé est un
**conflit** affiché, appliqué seulement avec `allow_unown=true` (case explicite).
Limites : 10 Mo CSV, 20 Mo Excel, 50 000 lignes, 50 Mo restauration.

## Ajouter un connecteur
Voir le skill `.claude/skills/connecteurs/SKILL.md`.
