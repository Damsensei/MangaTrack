# Avancement — mission autonome v3

Branche de travail et de livraison `main` (dépôt DMS-PROD). La consolidation de la v4 sur `main` est réalisée. Consulter le handover pour les étapes de validation et l’état de déploiement.

## Lots

| Lot | Statut | Preuve |
| --- | --- | --- |
| 0 Bootstrap | ✅ | § Environnement |
| 1 Audit | ✅ | `docs/AUDIT-V3.md` (13 constats, tous traités ou au backlog) |
| P0-1 Socle : migrations v1→v4, sauvegarde pré-migration, rollback, corrections verrouillées, `external_ids`, sauvegarde `personal-v2` | ✅ | `MigrationTests`, `test_manual_correction_*`, `test_personal_backup_*`, `test_old_v1_backup_still_restores` |
| P0-2 Connecteurs : registre, capacités, activation, santé, aucun réseau par défaut | ✅ | `test_fresh_install_has_every_connector_disabled_and_no_network`, E2E (0 requête externe), `test_connector_toggle_in_settings` |
| P0-3 Création manuelle : série, édition supplémentaire, tomes, coffret ; plage de tomes | ✅ | `test_add_local_edition_*`, `test_box_*`, `test_owned_range_in_one_action`, E2E `test_box_created_from_edition_dialog` |
| P0-4 Imports prévisualisés, idempotents, conflits explicites, bornés | ✅ | `test_csv_import_preview_writes_nothing`, `test_csv_import_matches_*`, `test_reimport_is_idempotent`, E2E `test_excel_import_preview_then_apply` |
| P1-1 Exemplaires, revente, commandes → réception → remboursement, prix cible | ✅ | `test_order_*`, `test_legacy_status_*`, `test_cancel_*`, `test_multiple_copies_and_resale`, E2E `test_receive_order_in_browser` |
| P1-2 Budget (strict, report, annuel, exceptionnel, par série) + plan 4 stratégies + panier | ✅ | `test_strict_plan_*`, `test_target_price_and_cart_simulation`, `test_manual_series_volumes_are_not_releases_of_the_month` |
| P1-3 Interface v3 (`static/v3.js`) | ✅ | E2E desktop 1280 / mobile 390, captures `tests/e2e/screenshots/` |
| P2-1 PWA hors serveur, file d'attente, conflits, purge | ✅ | E2E `test_offline_pwa_queue_replay_and_purge` (3 exécutions consécutives vertes) |
| Docs | ✅ | DATA-MODEL, CONNECTORS, TEST-PLAN, SECURITY, ROADMAP, BACKLOG, DECISIONS, DEVELOPMENT-WORKFLOW, architecture, README, CHANGELOG 3.0.0 |
| 3.1 Demandes utilisateur : MangaTrack (nom affiché), palette et pictogrammes, MangaCollec réduit à un connecteur, Lecture (listes + statistiques, migration v5), installation PWA, prix par éditeur, achat direct, mode magasin, plage de tomes | ✅ | `ReadingTests`, `PricingTests`, `SettingsCompletionTests`, E2E `test_reading_*`, `test_store_mode_*`, `test_dark_mode_screens` |
| 3.2 Lecture en masse, lu partout, statistiques, Découvrir, prix « offres dès », Réglages en 5 rubriques, thème, cache des assets | ✅ | `BulkReadTests`, `StatsTests`, `DiscoverTests`, `LocalAuthorTests`, E2E 11/11 ; brainstorm `docs/BRAINSTORM-3.2.md` |
| Suite | ⬜ | B-17 date de lecture au choix, B-18 fiche auteur, B-03 objectifs |

## Dernier résultat (2026-11-28, lot 3.1)

- `.venv/Scripts/python -m unittest discover -s tests -t .` → **Ran 113 tests, OK (skipped=10)** (les 10 ignorés = tests navigateur).
- `E2E=1 .venv/Scripts/python -m unittest tests.e2e.test_e2e` → **Ran 10 tests, OK**, 4 exécutions consécutives vertes.
- Deux concurrences corrigées grâce aux E2E : compte rendu d'import effacé par le rechargement ; rendu du panier magasin écrasé par un rendu plus ancien.
- `pip-audit` (lot 3.0) : aucune vulnérabilité ; pas de nouvelle dépendance en 3.1.

## Environnement (bootstrap)

