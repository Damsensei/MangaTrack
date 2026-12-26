# AUDIT-04 — Architecture, dette technique et sécurité (agent 2)

Date : 26/12/2026. Référence : dépôt `MangaTrack`, branche `main`, état Git propre (`git status --short` vide),
dernier commit `c23beb2`. Aucun fichier de code, de test ou de configuration n'a été modifié.
Fichiers temporaires de l'audit : scratchpad `audit-tech/` (scripts `schema.py`, `imports.py`, `n1.py`,
`routes_cov.py`, `front_use.py`, `robots.py`, `poc_check.py` et leurs sorties).

Légende : **[V]** vérifié (code lu, commande exécutée), **[H]** hypothèse, **[NT]** non testé.
Priorités : P0 bloquant/exploitable · P1 à corriger avant l'évolution concernée · P2 prochain lot ·
P3 dette à planifier · P4 confort/documentation.

Périmètre exclu (agent 1) : inventaire des écrans, parcours, ergonomie.

---

## 0. Synthèse (10 constats majeurs)

| # | Prio | Constat | Preuve |
|---|---|---|---|
| 1 | **P1** | **Deux moteurs de relevé de prix coexistent** ; l'ancien (`shops.check`, `shops.preview`) ne lit **pas robots.txt**, n'applique **aucun délai par domaine**, prend le **prix minimum d'une page de résultats sans vérifier l'ISBN** (`check`) et reste **appelé par le front v4**. Contredit `DECISIONS.md` (29/11) et `CONNECTORS.md`. | `main.py:384-404` (`/api/prices/check` → `shops.check`, `shops.py:244`), `main.py:424-482` (`/api/search` → `shops.preview_all`, `shops.py:259`) ; appelants `v4/pages/serie-tome.js:434`, `v4/pages/achats-common.js:121` |
| 2 | **P1** | `urllib.robotparser` **ignore les jokers `*` et `$`** : des interdictions sont vues comme autorisées. Une **redirection n'est pas revérifiée** contre robots.txt. | `pricing.py:98-125`, `pricing.py:137-143` (robots sur l'URL initiale, `shops._fetch` suit les redirections, `shops.py:225-241`) ; test local : `Disallow: /*?q=` → `can_fetch(".../catalog?q=123") = True` |
| 3 | **P1** | **Deux chaînes de prix divergentes** pour un même tome : `Catalog.volume_price` (prix minimum toutes boutiques, prix manuel d'édition, barème `price_by_type`) et `valuation.Prices.value` (relevé le plus récent des seules boutiques configurées, **ignore le prix manuel d'édition**, barème `price_reference`). Le « prix neuf » affiché et la « valeur » peuvent différer. | `catalog.py:266-294`, `valuation.py:82-117`, `db.py:105-112` et `db.py:140` |
| 4 | **P2** | **SSRF authentifiée** : toute URL `https://` saisie dans les boutiques est appelée par le serveur (IP privées, `localhost`) ; redirections suivies vers n'importe quel hôte. `SECURITY.md` affirme l'inverse. | `main.py:697-701` (`ShopInput.url` : `^https://` seulement), `pricing.scan_shop`, `shops._fetch` ; `docs/SECURITY.md` ligne « SSRF » |
| 5 | **P2** | **Résultats Brave Search mis en cache 6 h** (conditions Brave : stockage interdit) et **servis même si le connecteur Brave est désactivé** (lecture du cache avant le test d'activation). Brave n'a plus de palier gratuit (POC phase 1). | `main.py:510-525` |
| 6 | **P2** | Le **pseudo MangaCollec** entre dans les messages d'erreur (`/user/<pseudo>/collection : HTTP 404`) puis dans `sync_log.detail`, `connectors.last_error` et le **contexte joint aux rapports de bug** (donc dans un ticket GitHub prérempli). | `mangacollec.py:61-62,88,90` → `sync.py:228-237` → `reports.py:64-73` |
| 7 | **P2** | **Sauvegardes nocturnes et pré-migration avec secrets** (clé de session, hachage du compte, webhook, clé Brave, jetons calendrier/cadeaux) dans `BACKUP_DIR` (NAS) ; le téléchargement manuel, lui, les retire par défaut. | `backup.py:145` (`sqlite_bytes()` = `include_secrets=True`), `migrations.py:330-352` |
| 8 | **P2** | **Seed du devserver cassé** depuis la v12 : `table prices has 9 columns but 8 values were supplied` (profils `moyen`, `grand`, `complexe`) → plus de mesure de performance « grand profil » possible. | `tools/devdata.py:124` ; reproduit : `python tools/devdata.py --profile moyen …` |
| 9 | **P3** | **3 817 lignes de front v3 mort** (12 fichiers) toujours servies après connexion, avec 82 `innerHTML` ; aucune page ne les charge. | `main.py:28` (`PRIVATE_ASSETS`), `index.html:14-19` (seul `v4/main.js`), `grep innerHTML app/static/*.js` = 82 |
| 10 | **P3** | API organisée **par version** (v2 `features.py`, v3 `standalone.py`, 4.0 `api_v4.py`, 4.1 `api_sources.py`) et non par domaine : **154 routes dans 6 fichiers**, doublons (§2.3). `main.py` (880 l.) mélange middleware, pages, prix, todos, réglages, exports, notifications. | `main.py:79-83` |

Aucun **P0** constaté : toutes les routes `/api/*` hors `setup`/`login`/`logout` exigent une session
(`Depends(current_user)` ou `auth.require_user`), CSRF par en-tête, CSP stricte, SQL paramétré.

---

## 1. Architecture réelle

### 1.1 Vue d'ensemble [V]
Monolithe FastAPI mono-processus (`Dockerfile:13`, `--workers 1`), SQLite WAL via **une connexion unique
partagée protégée par un `RLock`** (`db.py:177,195-233`), 5 fils d'arrière-plan possibles (planificateur,
synchro, relevé BnF, relevé boutiques, pools de 6 fils pour les pages), front ES modules natifs sans build
(`index.html:19` → `v4/main.js`), Caddy en frontal TLS interne (`Caddyfile`).

