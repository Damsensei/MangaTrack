# Audit 4.0 — Architecte / dév senior backend

## 1. Ce qui a été réellement testé
- Serveur isolé `devserver.py --profile grand --port 8827` (260 séries, 4 515 tomes) ; copie de base séparée (`devdata.py`) pour les mesures dans le même processus (TestClient + cProfile) et les essais de règles d'achat (aucune écriture sur la base du serveur).
- Mesures HTTP, 5 appels, médiane : `/api/data` **454 ms, 6,7 Mio bruts / 246 Kio gzip** ; `/api/stats` 301 ms (56 Kio) ; `POST /api/plan` **593 ms** ; `/api/reading` 103 ms (500 Kio) ; `/api/budget/overview` 304 ms (2 Kio).
- Constructions de `Catalog` par requête : 1 pour data/stats/reading/overview/boxes/copies/shops ; **2 pour `/api/plan`** et `/api/recommendations`.
- Profil de `catalog.payload` : 958 ms sous cProfile, dont **0,72 s dans `unit_price`** (254 170 appels à `normalize` : les mots-clés « édition spéciale » sont renormalisés à chaque tome, `catalog.py:137-141`). `Catalog.__init__` = 32 ms seulement : le coût est dans les vues, pas dans la lecture SQLite.
- Playwright Chromium 1440 et 390 px : accueil affiché en 0,85 s, réseau calme à 1,8-2,1 s ; au démarrage `/api/budget/overview` est appelé **2 fois** ; `reload()` après une mutation = **810 ms** (re-téléchargement complet de `/api/data`) ; `openSeries()` ouvre une modale sans changer l'URL (le hash reste `#stats`) ; recherche ≈ 35-40 ms après anti-rebond ; 1 376 nœuds DOM sur la collection (pagination `S.limits`) ; 0 erreur JS.
- Module ES : `<script type="module" src="/assets/theme.js">` injecté sous la CSP actuelle → aucune violation ; `/assets/*.js` est servi en `text/javascript`. **Les modules natifs sont donc utilisables sans changer la CSP.**
- Captures : `tests/e2e/screenshots/avant/architecte-backend/` (collection 390/1440, fiche série en modale).

Biais du jeu fictif : les couvertures sont des `data:` SVG (834 octets en moyenne). En production (URL https ≈ 90 octets), `/api/data` ferait plutôt ~3 Mio bruts pour 4 500 tomes. Ça reste trop lourd.

## 2. Problèmes

| Prio | Domaine | Problème | Preuve | Proposition |
| --- | --- | --- | --- | --- |
| P0 | Finances | **Dépenses de l'année : deux vérités incompatibles.** `stats.overview` utilise les achats de la liste seulement s'il en existe au moins un, sinon les prix saisis sur les tomes. Mesuré : 2026 = 8 912 € ; après un seul achat de 7 € reçu → 2026 = **14 €**. | `stats.py:66` ; essai `rules.py` | Un registre unique des dépenses (§5), lu par stats, budget et accueil |
| P0 | Finances | Les prix payés en dehors de la liste d'achats (exemplaire supplémentaire, note de tome, coffret à 30 €) ne comptent **jamais** dans le budget : la ligne « payé du mois » ne bouge pas (mesuré). À l'inverse, `paid_total` de `/api/data` additionne `volume_notes`, que la réception alimente aussi (`purchases.py:167` puis INSERT `volume_notes`). Même argent, deux tables. | essai `rules.py` | Idem : une seule écriture comptable par achat |
| P0 | Achats | **La précommande n'existe pas comme notion.** C'est une « commande » sur un tome à paraître. Elle est comptée en « engagé » dès aujourd'hui pour sa totalité (`purchases.py:294`), retirée de la prévision de son mois de sortie, puis rattachée à la date de commande lors de la réception (`paid_on = purchased_at or ordered_at`) : une précommande passée en novembre et reçue en mars modifie **après coup** le « payé » de novembre (mesuré). | `purchases.py:167,294` | Statut `precommande` explicite, avec mois d'imputation = date de sortie (ou date de débit saisie) |
| P1 | Achats | Deux chemins pour une même transition, avec deux règles différentes : `PATCH /api/todos` « commande » ne renseigne pas `ordered_at` (mesuré : None) ; un passage en « acheté » via PATCH date l'achat d'aujourd'hui, alors que `/receive` reprend la date de commande. | `main.py:580` ; `purchases.py:167` | Supprimer `status` du PATCH et n'autoriser que les transitions `order/receive/cancel` |
| P1 | Perf | Chaque mutation renvoie les 6,7 Mio de `/api/data` (34 `reload()` dans le JS), et `/api/data` recalcule à chaque fois suggestions et statistiques | `app.js:1760` | Réponses partielles + version d'état (ETag) |
| P1 | Perf | `related()` et `universe()` parcourent tout le catalogue pour chaque édition, soit O(éditions × séries). Les auteurs synchronisés font grossir le catalogue au-delà de la collection : coût quadratique. 400 Kio de `related`/`universe` sont envoyés pour toutes les éditions, alors qu'ils ne servent qu'à la fiche. | `catalog.py:180,226` | Les calculer à la demande, dans l'endpoint de la fiche |
| P1 | Perf | `plan` construit `Catalog` 2 fois, calcule `overview` puis les 4 stratégies | `purchases.py:419-423` | Un seul contexte par requête |
| P1 | Front | Budget calculé 2 fois : côté client `budgetState()` (sans report ni budget exceptionnel) pour la tuile d'accueil, puis remplacé par le serveur (v3.js:137). Le chiffre change à l'écran et `overview` part 2 fois. | `app.js:566,1289` ; `v3.js:137` | Le serveur seul calcule ; supprimer `budgetState`/`purchasePlan` |
| P1 | Front | Le patron « réaffecter les globales » est intenable : `VIEWS.reglages` est réenveloppé **4 fois** (v3.js:306/469/486, settings.js:20) ; `openEdition` 2 fois (v3.js:337, series.js:53) ; `renderBudget` d'app.js est mort mais toujours chargé. Le comportement dépend de l'ordre des 12 `<script>`, chaque surcharge décore le DOM après le rendu, et un renommage dans app.js casse silencieusement les surcouches. | `index.html` | Modules ES (§6) |
| P2 | Plateformes | Activation de MangaCollec lue à deux endroits : `meta.mangacollec_disabled` (Catalog) et `connectors.is_enabled` (payload, sync) | `catalog.py:66` ; `library.py:61` | Une seule source, `connectors` |
| P2 | Domaines | `features.py` (91 définitions : prêts, sauvegarde, import, ISBN, cadeaux, catalogue local) et `standalone.py` (« routes v3 ») sont découpés par version, pas par domaine | — | Routeurs par domaine (§4) |
| P2 | Lecture | `reading.read_upto` (dérivé) est encore écrit et lu (`to_read` vaut `None` si absent, `catalog.py:304`) : la pile à lire dépend d'une table de compatibilité | — | Dériver de `reads` seulement ; retirer `PUT /editions/{id}/reading` |