- Windows 11, Python 3.14.3 (venv `.venv`) ; CI/Docker en 3.13 (non installé localement).
- **Absents** : Docker (image non construite localement ; job CI `image`), Node/npm (pas de MCP Playwright/Context7/DevTools), CLI `claude` dans le PATH (aucun `.mcp.json` créé).
- Installés : Playwright Python 1.65.2 + Chromium headless, ruff, pip-audit (venv) ; extensions VS Code ruff, playwright, docker, gitlens, sqlite-viewer.
- Agents `.claude/agents/` (7), skills `.claude/skills/` (5).

## Limites connues

- Détail des coffrets MangaCollec non lu (structure non vérifiée) : listés par identifiant (B-04).
- Couvertures MangaCollec chargées par le navigateur depuis le CDN de la source (B-07).
- File hors ligne limitée aux actions simples (posséder, liste d'achats, lecture, suivi) (B-15).
- Migration testée sur base historique **fictive** uniquement ; la base réelle n'a jamais été touchée.
- Changement de comportement : un import « non possédé » ne retire plus un tome possédé sans case explicite.

## Prochaine action

B-03 objectifs (compléter N séries, budget annuel) puis B-05 alertes « prix cible atteint ».

Avant déploiement (accord requis) : construire l'image en CI, déployer via Semaphore, vérifier
la sauvegarde `backups/pre-migration-v0-*.db` créée par la migration de la base réelle (v0 → v5).

## Mission Refonte 4.0 (démarrée le 2026-11-29) — voir docs/MISSION-REFONTE.md

| Étape | Statut | Preuve |
| --- | --- | --- |
| Outillage : jeux de données `tools/devdata.py` (vide 0 / petit 53 / moyen 794 / complexe 712 / grand 4 515 tomes), serveur isolé `tools/devserver.py` | ✅ | générés en ≤ 3 s |
| Mesure initiale (grand) | ✅ | /api/data 6,9 Mo (256 Ko gzip) 0,7 s ; /api/stats 0,5 s ; /api/plan 0,85 s |
| Audits parallèles (8 agents) | ✅ | 8 rapports docs/audit-4.0/*.md ; ~300 captures avant (tests/e2e/screenshots/avant/) ; coupure API la nuit, reprise le 29/11 matin |
| Confrontation + plan | ✅ | docs/REFONTE-PLAN.md (arbitrages, états de tome, contrat d'API, lots, critères de sortie) |
| L1 backend (ledger v6, précommande v7, listes v8, fiche agrégée, stats filtrables, sécurité, perf, CI build) | ✅ | 144 tests OK ; /api/data 864→115 ms, /api/plan 1112→59 ms, /api/stats 592→83 ms (grand) ; docs/API-V4.md |
| L2 socle front v4 (modules ES) + design system + Paramètres | ✅ | 18 routes × 4 largeurs × 2 thèmes : 0 erreur, 0 débordement ; défilement restauré ; docs/DESIGN-SYSTEM.md, app/static/v4/README.md |
| L3 Collection/fiche série · L4 Accueil/Stats · L5 Achats/Magasin | ⏳ | 3 agents en parallèle (fichiers disjoints) |
| Route /assets/v4 : css/pages/*.css et charts.js ajoutés à la liste blanche | ✅ | motif testé (« .. » refusé) |
| Validation QA + utilisateurs, cycles de correction | ⬜ | |
| Livraison Git (main) | ⬜ | |

Reprise : relire docs/MISSION-REFONTE.md, ce tableau, puis les rapports docs/audit-4.0/.

## Reprise Codex du 29 novembre 2026

- L3 et L4 ont repris avec le raccordement de la bibliothèque et des statistiques. Fiche série dédiée, retour avec recherche, couleurs de lecture, filtres statistiques et premières actions sur les tomes vérifiés dans Chromium.
- L5 : ressource CSS magasin rétablie, protection contre les réponses obsolètes du panier, recherche ISBN locale vérifiée. Les parcours d’achat et de précommande restent à valider en navigateur.
- Suite Python sur données fictives : 146 scénarios, 133 réussis, 13 ignorés (E2E). Deux parcours Chromium v4 réussis, dont une matrice de 14 routes aux quatre largeurs demandées.
- Les 11 E2E historiques échouaient avant la reprise sur l’interface v4. Portage des parcours, vérification du conteneur et validation du déploiement encore ouverts.
- Détails, limites et suites dans [HANDOVER-CODEX.md](HANDOVER-CODEX.md). Livraison et déploiement **NO GO**.

- Recherche hors collection vers la liste d’achats et le comparateur, et proposition de possession groupée dans la fiche tome. Demandes et prolongements consignés dans BACKLOG.md et HANDOVER-CODEX.md. Un scénario Playwright ciblé valide ces deux parcours sur base isolée.
- Recherche globale unifiée avec le catalogue et accès à la fiche hors collection. Voir les critères et les prolongements dans BACKLOG.md et HANDOVER-CODEX.md.

## Retrait de série — 29 novembre 2026

- Le retrait confirmé depuis la fiche masque la série dans la collection. Sa fiche reste accessible par la recherche et permet de la réintégrer avec les données conservées.
- 5 scénarios Chromium v4 réussis, dont `test_v4_remove_and_restore_a_collected_series`. Le test couvre l’annulation, le retrait de la vue, la fiche retrouvée par recherche et les deux possessions visibles après réintégration.
- Le handover décrit le parcours et le contrat. Les cas de synchronisation et de restauration de sauvegarde restent à suivre dans le backlog.

### Reprise du 2026-11-29 après-midi (Claude, après Codex)
- Codex a raccordé L3-L5, publié sur `main` (0354b04) et supprimé `feature/standalone-v3`. Verdict Codex : NO GO (parité navigateur, chaîne de déploiement).
- ⚠️ `origin/main` contient la refonte inachevée : **ne pas lancer Semaphore** avant la validation finale.
- Nouvelles demandes utilisateur : descriptifs des mangas disparus (régression) ; recherche universelle avec résultats hors collection et actions « Suivre » / « Ajouter à mes achats » — jamais dans la collection (= possession).
- En cours : agent QA parité v3→v4 (docs/audit-4.0/parite-v3-v4.md) ; agent dev recherche universelle + suivi + descriptifs (tests/e2e/test_v4_recherche.py).
- Ensuite : correction des régressions par lots de fichiers disjoints, validation QA + profils utilisateurs, chaîne de déploiement, livraison.

## Validation 4.0 et lot 4.1 (29-30 novembre 2026, Claude + agents)

- **Validations 4.0** : design (`docs/audit-4.0/validation-design.md`), QA/DevOps (`validation-qa.md` : migration
  réelle 3.3 → 4.0 sans perte, retour arrière démontré, verdict GO push / NO GO Semaphore tant que CI et version
  non vérifiées), utilisateurs simple/avancé/geek (`validation-utilisateurs.md`). Corrections : magasin stylé,
  budget cohérent (engagé identique Accueil/Achats/Budget), densité mobile Collection (1re couverture 680 → 392 px)
  et fiche (grille 870 → 662 px), barre de sélection collante, « Voir les manquants », recherche par champs,
  budget non défini, import CSV complet, hors ligne pré-caché, registre daté (v9), contrôle CSS automatique.
- **Lot 4.1** (`docs/BESOINS-4.1.md`, étude `docs/RECHERCHE-SOURCES-4.1.md`) : payé réel vs valeur estimée
  (barème par catégorie), recherche directe en boutique, favori de capture de prix, Achats › Envies, démographie,
  couverture par tome, Stats redessinées et personnalisables (longueur d'étagère), fiche façon BetaSeries
  (MangaUpdates, casting, univers, concordance MangaCollec, autres sites). Migrations v10-v12.
- **Tests** : voir le compte rendu de livraison (deux passes complètes unitaires + E2E avant commit).
- **Limites** : connecteurs réels (MangaUpdates, AniList, Google Books, boutiques) non exercés en E2E (réponses
  simulées) ; favori Safari et partage PWA non testés sur appareil ; Python local 3.14 (CI 3.13) ; image Docker
  construite seulement par la CI.
- **Prochaine action** : CI verte sur le commit poussé, puis déploiement Semaphore par l'utilisateur avec les
  précautions de `docs/audit-4.0/validation-qa.md` §7 ; confirmer avec l'utilisateur ce que désigne « mangatech /
  bdtech ».

## Audit Codex de la 4.1 du 30 novembre 2026

- Audit avec deux agents sur main (d0ac7bc). Suite Python : 217 réussis, 62 ignorés par défaut. Suite Chromium avec E2E=1 : 62 réussis.
- Prochaine itération : traiter d’abord l’écriture d’un prix estimé dans le registre et la restauration des couvertures locales. Ajouter des tests de régression à partir des cas décrits dans [HANDOVER-CODEX.md](HANDOVER-CODEX.md) et des critères de [BACKLOG.md](BACKLOG.md).

## Audit par profils du 30 novembre 2026

- Trois profils ont testé la 4.1 à f995770 sur bases fictives : collectionneur expert, graphiste et lecteur geek. Les preuves et critères sont dans HANDOVER-CODEX.md et BACKLOG.md.
- Points nouveaux à traiter au lot 4.2 : doublons dans une même édition, disparition du débit d’un coffret au retrait de possession, accès à la pile sans réseau, découverte des onglets mobiles et compacité de la fiche. Maintenir les priorités déjà identifiées sur le prix payé et les sauvegardes.

## Écarts entre sources — 26 décembre 2026 (Claude)

- Livré : comparaison MangaTrack ↔ MangaCollec (tomes, éditions suivies, coffrets), arbitrage par écart ou en lot (garder MangaTrack / reprendre la source / ignorer), liste « À reporter » avec liens, vérification automatique à la synchro suivante. Migration v13.
- Tests exécutés (Python 3.14.3, venv jetable hors dépôt avec `requirements.txt` + httpx) : `python -m unittest tests.test_sources_diff` → 12 réussis (dont reprise v12 → v13 sans perte, idempotente) ; `python -m unittest discover -s tests -t .` → 293 tests, 0 échec, 62 ignorés (navigateur) — référence avant le lot : 281 réussis ; `MigrationV12Tests` attend désormais les migrations jusqu'à `LATEST` ; `tests.test_css_classes` → OK ; `node --input-type=module --check` sur `parametres.js` → OK.
- Non testé : rubrique dans un navigateur (E2E non lancés, Chromium absent), MangaCollec réel.
- Prochaine action : essai manuel de la rubrique avec `tools/devserver.py` sur profil fictif, puis favori « Envoyer à MangaCollec » (BACKLOG).

## Langue des résumés — 26 décembre 2026 (Claude)

- Livré : résumés en français par défaut, réglage Français/Anglais, plus de repli silencieux sur l'anglais.
- Tests : `python -m unittest discover -s tests -t .` → 297 tests, 0 échec, 62 ignorés (navigateur) ; `node --input-type=module --check` sur les 4 pages modifiées → OK.
- Non testé : affichage dans un navigateur.

## Recherche « titre + tome » et aide du mode magasin — 26 décembre 2026 (Claude)

- Livré : numéro de tome décodé dans la recherche (en-tête, filtres, mode magasin), réponse directe en magasin, encadré « Comment ça marche ? ».
- Tests : harnais Node sur 17 saisies (« Boruto Tome 4 », « Kaiju n°8 », « Mob Psycho 100 », « t4 »…) → résultats attendus ; `node --check` sur search.js, main.js, magasin.js ; `python -m unittest discover -s tests -t .` → 297 tests, 0 échec, 62 ignorés.
- Non testé : navigateur (E2E non lancés). Prochaine action : E2E magasin « Boruto tome 4 » et recherche de l'en-tête.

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

## Prix éditeur officiels et calendrier — 26 décembre 2026 (Claude)

- Prix par défaut fiables : `app/bnf.py` (API SRU de la BnF, UNIMARC 010 $d), connecteur `bnf` désactivé par défaut, migration v15 `official_prices`, routes `/api/prices/official/status|refresh`. Cascade `catalog._unit_price` et `valuation.Prices.value` : boutique → BnF → Google Books → médiane prix éditeur (édition, puis éditeur ≥ 3) → barème fixe. Prix par type/éditeur/défaut et barème plus modifiables ; `/api/prices/learn` et `purchases.learn_prices` retirés. Paramètres › Budget, prix et boutiques réécrit (carte BnF, barème en lecture seule).
- Calendrier du mois (`core/calendar.js`) dans Achats › Calendrier et le widget « Prochaines sorties », masquable (préférences `calendar.achats`, `calendar.home`).
- Refus de se faire passer pour un navigateur auprès des boutiques (voir DECISIONS, 26/12).
- Preuves : 319 tests OK (63 ignorés) dont `tests/test_bnf.py` (10) et e2e `tests/e2e/test_v4_calendrier.py` ; `check_css_classes` 0 ; Playwright Paramètres › prix (1440, 390) et Achats › Budget sans erreur console.
- Non testé : relevé BnF réel depuis l'application (requêtes SRU vérifiées à la main : Boruto t.18 → 7,10 EUR) ; relevé nocturne automatique (non ajouté : le relevé se lance depuis Paramètres ou depuis un tome).
- Suite (retour utilisateur) : BnF = source de base toujours active (`always_on`, non désactivable, relevé quotidien dans `scheduler.tick`) ; relevés lancés par l'utilisateur envoyés avec le User-Agent et la langue de son navigateur (`shops.VISITOR`, `shops.bound` pour les fils), jamais les cookies. Tests : `tests/test_bnf.py` (14). Non testé : effet réel sur les boutiques avec l'en-tête d'un vrai navigateur (le test du 26/12 avec un User-Agent Chrome n'avait débloqué aucun site refusant).
