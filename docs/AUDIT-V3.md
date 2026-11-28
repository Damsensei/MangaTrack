# Audit v3 — 2026-11-28

Périmètre : `app/*.py`, `app/static/`, `tests/`, `compose.yml`, docs. Base de départ : v2.2.0, 75 tests verts
(`python -m unittest discover -s tests -t .`, Python 3.14.3 local, CI en 3.13).

## Constats (gravité · preuve · traitement)

| # | Gravité | Constat | Preuve | Traitement |
| --- | --- | --- | --- | --- |
| A1 | **P0 perte de données** | La sauvegarde personnelle omettait le catalogue créé localement (séries/éditions/tomes `local-…`) : restaurer sur une installation neuve laissait des possessions orphelines. Omettait aussi `outbox`, `imports`. | `backup.PERSONAL_TABLES` (v2.2) | Format `personal-v2` : catalogue local + nouvelles tables ; v1 toujours relu. Test `test_personal_backup_restores_local_series_into_empty_install`. |
| A2 | **P0 perte de données** | `adopt_mangacollec` ne copiait pas `box_possessions` : désactiver MangaCollec après adoption faisait disparaître les coffrets. | `library.adopt_mangacollec` | Copie dans `local_box_possessions`. Test `test_adoption_keeps_boxes_after_disabling_source`. |
| A3 | P0 | Aucune correction manuelle possible des entités MangaCollec : `store_catalog` réécrit `editions` (`INSERT OR REPLACE`) et `volumes` à chaque synchro. | `sync.store_catalog` | Table `overrides` appliquée à la lecture (`app/overrides.py`), jamais touchée par la synchro. |
| A4 | P0 | Migrations non versionnées (`db.migrate` ad hoc), sans sauvegarde ni rollback. | `db.migrate` | `app/migrations.py` : `meta.schema_version`, SAVEPOINT par migration, copie `backups/pre-migration-vN-*.db`. |
| A5 | P0 | Une migration en échec laissait la connexion partagée initialisée : les migrations n'étaient plus retentées. | `db.session` | Connexion fermée et non mémorisée en cas d'échec. |
| A6 | P0 | Connecteurs implicites : AniList/Wikipédia/Open Library/boutiques appelés sans activation explicite ; pas d'état de santé. | `enrich`, `library.isbn_lookup`, `shops` | Registre `app/connectors.py`, désactivés par défaut sur installation neuve (sauf configuration explicite), santé. |
| A7 | P1 | Tome sans date de sortie compté « manquant » côté tome mais pas côté édition (incohérence des compteurs). | `catalog.volume_view` vs `edition_view` | Nouvel état `date_inconnue`. |
| A8 | P1 | Un seul exemplaire par tome ; pas de doublon volontaire ni revente. | schéma | Table `copies`. |
| A9 | P1 | Commande → réception non reliée à la possession : passer « acheté » ne rendait pas le tome possédé. | `main.update_todo` | Réception idempotente `purchases.mark_received`. |
| A10 | P1 | Budget seulement mensuel (réglage unique), calcul côté navigateur ; pas d'annuel, report, exceptionnel, par série, remboursements, revente. | `app.js budgetState` | `purchases.overview` + table `budgets`. |
| A11 | P1 | Coffrets : seuls des identifiants (`box_possessions`), aucun contenu. | schéma | Table `boxes` (création locale, contenu = numéros). Le détail des coffrets MangaCollec n'est pas lu (structure non vérifiée). |
| A12 | P2 | Couvertures chargées depuis des CDN externes par le navigateur (`img-src https:`). | CSP `main.py` | Backlog B-07 : cache local facultatif des couvertures. |
| A13 | P2 | `app.js` ≈ 1 760 lignes. | — | Nouveaux écrans dans `static/v3.js`. |

## Points vérifiés sans anomalie
- `local_follows`/`local_possessions` priment bien sur MangaCollec ; `store_collection` ne touche pas aux tables locales.
- Retrait de série (−1) survit à la synchro (test existant).
- Imports : rapprochement ISBN puis série+tome ; réimport sans doublon (nouveau test).
- CSRF (`X-Requested-With`), CSP stricte, cookies `SameSite=Strict`, exports neutralisant les formules.