Possession et lecture : côté backend, la séparation est correcte. `reads` est indépendant de `possessions`, et `volume_view.read` est un champ distinct de l'état. Le mélange observable relève du front.

## 3. Supprimer, fusionner ou déplacer
- **Supprimer** : `budgetState`/`purchasePlan` et l'ancien `renderBudget` (app.js:1289-1393), `VIEWS.accueil` d'app.js réduit à un socle décoré, `PUT /api/editions/{id}/reading` et le `status` du `PATCH /api/todos`, `related`/`universe`/`suggestions`/`stats` dans `/api/data`.
- **Fusionner** : `volume_notes` et `copies` en `copies` (le premier exemplaire devient une ligne comme les autres) ; les montants de `todos` et `volume_notes.paid_price` en un registre `ledger` ; `statistics()` (catalog.py) et `stats.overview` en un seul service paramétrable ; les deux drapeaux MangaCollec.
- **Déplacer** : `features.py` et `standalone.py` vers des routeurs `routes/{collection,series,purchases,budget,reading,stats,connectors,system}.py`. `catalog.py` garde le cœur de lecture (index en mémoire), et les calculs métier vont dans `services/`.

## 4. Évolutions backend nécessaires
Cache : un `Catalog` mémorisé par processus, invalidé par un compteur `meta.data_version` incrémenté à chaque écriture (sessions `db.session` en écriture). Les GET répondent en `ETag: W/"<version>"` et le front revalide. `unit_price` est mémorisé par édition. Objectif : moins de 50 ms par lecture pour 5 000 tomes.

| Endpoint | Rôle |
| --- | --- |
| `GET /api/library?view=series\|volumes&q=&filters…&sort=&cursor=&limit=` | Collection paginée et allégée : une carte = id, titre, couverture, possédés/parus, lus, manquants, statut, prochaine sortie. Pas de `related` ni de prix détaillés. |
| `GET /api/series/{id}` | Fiche agrégée : méta, éditions, tomes (état, lu, prix, exemplaires), coffrets, sorties, historique d'achats et dépenses de la série (registre), coût pour compléter, séries liées et univers calculés à la demande, notes |
| `GET /api/stats?from=&to=&series=&publisher=&kind=&type=&group=` | Statistiques filtrables, une seule implémentation |
| `GET /api/home?widgets=…` | Données de widgets (budget, à acheter, sorties, presque complètes, pile à lire), une requête |
| `GET/PUT /api/me/layout` | Ordre et visibilité des widgets |
| `GET/POST/DELETE /api/lists`, `/api/lists/{id}/items` | Favoris, collections personnalisées, filtres sauvegardés (`kind=favoris\|collection\|filtre`, `query` JSON) |
| `POST /api/purchases/{id}/preorder\|order\|receive\|cancel\|refund` | Machine à états unique |
| `GET /api/budget?month=` | Vue budget fondée sur le registre |

