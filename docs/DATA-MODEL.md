# Modèle de données (schéma v12)

SQLite, fichier `DATA_DIR/mangatrack.db`. Version courante : `meta.schema_version`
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

Champs corrigeables (`app/overrides.py`) : série (titre, adulte, démographie `demographic`), édition (titre, éditeur,
nombre de tomes, dernier tome, arrêt, inachevée), tome (titre, date, ISBN, couverture `image_url`
— alias API `image` : adresse https, ou fichier téléversé servi par `/api/covers/<nom>` et rangé dans
`DATA_DIR/covers/` —, pages, non vendu).

Démographie d'une série (`app/demographics.py`) : correction manuelle (`overrides`, ou colonne
`series.demographic` pour une série locale), sinon détection à la lecture depuis les genres de la
série, puis les tags/genres AniList en cache (`series_info.anilist_json`), puis le type ; codes
`shonen|seinen|shojo|josei|kodomo|autre`, NULL = inconnue. Les fichiers de `DATA_DIR/covers/` ne sont
pas dans la sauvegarde JSON personnelle (seule l'adresse `/api/covers/…` l'est) : sauvegarder ce
dossier avec `DATA_DIR`.

## Collection
| Table | Rôle |
| --- | --- |
| `follows`, `possessions`, `box_possessions` | état lu chez MangaCollec (remplacé à chaque synchro) |
| `local_follows` | suivi local : 1 suivi, 0 abandonné, −1 retiré — **prioritaire** |
| `local_possessions` | possession locale : 1 / 0 — **prioritaire** |
| `local_box_possessions` | possession locale d'un coffret — **prioritaire** |
| `source_decisions` | arbitrage d'un écart avec une source (v13) : `source`, `kind` (`volume`/`edition`/`box`), `ref_id`, `choice` (`push` à reporter, `ignore`), `expected` (valeur MangaTrack au moment du choix, JSON), `decided_at` |
| `volume_notes` | premier exemplaire : prix payé, date d'achat, boutique, état, particularités, emplacement |
| `copies` | exemplaires supplémentaires : état, emplacement, prix, statut `possede`/`a_vendre`/`vendu`, prix et date de revente |
| `loans`, `series_personal` | prêts ; note, avis, priorité (1-3) et favori d'une série (v8) ; `wish` : série non possédée en envie (v11, `GET /api/wishlist`) |
| `lists`, `list_items` | listes (v8) : `kind` = `favoris` \| `collection` \| `filtre` ; `payload` JSON (filtre sauvegardé) ; éléments `ref_kind` = `series` \| `edition` \| `volume` |
| `reads`, `reading_queue`, `reading` | tomes lus (date), liste de lecture ordonnée, « lu jusqu'au tome N » (dérivé, compatibilité) |

