# Reprise MangaTrack v4 du 29 novembre 2026

## Point de départ

- Branche feature/standalone-v3, HEAD et branche distante à 4845215, arbre de travail et index propres. La consultation de l’origine a confirmé main à 69e3b9a. Six commits v4 séparent les deux branches.
- 691e841 prépare les audits, les profils fictifs et le serveur. 6d07af0 à d87245d introduisent le registre, les migrations 6 à 8, le contrat API, la coque v4 et les premiers tests. f032ad9 et 4845215 ajoutent les widgets, les achats, la bibliothèque, les onglets secondaires, les sections statistiques, l’ajout et le magasin.
- À l’interruption, L3 à L5 étaient en cours. La bibliothèque et les statistiques existaient en modules, tandis que les routes affichaient encore les vues provisoires. Le magasin chargeait une feuille de style absente. Les E2E historiques visaient les sélecteurs v3.

## Corrections

- Collection raccordée à la bibliothèque et aux vues Lecture, Prêts, Doublons et Idées. Styles de disposition, de densité et de lecture ajoutés. La fiche série conserve une page dédiée, avec panneau de tome et actions de possession et de lecture.
- Le retour depuis une fiche réemploie l’entrée d’historique de la collection. Le routeur décode les paramètres et les requêtes une fois, ce qui préserve les caractères de recherche réservés. Le panneau de tome vérifie l’appartenance à la série.
- Les statistiques utilisent le backend, ses dimensions, ses filtres et ses graphiques. Le tableau masque le bouton de pagination quand toutes les lignes sont visibles. Les vues auteur, éditeur et genre sont dans cet espace. Les requêtes de statistiques devenues obsolètes sont annulées.
- La CSS du magasin est fournie. Une réponse ancienne de simulation du panier ne remplace plus l’état produit par la dernière demande.
- Tests v4 ajoutés dans tests/e2e/test_e2e.py. Le test de migration historique rouvre la même base et vérifie l’inventaire, la version et l’unicité de la sauvegarde préalable.

## Preuves et limites

- `python -m unittest discover -s tests -t .` avec l’environnement virtuel existant. La suite finale a exécuté 146 scénarios dont 133 réussis et 13 ignorés (navigateur). Les tests API couvrent notamment les sessions, CSRF, achats, précommandes, budget, import, restauration, connecteurs inactifs et règles du registre.
- `E2E=1 python -m unittest tests.e2e.test_e2e` exécuté avant corrections sur Uvicorn et Chromium, avec base temporaire. Les 11 scénarios historiques échouent sur des étapes et sélecteurs v3. Conserver les assertions métier lors de leur portage.
- Les deux scénarios v4 se lancent avec `E2E=1 python -m unittest tests.e2e.test_e2e.BrowserTests.test_v4_responsive_routes_and_collection_return tests.e2e.test_e2e.BrowserTests.test_v4_collection_actions_and_local_store_lookup`. Résultat : 2 réussis, 0 échec. Ils couvrent la connexion réelle, 14 routes à 390, 768, 1440 et 1920 px, le retour avec recherche, les couleurs de lecture, les actions de tome, le filtrage par éditeur, la recherche ISBN locale et le téléchargement CSV. Captures dans tests/e2e/screenshots/, ignorées par Git.
- `python -m pip_audit -r requirements.txt` ne signale aucune vulnérabilité connue sur les dépendances applicatives résolues. L’audit du venv signale 10 entrées portant sur pip 25.3. Le pip présent dans l’image Docker reste à contrôler à la construction.
- La migration a été vérifiée avec des fixtures historiques, dont la reprise des dépenses, le rollback sur panne et la sauvegarde préalable. La base réelle, une copie représentative des données réelles et le rollback sur un volume conteneurisé restent à valider.
- Compose conserve le projet mangacollec-addon, le volume manga_data et le montage hôte des sauvegardes. Le playbook générique appelle Compose à l’état present, attend la santé du conteneur et conserve les volumes. Huit fichiers YAML (Compose, CI, catalogue, projet MangaTrack et modèle de déploiement) ont été analysés par PyYAML. Docker et ansible-playbook sont absents de l’environnement utilisé. La configuration exacte de la tâche Semaphore et sa branche restent à confirmer.

## Priorités avant livraison

