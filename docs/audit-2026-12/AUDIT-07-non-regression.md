# Audit 2026-12 — 07. Plan de non-régression

But : qu'aucune rationalisation ne retire une capacité ni ne perde une donnée. Référence : `main` propre au 26/12/2026
(dernier commit `c23beb2`), suite unitaire **325 tests OK, 63 ignorés** (dont 45 tests navigateur actifs avec `E2E=1`),
`tools/check_css_classes.py` = 0.

## 1. Règles de validation de chaque lot

1. Avant le lot : suite unitaire complète, `E2E=1` sur les fichiers touchés, captures 390 / 1440 px des écrans concernés (référence « avant »).
2. Pendant : un test nouveau ou modifié par comportement changé (pas de test supprimé sans remplaçant qui couvre la même capacité).
3. Après : suite complète, `E2E=1` complet, `check_css_classes` = 0, `node --check` sur les JS modifiés, captures « après » comparées.
4. Calculs financiers (prix, valeur, budget) : test croisé sur le profil `grand` du jeu de test — **bloqué tant que le seed est cassé** (`tools/devdata.py:124`, lot 0).
5. Migration : test sur une copie de base de la version précédente (`tests/test_migrations.py`), inventaire `migrations.inventory()` identique hors tables ajoutées, idempotence, sauvegarde `pre-migration-vN-*.db` vérifiée.
6. Aucun lot ne touche la base de production ; déploiement seulement après accord explicite.

## 2. Matrice de conservation des fonctionnalités touchées

| Fonctionnalité | Comportement actuel | Comportement attendu | Données à préserver | Tests | Dépendances | Risque |
|---|---|---|---|---|---|---|
| Réglage du budget mensuel (R1) | 2 formulaires (Paramètres, Achats › Budget) | 1 formulaire (Achats › Budget) ; liens « Définir mon budget » redirigés | `monthly_budget`, `shipping_per_order`, `budget_strict`, `budget_carry_over` | E2E : saisie depuis Achats, lecture identique dans l'accueil et le plan d'achat | Accueil, magasin, plan | Faible : lien manquant |
| Prix d'un tome et valeur (R11, T3) | 2 chaînes, 2 barèmes ; 403 € vs 420 € | 1 fonction serveur, 1 barème par catégorie ; même valeur partout | prix relevés, `edition_prices`, `official_prices`, historique | Tests unitaires de cascade (boutique, Google Books, manuel, tarif BnF, barème) ; test croisé « tuile = `/api/valuation` » ; comparaison avant/après sur profil grand | Plan d'achat, exports, stats, budget « sorties prévues » | **Moyen** : montants qui changent → note de version |
| Relevé de prix d'un tome (T1) | `/api/prices/check` (sans robots.txt ni délai) | `pricing.shop_prices(refresh=True)` | `prices`, `price_history` | Test « robots refuse » et « délai par hôte » sur ce chemin ; E2E fiche tome | Fiche tome | Moins de prix trouvés (voulu, expliqué) |
| Recherche boutiques (T2) | `/api/search` (sans robots.txt) + Brave en cache | `/api/shops/search` ; Brave sans stockage | — | E2E recherche hors collection ; test « Brave jamais stocké », « Brave désactivé = aucun appel ni cache » | Mode magasin, Ma liste | Format de réponse |
| robots.txt (P1) | jokers ignorés, redirections non revérifiées | RFC 9309, redirections revérifiées | — | Tests unitaires (`Disallow: /*?q=`, `$`, redirection vers chemin interdit) | Tous les relevés | Faible |
| Boutiques personnalisées (SSRF) | toute URL https appelée | IP non publiques et redirections hors hôte refusées | `settings.shops` | Tests : `https://127.0.0.1`, `https://10.0.0.1`, nom résolu en IP privée, redirection | Relevés, aperçus | Boutique locale légitime refusée (cas à documenter) |
| Clés API (A3) | Brave sous Avancé ; Google Books non saisissable | une rubrique, 3 clés, verrou « défini par le déploiement » | clés existantes en `meta` et fichiers `*_FILE` | Test : jamais renvoyées par l'API ; présentes dans la liste des secrets ; retirées de la base .db téléchargée | `runtime`, `backup` | **Fuite** si la liste des secrets n'est pas mise à jour en premier |
| Signaler un problème (A1) | rapport local, .md, e-mail, lien prérempli | + création directe (jeton) ; repli inchangé | `bug_reports` | Test avec client GitHub simulé (aucun réseau) ; jeton jamais dans les réponses | Clés API | Jeton trop large : documenter la portée minimale |
| Diagnostic ZIP (A2) | n'existe pas (Système, Journal, contexte rapport) | ZIP sur liste blanche + aperçu | — | Test : le ZIP ne contient ni secret connu, ni pseudo, ni e-mail, ni titre de série (données de test semées avec des valeurs piégées) | Journal, connecteurs | **Fuite** si expurgation incomplète |
| Pseudo MangaCollec dans les erreurs (P2) | présent dans `sync_log`, `connectors.last_error`, contexte de rapport | expurgé | journaux existants (expurgés à la lecture, pas réécrits) | Test : erreur 404 simulée → message sans pseudo | Rapports, diagnostic | Faible |
| Favori « Envoyer à MangaTrack » (A4) | carte, page `#/capture`, routes | retiré ; partage mobile selon décision | prix `source='capture'` **conservés** et toujours affichés | Tests de `test_sources.py` adaptés ; test « prix capturé existant toujours lu » | Fiche tome, prix | Faible |
| Écarts entre sources (R2) | barre latérale + rubrique Paramètres | une entrée conditionnelle + bouton dans Connecteurs | décisions d'arbitrage, liste à reporter | E2E : accès mobile et ordinateur, pastille | Synchronisation | Accès mobile en 3 touches |
| Envies et Séries suivies (R7) | 2 onglets | Envies avec filtre « Séries suivies » ; ancienne route redirigée | suivis, envies | E2E : « J'en possède », « Ajouter à mes achats » depuis le filtre | `/api/wishlist` | Vérifier que l'API renvoie toutes les séries suivies non possédées |
| Liste cadeaux / agenda (R5, R6) | 2 rendus chacun | 1 composant chacun | jetons `gift_token`, `calendar_token` (adresses existantes valides) | E2E : renommer, nouvelle adresse, désactiver ; ancienne adresse toujours valide tant qu'elle n'est pas renouvelée | Pages publiques | Faible |
| Système / Journal / Connecteurs détail (R3, R17) | cartes dépliées sous Avancé | repliées dans Aide et diagnostic / Connecteurs | — | E2E : informations toujours visibles | — | Nul |
| Sauvegardes automatiques (P2) | avec secrets | selon décision utilisateur | sauvegardes existantes intactes | Test : restauration d'une sauvegarde ancienne (avec secrets) toujours acceptée | Restauration | **Moyen** : restauration sans secret de session → reconnexion |
| Front v3 (T14) | servi après connexion, non chargé | retiré | — | Test `test_api.py:47` adapté ; vérifier la parité (`docs/audit-4.0/parite-v3-v4.md`) | `login.js`, `setup.js`, `sw.js`, `theme.js`, `style.css` restent | Faible |
| `PUT /api/editions/{id}/reading` (T13) | appelée par v3 seulement | dépréciée puis retirée | `reading`, `reads` | Recherche d'appelants externes (scripts) avant retrait | v3 | Scripts personnels |

