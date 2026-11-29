# Audit 4.0 — DevOps / SecOps

Serveur isolé : profil `complexe`, port 8828 (arrêté en fin d'audit). Production non touchée, aucun playbook exécuté.
Docker n'est pas installé sur le poste : la partie conteneur est une analyse statique.

## 1. Ce qui a été réellement testé

- **Routes** : liste des 108 routes FastAPI avec leurs dépendances. Seules `/health`, `/login`, `/setup`, `/api/setup` (GET/POST), `/api/login`, `/api/logout`, `/`, `/sw.js`, `/assets/*` (les scripts privés sont contrôlés), `/calendar/{jeton}.ics` et `/gift/{jeton}` sont sans `Auth`. **Tout le reste de `/api` exige une session.**
- **Requêtes HTTP sur le serveur local (httpx)** :
  - sans cookie : 401 partout (`/api/data`, sauvegardes, `/assets/app.js`) ; `POST /api/setup` répond 409 quand un compte existe ;
  - sans `X-Requested-With: fetch` : 403, y compris sur la déconnexion ; un JSON envoyé en `text/plain` donne 422 ;
  - restauration avec un nom de colonne contenant du SQL : la colonne est ignorée ;
  - import CSV de 30 Mo envoyé en morceaux (sans Content-Length) : 413 ;
  - ancien jeton après déconnexion : **toujours accepté (200)**.
- **Playwright, 1280 px et 390 px** : une charge `"'><img id=xssprobe><svg id=xsssvg>` a été placée dans le titre, l'éditeur, l'édition, les auteurs, la couverture (`https://…"onerror=…`) et une ligne de la liste d'achats. J'ai ensuite ouvert les 11 vues, `openSeries`, `openEdition` et la recherche : **aucun élément injecté, aucune violation CSP, aucune erreur JS**. Le texte s'affiche échappé (capture `tests/e2e/screenshots/avant/devops-secops/collection-xss-1280.png`).
- **Bombe xlsx, appel direct de `library.rows_from_xlsx`** : un fichier de 0,57 Mo se décompresse en 148 Mo de XML, soit 600 000 lignes, **131 s de CPU** et un pic mémoire Python de 284 Mo.
- `pip_audit -r requirements.txt` : **aucune vulnérabilité connue** (fastapi 0.165.0, starlette 1.10.0, uvicorn 0.54.0, openpyxl 3.1.5).

## 2. Tableau des risques

| Prio | Domaine | Risque | Preuve | Correctif |
|---|---|---|---|---|
| P1 | CI | **Aucune construction de l'image avant la prod.** `.github/workflows/tests.yml` est inactif dans le monorepo, car seul `.github/workflows/ci.yml` à la racine est lu. Ce job lance les tests sous **Python 3.12**, alors que l'image est en 3.13. Le contrôle de syntaxe Ansible exclut `playbooks/docker/`. Le premier `docker build` a donc lieu sur .162, pendant le déploiement Semaphore. | `ci.yml:30-44`, `ci.yml:65` | Ajouter au job : `setup-python 3.13`, `docker build`, puis un lancement du conteneur avec contrôle de `/health`. Ajouter aussi la vérification de syntaxe de `install.yml`. |
| P1 | Déploiement | **`main` = branche de travail** (69e3b9a des deux côtés). Semaphore déploie `main` (`AUDIT/01-inventaire/semaphore-live.json` : `git_branch: main`). Toute fusion de la refonte part donc en production au prochain lancement. | `git log origin/main` | Garder la refonte sur sa branche et ne fusionner qu'après la liste du §3. |
| P1 | Retour arrière | Il n'y a pas de version d'image : `mangacollec-addon:local` est reconstruite sur place, et l'ancienne image devient orpheline. Les migrations ne vont que vers l'avant. La sauvegarde pré-migration est dans `/data/backups`, donc dans le même volume : jamais purgée, jamais copiée sur le NAS. | `compose.yml:4`, `migrations.py:170` | Étiqueter l'image (`:3.3`, `:4.0`) et documenter la restauration (voir §3). Copier la sauvegarde pré-migration vers `BACKUP_DIR`. |
| P1 | Sessions | **Session non révocable.** Le jeton HMAC reste valable 14 jours. La déconnexion se contente de supprimer le cookie. Le changement de mot de passe ne change pas `session_secret`, donc les anciens jetons restent valides. | test : 200 après déconnexion ; `auth.py:93-114`, `main.py:245-253` | Ajouter un compteur `session_epoch` (en `meta`) inclus dans le jeton, incrémenté à la déconnexion, au changement de mot de passe et par un bouton « déconnecter partout ». |
| P1 | Import / disponibilité | **Bombe de décompression xlsx.** La route est en `async def`, donc l'analyse bloque la boucle d'événements de l'unique worker. Résultat : `/health` expire et Docker passe en *unhealthy*, mais sans redémarrage. La limite de 20 Mo permet un fichier environ 35 fois plus gros que celui du test. | `features.py:487-494`, `library.py:403-406`, mesure ci-dessus | Passer la route en `def` (pool de threads). Refuser si la somme des `ZipInfo.file_size` dépasse environ 50 Mo. Arrêter la lecture à `MAX_IMPORT_ROWS + 1`. Ajouter `mem_limit` dans compose. |
| P2 | Import | `request.body()` lit tout le corps avant de vérifier la taille quand il n'y a pas de Content-Length. Ni Caddy ni uvicorn ne limitent la taille. | `features.py:470-478` | Dans le `Caddyfile` : `request_body { max_size 25MB }`. |
| P2 | Secrets | Le volume Ansible ne fournit pas `session_secret`, donc la clé est générée dans `meta`. La sauvegarde nocturne `.db` contient ainsi la clé de session, le hachage du compte et le webhook Discord. Quiconque lit le NAS peut forger une session. | `auth.py:52-61`, `prepare.yml` (pas de session_secret), `backup.py:84` | Générer `session_secret` dans `prepare.yml` (0600, 10001), ou exclure ces clés de `meta` de la copie. Restreindre les droits du partage NAS. |
| P2 | Restauration | La restauration remplace toutes les tables personnelles sans instantané préalable. Test : la liste d'achats a été écrasée par une seule ligne. Elle réinjecte aussi `settings` et `connectors` sans validation Pydantic. | `backup.py:57-93` | Faire une sauvegarde automatique avant restauration et revalider boutiques et connecteurs. |
| P2 | SSRF (authentifié) | Les URL des boutiques doivent être en `https://`, mais n'importe quel hôte est accepté (ex. `https://192.168.1.x`). `urllib` suit les redirections. Une restauration contourne même ce contrôle. | `main.py:627`, `shops.py:161-178` | Refuser les IP privées ou de bouclage après résolution DNS, y compris sur les redirections. |
| P2 | Assistant d'installation | Uvicorn tourne avec `--forwarded-allow-ips "*"`. Avec Caddy seul, c'est correct. Si un proxy (BunkerWeb) est ajouté devant, tous les clients paraîtront « privés » et l'assistant sera ouvert depuis Internet tant qu'aucun compte n'existe. | `Dockerfile:12`, `main.py:118-124` | Limiter `--forwarded-allow-ips` au réseau compose de Caddy. |
| P2 | Reproductibilité | Les dépendances sont des plages (`fastapi<1`, `uvicorn<1`), résolues au moment du build sur la prod. `python:3.13-slim` et `caddy:2-alpine` sont des étiquettes flottantes. | `requirements.txt`, `Dockerfile:1` | Fichier verrouillé avec hachages (`pip-compile`) et images épinglées par empreinte. |
| P2 | Ansible | La copie de `app/` n'efface pas les fichiers supprimés : des modules ou scripts retirés restent sur l'hôte et dans l'image. Les nouveaux `app/static/*.js` sont bien copiés, mais ils renvoient 404 s'ils ne sont pas ajoutés à `PRIVATE_ASSETS`. `tools/` n'est pas copié, **et c'est correct** (outils de dev). | `vars.yml:29-30`, `main.py:25-26` | Utiliser `synchronize` avec `delete`, ou purger `app/` avant la copie. Ajouter un test qui vérifie que chaque `static/*.js` est listé. |
| P2 | Build | Le dossier de sauvegarde par défaut (`/opt/apps/mangacollec-addon/backups`) est dans le contexte de build, et `.dockerignore` ne l'exclut pas. Les copies de la base sont donc envoyées au démon Docker à chaque build. | `vars.yml:51`, `.dockerignore` | Ajouter `backups` à `.dockerignore`. |
| P2 | En-têtes | Pas de HSTS, de `Permissions-Policy` ni de COOP. `img-src https:` autorise des pixels traceurs via les couvertures. | test des en-têtes de `/` | Ajouter ces en-têtes. Envisager un proxy local des couvertures. |
| P2 | Supervision | `/health` ne teste pas la base. Un échec de sauvegarde n'est que journalisé. | `main.py:104`, `backup.py:103` | Ajouter un `/health?deep` (ouverture SQLite, âge de `last_backup`). |

**Points vérifiés et conformes :**
- cookie `HttpOnly` + `SameSite=Strict`, et `Secure` en production (`COOKIE_SECURE`) ;
- scrypt avec comparaison en temps constant, limitation à 5 essais par 15 min ;
- jetons du calendrier et de la liste cadeaux de 144 à 192 bits, comparés avec `compare_digest` ; page cadeaux échappée par `html.escape` ;
- secrets lus via `*_FILE`, `no_log` dans Ansible ;
- conteneur `read_only`, `cap_drop: ALL`, `no-new-privileges`, UID 10001 ;
- **`/data` est bien inscriptible** : volume nommé, initialisé depuis l'image avec `chown app /data`. `/tmp` est un tmpfs (utilisé par `sqlite_bytes`) ;
- migrations transactionnelles avec sauvegarde ; un échec bloque le démarrage : `wait: true` fait échouer la tâche Semaphore et le proxy attend `service_healthy` ;
- le service worker ne met jamais `/api` en cache ; la déconnexion purge IndexedDB et les caches avant d'appeler l'API (`offline.js:217-226`).

## 3. Vérifications obligatoires avant le prochain déploiement Semaphore

1. CI verte sur la branche, avec Python 3.13, `docker build` et `/health` depuis un conteneur lancé en `read_only`.
2. Migration testée sur une **copie de la base de prod** (skill `migration`). Relever l'inventaire avant/après (`migrations.inventory`) et vérifier que le code 3.3 démarre encore sur la base migrée (retour arrière possible).
3. Avant le lancement, sur .162 : faire une copie manuelle hors volume, par exemple `docker run --rm -v mangacollec-addon_manga_data:/data -v /root:/out alpine cp /data/mangacollec-addon.db /out/pre-4.0.db`. Vérifier aussi que le dernier fichier de `BACKUP_HOST_DIR` date de moins de 24 h.
4. Étiqueter l'image courante : `docker tag mangacollec-addon:local mangacollec-addon:3.3`. Retour arrière : réétiqueter, `docker compose up -d --no-build app`, puis restaurer `pre-4.0.db` si le schéma a changé.
5. Vérifier que tout nouveau `app/static/*.js` figure dans `PRIVATE_ASSETS`/`PUBLIC_ASSETS`, et qu'aucun fichier supprimé n'est encore requis (copie Ansible sans suppression).
6. Nom du projet compose inchangé (`name: mangacollec-addon`) et volume `manga_data` inchangé : sinon un volume vide est créé et l'assistant réapparaît.
7. Relancer `pip_audit` ; en cas de nouvelle mineure FastAPI/Starlette, faire passer les tests à la version qui sera résolue au build.
8. Après déploiement : `check.yml` OK, version affichée = 4.0 · empreinte, connexion, synchro manuelle, puis une sauvegarde nocturne observée le lendemain.

## 4. Ce qu'il faut supprimer, fusionner ou déplacer

- Supprimer `.github/workflows/tests.yml` (trompeur dans le monorepo) ou le documenter comme miroir. Fusionner son job `image` dans `ci.yml`.
- Déplacer les sauvegardes pré-migration de `/data/backups` vers `BACKUP_DIR`.
- Supprimer `init_secrets.py` de l'image et de la copie Ansible : il n'est plus utilisé par le déploiement (assistant + `prepare.yml`). Ou bien le réutiliser pour `session_secret`.

## 5. Recommandations majeures pour la refonte

1. **Faire de la CI le seul chemin vers `main`** : build de l'image, tests en 3.13, e2e fumée. Aujourd'hui, la prod sert de premier environnement de build.
2. **Révoquer les sessions côté serveur** (`session_epoch`) avant d'ajouter d'autres données personnelles ou un mode hors ligne.
3. **Durcir les imports** : routes synchrones, plafond de décompression et de lignes, `request_body` dans Caddy, `mem_limit`. C'est la seule voie de déni de service constatée.
4. **Rendre le retour arrière concret** : images étiquetées, procédure écrite, sauvegarde pré-migration hors volume.
5. **Sortir les secrets de la base et des sauvegardes** (`session_secret` fourni par Ansible, webhook exclu de la copie) et valider de nouveau toute donnée restaurée.