1. Porter les onze E2E v3 en conservant leur couverture de la réception, du panier, du hors-ligne, de l’import, des coffrets, des éditions, du thème et des connecteurs. Vérifier la parité des actions de fiche série et de gestion des données. Mesurer le défilement au retour, les tris, la densité et la recherche avec le profil grand.
2. Vérifier les parcours achats, précommandes, budget et calendrier avec des actions de bout en bout et la cohérence des montants. Compléter les interactions des panneaux de série (éditions, coffrets, informations personnelles et registre de la série).
3. Construire l’image avec Python 3.13, valider la configuration Compose et vérifier la santé et les données après redémarrage. Vérifier la syntaxe Ansible et tester le déploiement sur un hôte isolé.
4. Confirmer la révision consommée par la tâche Semaphore. Le plan de livraison et la branche de travail utilisent `main`. Vérifier le volume et un instantané SQLite cohérent sur une copie isolée. Valider la restauration avec l’ancienne image et la copie d’avant migration avant diffusion.
5. Relire le diff depuis origin/main et les fichiers explicitement sélectionnés. Laisser les bases, captures, journaux, environnements virtuels et sauvegardes hors de Git.

## Retour arrière à vérifier sur une copie isolée

Conserver l’image déployée et un instantané SQLite cohérent de la base et des réglages avant la migration. Sur une copie isolée, démarrer la v4, vérifier les données, puis arrêter le service. Restaurer l’instantané dans un volume de test et démarrer l’image précédente sur ce volume. Vérifier la connexion, l’inventaire et le budget. Conserver séparément l’état de la base v4 pour la reprise des écritures effectuées depuis la migration.

## Périmètre Git

Les changements de reprise concernent uniquement ce projet. Inclure .gitignore, AGENTS.md, docs/HANDOVER-CODEX.md, docs/PROGRESS.md, app/static/v4/core/router.js, app/static/v4/pages/{collection,collection-shared,serie,stats,stats-table,magasin}.js, app/static/v4/css/pages/{collection,magasin}.css, tests/e2e/test_e2e.py et tests/test_standalone.py. Aucun commit ni push effectué.

Verdict de livraison et de déploiement **NO GO** tant que la parité navigateur et la chaîne de déploiement restent incomplètes.

Archive des commandes préparées avant la consolidation des branches. Pour les changements actuels, reprendre le diff et sélectionner les fichiers concernés depuis `main`.

```powershell
git diff --check
git diff --stat origin/main
git add -- .gitignore AGENTS.md docs/HANDOVER-CODEX.md docs/PROGRESS.md app/static/v4/core/router.js app/static/v4/pages/collection.js app/static/v4/pages/collection-shared.js app/static/v4/pages/serie.js app/static/v4/pages/stats.js app/static/v4/pages/stats-table.js app/static/v4/pages/magasin.js app/static/v4/css/pages/collection.css app/static/v4/css/pages/magasin.css tests/e2e/test_e2e.py tests/test_standalone.py
git diff --cached --check
git diff --cached --stat
git commit -m "Stabilise les parcours MangaTrack v4"
git push origin main
```

La consolidation a publié `50d04cf` sur `main` et supprimé `feature/standalone-v3`. Vérifier la révision consommée par Semaphore avant toute exécution de la tâche.

## Suivi des demandes utilisateur après publication de main

Voir les deux demandes et leurs critères dans [BACKLOG.md](BACKLOG.md). Le parcours v4 test_v4_shops_and_previous_missing_volumes vérifie la recherche globale de Naruto Two Blue Vortex, le rendu d’une réponse boutique simulée, l’écriture réelle en liste d’achats et le marquage groupé de deux tomes avec lecture inchangée. Aucun site marchand réel n’a été interrogé par ce test.
- Recherche universelle demandée ensuite. La recherche globale interroge le catalogue local en parallèle du store de collection. La fiche hors collection réutilise GET /api/series/{id}/sheet et ouvre les actions d’achat sans suivi préalable. Le résultat AniList à la demande s’appuie sur le panneau Découverte existant. Le test test_v4_universal_search_opens_an_unfollowed_profile vérifie les deux types de résultats, le choix du tome et le maintien hors collection.

## Retrait de série et réintégration