### 1.2 Modules Python (42 fichiers, 11 135 lignes)

| Couche | Modules (lignes) | Responsabilité |
|---|---|---|
| HTTP / routes | `main.py` (880, 37 routes), `features.py` (610, 41), `standalone.py` (352, 36), `api_v4.py` (425, 24), `api_sources.py` (136, 9), `reports.py` (202, 7) | Routes groupées par **version d'apparition** ; `main.py` porte aussi middleware sécurité, pages, assets, `/api/data`, prix, todos, réglages, exports, mail, notifications |
| Domaine | `catalog.py` (705), `library.py` (890), `purchases.py` (603), `ledger.py` (267), `valuation.py` (273), `stats.py` (283), `reading.py` (195), `wishlist.py` (169), `overrides.py` (164), `sources_diff.py` (316), `references.py` (291), `demographics.py` (72), `sheet.py` (102), `covers.py` (117), `ics_feed.py` (43) | `Catalog` = vue métier calculée en mémoire à chaque appel |
| Connecteurs / réseau | `connectors.py` (136), `mangacollec.py` (103), `sync.py` (260), `enrich.py` (428), `mangaupdates.py` (217), `bnf.py` (238), `pricing.py` (518), `shops.py` (377), `notify.py` (178), `exports.py` (82), `updates.py` (126), `capture.py` (185) | 9 clients HTTP `urllib` distincts (§5.2) |
| Infra | `db.py` (306), `migrations.py` (388), `config.py` (73), `runtime.py` (24), `auth.py` (157), `backup.py` (155), `scheduler.py` (73), `timeutil.py` (16) | |

Top 10 Python par taille : `library.py` 890 · `main.py` 880 · `catalog.py` 705 · `features.py` 610 ·
`purchases.py` 603 · `pricing.py` 518 · `enrich.py` 428 · `api_v4.py` 425 · `migrations.py` 388 · `shops.py` 377.

