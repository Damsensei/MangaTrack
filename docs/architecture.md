# Architecture

```text
Navigateur ──HTTPS──► Caddy (proxy, CA interne) ──► app : FastAPI + uvicorn (1 worker)
                                                      ├─ SQLite (/data, volume Docker)
                                                      ├─ planificateur (thread)
                                                      └─► www.mangacollec.com (pages publiques)
                                                          Discord (webhook) · boutiques · SMTP
```

Un seul processus : le planificateur et le verrou de synchronisation vivent en mémoire,
d'où `--workers 1`. Le conteneur `app` est en lecture seule (`/data` et `/tmp` exceptés),
sans capacités Linux, utilisateur non root `10001`.

## Modules (`app/`)

| Module | Rôle |
| --- | --- |
| `main.py` | routes HTTP, validation (Pydantic), en-têtes de sécurité, CSRF |
| `auth.py` | scrypt, cookie de session signé HMAC-SHA256, limitation des essais |
| `config.py` | variables d'environnement et secrets `*_FILE` |
| `db.py` | schéma SQLite, connexion partagée verrouillée, réglages par défaut |
| `mangacollec.py` | téléchargement poli des pages publiques, extraction de `DATA_STORE` |
| `sync.py` | modes rapide / complet / force, cache par âge, détection des nouveaux tomes |
| `catalog.py` | vue métier : statut, complétion, prix, manquants, suggestions, statistiques |
| `shops.py` | liens boutiques, relevé de prix JSON-LD schema.org |
| `notify.py` | webhooks Discord : rappels de sortie, nouveaux tomes, planning |
| `exports.py` | classeurs `.xlsx` (openpyxl), envoi SMTP |
| `scheduler.py` | synchronisation nocturne, alertes quotidiennes, première synchronisation |
| `static/` | interface : `app.js` (vues, recherche, tableaux), `charts.js` (graphiques SVG) |

## Principe : la base locale fait foi

Collection effective = sources actives (MangaCollec : `follows`, `possessions`), puis
**saisies locales prioritaires** : `local_follows` (1 suivi, 0 abandonné, −1 retiré) et
`local_possessions` (1 possédé, 0 non possédé). Désactiver MangaCollec
(`meta.mangacollec_disabled`) ignore ses tables ; « Adopter » les copie en local.
Séries/éditions/tomes créés dans l'addon ont des identifiants `local-…` et ne sont jamais
touchés par une synchronisation. Modules : `library.py` (création, retrait, imports,
export, propagation), routes dans `features.py`, interface dans `static/library.js`.

## Modèle de données

Copie locale du catalogue (écrasée à chaque lecture) :
`series`, `editions`, `volumes`, `publishers`, `kinds`, `types`, `authors`, `jobs`,
`tasks` (auteur ↔ série ↔ rôle).

État de la collection (remplacé à chaque synchronisation) :
`follows` (édition, suivie ou abandonnée), `possessions` (tome, date d'ajout),
`box_possessions`.

Données propres à l'addon (jamais écrasées) :
`account` (compte unique de l'assistant), `todos`, `prices` (relevés par tome/boutique/condition), `edition_prices` (prix manuels),
`dismissed` (idées écartées), `notified` (alertes déjà envoyées), `settings`, `meta`,
`sync_log` (50 dernières).

## Synchronisation

1. `/user/<pseudo>/collection` → catalogue des éditions suivies + possessions + suivis.
2. Pour chaque série de la collection dont le cache est périmé → `/series/<id>` :
   toutes les éditions (y compris non suivies), tous les tomes, éditeurs, genres, auteurs.
   Périmé = plus de 20 h si une édition suivie est en cours, sinon 7 jours.
3. Pour chaque auteur de ces séries lu il y a plus de 14 jours → `/authors/<id>` :
   ses autres séries (source des idées « mêmes auteurs » et « même univers »).
4. Les tomes **à paraître** apparus dans une édition suivie déclenchent l'alerte
   « nouveau tome » (pas lors de la toute première synchronisation).

Une erreur sur une page n'interrompt pas la synchronisation (statut « partiel »).

## Calculs

- **Statut d'édition** : arrêt de commercialisation > inachevée > terminée
  (`last_volume_number` connu) > en cours.
- **Manquant** : tome paru (date ≤ aujourd'hui, vendu) d'une édition suivie, non possédé.
- **Prix d'un tome** : prix neuf relevé le plus bas → Google Books sauf prix manuel de l'édition →
  prix manuel de l'édition → **tarif BnF de sa catégorie** (catégorie du barème × éditeur, à défaut
  catégorie seule ; médiane de 3 tomes témoins lus une seule fois, `catalog.bnf_tariff`) →
  « édition spéciale » → barème fixe.
- **Occasion** : prix d'occasion relevé, sinon prix neuf × coefficient.

## Interface

Une seule requête `/api/data` (≈ 1 Mo, compressée en gzip) charge toute la collection ;
recherche, tri et filtres sont faits dans le navigateur, d'où la fluidité. Les tableaux
affichent 150 lignes puis « Afficher plus ». La CSP interdit tout script ou style externe
ou inline.

## Sécurité

- Première installation : tant qu'aucun identifiant n'existe (ni secret, ni compte en
  base), `/` et `/login` redirigent vers `/setup`. `POST /api/setup` n'est accepté que
  depuis une adresse privée ou locale et crée l'unique compte (`account.id = 1`,
  `INSERT OR IGNORE` : le premier arrivé l'emporte), puis l'assistant est refusé (409).
- Cookie `HttpOnly`, `Secure`, `SameSite=Strict` ; toute requête API non GET exige
  l'en-tête `X-Requested-With: fetch`.
- 5 échecs de connexion en 15 minutes par IP → refus temporaire (429).
- Exports Excel : les cellules commençant par `= + - @` sont neutralisées (injection de formules).
- Aucun secret dans l'image, le dépôt ou les logs ; secrets montés en lecture seule.

## v3 — application autonome

Nouveaux modules :

| Module | Rôle |
| --- | --- |
| `migrations.py` | schéma versionné (`meta.schema_version`), sauvegarde avant migration, SAVEPOINT par version |
| `overrides.py` | corrections manuelles verrouillées (surcouche lue par `Catalog`) |
| `connectors.py` | registre des connecteurs, activation, santé (`docs/CONNECTORS.md`) |
| `purchases.py` | exemplaires, coffrets, commandes/réception/remboursement, budgets, plan d'achat |
| `standalone.py` | routes v3 (`/api/catalog/*`, `/api/connectors`, `/api/copies`, `/api/boxes`, `/api/todos/{id}/order…`, `/api/budget/overview`, `/api/plan`) |
| `static/v3.js` | écrans v3 (budget/plan, commandes, exemplaires, corrections, coffrets, connecteurs), étend `app.js` |
| `static/offline.js`, `static/sw.js` | PWA : instantané IndexedDB, file hors ligne, service worker de la coquille |

Ordre de priorité des données : **corrections et saisies locales > sources actives**. Une
synchronisation réécrit ses tables (`follows`, `possessions`, catalogue) mais jamais
`overrides`, `local_*`, `copies`, `todos`, `budgets`. Modèle détaillé : `docs/DATA-MODEL.md`.