- Depuis la fiche, utiliser **Retirer cette série**, puis **Retirer la série** dans la confirmation. La fiche passe à **Hors collection** avec **Réintégrer à la collection**.
- Les routes existantes `POST /api/series/{id}/remove` et `POST /api/series/{id}/restore` gèrent l’action. La fiche agrégée expose `removed`. Le marqueur de retrait dans `dismissed` permet de masquer la série de `/api/data` en conservant les données métier. Les retraits historiques gardent leur compatibilité. Ce marqueur utilise le mécanisme de sauvegarde personnelle existant.
- Examiner à la reprise le parcours complet et les cas de synchronisation et de restauration. Conserver les scénarios de recherche universelle, d’achat hors collection et de possessions groupées lors de tout changement de fiche.

## Recherche universelle, suivi sans possession et descriptifs (Claude, 29/11, non commité)

**Règle métier** : collection = possession. Une série suivie sans tome possédé n'apparaît ni dans Collection › Mes séries, ni dans les compteurs de possession (`/api/stats` `owned`, `series`, nouveau `editions_owned` ; `/api/data` `stats.totals.series|volumes` étaient déjà calculés sur la possession). Elle a son espace **Achats › Suivies** (`#/achats/suivies`) — choix : Achats regroupe déjà ce que l'on veut acquérir (liste, calendrier, manquants), et l'utilisateur refuse que « suivre » ressemble à « posséder ». La bibliothèque affiche un lien « N séries suivies sans tome possédé → Achats › Suivies ». Le retrait de série reste en place ; pour une série non possédée le bouton s'appelle « Ne plus suivre » (même route `/remove`).

**Backend** (`app/library.py`, `app/features.py`, `app/stats.py`) :
- `create_series(..., follow=True)` : `follow=False` crée une série seulement connue (aucun `local_follows`, sauf tomes possédés).
- `adopt_online_series` + `POST /api/catalog/online/adopt` : crée ou retrouve (même `anilist_id` dans `series_info`, sinon même titre normalisé) la série locale d'un résultat en ligne ; suit si `follow` ; enregistre la correspondance AniList (manuelle, relue à l'ouverture des Infos) ; possession uniquement par `owned` explicite.
- `add_series_todos` + `POST /api/series/{id}/todos {numbers, edition_id?}` : tomes → liste d'achats (`a_acheter`, prix public estimé), ignore possédés/déjà présents, ne suit pas.
- `search_catalog` : `owned`, `following`, `removed` par résultat. `stats.overview.editions_owned`.
- Tests : `tests/test_recherche.py` (6).

**Front** : `main.js` (recherche groupée, connecteurs, ISBN), `core/router.js` (route `#/decouverte/<id>`), `core/ui.js` (`Notice(opts, ...enfants)`), nouveaux `pages/serie-actions.js`, `pages/serie-infos.js`, `pages/decouverte.js`, `pages/achats-suivies.js` ; modifiés `pages/serie.js` (onglets Tomes · Infos, bandeau « suivie, aucun tome possédé », fiche catalogue avec résumé et actions), `pages/collection-library.js` (portée = possédées), `pages/collection-tabs.js` (`openDiscover` → page découverte), `pages/achats.js` (onglet Suivies), `pages/ajout.js` (`?creer=1`, lien MangaCollec si actif, libellés suivie/possédée), `pages/stats-sections.js`, `css/components.css`. Docs : `docs/API-V4.md`, `app/static/v4/README.md`.

**Tests E2E** : `tests/e2e/test_v4_recherche.py` (hérite du serveur isolé de `test_e2e.py`, scénarios parents neutralisés ; AniList simulé par `page.route`, descriptif écrit dans la base de test). Deux assertions de `test_e2e.py` adaptées aux nouveaux libellés : option « Connue · non suivie » au lieu de « Hors collection », option du retrait ciblée dans le groupe `[data-group=connues]` (l'option « Créer « titre » à la main » porte aussi le titre).

**Limites** : AniList ne fournit ni auteurs ni éditeur français (formulaire prérempli modifiable) et son nombre de tomes est souvent japonais ; « Ajouter à mes achats » vise l'édition principale (l'API accepte `edition_id`) ; le lien MangaCollec ouvre une recherche web `site:mangacollec.com` puis le collage du lien dans Ajouter ; `/api/discover` exige AniList actif (message sinon). Aucun appel réel à AniList/Wikipédia n'a été fait pendant les tests. `docs/PROGRESS.md` non modifié (tenu par le responsable).

## Fiche série, éditions et panneau tome : régressions P0/P1 (Claude, 29/11, non commité)

