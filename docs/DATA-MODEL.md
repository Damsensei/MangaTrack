# Modèle de données (schéma v5)

SQLite, fichier `DATA_DIR/mangacollec-addon.db`. Version courante : `meta.schema_version`
(voir `app/migrations.py`). Montants en euros décimaux (centimes arrondis).

## Identifiants
- Entités d'une source externe : identifiant de la source (UUID MangaCollec), conservé tel quel.
- Entités créées dans l'application : `local-<16 hex>` (jamais touchées par une synchronisation).
- `external_ids(entity, entity_id, source, external_id)` : correspondances (MangaCollec, AniList…).

## Catalogue
| Table | Rôle | Écrite par |
| --- | --- | --- |
| `series` | œuvre / série (titre, type, genres) | source ou local |
| `editions` | édition d'une série (éditeur, nombre de tomes, statut) | source ou local |
| `volumes` | tome (n°, date, ISBN/EAN, couverture) ; `date_precision='paru'` = sorti, date réelle inconnue | source ou local |
| `boxes` | coffret : édition, tomes contenus (`numbers` JSON), prix, ISBN | local |
| `publishers`, `types`, `kinds`, `authors`, `jobs`, `tasks` | référentiels | source ou local |
| `overrides` | **correction manuelle** d'un champ d'entité externe ; appliquée à la lecture, jamais écrasée par une synchro | utilisateur |

Champs corrigeables (`app/overrides.py`) : série (titre, adulte), édition (titre, éditeur,
nombre de tomes, dernier tome, arrêt, inachevée), tome (titre, date, ISBN, couverture https,
pages, non vendu).

## Collection
| Table | Rôle |
| --- | --- |
| `follows`, `possessions`, `box_possessions` | état lu chez MangaCollec (remplacé à chaque synchro) |
| `local_follows` | suivi local : 1 suivi, 0 abandonné, −1 retiré — **prioritaire** |
| `local_possessions` | possession locale : 1 / 0 — **prioritaire** |
| `local_box_possessions` | possession locale d'un coffret — **prioritaire** |
| `volume_notes` | premier exemplaire : prix payé, date d'achat, boutique, état, particularités, emplacement |
| `copies` | exemplaires supplémentaires : état, emplacement, prix, statut `possede`/`a_vendre`/`vendu`, prix et date de revente |
| `loans`, `series_personal` | prêts, note et avis |
| `reads`, `reading_queue`, `reading` | tomes lus (date), liste de lecture ordonnée, « lu jusqu'au tome N » (dérivé, compatibilité) |

## Achats et budget
| Table | Rôle |
| --- | --- |
| `todos` | liste d'envies / achats : statut `a_acheter` → `commande` (`ordered_at`, `shipping`, `order_ref`, `condition`) → `achete` (`received_at`, `purchased_at`) ; `refund` ; `target_price` ; `gift` |
| `budgets` | annuel, exceptionnel (libellé `AAAA-MM…`), mensuel par série ; le budget mensuel global est le réglage `monthly_budget` (+ `budget_strict`, `budget_carry_over`) |
| `prices`, `price_history`, `edition_prices`, `shop_cache` | relevés de prix, prix manuels |

Règles : payé = `achete` daté par `purchased_at` (prix + port − remboursement) ; engagé =
`commande` ; estimé = sorties suivies datées du mois non commandées. Réception idempotente :
`received_at` posé une fois, possession locale posée une fois.

## Système
`connectors` (activation : NULL = automatique, santé), `settings`, `meta`, `account`,
`sync_log`, `imports`, `outbox` (propagation assistée), `notified`, `dismissed`, `series_info`.

## Migrations
| v | Contenu |
| --- | --- |
| 1 | colonnes `todos.purchased_at`, `todos.gift` (ex-`db.migrate`) |
| 2 | `overrides`, `external_ids` (rempli pour MangaCollec et AniList), `boxes`, `local_box_possessions`, `copies`, colonnes de commande dans `todos` |
| 3 | `connectors` (installations existantes : état antérieur conservé), `budgets` |
| 4 | `volumes.date_precision` ; tomes locaux datés du jour de leur création requalifiés « paru, date inconnue » |
| 5 | `reads(volume_id, read_at)` lecture tome par tome ; `reading_queue(edition_id, position)` liste de lecture ; reprise de `reading.read_upto` (dates inconnues) |

Procédure : sauvegarde `DATA_DIR/backups/pre-migration-vN-*.db` avant toute migration
d'une base contenant des données, puis chaque migration dans un SAVEPOINT. **Rollback** :
arrêter l'application, remplacer le fichier de base par la sauvegarde `pre-migration-…`,
redéployer la version précédente.

## Sauvegarde personnelle (`personal-v2`)
JSON : tables personnelles + catalogue local (`local_series`, `local_editions`,
`local_volumes`, `local_boxes`, `local_publishers`, `local_types`). La restauration remplace
ces données sans toucher aux lignes des sources externes ; rejouable sans doublon. Le format
`personal-v1` reste accepté.
