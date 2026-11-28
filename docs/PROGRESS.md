# Avancement — mission autonome v3

Branche : `feature/standalone-v3` (dépôt DMS-PROD). **Aucun commit, push ni déploiement** (sur demande uniquement).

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
| Suite | ⬜ | `docs/BACKLOG.md` — prochaine : **B-01 mode magasin** |

## Dernier résultat (2026-11-28)

- `.venv/Scripts/python -m unittest discover -s tests -t .` → **Ran 104 tests, OK (skipped=7)** (les 7 ignorés sont les tests navigateur, lancés à part).
- `E2E=1 .venv/Scripts/python -m unittest tests.e2e.test_e2e` → **Ran 7 tests, OK**.
- `ruff check` (E,F,W,B) sur les modules v3 → OK. `pip-audit -r requirements.txt` → aucune vulnérabilité connue.
- Lancement réel `uvicorn app.main:app` sur base vide : `/health` 200, connexion OK, schéma v4, `/sw.js` 200, aucune erreur au journal.
- Traces « HTTP 503 » et « panne simulée » dans le journal des tests : pannes volontaires.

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

B-01 mode magasin (écran scan en rafale + panier via `/api/plan` `cart`), puis B-03 objectifs.
Avant déploiement (accord requis) : construire l'image en CI, déployer via Semaphore, vérifier
la sauvegarde `backups/pre-migration-v3-*.db` créée par la migration de la base réelle.
