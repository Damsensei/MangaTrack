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
| `anilist` | recherche, infos, recommandations, note de référence (repli), casting | `enrich._http_json`, `enrich_collection` ; `references.anilist_details` (note `averageScore`/10, tags « Demographic » sans filtre de rang, `staff` et `characters` ≤ 25, cache 30 j `book_info` clé `anilist:<série>`) | API GraphQL publique, lots limités, crédit « Données : AniList » |
| `mangaupdates` | note de référence, infos | `mangaupdates._call` (`references.series_reference`, `/api/series/{id}/reference`) | API publique officielle `api.mangaupdates.com/v1`, sans compte ; crédit « Données : MangaUpdates » affiché ; 1 requête/s ; cache 30 j (`book_info`, clé `mangaupdates:<série>`, introuvable 7 j) ; UA de l'application ; seul le titre de la série est envoyé |
| `wikipedia` | infos | `enrich._http_json` | API REST Wikimedia |
| `openlibrary`, `googlebooks` | ISBN | `library.isbn_lookup` ; `googlebooks` aussi `pricing.googlebooks` (résumé + prix catalogue EUR, cache `book_info` 30 j) | API publiques ; Google Books : API officielle seulement, clé facultative `GOOGLE_BOOKS_API_KEY` (sans clé : quota anonyme, 429 constaté) |
| `shops` | prix, disponibilité | routes `/api/prices/check` (409 si inactif), `/api/search` (liens seuls si inactif) ; `pricing.shop_prices` (`/api/volumes/{id}/prices`, `/api/prices/refresh`) et `pricing.search` (`/api/shops/search`, liens seuls si inactif) | pages publiques, aucun contournement anti-robot ; `pricing` : robots.txt respecté, 2 s par domaine, délai court, jamais MangaCollec ni Google |
| `brave` | prix (repli) | `main._engine_fallback` | API officielle, clé personnelle |
| `discord` | notifications | `notify.post` | webhook fourni |
| `smtp` | envoi d'exports | `exports.send_mail` | serveur de l'utilisateur |
| `bnf` | prix, isbn | `bnf.official_price`, `bnf.start` (planificateur, `/api/prices/official/*`) ; hors du relevé des prix en boutique (`pricing.refresh_volumes`) | **Source de base, toujours active** (non désactivable ; relevé automatique quotidien par le planificateur). API SRU publique du catalogue général de la BnF, sans compte ; robots.txt et 2 s entre deux requêtes ; prix éditeur (UNIMARC 010 $d) de 3 tomes témoins par catégorie × éditeur, lus une seule fois |
| `github` | mises à jour de l'application | `updates.check` (`/api/system/update`, `/api/system/update/check`) | API publique des versions du dépôt `UPDATE_REPO`, sans compte ; au plus une lecture par 24 h hors « Vérifier maintenant » ; rien n'est téléchargé ni installé |

## Sources sans connecteur (liens seulement)
Manga-Sanctuary (CGU : reproduction interdite), Bédéthèque, Manga-News : liens de **recherche**
construits depuis le titre ou l'ISBN (`GET /api/series/{id}/external-links`), aucune page lue.
Jikan (MyAnimeList non officiel) : **exclu** (contraire à la licence MAL).
Capture de prix par le navigateur de l'utilisateur (favori, partage PWA) : pas un connecteur,
aucune requête du serveur (voir `docs/utilisation.md`).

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