Règles cibles : **prix public** = relevé ou saisi par l'éditeur ; **prix estimé** = moyenne (toujours marqué comme tel) ; **payé** = ligne du registre (unique). Une précommande est engagée et imputée au mois de sortie ou de débit. Elle ne figure jamais à la fois dans « engagé » et dans « estimé ».

## 5. Migrations de schéma requises (v6 à v9, sauvegarde et SAVEPOINT existants)
- **v6** `ledger(id, purchase_id NULL, volume_id NULL, box_id NULL, copy_id NULL, kind[achat|port|remboursement|revente], amount, currency, booked_on, source)`. Reprise : achats reçus de `todos` (prix, port, remboursement), puis `volume_notes.paid_price` **seulement** pour les tomes sans achat reçu, puis `copies.paid_price`/`sold_price`. Contrôle de non-double-comptage dans le test de migration. Index `(booked_on)`, `(volume_id)`.
- **v7** `todos` : statut `precommande`, colonnes `charge_on` (date de débit prévue) et `expected_at`. Reprise : `commande` sur un tome dont `release_date > ordered_at` → `precommande`. Ajout de `box` comme `kind` d'achat.
- **v8** `lists(id, kind, name, query_json, position, created_at)`, `list_items(list_id, entity, entity_id, position)`, `ui_prefs(key, json)` (widgets).
- **v9** `copies` absorbe `volume_notes` (une ligne `is_first=1` par tome), `volume_notes` reste une vue de compatibilité pendant une version ; suppression du drapeau `meta.mangacollec_disabled` après bascule vers `connectors`. Ajout de l'index `local_possessions(owned)` et de `reads(read_at)`. La sauvegarde `personal-v3` reprend `ledger`, `lists` et `ui_prefs` et continue d'accepter `personal-v1` et `personal-v2`.

## 6. Architecture front cible (sans build)
- **Modules ES natifs**, vérifiés sous la CSP actuelle : `index.html` charge un seul `<script type="module" src="/assets/main.js">`. Le serveur doit accepter un sous-dossier (`/assets/js/{path}`, liste blanche par glob, refus de `..`). Comme `?v=` n'est ajouté qu'aux URL du HTML, les imports relatifs ne sont pas versionnés : garder `Cache-Control: no-cache` (revalidation ETag déjà en place). Pas d'import map : externe non supporté, inline soumis à la CSP (non testé).
- **Routeur hash** : `#/accueil`, `#/collection?f=…`, `#/serie/<id>`, `#/serie/<id>/tomes`, `#/achats/budget`, `#/stats?periode=…`. Il fonctionne sans route serveur supplémentaire. History API possible plus tard via un catch-all `GET /{path}` → index (exclure `/api`, `/assets`, `/calendar`, `/gift`, `/login`, `/setup`), mais le gain ne justifie pas le risque. Au retour, l'état de la collection (filtres, recherche, défilement) est sérialisé dans l'URL et `sessionStorage`.
- **Découpage** : `core/{api,store,router,dom,format}.js`, `components/{card,volume-grid,state-badge,chart,modal,widget}.js`, `pages/{home,library,series,purchases,budget,releases,discover,stats,settings}.js`. Chaque page exporte `mount(root, params)` et `unmount()`, rendue par composition et non par décoration du DOM d'un tiers.
- **État** : un `store` unique par ressource (`library`, `series:<id>`, `budget:<mois>`), cache mémoire et IndexedDB (le hors-ligne existant), revalidation par ETag. Les mutations retournent l'entité modifiée et invalident les clés concernées : fin du `reload()` global.
- **Chargement progressif** : `import()` dynamique par page (stats et réglages chargés seulement si visités), pagination par curseur et `IntersectionObserver` pour la bibliothèque, images `loading="lazy"` et dimensions fixes.

## 7. Cinq recommandations majeures
1. **Registre comptable unique (`ledger`) et machine à états d'achat avec précommande** : c'est le seul moyen de garantir « jamais de double comptage » et de distinguer payé, engagé et estimé. Aujourd'hui, trois chiffres « dépensé » coexistent et se contredisent (8 912 € contre 14 €).
2. **Abandonner `/api/data` monolithique** au profit d'endpoints par écran, de la pagination et d'ETag. 6,7 Mio et 450-800 ms à chaque clic ne passeront pas à 5 000 tomes sur mobile.
3. **Catalog mémorisé et invalidé par version**, plus les correctifs ciblés (`unit_price` mémorisé : −70 % du temps de payload ; `related`/`universe` à la demande). Le gain est immédiat et le risque faible.
4. **Front en modules ES et routeur hash** avec une vraie page `#/serie/<id>`. Il faut supprimer le patron de réaffectation plutôt que l'étendre, car chaque lot ajoute une couche de surcharges.
5. **Routeurs et services par domaine** (collection, catalogue, achats/budget, lecture, stats, connecteurs, système). Les connecteurs restent des adaptateurs derrière `connectors`, avec une seule source d'activation, pour que tout fonctionne connecteurs coupés.
