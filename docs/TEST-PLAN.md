# Plan de test

## Commandes
```sh
# unitaires + intégration (hors ligne, CI)
python -m unittest discover -s tests -t . -v
# navigateur (local) : pip install -r requirements-dev.txt && python -m playwright install chromium
E2E=1 python -m unittest tests.e2e.test_e2e -v        # PowerShell : $env:E2E="1"; python -m unittest tests.e2e.test_e2e -v
```
Sous Windows avec le venv du projet : `.venv/Scripts/python …`.

## Critères de livraison → preuves
| Critère (mission) | Test(s) | Statut 2026-11-28 |
| --- | --- | --- |
| Installation neuve sans compte externe | `test_fresh_install_has_every_connector_disabled_and_no_network`, E2E (serveur sans pseudo) | ✅ |
| Création manuelle série / édition / tomes / coffret | `test_create_local_series_*`, `test_add_local_edition_to_external_series`, `test_box_marks_contained_volumes`, E2E `test_box_created_from_edition_dialog` | ✅ |
| Exemplaires multiples | `test_multiple_copies_and_resale` | ✅ |
| Import historique sans perte, réimport sans doublon | `test_csv_import_*`, `test_csv_import_preview_writes_nothing`, `test_reimport_is_idempotent`, E2E `test_excel_import_preview_then_apply` | ✅ |
| Connecteurs désactivés, réseau externe bloqué | `test_fresh_install_…`, E2E (0 requête externe sur tous les écrans) | ✅ |
| Corrections manuelles conservées | `test_manual_correction_survives_sync_and_can_be_reverted` | ✅ |
| Commandes / réception / remboursement sans double comptage | `test_order_receive_refund_without_double_counting`, `test_legacy_status_purchased_marks_owned_once`, `test_cancel_order_returns_to_wishlist`, E2E `test_receive_order_in_browser` | ✅ |
| Plan strict respectant le budget | `test_strict_plan_never_exceeds_budget_and_skips_ordered`, `test_target_price_and_cart_simulation`, `test_manual_series_volumes_are_not_releases_of_the_month` | ✅ |
| Sauvegarde / restauration | `test_personal_backup_restores_local_series_into_empty_install`, `test_old_v1_backup_still_restores` | ✅ |
| Migration versionnée, copie, inventaire, rollback | `test_legacy_database_migrates_without_loss_and_with_backup`, `test_failed_migration_rolls_back` | ✅ (base fictive ; base réelle jamais touchée) |
| Parcours desktop / mobile (1280 / 390 px), sans débordement ni erreur console | E2E `test_desktop_tour`, `test_mobile_tour` | ✅ |
| PWA hors serveur + resynchronisation + purge à la déconnexion | E2E `test_offline_pwa_queue_replay_and_purge` | ✅ |
| Lecture : listes, marquage, statistiques, reprise de l'existant | `ReadingTests` (3), E2E `test_reading_view_mark_read_and_queue` | ✅ |
| Mode magasin, achat direct, prix par éditeur | E2E `test_store_mode_cart_and_purchase`, `PricingTests` | ✅ |
| Mode sombre, manifeste et icônes installables | E2E `test_dark_mode_screens`, `test_reading_view_…` (manifeste, icônes 200) | ✅ |
| Lecture en masse, coche « lu » partout, thème mémorisé | `BulkReadTests`, E2E `test_bulk_read_in_series_sheet_and_theme_toggle` | ✅ |
| Statistiques par auteur/série/année, auteurs locaux | `StatsTests`, `LocalAuthorTests`, E2E (parcours `stats`) | ✅ |
| Fiche découverte sans Google | `DiscoverTests` | ✅ |
| Image Docker | CI `tests.yml` (job `image`) | ⚠️ non construite localement (Docker absent du poste) |

## Données
Fixtures fictives (`tests/fixtures.py`), bases temporaires, aucun service réel. Captures dans
`tests/e2e/screenshots/` (données fictives, ignorées par Git).
