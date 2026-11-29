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