Graphe d'imports (script `imports.py`) : fan-in `db` 31, `timeutil` 28, `config` 22, `catalog` 18, `connectors` 17 ;
fan-out `main` 20, `features` 13. **Cycles** contournés par imports locaux [V] :
`catalog ↔ valuation` (`catalog.py:230,257`, `bnf.py:227`), `catalog → pricing → valuation → catalog`,
`overrides ↔ covers` (`overrides.py:137`), **`features → main`** (`features.py:22` : un routeur importe
l'application pour `ASSET_VERSION`, dépendance inversée), `sources_diff → library` (`sources_diff.py:157`),
`mangacollec → connectors` (`mangacollec.py:74`), `migrations → ledger` (`migrations.py:155,199`).
Gravité P3 : fonctionne, mais rend les modules difficiles à tester isolément. Remède simple : déplacer
`ASSET_VERSION` dans un petit module `assets.py`, et `valuation.CATEGORIES/category()` dans un module
`categories.py` sans dépendance au catalogue.

### 1.3 Front

| Ensemble | Fichiers | Lignes | Statut |
|---|---|---|---|
| v4 JS (`static/v4/**/*.js`) | 46 | 11 314 | **actif** |
| v4 CSS | 12 | 2 131 | actif |
| Racine utilisée (`theme.js`, `login.js`, `setup.js`, `sw.js`, `style.css`) | 5 | 844 | actif (connexion, assistant, page cadeaux `features.py` utilise `style.css`) |
| v3 historique (`app.js` 1 802, `v3.js` 523, `features.js` 331, `library.js` 292, `offline.js` 231, `store.js` 155, `reading.js` 102, `charts.js` 95, `settings.js` 84, `series.js` 75, `stats.js` 71, `discover.js` 56) | 12 | **3 817** | **mort** : aucune page ne le charge, mais servi (`main.py:28`) et testé seulement pour son 401 (`test_api.py:47`) |

Top 5 JS v4 : `parametres.js` 973 · `collection-library.js` 898 · `serie-tome.js` 538 · `magasin.js` 519 ·
`core/ui.js` 467. `parametres.js` regroupe une dizaine de sections (imports, connecteurs, intégrations,
rapports de bug/ticket GitHub `:685-701`, capture…) : à découper en `parametres-*.js` comme déjà fait pour
`achats-*`, `serie-*`, `stats-*` (P3).

v4 : **0 `innerHTML`** [V] (`grep` → seule occurrence dans `v4/README.md:153`, règle « préférer `h()` »).
Doublons de petites fonctions entre pages (§ notes redondances) : `isHttps` ×3, `isoOf`/`pad`/`addDays`/`today`
×2, `toNumber` ×2, `stateTag` ×2, `sourceLabel` ×2, `releaseTone` ×2, `isOffline` ×2 (`core/offline.js:73`
et `core/store.js:117`). Tous mutualisables dans `core/format.js` / `core/calendar.js` (P3, faible risque).

---

## 2. API

### 2.1 Comptage [V]
`grep` des décorateurs : **154 routes** (`main.py` 37, `features.py` 41, `standalone.py` 36, `api_v4.py` 24,
`api_sources.py` 9, `reports.py` 7), dont **144 sous `/api/`**. Documentation OpenAPI désactivée
(`main.py:77` `openapi_url=None`) : la seule référence est `docs/API-V4.md` (92 lignes, partielle).

### 2.2 Couverture
- Tests unitaires : 143/154 routes citées dans `tests/*.py` (heuristique `routes_cov.py`). Non citées :
  `PUT /api/account/integrations`, `DELETE /api/budgets/{id}`, `GET|POST /api/enrich`,
  `POST /api/prices/official/refresh`, `GET /api/reports/context`, `PUT /api/series/{id}/anilist`,
  `POST /api/suggestions/*` (2), `POST /api/sync`, `GET /api/catalog/anilist` (E2E seulement).
- Front v4 : routes `/api/*` sans appelant v4 (heuristique `front_use.py`, vérifiées à la main) :
  **`PUT /api/editions/{id}/reading`** (`main.py:538`, appelée seulement par l'ancien `app.js`, doublon de
  `/api/volumes/{id}/read-until`) et `POST /api/prices/official/refresh` (`standalone.py:178`, sans bouton par
  décision du 26/12, non testée).

### 2.3 Redondances et incohérences d'API

| Domaine | Routes | Constat |
|---|---|---|
| Relevé de prix | `POST /api/prices/check` (main, `shops.check`) · `POST/GET /api/prices/refresh` (api_v4, `pricing`) · `GET /api/volumes/{id}/prices?refresh=1` (api_v4, `pricing`) | 2 moteurs, règles différentes (constat n° 1) |
| Recherche boutiques | `POST /api/search` (main, `shops.preview_all` + Brave) · `GET /api/shops/search` (api_v4, `pricing.search`) | même besoin, l'un respecte robots.txt, l'autre non ; même table `shop_cache` avec 3 préfixes de clé (`url`, `magasin:`, `brave:`) |
| Liens/prix d'un tome | `GET /api/volumes/{id}/shops` (liens + lignes brutes de `prices`) · `GET /api/volumes/{id}/prices` (valeur + relevés) | deux formats pour les mêmes données |
| Ajouter une série | `POST /api/local/series` (référence MangaCollec) · `/api/local/series/create` (manuelle) · `/api/catalog/series/{id}/follow` · `/api/catalog/online/adopt` | 4 entrées ; à garder (cas différents) mais à documenter ensemble |
| Identification ISBN | `GET /api/isbn/{isbn}` (base locale) · `/api/isbn/{isbn}/identify` (Open Library/Google Books) | nommage peu explicite |
| Lecture | `PUT /api/editions/{id}/reading` (legacy) · `POST /api/volumes/{id}/read-until` · `/read` | legacy à déprécier |
| Envoi e-mail | `POST /api/mail` · `POST /api/reports/mail` | même SMTP, deux routes (acceptable) |
| Auth | `main.current_user` (`main.py:123`) · `auth.require_user` (`auth.py`) | même code dupliqué |
| Corps non typé | `POST /api/calendar` accepte `values: dict` (`main.py:568`) | seul endpoint sans modèle Pydantic (P4) |

Recommandation (P3) : sans changer aucune URL, réorganiser les routeurs **par domaine**
(`routes_prix.py`, `routes_achats.py`, `routes_collection.py`, `routes_systeme.py`…), sortir de `main.py`
tout ce qui n'est pas application/middleware/pages. Déprécier puis retirer `/api/prices/check`,
`/api/search` (après bascule du front sur `pricing`) et `PUT /api/editions/{id}/reading`.

---

## 3. Base de données

### 3.1 Schéma réel [V]
Base vierge migrée (`schema.py`) : `schema_version = 15 = migrations.LATEST`, **48 tables** (+ `sqlite_sequence`),
journal WAL, `foreign_keys=ON` (`db.py:200`) mais **aucune clé étrangère déclarée** (intégrité assurée par le code).
15 migrations (`migrations.py:290`), une `SAVEPOINT` par version, sauvegarde avant migration.
`docs/DATA-MODEL.md` est titré « schéma v12 » (**obsolète**, P4).

### 3.2 Index
Présents : `volumes(edition_id)`, `editions(series_id)`, `tasks(author_id)`, `copies(volume_id)`,
`external_ids_lookup`, `ledger(volume_id|booked_on|source)`, `list_items_ref`, `price_history_volume`, `todos_ref`.
Manquants mais **peu utiles en pratique** car `Catalog` charge les tables entières : `tasks(series_id)`,
`loans(volume_id)`, `boxes(edition_id)`, `shop_cache(fetched_at)` (purge `DELETE … WHERE fetched_at < ?`,
`main.py:473`), `volumes(isbn)` (recherche ISBN `features.py:272`). P4 : à ajouter seulement si une mesure
« grand profil » le justifie (bloquée par le constat n° 8).

### 3.3 Requêtes et performance
- `Catalog(connection)` (`catalog.py:61-140`) exécute ~25 `SELECT *` de tables entières ; il est instancié
  dans **42 sites d'appel** de 18 modules, y compris pour lire **un seul tome** (`main.py:_volume_view`,
  `/api/volumes/{id}/shops`) ou deux fois dans le même appel (`valuation.volume_prices`, `valuation.py:250,260`).
  Tout se fait sous le verrou global de la connexion : un calcul lourd bloque les autres requêtes. P3 : mémoïser
  le `Catalog` par `db.data_version()` (déjà utilisé pour l'ETag de `/api/data`, `main.py:290`) plutôt que
  d'introduire un cache nouveau.
- `auth.read` fait 2 requêtes SQL par requête authentifiée (`credentials()` + `session_version()`) [V] ; négligeable.
- Mesure (profil `petit`, `tools/devdata.py --measure`) : `/api/data` 69 115 octets, 3 ms ; `/api/plan` 4 ms ;
  `/api/stats` 4 ms ; revalidation 304 en 1 ms. **Profils `moyen`/`grand`/`complexe` non mesurables** (seed cassé).
  L'audit 4.0 (`docs/audit-4.0/architecte-backend.md:22`) citait 6,7 Mio pour `/api/data` : **non revérifié**.
- Requêtes dans des boucles (script `n1.py`) : cas réels mais bornés (`sync.py:119,124` par série ;
  `references.py:262-265` éditions → tomes ; `purchases.py:153` ; `main.py:448,512` lecture `shop_cache` par lien).
  Pas de N+1 critique.

### 3.4 Données stockées plusieurs fois / sources de vérité

| Donnée | Emplacements | Source de vérité | Risque |
|---|---|---|---|
| **Prix d'un tome** | `prices` (boutiques + `source` `releve`/`capture`), `price_history`, `shop_cache` (aperçus, magasin, Brave), `book_info` (Google Books **et** caches MangaUpdates/AniList sous des clés non-ISBN `mangaupdates:<série>`, `anilist:<série>`), `official_prices` (BnF), `edition_prices` (manuel), `todos.target_price`, barèmes `price_by_type`/`price_default`/`price_special` **et** `price_reference` (`db.py`) | **aucune unique** : deux chaînes (constat n° 3) | affichages contradictoires ; `book_info.isbn` surchargé |
| **Payé** | `todos.price/shipping/refund`, `volume_notes.paid_price`, `copies.paid_price/sold_price`, `local_box_possessions.paid_price`, `ledger` | `ledger` (dérivé par `ledger.sync_*`, `ledger.py:93-157`, reconstruit par `rebuild`) | bien conçu ; tout nouvel écrivain doit appeler `ledger.sync_*` (règle à garder dans `CLAUDE.md`) |
| **Budget** | `settings.monthly_budget/budget_strict/budget_carry_over` **et** table `budgets` (`period`, `scope`, `strict`, `carry_over`) | ambigu [H] | deux façons de définir un budget mensuel |
| **Lecture** | `reads` (tome par tome) et `reading.read_upto` (dérivé, « tenu à jour pour compatibilité ») | `reads` | déjà signalé par l'audit 4.0 (P2 `architecte-backend.md:29`), toujours présent |
| **Possession** | `possessions` (MangaCollec), `local_possessions`, `copies`, `volume_notes`, `box_possessions`, `local_box_possessions` | `Catalog` (règle documentée « local > source ») | cohérent, documenté |
| **Secrets/config** | variables d'env / `*_FILE` puis `meta` (`runtime.py`) | env prioritaire | cohérent ; voir §8 |

### 3.5 Migrations et retour arrière
- Pas de migration descendante : retour arrière = restaurer `pre-migration-vN-*.db` (`migrations.py:330`). [V]
- Les fichiers `pre-migration-*` **ne sont jamais purgés** (seuls `pre-restore-*` le sont, `backup.py:SNAPSHOTS_KEEP`),
  ni dans `DATA_DIR/backups`, ni dans `BACKUP_DIR` (P3).
- Une version plus ancienne de l'application démarrée sur une base plus récente ne s'arrête pas
  (`apply` : `version >= LATEST` → rien) [V] ; risque de comportement incohérent après un retour arrière d'image
  sans restauration de base (P3 : refuser de démarrer si `schema_version > LATEST`).

---

## 4. Caches et fraîcheur

| Cache | Où | Durée | Remarque |
|---|---|---|---|
| Relevé boutique (`prices`) | `pricing.PRICE_TTL_DAYS` | 7 j (erreur : 1 j) | `/api/prices/check` (legacy) n'a **aucun** TTL : relève à chaque appel |
| Google Books (`book_info`) | `pricing.BOOK_TTL_DAYS` | 30 j | |
| Recherche magasin (`shop_cache`, préfixe `magasin:`) | `pricing.SEARCH_CACHE_HOURS` | 6 h | |
| Aperçus `/api/search` + Brave (`shop_cache`) | `main.SHOP_CACHE_HOURS` (`main.py:421`) | 6 h | **constante dupliquée** ; Brave ne devrait pas être stocké |
| robots.txt | mémoire `Polite._robots` | 24 h (erreur 10 min) | perdu au redémarrage (acceptable) |
| BnF (`official_prices`) | `bnf._fresh` | définitif si ok/introuvable, erreur 1 j | conforme à la décision « une seule fois » |
| AniList/Wikipédia (`series_info`) | `enrich.CACHE_DAYS` | 30 j | |
| MangaUpdates/AniList références (`book_info`) | `mangaupdates.CACHE_DAYS/MISS_DAYS` | 30 j / 7 j | réutilise `enrich.CACHE_DAYS` (`references.py:108`) |
| Mise à jour GitHub | `updates.MAX_AGE` | 24 h | |
| `/api/data` | ETag `data_version + jour` | revalidation | bon mécanisme |

Purge : `shop_cache` n'est purgé que lors d'un `POST /api/search` (`main.py:473`) ; les entrées `magasin:` ne sont
jamais purgées si ce chemin legacy disparaît (P3 à traiter lors de la fusion).

---

## 5. Concurrence, réseau, erreurs, journalisation

### 5.1 Tâches planifiées et fils [V]
`scheduler.py` : boucle 60 s dans un fil démon (`scheduler.py:58-70`) : synchro nocturne (`SYNC_HOUR`) suivie de
`enrich.enrich_collection(limit=40)` et `backup.run_scheduled()` **dans le même fil, séquentiellement** ; relevé
BnF quotidien (`bnf.start`, fil séparé) ; alertes Discord (`NOTIFY_HOUR`) et récapitulatif mensuel. Les jours déjà
traités sont mémorisés dans `meta` (redémarrage sûr). La sauvegarde nocturne ne s'exécute qu'après une synchro :
sans pseudo ni collection locale, `tick()` sort tôt (`scheduler.py:12-15`) — comportement attendu.
États de tâches : **4 implémentations parallèles du même patron** « job + verrou + dict d'état »
(`sync.state`/`_run_lock`, `pricing._job`/`_job_lock`, `bnf._job`/`_lock`, `enrich._lock`) — mutualisable
(§ notes redondances).
Un seul relevé de prix à la fois pour toute l'application (`pricing.start_refresh`, `pricing.py:398-404`) :
bloquant pour un « Comparer les prix » par tome (AUDIT-06).

### 5.2 Clients HTTP
9 points d'appel `urllib` distincts avec délais différents : `shops._fetch` 20 s (8 s via `pricing`),
`enrich` 20 s, `mangacollec` 30 s, `library.isbn_lookup` 15 s, `mangaupdates` 15 s, `notify` 15 s,
`updates` 15 s, `shops.brave_search` 20 s, `pricing.fetch_googlebooks` 8 s. 3 mécanismes de politesse
distincts (`pricing.Polite`, `enrich._throttle`, `mangaupdates._throttle`, plus le délai de `mangacollec.Client`).
User-Agent : `config.USER_AGENT = "MangaTrack/3.0 …"` alors que `APP_VERSION = "4.1"` (`config.py:40`, P4).
Aucun contrôle d'IP de destination ni de redirection (voir §7 SSRF).

### 5.3 Gestion des erreurs
13 `except Exception` (dont `scheduler.py:62`, `pricing.py:202,413`, `bnf.py:214`, `migrations.py:381`), tous
journalisés ou transformés en statut ; erreurs de connecteur tronquées à 300 caractères (`connectors.py:118-119`).
Erreurs de validation rendues lisibles (`main.py:86-91`). Correct pour la taille du projet.

### 5.4 Journalisation [V]
`logging.basicConfig(level=INFO)` sur la sortie standard (`main.py:24`), **aucun fichier de log**, aucun
`FileHandler`, uvicorn lancé avec `--no-access-log` (`Dockerfile:13`). 9 loggers nommés `mangatrack.*`,
17 appels `log.*` au total : les journaux ne sont lisibles que par `docker logs`, sans rotation applicative ni
mémoire tampon. Conséquence pour le diagnostic : voir §9.

---

## 6. Dépendances, outillage, Docker, documentation

### 6.1 Dépendances [V]
`requirements.txt` : `fastapi>=0.115,<1`, `uvicorn>=0.34,<1`, `openpyxl>=3.1,<4`, `tzdata>=2024.1` — toutes
utilisées. `requirements-dev.txt` : `httpx`, `playwright`, `ruff`, `pip-audit`. Versions installées dans le venv
d'audit : fastapi 0.168.5, starlette 1.11.2, pydantic 2.14.4, uvicorn 0.58.0, openpyxl 3.1.5, tzdata 2026.6,
httpx 0.29.0, playwright 1.66.1, ruff 0.17.8 (Python **3.14.3** localement, 3.13 en CI/Docker).
- **Aucune dépendance inutilisée** repérée ; aucune dépendance de scraping (stdlib seulement).
- Plages non épinglées, pas de fichier de verrouillage ni de hachages : deux constructions d'image peuvent
  différer (P3).
- `pip-audit` **non installé** dans le venv d'audit → **vulnérabilités non vérifiées** ce jour ; dernier passage
  documenté : 28/11/2026 (`SECURITY.md`). La CI (`.github/workflows/tests.yml`) ne lance ni `pip-audit` ni `ruff`.
- `ruff check app tools` : 231 remarques, presque toutes cosmétiques (UP045 ×140, RUF100 ×41, I001 ×21) ;
  réelles : `F841` `tools/devdata.py:165`, `B008` `standalone.py:179`.
- **Aucun fichier `LICENSE`** (relevé aussi par `poc/prix/phase1/rapport.md`) : à décider avant toute réutilisation
  de code tiers (LGPL/Apache) ou publication.

### 6.2 Docker [V lecture ; NT construction locale]
Bonnes pratiques présentes : utilisateur non root 10001 (`Dockerfile:4,7`), `read_only`, `tmpfs /tmp`,
`cap_drop: ALL`, `no-new-privileges`, `HEALTHCHECK` sur `/health` (Dockerfile et compose), secrets en fichiers
`*_FILE` montés en lecture seule (`compose.yml`), un worker (justifié). À noter :
- `--forwarded-allow-ips "*"` (`Dockerfile:13`) : fait confiance à tout `X-Forwarded-For`. Sûr tant que le port
  8000 n'est pas publié (cas de `compose.yml`) et que Caddy remplace l'en-tête [H, comportement Caddy non vérifié] ;
  l'assistant `/api/setup` décide « réseau local » sur cette IP (`main.py:147-153`). P3 : limiter à l'IP du réseau
  Docker du proxy.
- Image de base `python:3.13-slim` non épinglée par empreinte (P4).
- Construction de l'image **non testée** localement (Docker absent, déjà noté dans `TEST-PLAN.md`) ; la CI construit
  et démarre l'image.

### 6.3 Tests [V]
`python -m unittest discover -s tests -t .` : **325 tests, OK, 63 ignorés** (57 s), dont 45 méthodes de test E2E
(`E2E=1`) non lancés ici. 17 fichiers de tests unitaires (6 674 lignes avec les E2E). `tools/check_css_classes.py` :
**0** classe sans règle. Zones faibles : `tools/devdata.py` (non testé → seed cassé), routes non citées (§2.2),
aucun test que `/api/prices/check` et `/api/search` respectent robots.txt (ils ne le font pas), aucun test de
robots.txt avec jokers, aucun test SSRF. Pas d'outil de couverture installé (`coverage` absent) : couverture par
module **non mesurée**.

### 6.4 Documentation
`docs/` : 29 fichiers Markdown (≈ 3 500 lignes) + `docs/audit-4.0/` (10) + `app/static/v4/README.md`.
Obsolètes ou trompeurs : `architecture.md` (décrit encore `static/app.js`, `static/library.js`, `v3.js` comme
interface), `DATA-MODEL.md` (« schéma v12 »), `SECURITY.md` (SSRF « aucune URL utilisateur appelée », pip-audit du
28/11), `CONNECTORS.md` (ne dit pas que `/api/prices/check` contourne robots.txt). Documents de pilotage
historiques redondants : `MISSION-AUTONOME`, `MISSION-REFONTE`, `PROMPT-PRODUIT`, `REFONTE-PLAN`, `BRAINSTORM-3.2`,
`BESOINS-4.1`, `LOT-4.2`, `AUDIT-V3`, `ROADMAP`, `BACKLOG`, `PROGRESS`, `HANDOVER-CODEX` : proposer un dossier
`docs/historique/` et un index unique (`docs/README.md`) — décision utilisateur (les fichiers `CLAUDE.md`/`AGENTS.md`
les citent).

---

## 7. Sécurité (classée P0–P4)

| Prio | Sujet | Constat | Preuve | Recommandation |
|---|---|---|---|---|
| — | Authentification | scrypt (n=16384), cookie HMAC-SHA256 `HttpOnly`/`Secure`/`SameSite=Strict`, 14 j, sessions **révocables** (version en `meta`), 5 échecs/15 min/IP (mémoire). [V] | `auth.py` | RAS |
| — | CSRF | `X-Requested-With: fetch` exigé pour tout `/api/*` non GET. [V] | `main.py:94-97` | RAS |
| — | CSP / en-têtes | `default-src 'self'`, `script-src 'self'`, `style-src 'self'`, `frame-ancestors 'none'`, `base-uri 'none'`, `nosniff`, `no-referrer`, `DENY`. `img-src https:` (couvertures externes, limite connue B-07). [V] | `main.py:104-110` | Ajouter HSTS côté Caddy (P4) |
| — | XSS | v4 : 0 `innerHTML` ; pages HTML serveur échappées (`html.escape` : `/gift/{token}` `features.py:339`, `/capture` `api_sources.py:90`). [V] | | RAS |
| — | Injection SQL | Valeurs toujours paramétrées ; SQL dynamique (21 sites, script `n1.py`) limité à des identifiants de listes blanches ou de champs Pydantic (`main.py:664`, `api_v4.py:237`, `features.py:74`, `purchases.py:57-81`, `overrides.py:110-113`, `backup.py` listes fixes). [V échantillon] | | RAS |
| — | Restauration / imports | 50 Mo, colonnes filtrées par `PRAGMA table_info`, lignes non `local-` refusées, instantané avant restauration. [V] | `backup.py:94-135`, `features.py:374-383` | RAS |
| **P1** | Conformité robots.txt | jokers ignorés ; redirections non revérifiées ; deux routes sans robots.txt ni délai (constats 1-2) | `pricing.py:98-148`, `main.py:384-482` | Porter l'analyseur RFC 9309 du POC (`poc/prix/connecteurs/commun.py`) dans `pricing.py`, suivre les redirections à la main (gestionnaire `urllib` qui revérifie hôte + robots), basculer `/api/prices/check` et `/api/search` sur `pricing` |
| **P2** | SSRF | URL de boutique libre (`^https://`) appelée par le serveur, redirections suivies, aucune vérification d'IP ; impact limité (compte unique authentifié, https seulement, réponse non renvoyée brute mais parsée) | `main.py:697-701`, `pricing.scan_shop`, `shops._fetch` | Résoudre l'hôte et refuser les IP non publiques (`ipaddress.ip_address(...).is_global`), refuser les redirections hors hôte, documenter. Webhook Discord : motif d'hôte strict (`main.py:333`) ; GitHub : hôte fixe (`updates.py:23`) |
| **P2** | Conditions Brave | cache 6 h, servi même connecteur désactivé | `main.py:510-525` | Ne plus stocker (ou purger immédiatement) ; tester `is_enabled("brave")` avant toute lecture ; décider du maintien de Brave (payant) |
| **P2** | Confidentialité diagnostics | pseudo MangaCollec dans erreurs → contexte des rapports | `mangacollec.py:88,90`, `reports.py:64-73` | Expurger (voir §9) |
| **P2** | Secrets dans les sauvegardes automatiques | nocturnes et pré-migration avec secrets | `backup.py:145`, `migrations.py:330` | Décision utilisateur : garder (restauration complète) et le documenter, ou `include_secrets=False` + secret de session régénéré à la restauration |
| P3 | Code mort servi | 3 817 lignes v3, 82 `innerHTML`, servies après connexion | `main.py:28` | Retirer de `PRIVATE_ASSETS` puis supprimer (fonctions toutes reprises en v4 d'après `docs/audit-4.0/parite-v3-v4.md`, à revérifier) |
| P3 | Proxy | `--forwarded-allow-ips "*"` | `Dockerfile:13` | IP du réseau Docker |
| P3 | Dépendances | plages libres, pip-audit absent de la CI, **non vérifié ce jour** | `requirements.txt`, `tests.yml` | Ajouter `pip-audit -r requirements.txt` au job CI ; fichier de contraintes |
| P3 | Migrations | pas de purge `pre-migration-*`, pas de garde « base plus récente que le code » | `migrations.py:330-388` | Purge à N fichiers ; refus de démarrage |
| P3 | Validation | `POST /api/calendar` `values: dict` | `main.py:568` | Modèle Pydantic |
| P4 | Documentation | `SECURITY.md` faux sur SSRF ; date pip-audit | `docs/SECURITY.md` | Mettre à jour après correctifs |
| P4 | Confidentialité | couvertures MangaCollec chargées depuis le CDN par le navigateur (connu) ; liste cadeaux publique expose libellé, note, prix (choix assumé, jeton révocable) | `SECURITY.md`, `features.py:330-348` | RAS / documenter |
| P4 | Conteneur | image non épinglée par empreinte ; pas de HSTS | `Dockerfile:1`, `Caddyfile` | Optionnel |

Secrets [V] : lus via `config._secret` (`*_FILE` prioritaire, `config.py:6-11`), sinon `meta` (`runtime.py`) ;
jamais renvoyés par l'API (`/api/status` ne renvoie que des booléens `brave`, `brave_locked`, `main.py:298-310`) ;
export `.db` manuel sans secrets par défaut (`backup.py:31,41-58`) ; `personal.json` n'exporte pas `meta`
(sauf `preferences`). `SECRET_META` ne contient pas `google_books_api_key` (sans effet aujourd'hui : aucune
route ne l'écrit — à ajouter si la clé devient saisissable).

---

## 8. Indicateurs techniques

| Indicateur | Valeur | Méthode |
|---|---|---|
| Routes HTTP | 154 (144 `/api/*`) dans 6 fichiers | `grep` décorateurs |
| Routes sans test unitaire cité | 11 | `routes_cov.py` |
| Routes `/api` sans appelant v4 | 2 (`PUT /api/editions/{id}/reading`, `POST /api/prices/official/refresh`) | `front_use.py` + lecture |
| Modules Python | 42 (11 135 lignes) | `wc -l` |
| Top 3 Python | `library.py` 890, `main.py` 880, `catalog.py` 705 | |
| Cycles d'import contournés | 6 | `imports.py` |
| Front v4 | 46 JS (11 314 l.) + 12 CSS (2 131 l.) | |
| Front v3 mort | 12 fichiers, 3 817 lignes | |
| Tables SQLite | 48 (+ `sqlite_sequence`) | `schema.py` |
| Migrations | 15 | `migrations.LATEST` |
| Tests | 325 exécutés, OK, 63 ignorés (45 méthodes E2E) | `unittest` |
| Dépendances | 4 prod, 4 dev ; 0 inutilisée ; vulnérabilités **non vérifiées** | |
| Clients HTTP distincts | 9 ; mécanismes de politesse : 4 | `grep urlopen` |
| Patrons « tâche de fond » parallèles | 4 | lecture |
| Constantes TTL dupliquées | 1 (`SHOP_CACHE_HOURS` = `SEARCH_CACHE_HOURS`) | |
| Chaînes de prix concurrentes | 2 (+ 2 barèmes) | lecture |
| Fonctions front dupliquées | 10 noms (19 définitions) | `grep` |
| Documents `docs/` | 29 + 10 (`audit-4.0`) ; 4 obsolètes identifiés | |

---

## 9. Pré-étude : clés API, diagnostic, tickets

### 9.1 Toutes les clés API saisissables dans l'interface

Existant [V] :
- `config._secret(NAME)` lit `NAME_FILE` puis `NAME` (`config.py:6-11`) ; `runtime.*()` renvoie la valeur d'env, sinon
  `meta` (`runtime.py:14-24`).
- `PUT /api/account/integrations` (`main.py:330-346`) accepte `mangacollec_user`, `discord_webhook`, `brave_api_key`
  (`^[\w-]*$`, 200 car.) ; une valeur d'environnement **verrouille** le champ (`not config.X`). Le front
  (`v4/pages/parametres.js:929-933`) saisit/retire la clé Brave ; `/api/status` expose `brave`/`brave_locked`.
- **`GOOGLE_BOOKS_API_KEY`** : lue par `runtime.google_books_key()` (`runtime.py:23-24`, clé `meta.google_books_api_key`)
  mais **aucune route ne l'écrit** et elle n'est pas dans `SECRET_META` (`backup.py:31`). Route non testée
  (`PUT /api/account/integrations`, §2.2).
- SMTP (`SMTP_HOST/PORT/USER/PASSWORD/FROM`) : environnement uniquement (`config.py:61-66`).

Proposition (P2, petite) :
1. Remplacer les fonctions une-par-une de `runtime.py` par une **table déclarative** `SECRETS = {"brave_api_key":
   (config.BRAVE_API_KEY, motif), "google_books_api_key": (...), "discord_webhook": (...), "github_token": (...)}`
   utilisée par `runtime.get(name)`, par `IntegrationsInput` et par `backup.SECRET_META` (une seule liste → aucun
   oubli lors d'un ajout).
2. Ajouter `google_books_api_key` à `IntegrationsInput` (même motif que Brave) et `google_books`/`google_books_locked`
   à `/api/status`. Interface : même composant que la clé Brave (aucun nouveau menu).
3. SMTP dans l'interface : **décision utilisateur** (5 champs, mot de passe stocké en clair dans `meta` comme les autres
   clés) ; sinon le laisser en variables d'environnement.
4. Ne jamais renvoyer une valeur ; afficher « définie / verrouillée par le déploiement » ; bouton « Retirer ».
5. Tests : écriture, verrouillage par env, absence dans `/api/status`, `/api/backup/full.sqlite` et `personal.json`.
Limite assumée : stockage en clair dans `meta` (mono-utilisateur, volume Docker) ; protégé du téléchargement par défaut
mais présent dans les sauvegardes automatiques (§7, P2).

### 9.2 Bouton « Télécharger un diagnostic » (ZIP purement technique)

Déjà disponible [V] :
- `reports.server_context()` (`reports.py:64-73`) : version, schéma, Python, système, connecteurs actifs et dernière
  erreur, 5 dernières tâches `sync_log` en échec — exposé par `GET /api/reports/context`.
- Navigateur : `v4/core/diagnostics.js` (`clientContext()` : user-agent, fenêtre, mode, page, langue, PWA, en ligne,
  10 dernières erreurs JS en `sessionStorage`).
- `connectors.listing()` (santé), `GET /api/system/schema` (`standalone.py:42`, inventaire des tables), états de tâches
  `sync.state`, `pricing.job_status()`, `bnf.status()`, `updates.check()` (résultat mémorisé).
- Export Markdown des rapports (`/api/reports/export.md`) et lien de ticket GitHub prérempli (`parametres.js:697-701`).

Manque :
- **Journaux** : rien n'est conservé dans l'application (§5.4). Proposer un `logging.Handler` en mémoire
  (`collections.deque(maxlen=500)`), branché dans `main.py` au démarrage, **avec le filtre d'expurgation appliqué à
  l'écriture** (un secret n'entre jamais dans le tampon). Pas de fichier (conteneur en lecture seule).
- **Expurgation** (une fonction `redact(text)` testée, utilisée par le tampon, le contexte des rapports et le ZIP) :
  valeurs exactes de tous les secrets connus (`runtime` + `config.SESSION_SECRET`, `ADMIN_*`, `SMTP_PASSWORD`, jetons
  `calendar_token`/`gift_token`) ; paramètres d'URL `key|api_key|token|access_token|sig|signature` et en-tête
  `X-Subscription-Token` ; URL de webhook Discord (`/api/webhooks/<id>/<jeton>`) ; e-mails (regex) ; **pseudo
  MangaCollec et nom du compte** (remplacement exact, y compris dans `/user/<pseudo>/`) ; adresses IPv4/IPv6 ;
  chemins `/calendar/<jeton>.ics` et `/gift/<jeton>`. Les identifiants techniques (UUID de série) peuvent rester.
- Contenu proposé du ZIP (`zipfile` stdlib, aucune dépendance) : `manifest.json` (version, `ASSET_VERSION`, schéma,
  Python, OS, fuseau, heure, drapeaux de configuration **booléens** : planificateur, cookie sécurisé, `BACKUP_DIR`
  monté, SMTP configuré…), `connecteurs.json` (id, actif, explicite, configuré, dernier succès, dernière erreur
  expurgée), `taches.json` (états synchro/prix/BnF/mise à jour), `sync_log.json` (expurgé), `schema.json`
  (version + nombre de lignes par table — **à valider** : révèle la taille de la collection, pas son contenu),
  `journal.txt` (tampon expurgé), `navigateur.json` (envoyé par le front). Route : `POST /api/diagnostics` (corps =
  contexte navigateur) → `application/zip`. Bouton dans *Paramètres › Signaler un problème* (pas de nouveau menu).
- Tests : injecter un secret, un e-mail, le pseudo et une IP dans les journaux et `sync_log`, vérifier leur absence de
  chaque fichier du ZIP ; vérifier qu'aucune table métier n'est lue.

### 9.3 Création directe d'une issue GitHub

Existant : lien `https://github.com/<repo>/issues/new?title&body&labels` ouvert par l'utilisateur
(`parametres.js:697-701`), aucun jeton. Connecteur `github` en lecture seule (mises à jour, `updates.py`).

Option « jeton saisi dans l'interface » [NT, non implémenté] :
- API REST `POST https://api.github.com/repos/{owner}/{repo}/issues` (hôte fixe : pas de SSRF), jeton **fine-grained**
  limité au seul dépôt `UPDATE_REPO` avec la permission **Issues : lecture/écriture** (métadonnées en lecture) et une
  date d'expiration — **portée exacte à reconfirmer dans la documentation GitHub au moment de l'implémentation**
  (non consultée en ligne dans cet audit).
- Stockage : même mécanisme que §9.1 (`GITHUB_TOKEN_FILE` ou `meta.github_token`), ajouté à `SECRET_META`, jamais
  renvoyé, expurgé des journaux ; capacité « tickets » du connecteur `github`, désactivée par défaut.
- Risques : jeton dans les sauvegardes automatiques (§7) ; dépôt public → le contenu du ticket est **public** (aperçu
  obligatoire avant envoi, contexte expurgé) ; abus limité aux issues du dépôt ; quotas API ; un jeton classique (`repo`)
  donnerait l'accès en écriture au code → à refuser explicitement dans l'aide.
- Limite importante : l'API des issues **ne permet pas de joindre un fichier** [H, à confirmer] : le ZIP de diagnostic
  ne pourra pas être envoyé avec le ticket ; seul un résumé texte expurgé ira dans le corps.
- Recommandation : garder le **lien prérempli** (zéro secret) + **ZIP téléchargé** joint à la main par glisser-déposer
  dans GitHub ; n'ajouter le jeton que si l'utilisateur confirme le besoin (décision).

---

## 10. Limites de cet audit
- Non testé : construction/démarrage de l'image Docker, scénarios E2E (`E2E=1`), comportement réel de Caddy sur
  `X-Forwarded-For`, `pip-audit` (outil absent), couverture de code (outil absent), performance sur gros profil
  (seed cassé), base de production (jamais touchée).
- Les comptages « routes sans appelant » et « routes sans test » sont heuristiques (chaînes) ; les cas signalés ont été
  relus à la main.
- Aucun appel réseau vers des boutiques ni vers GitHub n'a été effectué.