## Achats et budget
| Table | Rôle |
| --- | --- |
| `ledger` | **registre des dépenses (v6), source unique de « payé »** : `kind` (`achat`, `port`, `remboursement` < 0, `revente` > 0), `amount`, `booked_on` (date de débit, toujours renseignée depuis la v9 : date d'achat, sinon date de saisie de la source, posée une fois puis conservée), `source` (`todo`, `exemplaire`, `copie`, `coffret`, `manuel`) + `source_id` (unique par source et type), `volume_id`, `box_id`, `shop`, `label` |
| `todos` | liste d'envies / achats : `a_acheter` → `commande` \| `precommande` (`ordered_at`, `expected_at`, `shipping`, `order_ref`, `condition`) → `achete` (`received_at`, `purchased_at` = date de débit) ; annulation (retour `a_acheter`) ; `refund` + `refunded_at` ; `target_price` ; `gift` |
| `local_box_possessions` | possession locale d'un coffret + `paid_price`, `purchase_date`, `shop` (v6, prix payé ≠ prix public `boxes.price`) |
| `budgets` | annuel, exceptionnel (libellé `AAAA-MM…`), mensuel par série ; le budget mensuel global est le réglage `monthly_budget` (+ `budget_strict`, `budget_carry_over`) |
| `prices`, `price_history`, `edition_prices`, `shop_cache` | relevés de prix, prix manuels (`prices` : aussi les relevés de `app/pricing.py`, statuts `ok`/`introuvable`/`refuse`/`erreur` ; `source` (v12) = `releve` (relevé automatique de l'application), `capture` (prix envoyé par le navigateur de l'utilisateur puis confirmé, `POST /api/prices/capture`), NULL = relevé antérieur à la v12 ; écrire `prices` avec la liste de colonnes explicite ; `shop_cache` : clés `magasin:<url>` du mode magasin) |
| `book_info` (v10) | fiche Google Books par ISBN (cache 30 j) : `status`, `price` + `currency` (EUR seulement retenu), `payload` (titre, éditeur, date, résumé court) |

Règles (app/ledger.py, app/purchases.py) :
- **payé** = somme des lignes `achat` + `port` + `remboursement` du registre, au mois de `booked_on` ;
  la revente est comptée à part. Budget, stats, fiche série, `/api/data` (`paid`, `paid_total`) et
  `/api/ledger` lisent tous le registre : un seul chiffre.
- Alimentation : réception d'un article (prix, port), remboursement (date du crédit), prix payé du
  premier exemplaire (`volume_notes`), exemplaire supplémentaire (achat, revente), coffret acheté
  avec un prix, achat direct `POST /api/volumes/{id}/buy`, ligne manuelle `POST /api/ledger`.
- **Pas de double comptage** : le prix d'un premier exemplaire n'est pas repris quand le tome a une
  ligne d'achat issue de la liste (la réception ne recopie plus le prix dans `volume_notes`) ;
  saisir un prix payé sur un tome acheté via la liste corrige l'achat de la liste.
- Supprimer un article reçu de la liste ne supprime pas la dépense (la ligne reste).
- **Précommande** (v7) : commande d'un tome non paru (date future, ou annoncé sans date) ; statut
  `precommande` automatique à `/order`. Engagée sans être payée, imputée au mois de sa sortie
  attendue (`expected_at`, jamais avant le mois courant) ; débitée **à la réception, au mois de
  réception** : le mois de la commande n'est jamais réécrit. Une commande simple est débitée à
  la date de commande. Commandes et précommandes sont retirées de l'« estimé » (pas de double comptage).
- **engagé** du mois = commandes en cours (mois courant) + précommandes imputées au mois ;
  **estimé** = sorties suivies du mois ni achetées, ni commandées, ni précommandées.
- Le statut ne change que par `/order`, `/receive`, `/cancel`, `/refund` (ou `/api/volumes/{id}/buy`) :
  `PATCH /api/todos/{id}` refuse `status` (422) ; un article est créé `a_acheter`.
- Réception idempotente : `received_at` posé une fois, possession locale posée une fois.

## Système
`connectors` (activation : NULL = automatique, santé), `settings`, `meta`, `account`,
`sync_log`, `imports`, `outbox` (propagation assistée), `notified`, `dismissed`, `series_info`.

Clés `meta` notables : `session_version` (sessions révocables : incrémentée à la déconnexion et au
changement de mot de passe, tout cookie antérieur est refusé), `preferences` (JSON libre de
l'interface, `GET/PUT /api/preferences`, 20 000 caractères et 6 niveaux au maximum).

## Migrations
| v | Contenu |
| --- | --- |
| 1 | colonnes `todos.purchased_at`, `todos.gift` (ex-`db.migrate`) |
| 2 | `overrides`, `external_ids` (rempli pour MangaCollec et AniList), `boxes`, `local_box_possessions`, `copies`, colonnes de commande dans `todos` |
| 3 | `connectors` (installations existantes : état antérieur conservé), `budgets` |
| 4 | `volumes.date_precision` ; tomes locaux datés du jour de leur création requalifiés « paru, date inconnue » |
| 5 | `reads(volume_id, read_at)` lecture tome par tome ; `reading_queue(edition_id, position)` liste de lecture ; reprise de `reading.read_upto` (dates inconnues) |
| 6 | `ledger` (registre des dépenses) ; `todos.refunded_at` ; `local_box_possessions.paid_price/purchase_date/shop`. Reprise **sans double comptage** : achats reçus de la liste (prix, port, remboursement), puis `volume_notes.paid_price` seulement pour les tomes sans achat de liste, puis `copies` (achat, revente). Données d'origine inchangées |
| 7 | `todos.expected_at` ; reprise : une `commande` passée avant la date de sortie connue du tome (hors « paru ») devient `precommande` |
| 8 | `lists`, `list_items` ; `series_personal.priority`, `series_personal.favorite` |
| 10 | `book_info(isbn, source, status, price, currency, payload, fetched_at)` : fiches Google Books en cache (résumé, prix catalogue en euros) pour la valeur estimée |
| 11 | `series_personal.wish` (envies, défaut 0) ; `series.demographic` (démographie saisie d'une série locale ; NULL = détection). Ajouts de colonnes seulement, aucune donnée modifiée |
| 12 | `prices.source` (provenance du relevé, NULL pour l'existant). Reprise du journal temporaire `meta.price_captures` (captures enregistrées avant la v12) : les relevés encore identiques (tome, boutique, état, prix, date) passent en `capture`, puis la clé est supprimée. Aucun prix modifié |
| 13 | `source_decisions` (arbitrage des écarts entre MangaTrack et les sources). Création de table seulement |
| 9 | `ledger.booked_on` renseigné pour les lignes sans date (prix saisi sans date d'achat : compté dans Stats mais dans aucun mois du Budget) : date d'achat de la source, sinon sa date de saisie, sinon création de la ligne, sinon jour de la reprise. Seule la date change (mêmes lignes, mêmes montants) |

Procédure : sauvegarde `pre-migration-vN-*.db` dans `BACKUP_DIR` (volume `/backups`, hors du volume
de la base) s'il est configuré et inscriptible, sinon dans `DATA_DIR/backups` (avertissement journalisé), avant toute migration
d'une base contenant des données, puis chaque migration dans un SAVEPOINT. **Rollback** :
arrêter l'application, remplacer le fichier de base par la sauvegarde `pre-migration-…`,
redéployer la version précédente.

## Sauvegarde personnelle (`personal-v3`)
JSON : tables personnelles (dont `ledger`, `lists`, `list_items`) + catalogue local
(`local_series`, `local_editions`, `local_volumes`, `local_boxes`, `local_publishers`,
`local_types`) + `preferences`. La restauration remplace ces données sans toucher aux lignes des
sources externes ; rejouable sans doublon. **Un instantané de la base courante est écrit avant
toute restauration** (`DATA_DIR/backups/pre-restore-*.db`, 10 conservés ; nom renvoyé dans
`restored._snapshot`). Les formats `personal-v1` et `personal-v2` restent acceptés : leur
registre est reconstruit depuis les achats, exemplaires et coffrets restaurés (règles de la v6).

## Copie complète `.db`
`GET /api/backup/full.sqlite` renvoie par défaut une copie **sans secrets** (en-tête
`X-Backup-Secrets: exclus`) : table `account` vidée, clés `meta` `session_secret`,
`session_version`, `discord_webhook`, `brave_api_key`, `calendar_token`, `gift_token` retirées,
puis `VACUUM` (aucune page libre ne les conserve). Restaurer ce fichier ramène à l'assistant de
première installation (compte à recréer, adresses calendrier/cadeaux à régénérer).
`?secrets=1` donne la copie intégrale, à protéger comme un mot de passe. La sauvegarde
nocturne vers `BACKUP_DIR` reste intégrale (reprise après sinistre).

## Imports et exports
- Import CSV/XLSX borné : 50 000 lignes, 60 colonnes, 2 000 caractères par cellule ; XLSX refusé
  au-delà de 60 Mo décompressés (bombe de décompression) ; analyse hors de la boucle d'événements.
  Le classeur exporté par l'application est relu depuis sa feuille « Tomes possédés ».
- La colonne **Édition** est respectée : rapprochement « série + édition + tome » (vide ou
  « Édition simple » = édition simple) ; une édition inconnue d'une série existante est créée
  dans cette série (un Collector n'est jamais fusionné avec l'édition simple).
- Export CSV : Série, Édition, Éditeur, Tome, ISBN, Possédé, Lu, Date de lecture, Date de sortie
  (jamais la sentinelle interne `0001-01-01`), Ajouté le, Prix payé (registre), État,
  Particularités, Emplacement, Prêté à, Commande, Note.

## v14 — rapports de bug et idées

`bug_reports(id INTEGER PK AUTOINCREMENT, kind bug|idee, title, description, steps, expected, context JSON|NULL, status ouvert|traite, created_at, updated_at)`.
Rédigés dans Paramètres › Signaler un problème (app/reports.py) ; table incluse dans la sauvegarde personnelle (`backup.PERSONAL_TABLES`).

## v15 — prix éditeur officiels

`official_prices(isbn TEXT PK, source DEFAULT 'bnf', status ok|introuvable|refuse|erreur, price REAL|NULL, currency, title, url, fetched_at)`.
Prix BnF des tomes témoins (app/bnf.py, 3 par catégorie de prix × éditeur) : lus une seule fois (trouvé ou absent : définitif), une erreur est retentée après un jour et ne remplace jamais un prix trouvé. Le tarif d'une catégorie (médiane des témoins) est calculé à la lecture (`catalog.bnf_tariffs`), sans table dédiée.
Donnée publique, recalculable : non incluse dans la sauvegarde personnelle.
