# Installation et exploitation

Cible de référence : **PROX-DOCKER** (`192.168.1.162`, groupe Ansible `docker_media`),
port HTTPS **10020**. Toute autre machine Docker convient.

## Prérequis

- Docker Engine avec le plugin Compose ;
- un profil MangaCollec **public** (vérifier que `https://www.mangacollec.com/user/<pseudo>/collection`
  s'affiche sans être connecté) ;
- accès sortant HTTPS vers `www.mangacollec.com` (et Discord, boutiques, SMTP si utilisés).

## Emplacements

| Élément | Chemin |
| --- | --- |
| Fichiers de déploiement | `/opt/apps/mangatrack` |
| Variables non secrètes | `/opt/apps/mangatrack/.env` |
| Secrets | `/etc/mangatrack` (hors Git, mode 700) |
| Données (SQLite) | volume Docker `mangatrack_manga_data` |
| CA locale Caddy | volume `mangatrack_caddy_data` |

## Option A — Ansible / Semaphore (homelab DMS-PROD)

**Aucune intervention sur le serveur.** Le projet est déclaré dans le catalogue sous
l'identifiant `mangatrack` (type *project*, cible `docker_media`). La tâche
Semaphore des projets :

1. crée `/etc/mangatrack` (fichiers de secrets facultatifs, vides par défaut :
   aucun mot de passe n'est généré, c'est l'assistant qui crée le compte) ;
2. écrit `/opt/apps/mangatrack/settings.env` (réglages non secrets, réécrit à
   chaque déploiement depuis l'inventaire) — il remplace le `.env` du mode manuel ;
3. clone ce dépôt dans `/opt/apps/mangatrack/src` (branche `main` par défaut,
   variables `mangatrack_git_repo` / `mangatrack_git_version`), construit l'image et
   lance `docker compose up` (le `compose.yml` de déploiement est maintenu dans DMS-PROD,
   `ANSIBLE/playbooks/docker/projects/mangatrack`) ;
4. reconstruit l'image après un nouveau commit, redémarre l'application si un secret a changé, vérifie `https://<hôte>:10020/health`
   et affiche l'adresse d'accès dans le log (jamais de secret).

### Première installation (assistant)

Au premier déploiement, aucun compte n'existe : la première visite de
`https://192.168.1.162:10020` ouvre l'assistant **Première installation** (utilisateur,
mot de passe, pseudo MangaCollec, webhook Discord facultatif). Le compte et la clé de
session sont enregistrés dans le volume de données ; l'assistant **disparaît
définitivement** et ne revient pas aux déploiements suivants (le volume est conservé).
La première synchronisation démarre aussitôt.

Garde-fous : l'assistant n'accepte que les adresses du réseau local (privées), et un seul
compte peut être créé (le second essai reçoit 409). Faire la première visite juste après
le déploiement. Le mot de passe, le pseudo et le webhook se modifient ensuite dans
**Réglages → Compte et intégrations**.

Pour réinstaller de zéro (rare) : supprimer le volume `mangatrack_manga_data`, ce
qui efface aussi la liste d'achats et les réglages.

### Secrets dans l'environnement Semaphore (facultatif)

Utiles seulement pour imposer une valeur depuis Semaphore ; ils **priment** sur
l'assistant et les Réglages, et y apparaissent comme « défini par le déploiement ».

| Variable (secret) | Effet |
| --- | --- |
| `MANGATRACK_ADMIN_PASSWORD` | mot de passe imposé (l'assistant ne s'affiche pas ; utilisateur `mangatrack_admin_user`) |
| `MANGATRACK_DISCORD_WEBHOOK` | webhook Discord imposé |
| `MANGATRACK_SMTP_PASSWORD` | mot de passe SMTP (seul moyen de le fournir) |
| `MANGATRACK_BRAVE_API_KEY` | clé Brave Search imposée (repli de recherche des boutiques bloquées ; sinon saisie dans Réglages) |
| `MANGATRACK_GOOGLE_BOOKS_API_KEY` | clé Google Books (gratuite, console Google Cloud) : quota propre au lieu du quota anonyme souvent épuisé |

Une valeur définie est réécrite à chaque déploiement et l'application redémarre. Retirer
une variable de Semaphore ne vide pas le fichier déjà écrit sur l'hôte.

### Réglages par VM (`inventories/host_vars/<VM>.yml`, optionnel)

| Variable | Défaut |
| --- | --- |
| `mangatrack_mangacollec_user` | `dams93` (vide = saisi dans l'assistant) |
| `mangatrack_https_port` | `10020` |
| `mangatrack_admin_user` | `admin` |
| `mangatrack_sync_hour` / `mangatrack_notify_hour` | `4` / `9` |
| `mangatrack_smtp_host`, `mangatrack_smtp_port`, `mangatrack_smtp_user`, `mangatrack_smtp_from` | vide, `587`, vide, vide |
| `mangatrack_mail_default_to` | vide |

`SITE_ADDRESS` (adresse du certificat) prend automatiquement l'`ansible_host` de la VM.
Le déploiement s'arrête si le port HTTPS est déjà pris par un autre service.

En ligne de commande depuis `ANSIBLE/` :

```sh
ansible-playbook playbooks/docker/projects/mangatrack/install.yml
```

## Option B — Docker Compose manuel (hors homelab, ou publication GitHub)

```sh
sudo -i
cd /opt/apps/mangatrack          # copie de ce dossier (sans .venv, data, secrets)

# 1. Variables non secrètes
cp .env.example .env
vi .env                                  # MANGACOLLEC_USER, SITE_ADDRESS, HTTPS_PORT…

# 2. Image
docker compose build

# 3. Démarrage, puis première visite = assistant de première installation
docker compose up -d
docker compose ps
```

Facultatif, pour imposer un mot de passe sans assistant : `init_secrets.py` crée
`admin_password`, `admin_hash`, `session_secret` et deux fichiers vides
(`discord_webhook`, `smtp_password`), sans rien afficher :

```sh
install -d -m 700 /etc/mangatrack
docker run --rm --user root -v /etc/mangatrack:/bootstrap mangatrack:local \
  python init_secrets.py --directory /bootstrap --owner 10001
```

## Premier accès

1. Ouvrir `https://192.168.1.162:10020` depuis le réseau local → assistant de première
   installation (ou page de connexion si un mot de passe a été imposé).
2. La première synchronisation complète démarre automatiquement (quelques minutes :
   une page par série et par auteur, avec une pause de 2 s entre deux pages). La pastille
   en haut à droite affiche la progression.

### Certificat HTTPS

Caddy utilise une CA locale. Pour supprimer l'avertissement du navigateur, importer sa
racine sur les postes et téléphones :

```sh
docker compose cp proxy:/data/caddy/pki/authorities/local/root.crt ./mangatrack-root.crt
```

Ne jamais exporter la clé privée de cette CA.

### Changer le mot de passe

Compte créé par l'assistant : **Réglages → Compte et intégrations**. Mot de passe imposé
par Semaphore : modifier `MANGATRACK_ADMIN_PASSWORD` et redéployer. Mode manuel :

```sh
docker run --rm --user root -v /etc/mangatrack:/bootstrap mangatrack:local \
  python init_secrets.py --directory /bootstrap --owner 10001 --reset-password
docker compose restart app
```

Les sessions ouvertes restent valides jusqu'à expiration ; pour les révoquer toutes,
remplacer aussi `session_secret` par une nouvelle valeur aléatoire.

## Alertes Discord

1. Discord → salon → *Modifier le salon* → *Intégrations* → *Webhooks* → *Nouveau webhook* → copier l'URL.
2. La coller dans l'assistant, ou plus tard dans **Réglages → Compte et intégrations**
   (ou la définir dans Semaphore : `MANGATRACK_DISCORD_WEBHOOK`).
3. **Réglages → Alertes Discord → Tester**.

Envois automatiques, chaque jour à partir de `NOTIFY_HOUR` (9 h par défaut) :

- un rappel *N* jours avant la sortie (par défaut 7 jours, puis le jour J) pour chaque tome
  **non possédé** d'une édition **suivie**, avec liens Amazon / FNAC / Bazar du Manga ;
- un message dès qu'une synchronisation découvre un **nouveau tome annoncé** dans une
  édition suivie.

Chaque alerte n'est envoyée qu'une fois.

## E-mail (optionnel)

Renseigner dans `.env` : `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_FROM`,
`MAIL_DEFAULT_TO` (destinataire proposé par défaut) ; mettre le mot de passe SMTP dans
`/etc/mangatrack/smtp_password`, puis `docker compose up -d`.

Pour Gmail : mot de passe d'application, `smtp.gmail.com`, port 587, STARTTLS.
Sans SMTP, les boutons « E-mail » téléchargent le fichier Excel pour un envoi manuel.

## Mise à jour

```sh
docker compose build && docker compose up -d
```

(ou relancer la tâche Semaphore en mode *Mettre à jour*). Les données sont conservées : les
migrations du schéma s'appliquent au démarrage, après une sauvegarde automatique.

Pour être prévenu d'une nouvelle version : **Paramètres › Application et mises à jour**, activer
« Vérifier automatiquement » (connecteur `github`, une requête par jour au plus vers l'API publique
de GitHub). MangaTrack affiche alors un message au démarrage et les notes de version ; il
n'installe rien lui-même.

## Sauvegarde et restauration

À sauvegarder ensemble : le volume `mangatrack_manga_data` (compte, clé de
session, webhook, liste d'achats, prix relevés, réglages, historique des alertes) et
`/etc/mangatrack`. Les données
MangaCollec elles-mêmes se reconstruisent par une synchronisation.

```sh
docker run --rm -v mangatrack_manga_data:/data -v "$PWD":/backup alpine \
  tar czf /backup/mangatrack-data.tgz -C /data .
```

Les scripts `DOCKER/backup_docker_volumes.sh` / `restore_docker_volumes.sh` du dépôt
DMS-PROD s'appliquent aussi à ce volume.

## Supervision

- `GET /health` (sans authentification) renvoie `{"status": "ok"}` ; le conteneur
  `app` a un healthcheck Docker.
- Le journal des 10 dernières synchronisations est visible dans **Réglages**.
- Logs : `docker compose logs -f app`.

## Dépannage

| Symptôme | Cause probable |
| --- | --- |
| Synchronisation « erreur : Collection publique introuvable » | pseudo erroné ou profil privé |
| « Structure de page MangaCollec inattendue » | le site a changé son format : voir [sources-et-limites](sources-et-limites.md) |
| Éditeur « ? » | page série pas encore lue : attendre la fin de la synchronisation complète |
| Aucune idée proposée | les pages auteurs n'ont pas encore été lues (synchronisation complète) |
| Prix « bloqué (anti-robot) » | normal pour certaines boutiques : utiliser le lien |
| Connexion refusée 429 | 5 échecs en 15 min depuis la même IP : patienter |