## 3. Compatibilité

| Élément | Garantie | Vérification |
|---|---|---|
| Collections existantes | aucune table vidée ; possessions, suivis, saisies locales intacts | inventaire avant/après migration |
| Historiques de prix | `prices` et `price_history` conservés ; colonnes ajoutées facultatives (v16) | test de migration sur base v15 remplie |
| Paramètres utilisateur | clés de `settings` inchangées ; `price_by_type` gardé en lecture pour les anciennes bases tant que le barème unique n'est pas migré | test de lecture d'anciens réglages |
| Données d'achat | `ledger`, `todos`, `budgets` intacts | total payé identique avant/après |
| Statistiques | mêmes totaux hors valeur (qui change volontairement si T3) | comparaison `/api/stats` avant/après sur profil grand |
| Sauvegardes existantes | `personal.json` et `.db` des versions précédentes restaurables | tests de restauration existants + une sauvegarde v15 |
| Installations Docker | mêmes variables, mêmes volumes ; secrets `*_FILE` toujours prioritaires sur la saisie | `docker compose config` ; démarrage avec et sans fichiers secrets |

## 4. Procédure de retour arrière (toute migration)

1. Avant déploiement : sauvegarde automatique `pre-migration-vN-*.db` (déjà faite par `migrations.apply`) + sauvegarde `personal.json`.
2. En cas de problème : redéployer l'image précédente **et** remettre la base `pre-migration-vN-*.db` (le code ancien ne connaît pas le schéma plus récent ; il n'existe pas aujourd'hui de garde qui refuse de démarrer sur une base plus récente — recommandation P3 d'AUDIT-04).
3. Vérifier : connexion, nombre de tomes possédés, total payé, dernière synchronisation.
4. Documenter l'incident dans `docs/DECISIONS.md` si le lot est abandonné.
