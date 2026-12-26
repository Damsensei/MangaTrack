# Configuration

## Variables d'environnement (`.env`)

| Variable | Défaut | Rôle |
| --- | --- | --- |
| `MANGACOLLEC_USER` | vide | pseudo MangaCollec ; vide = saisi dans l'assistant (et modifiable dans Réglages) |
| `MANGATRACK_SECRETS_DIR` | `./secrets` | répertoire des secrets facultatifs, monté en lecture seule |
| `SITE_ADDRESS` | `192.168.1.162` | adresse servie par Caddy (certificat interne) |
| `HTTPS_PORT` | `10020` | port publié |
| `BIND_ADDRESS` | `0.0.0.0` | interface d'écoute |
| `ADMIN_USER` | `admin` | identifiant de connexion |
| `TZ` | `Europe/Paris` | fuseau des dates et des tâches planifiées |
| `SYNC_HOUR` | `4` | heure de la synchronisation complète quotidienne |
| `NOTIFY_HOUR` | `9` | heure des alertes de sortie |
| `SYNC_DELAY_SECONDS` | `2` | pause entre deux pages MangaCollec |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_FROM`, `SMTP_STARTTLS` | vide, `587`, vide, vide, `true` | envoi d'e-mails |
| `MAIL_DEFAULT_TO` | vide | destinataire(s) proposé(s) par défaut |

| `BACKUP_HOST_DIR` | `./backups` | dossier de l'hôte recevant la sauvegarde nocturne (monté sur `/backups`, inscriptible par l'UID 10001) ; Ansible : `mangatrack_backup_dir` |
| `BACKUP_KEEP` | `14` | nombre de sauvegardes conservées ; Ansible : `mangatrack_backup_keep` |

Variables avancées (lues par l'application, non exposées dans `compose.yml`) :
`SERIES_REFRESH_HOURS` (20 : séries suivies en cours), `FINISHED_REFRESH_DAYS` (7),
`AUTHOR_REFRESH_DAYS` (14), `SESSION_HOURS` (336), `COOKIE_SECURE` (`true`),
`SCHEDULER_ENABLED` (`true`), `HTTP_USER_AGENT`.

Mises à jour : `UPDATE_REPO` (défaut `Damsensei/MangaTrack`) = dépôt GitHub dont les versions publiées sont annoncées dans Paramètres › Application et mises à jour (connecteur `github`).

## Secrets (`MANGATRACK_SECRETS_DIR`) — tous facultatifs

Sans aucun secret, l'assistant de première installation crée le compte ; la clé de
session est alors générée et conservée dans la base (volume de données). Un secret
présent **prime** sur l'assistant et les Réglages.

| Fichier | Contenu |
| --- | --- |
| `admin_hash` | hachage scrypt du mot de passe (`sel:empreinte` en base64), prioritaire |
| `admin_password` | mot de passe en clair, haché en mémoire au démarrage (mode Ansible) |
| `session_secret` | clé HMAC des cookies de session |
| `discord_webhook` | URL du webhook Discord (sinon celle saisie dans l'application) |
| `brave_api_key` | clé de l'API Brave Search pour le repli des boutiques bloquées (sinon celle saisie dans Réglages) |
| `google_books_api_key` | clé facultative de l'API Google Books (résumé et prix catalogue) ; sans clé, le quota anonyme peut être épuisé (429). Monté par `compose.yml` (`GOOGLE_BOOKS_API_KEY_FILE`) ; une clé fournie active le connecteur `googlebooks` |
| `smtp_password` | mot de passe SMTP |

Propriétaire UID `10001` (utilisateur du conteneur), mode `600`. Chaque `*_FILE` a un
équivalent en variable directe (`DISCORD_WEBHOOK_URL`, `SMTP_PASSWORD`…) pour un usage
hors Docker ; le fichier est prioritaire.

## Réglages dans l'interface

Stockés en base (table `settings`), modifiables dans **Réglages** :

| Réglage | Défaut |
| --- | --- |
| Prix moyen par type | Manga 7,20 € · Global Manga 7,95 € · Manhwa 9,95 € · Manhua 9,95 € · Roman 8,50 € · BD 14,50 € · Anime Comics 9,99 € · Guidebook 12,00 € |
| Autres types | 7,50 € |
| Éditions spéciales | 13,50 € si le titre d'édition contient un mot-clé (perfect, deluxe, collector, ultimate, kanzenban, intégrale, luxe, master, full color, couleur) |
| Coefficient occasion | 0,55 × prix neuf, si aucun prix d'occasion relevé |
| Rappels de sortie | 7 et 0 jours avant |
| Alertes nouveaux tomes | activées |
| Horizon du planning | 90 jours |
| Boutiques | BDfugue (aperçu données produit, relevé auto), Vinted (aperçu), Amazon, FNAC, Bazar du Manga, Leboncoin (liens + repli moteur) |

### Boutiques

Chaque boutique : identifiant, nom, condition (`neuf` / `occasion`), modèle d'URL,
**aperçu** (`Lien seul`, `données produit` = JSON-LD schema.org, `Vinted`), case
« relevé de prix auto » et case « UA navigateur » (désactivée par défaut, voir
[sources-et-limites](sources-et-limites.md#option-ua-navigateur)). Le domaine utilisé par
`site:` est déduit de l'URL (ou du `site:` d'une URL Google). Dans l'URL, `{isbn}` est remplacé par l'ISBN du tome et `{query}` par
« série tome N » (utile pour les sites d'occasion où l'ISBN est rarement saisi). Sans
ISBN, `{isbn}` est remplacé par la requête texte.

Pour ajouter une boutique, faire une recherche sur son site, copier l'URL de la page de
résultats et remplacer le terme cherché par `{isbn}` ou `{query}`. Le lien Bazar du Manga
passe par une recherche Google `site:` car l'URL de recherche du site n'a pas pu être
vérifiée (site protégé) ; la remplacer par l'URL directe si vous la connaissez.