Référence : `docs/audit-4.0/parite-v3-v4.md` lots S0 (#42, #48, #49), S1 (#43, #47, #52, #54, #55, #56, #46) et S2 (#60-#65, #68, #69, #71). Aucun changement backend : toutes les routes existaient.

**Fichiers** : `app/static/v4/pages/serie.js` (branchement), nouveaux `pages/serie-tome.js` (contenu du panneau tome) et `pages/serie-editions.js` (outils d'édition), nouvelle feuille `css/pages/serie.css` (chargée par `useCss("serie")`), nouveau `tests/e2e/test_v4_serie.py`.

**Comportement** :
- Grille : mode **Collection** = toucher ouvre le panneau (lien `#/serie/<id>/tome/<vid>`, inchangé) ; mode **Lecture** = toucher le tome N appelle `POST /api/volumes/{id}/read-until {read: !lu}` (lus 1→N, ou non lus N→fin), écriture optimiste via `store.mutate`, sans panneau. Un tome lu non possédé s'affiche « lu » en mode Lecture. Légende dans un `<details>` ouvert par défaut.
- En-tête : bouton **Favori** (`aria-pressed`, `setFavorite` de `collection-shared.js` : liste Favoris + `PUT /personal {favorite}`), liste **Priorité** (`PUT /api/series/{id}/personal {priority}`), bouton **« Manquants → liste d'achats (N) »** (`addTodos` → `POST /api/todos/bulk`). La fiche lit `GET /api/series/{id}/sheet` en arrière-plan (favori, priorité, coffrets, éditions hors collection).
- Panneau tome (`VolumePanel`) : possédé → Marquer lu/non lu, « Lu jusqu'ici (t.1 → N) », Retirer de la collection, rubriques **Mon exemplaire** (`PUT /volumes/{id}/personal`), **Prêter** (un tome ou toute l'édition, `POST /api/loans`) / **Rendu**, **Exemplaires** (ajout `POST /api/copies`, statut possédé/à vendre/vendu avec prix de vente `PATCH`, suppression confirmée `DELETE`) ; manquant → Marquer possédé, **Acheter** (`POST /volumes/{id}/buy`, registre), Ajouter à la liste, Prix cible ; à paraître → **Précommander** (`preorderVolume` : liste + `/order`), Ajouter à la liste ; tous → **Où l'acheter** (`GET /volumes/{id}/shops` : boutons « Acheter sur X » si `buy_url`, liens, prix relevés ; « Relever les prix » seulement si le connecteur Boutiques est actif ; comparateur `PriceCompare`) et **Corriger** (date, ISBN, titre via `PUT /api/catalog/volume/{id}` ; « Annuler mes corrections » pour les tomes non locaux). Le contenu du panneau est redessiné sur place après chaque écriture (rubrique ouverte conservée).
- Outils d'édition (repliés sous chaque grille) : suivre / ne plus suivre, prix unitaire et « Prix par défaut », plage « 3-12 » je les ai / je ne les ai plus, coffrets (liste, posséder, créer), nouveau tome (éditions `local-` seulement). Bloc « Éditions » : autres éditions à suivre, créer une autre édition, supprimer définitivement une série locale (confirmation).

**Tests** : `E2E=1 python -m unittest tests.e2e.test_v4_serie` (5 scénarios : mode Lecture 1→N puis annulation, panneau par état à 390 et 1440 px avec exemplaire, liste, prix cible, achat direct, précommande et correction, prêt/rendu et exemplaire revendu puis supprimé, outils d'édition, favori/priorité/manquants/suppression à 768 et 1920 px ; 0 erreur JS, 0 débordement, aucun appel externe).

**À reprendre par le propriétaire de `tests/e2e/test_e2e.py`** : `test_v4_collection_actions_and_local_store_lookup` bascule en mode Lecture puis attend le panneau (« Marquer lu ») ; en mode Lecture, toucher marque désormais 1→N. Retirer le clic sur « Lecture » et viser `.vol-grid a.vol[data-state=possede]`. Les libellés du panneau utilisés par ce test sont conservés.

**Limites** : relevé de prix et boutons « Acheter sur X » vérifiés seulement connecteur coupé (lien d'achat direct absent pour les ISBN 979 sans ISBN-10) ; « Annuler mes corrections » non exercé (profils de test entièrement locaux) ; hors ligne : le mode Lecture passe par la file d'écritures, les autres actions du panneau exigent le réseau (`noQueue`). `app/static/v4/README.md` (liste des modules) reste à compléter avec `serie-tome.js` et `serie-editions.js`.

## Parité hors fiche (lots S3, S4, P2) et portage des E2E v3 (Claude, 29/11, non commité)

Référence : `docs/audit-4.0/parite-v3-v4.md`. Aucun changement backend ni dans `core/*`, `components.css`, `serie*`.

**Corrigé** :
- #7 (S3) Report ⇄ : Paramètres › Avancé liste « À reporter (N) » (`GET /api/outbox`), liens vers chaque outil actif, « Fait sur X » / « Fait » (`POST /api/outbox/{id}/done {tool}`), « Tout marquer fait » (confirmation). `main.js` : compteur `#outbox-link` « ⇄ N » en en-tête, uniquement en mode avancé et s'il reste des éléments (événement `mt4:outbox`, revalidation après modification des données).
- #8 Synchronisation : `main.js` suit `/api/status` après l'événement `mt4:sync` (ou si une synchro tourne au démarrage), toast de fin puis rechargement. #129 : « Synchroniser… » propose Rapide / Complète / Tout relire (`parametres.js`, `syncMenu`).
- #133 « Proposer depuis mes prix payés » (`GET /api/prices/learn`, cases à cocher, rien d'écrit sans « Appliquer »).
- S4 #65/#69 : Collection › Prêts « Prêter des tomes » (série, édition, « 1-3, 5 », emprunteur → `POST /api/loans`) ; Doublons « Ajouter un exemplaire » (`POST /api/copies`). Les textes ne renvoient plus au panneau. Doublons sans prix ajoutés ici retenus dans l'état de vue (aucune route ne liste tous les exemplaires).
- #114 Idées : AniList coupé → « Activer AniList » (Paramètres › Connecteurs), plus de « Analyse lancée ».
- #142 « null » : `replaceChildren` filtré dans Budget, Calendrier (.ics sans adresse), Plan, sélection de la liste d'achats, densité en vue Tableau. #143 et autres accords (« tomes manquants », « achat(s) », aperçu d'import, « éditions dont 1 complète »…).
- #14 Accueil : « Bonjour · N séries · N tomes possédés · synchronisé … ». #29 Collection : résumé « tomes possédés · valeur ». #13 Vue Tableau : « Exporter ce tableau (Excel) » / « Envoyer par e-mail » (`POST /api/export`, `/api/mail` avec `sheet`). #95 Achats › Liste : export Excel / e-mail. #78 Calendrier : « Envoyer sur Discord » (`/api/notify/digest`).

**Non traité (P2)** : #23/#24 pas jour/semaine/année, cumul, masquage des imports en masse, journal par jour (Stats) ; #26/#27 vue Éditions, puce « Intégrale » ; #72 ⚠ épuisement ; #115/#116 filtres Idées (France, catégories, adulte) ; #119 type et export dans Stats ; #21 bande de couvertures.

**Besoins hors périmètre** : `coffret:oui` ne trouve rien (aucun champ coffret par tome/édition dans `/api/data`, `core/search.js` lit `v.box`/`e.boxes`) ; le service worker ne met en cache que les modules déjà ouverts : une page jamais visitée en ligne échoue hors ligne (`sw.js` : précharger `pages/*.js`) ; textes serveur « manquant(s) » (raison du plan) et `core/offline.js` « modification(s) ».

**E2E** (`tests/e2e/test_e2e.py`) : les 11 scénarios v3 portés en v4 — tours aux 4 largeurs (desktop 1440/1920 en mode avancé, mobile 390/768 ; 33 routes dont toutes les rubriques, fiche et panneau tome : 0 erreur JS, 0 requête externe, 0 réponse ≥ 400, 0 débordement, aucun nœud texte « null »), réception d'une commande, PWA hors ligne (file via `core/api.js`, rejeu, purge à la déconnexion), import Excel avec aperçu, coffret (créé par API ; saisie couverte par `test_v4_serie.py`) + plage par la sélection de la collection, lecture (pile + « Lu »), thème sombre, magasin (verdicts, panier, achat au registre, lien Amazon `/dp/` via `/shops`), lecture en masse par la sélection + thème mémorisé (Paramètres › Apparence), connecteur on/off. Nouveau `test_v4_loans_copies_outbox_and_honest_texts`. `test_v4_collection_actions_and_local_store_lookup` ouvre le panneau en mode Collection. `wait_for_function` est interdit par la CSP (eval) : utiliser des locators. Résultat : 17/17 + `test_v4_recherche` 4/4 + `test_v4_serie` 5/5 ; unitaires 167 OK (26 ignorés).

## Audit partagé de MangaTrack 4.1 du 30 novembre 2026

Référence auditée : main, d0ac7bc. Deux agents ont examiné séparément le backend et le frontend. Voir les critères et priorités dans [BACKLOG.md](BACKLOG.md#régressions-41-confirmées-le-30-novembre-2026).

- Magasin, app/static/v4/pages/magasin.js:342,427,451 : le prix moyen « Manga » préremplit le prix payé. Valider sans saisie a créé une écriture réelle de 7,20 €. Vérifier aussi le panier. La reprise après échec partiel est un risque relevé par lecture du code et reste à reproduire.
- Sauvegardes, app/covers.py:27 et app/backup.py:134 : une couverture PNG fictive répondait 200 après envoi. Après restauration de l’export SQLite seul puis, séparément, de l’export JSON personnel sur des répertoires neufs, la fiche répondait 200 et l’image 404. L’archive Docker de tout /data inclut /data/covers et suit une procédure distincte.
- Recherche, app/static/v4/main.js:123,137,194 : « tome:18 » affiche un tome manquant dans « Dans ma collection », comme un ISBN inconnu. Pour un ISBN catalogue hors collection, le lien ouvre la fiche de la série sans sélectionner le tome.
- Mode magasin, app/static/v4/pages/magasin.js:107 : retarder la réponse du premier ISBN permet de reproduire le retour du verdict précédent après une seconde saisie.
- Valorisation, app/valuation.py:126,177 : cocher un exemplaire supplémentaire puis décocher le tome principal a fait passer le total de cinq à trois, alors qu’un exemplaire supplémentaire restait possédé. Total attendu : quatre.
- Statistiques, app/stats.py:79,250 : avec un achat de 7 € hors période, la période filtrée a affiché payé 0 €, valeur estimée 22,50 € et écart 15,50 €.
- Envies, app/wishlist.py:126,142 : une série de deux tomes et son tome 1 comptent trois unités. Le coût décompte déjà le tome commun.

Vérifications de référence : python -m unittest discover -s tests -t . → 217 réussis, 62 tests navigateur ignorés par défaut. E2E=1 python -m unittest discover -s tests/e2e -t . → 62 réussis. Reproductions ciblées avec FastAPI TestClient, SQLite temporaire et Chromium sur données fictives. Docker, Semaphore et les connecteurs réels restent à valider séparément. Aucune correction applicative dans ce lot documentaire.

## Audit par profils du 30 novembre 2026

Référence : main à f995770. Ce commit ajoute le brief du lot 4.2 ; l’application reste en 4.1. Trois agents ont travaillé sur des bases fictives isolées. Les critères actionnables sont dans [BACKLOG.md](BACKLOG.md#audit-par-profils-du-30-novembre-2026).

- **Fan et collectionneur expert.** Sept tests API et deux tests Chromium réussis (éditions, coffrets, exemplaires, revente, retrait et réintégration). Le POST d’un numéro existant dans la même édition renvoie 201 et la fiche affiche deux tomes 1. Saisir 0 crée le tome 4 si les tomes 1 à 3 existent (app/library.py:231). La plage « 1 - 3 » renvoie 422 (app/library.py:43). Un coffret déclaré avec 1 et 99 dans une édition de trois tomes est accepté, mais seul le tome 1 est marqué possédé (app/purchases.py:117). Décocher un coffret payé 20 € laisse ses tomes possédés et retire les 20 € du registre sans remboursement (app/purchases.py:132, app/ledger.py:146).
- **Graphiste.** Vingt captures Chromium, cinq pages à 390 et 1440 px, chacune en clair et sombre. Aucun débordement à la racine, erreur console ou appel externe. Sur la fiche, le premier tome commence à y=928 px sur une vue 390 × 844 et à y=956 px sur une vue 1440 × 900. Les boutiques occupent l’espace avant les onglets (app/static/v4/pages/serie.js:352). À 390 px, Tab vers Idées laisse l’onglet partiellement masqué dans Collection (app/static/v4/css/components.css:313). À 1440 px, une rangée de widgets de 610 px contient des corps de 158, 453 et 60 px. Les numéros des sorties peuvent être tronqués avec le titre (app/static/v4/css/pages/accueil.css:4).
- **Lecteur geek.** La recherche universelle, la lecture et la mise en pile en ligne ainsi que le rejeu hors ligne et la purge passent dans les parcours ciblés. Après rechargement et vérification de l’instantané, la Collection s’ouvre sans réseau mais Lecture affiche « Serveur injoignable » jusqu’à la reconnexion. La vue dépend de GET /api/reading, absent de l’instantané (app/static/v4/pages/collection-tabs.js:95, app/static/v4/core/offline.js:57). La recherche « tome:11 » propose de créer une série avec l’expression brute (app/static/v4/main.js). Le test de lecture en masse réussit seul mais échoue après le test de lecture simple en raison du nombre de tomes déjà lus dans la fixture partagée (tests/e2e/test_e2e.py:727).

Contrôle CSS : python tools/check_css_classes.py → 0 classe sans règle. Les connecteurs réels, la production, les coffrets importés réels et l’exécution sur appareil mobile physique ne font pas partie de cette validation.

- **Lecture : rejeu et date.** Avec la fixture API, POST /api/volumes/v-n1/read avec date 2020-03-01, puis POST avec read=true sans date. Deux réponses 200, date finale 2026-11-30. Le défaut d’idempotence peut déplacer l’activité à la date du rejeu (app/reading.py). Les trois tests API Lecture existants passent.

## Écarts entre sources — 26 décembre 2026 (Claude)

Demande : comparer MangaTrack et MangaCollec (puis d'autres sites), indiquer les différences, et qu'un ajout dans MangaTrack arrive sur MangaCollec. L'écriture serveur vers MangaCollec est écartée : l'API de l'application est protégée contre les clients tiers (jeton, en-têtes signés, épreuve anti-robot), la reproduire serait un contournement. L'utilisateur a validé l'arbitrage écart par écart et le report assisté vérifié par la synchro.

- **Fichiers** : `app/sources_diff.py` (nouveau : état effectif via `catalog.Catalog`, comparaison, décisions, `reconcile`), `app/api_sources.py` (2 routes), `app/sync.py` (appel de `reconcile` après lecture de la collection, erreurs isolées), `app/migrations.py` (v13 `source_decisions`), `app/backup.py` (table dans l'export personnel), `app/static/v4/pages/parametres.js` (rubrique `#/parametres/ecarts`, bouton « Voir les écarts » sur la carte MangaCollec), `tests/test_sources_diff.py` (12 tests), `tests/test_sources.py` (le test v12 attend les migrations jusqu'à `LATEST`).
- **Contrat** : voir `docs/API-V4.md` § Écarts entre sources. Ajouter une source = une entrée de `SOURCES` (`snapshot`, `last_sync`, `url`). « Reprendre la source » écrit une saisie locale, supprimée si elle égale la copie MangaCollec (couche de base).
- **Limites** : la rubrique n'a pas été testée dans un navigateur (pas de Chromium/Playwright dans l'environnement) ; seuls la syntaxe JS et le contrôle CSS ont été exécutés. Les écarts ne portent pas sur les lectures (absentes de la page publique MangaCollec). Le favori d'envoi reste à faire (BACKLOG).

## Langue des résumés — 26 décembre 2026 (Claude)

Demande : résumés en français, sauf choix « EN » dans les réglages. Fichiers : `app/enrich.py` (`content_language`, `synopsis`, fiche découverte), `app/sheet.py`, `app/db.py` (défaut `content_language: "fr"`), `app/main.py` (validation), `app/static/v4/pages/serie-infos.js` (`Synopsis`, `synopsisSource`, `missingSynopsis`), `serie.js`, `decouverte.js`, `parametres.js` (Apparence). Tests : `SynopsisLanguageTests` (tests/test_recherche.py), `DiscoverTests` adapté. Limite : pas de traduction ; une série sans page Wikipédia FR n'a pas de résumé en français. Affichage non vérifié dans un navigateur.

## Recherche « titre + tome » et aide du mode magasin — 26 décembre 2026 (Claude)

- `app/static/v4/core/search.js` : `findVolume` décode le numéro (mots-clés tome/t/vol/volume/n°/#, forme collée « t4 », ou nombre final si le reste correspond à un titre connu) ; jeton `{field:"volume", op:"="}` exact sur les tomes, sans effet sur séries/éditions ; `parse(q).volume` et `parse(q).title`. Non décodé : saisie entière contenue dans un titre connu, ou numéro sans titre (« t4 »). Tomes de `globalSearch` triés selon l'ordre des séries.
- `app/static/v4/main.js` : note « Tome N de « titre » », tome non possédé rangé dans « Suivies ou connues », recherches en ligne et création avec le titre seul.
- `app/static/v4/pages/magasin.js` : `HelpCard` (repli mémorisé `mt4:magasin-aide-vue`), réponse directe pour un tome, `pickVolume` si plusieurs, avis si le numéro n'existe pas.
- Vérifié : 17 saisies via un harnais Node (store simulé, hors dépôt) ; syntaxe des modules ; suite Python 297 tests OK. Non vérifié dans un navigateur (pas de Playwright ici) ; à couvrir par un E2E magasin « Boruto tome 4 ».

## Interface ordinateur, accueil, mises à jour, préparation mobile — 26 décembre 2026 (Claude)

- Livré : barre latérale complète (et un panneau de fiche à droite, retiré ensuite : voir plus bas) en mode ordinateur (`core/nav.js`, `core/router.js`, `main.js`, `css/base.css`) ; accueil en chiffres clés + 4 rubriques (`pages/accueil.js`, `accueil-widgets.js` `GROUPS`, `css/pages/accueil.css`) ; « Mettre à jour MangaCollec » guidé (`parametres.js` `ReportGuide`) ; vérification des mises à jour GitHub (`app/updates.py`, connecteur `github`, routes `/api/system/update*`, `config.APP_VERSION`/`UPDATE_REPO`) ; rubrique Paramètres › Application et mises à jour ; `docs/MOBILE.md`, README et `docs/README.md` réécrits, captures fictives dans `docs/images/`.
- Preuves : suite complète 302 tests OK (62 ignorés) dont `tests/test_updates.py` (5) ; `tools/check_css_classes.py` 0 classe sans règle ; `node --check` sur les modules modifiés ; Playwright sur le serveur de dev (profil complexe) à 1440 px (barre latérale, panneau, ↑/Échap, accueil, guide de report avec écarts simulés, page Application) et 390/1024 px tactile (affichage mobile inchangé, panneau absent), 0 erreur console.
- Non testé : vraie vérification GitHub (réseau) ; vraie mise à jour MangaCollec (pas de MangaCollec dans les données de dev) ; Safari iOS.

## Retours du 26 décembre 2026 (suite) — Claude

- Volet latéral de fiche retiré (demande utilisateur) : `core/router.js` revenu à la version précédente, `main.js` et `base.css` nettoyés ; détail du tome sous la grille de l'édition sur tablette et ordinateur (`pages/serie.js` : `openInline`, `placeInline`), volet du bas sur téléphone.
- Mode ordinateur pleine largeur ; correctif de la barre latérale qui ne restait pas collée (`inset: auto` annulait `top: 0`, défaut antérieur).
- Decitre retirée (`db.RETIRED_SHOPS`, filtrée aussi des listes enregistrées).
- Prix : relevé réel le 26/12 avec le code de l'application — Cultura interdit par robots.txt, FNAC = page de vérification DataDome, BDfugue et Leboncoin refusent, Amazon renvoie une page appauvrie (et ses conditions interdisent les robots), Vinted lisible. Réponse retenue : favori « Envoyer à MangaTrack » étendu au prix affiché (Amazon/FNAC), à l'ISBN du texte et à l'ASIN (`app/capture.py`).
- Rapports de bug : migration v14 `bug_reports`, `app/reports.py`, `core/diagnostics.js`, Paramètres › Signaler un problème.
- Preuves : 308 tests OK (62 ignorés), dont `tests/test_reports.py` (5) et `RetiredShopTests` ; `check_css_classes` 0 ; Playwright 1440/2560 px (pleine largeur, barre collante, détail de tome sous la grille, changement de tome, fermeture), 390 px (volet du bas), rapport enregistré puis téléchargé (.md), liens GitHub et mailto préremplis, 0 erreur console ; favori testé sur des pages simulées (Amazon : 6,95 € → 6.95, ISBN et ASIN).
- Non testé : favori sur les vraies pages Amazon/FNAC dans un navigateur connecté ; envoi SMTP réel ; ticket GitHub réel.
