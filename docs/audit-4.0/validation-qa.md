# Validation QA / DevOps indépendante — MangaTrack 4.0

- Date : 29/11/2026. Branche `main`, HEAD local `23f2304` (2 commits devant `origin/main` = `0354b04`). Arbre propre.
- Périmètre : tests réellement exécutés sur ce poste (Windows, venv Python **3.14.3**, Chromium Playwright 1.65), données fictives,
  dossiers temporaires, ports locaux 8831-8864. Aucun accès à la production (192.168.1.162), aucun déploiement, aucun commit.
- Docker, `gh` et `ansible-playbook` absents : chaîne de déploiement vérifiée par analyse statique uniquement.
- Scripts QA (hors dépôt) : `scratchpad/qa/scripts/{qa_browser.py, migration_check.py, seed33.py, client.py}`.
  Captures : `tests/e2e/screenshots/validation/` (281 fichiers, ignorés par Git).

## 1. Tests automatisés (deux passes)

| Commande | Passe 1 | Passe 2 |
|---|---|---|
| `.venv/Scripts/python -m unittest discover -s tests -t .` | `Ran 167 tests in 27.684s — OK (skipped=26)` | `OK (skipped=26)`, 28,2 s |
| `E2E=1 .venv/Scripts/python -m unittest discover -s tests/e2e -t . -v` | `Ran 26 tests in 101.002s — OK` | `Ran 26 tests in 100.960s — OK` |

Les 26 E2E couvrent `test_e2e` (17), `test_v4_recherche` (4) et `test_v4_serie` (5). Les modules `test_v4_collection`,
`test_v4_accueil_stats` et `test_v4_achats` **n'existent pas**. Aucune instabilité n'apparaît sur les deux passes.
`pip_audit -r requirements.txt` : `No known vulnerabilities found`. Analyse syntaxique des 44 fichiers Python avec la grammaire 3.13 : OK.
Ruff (configuration globale) : 0 erreur F/E9 bloquante, 221 remarques de style (UP045, RUF100…), sans incidence.

## 2. Critères de sortie (REFONTE-PLAN §6), mesurés dans Chromium

Les profils viennent de `tools/devdata.py` : vide (0 tome), petit (6 séries), complexe (40 séries, 358 tuiles contrôlées) et grand
(260 séries, **4 401 tomes**). Le profil finance part de la base vide et suit un scénario contrôlé. Aucun connecteur n'est actif.

| Critère | Résultat | Preuve chiffrée |
|---|---|---|
| Possession ≠ lecture (mode Lecture, couleurs calculées) | **OK** | Fiches série en modes Lecture et Collection. Tomes possédés non lus colorés en vert (teinte 75-170°, fond ou bordure) : petit 0/36, complexe 0/220, grand 0/256. Aucun n'a la couleur de référence « lu ». |
| Fiche en page + Retour (filtres, recherche, défilement ≤ 50 px) | **OK** | Grand et complexe, à 1440 et 390 px. Filtre « Incomplètes » + recherche « de », défilement à 1 800 px, puis fiche `#/serie/…`. Retour navigateur et lien Retour : écart **0 px** dans les 8 cas. `q=de` est conservé, l'état `filters.own=["incomplete"]` est identique et le nombre de cartes ne change pas (61→61). Profil petit : non mesurable, car moins d'un écran de cartes. |
| « Je l'ai ? » ≤ 2 actions, mobile 390 px (ISBN) | **OK** | Profils petit, complexe et grand. Recherche globale visible sur l'Accueil : 1 toucher sur le champ, puis la saisie ou le collage de l'ISBN. Résultat en 0,7 s. Possédé : « Dans ma collection · tome 1 · Possédé · à lire ». Manquant : « Suivies ou connues, non possédées · Manquant ». |
| Cohérence financière croisée | **OK sous réserve D1** | Scénario : commande 7 € + port 2 € reçue, achat 8 € remboursé 3 €, précommande 7,50 € reçue, 2ᵉ précommande non reçue, achat direct 6 €, prix d'exemplaire 6,90 €, coffret payé 20 €, re-réception idempotente. Attendu **54,40 €**. Avec un prix d'exemplaire daté, on obtient 54,40 € partout : Accueil, Achats › Liste, Budget (mois, annuel, registre de 8 lignes), Stats › Vue d'ensemble, Stats › Finances, `/api/ledger`, `/api/budget/overview` et `/api/series/{id}/sheet.spending`. Panneaux tome : t1 6,90, t3 9,00 (port compris), t4 5,00, t5 6,00, t11 7,50. Aucune double comptabilisation. Sans date d'achat : **47,50 €** dans Accueil/Achats/Budget et **54,40 €** dans Stats (voir D1). |
| Performance, profil grand (4 401 tomes) | **OK, marge faible** | Bibliothèque par navigation interne : 107/40/66/58/55 ms. Rechargement complet de `#/collection`, `/api/data` compris (272 ms) : 921/909/971 ms (< 1 s). Frappe dans la recherche de la collection, du clavier au DOM : séries 120/111/110/109 ms, tomes 104/118/103/115 ms (< 150). Recherche globale : 93/92/**185**/91 ms (D7). |
| 0 erreur JS / réseau / débordement à 390, 768, 1440, 1920 | **OK** | 4 profils × 4 largeurs × 31-33 routes, dont la fiche, le panneau tome et les Paramètres en mode avancé. 0 erreur console ou page, 0 réponse ≥ 400, 0 requête externe, 0 débordement du document ou d'un élément non rogné, 0 texte « null/undefined/NaN ». Seul bruit : `net::ERR_ABORTED /api/login`, la page de connexion naviguant avant la lecture du corps de réponse (bénin, `login.js`). |
| Connecteurs tous coupés | **OK** | `/api/connectors` : aucun actif. Collection, achats (liste, commande, réception, achat direct, coffret) et budget fonctionnent. Aucune requête externe sur tous les tours. |
| Tests unitaires + E2E verts ; image Docker construite par la CI | **Partiel** | Tests verts (§1). Image **non construite** : Docker est absent du poste et l'état de la CI sur `23f2304` est inconnu (`gh` absent). |

## 3. Migration réelle 3.3 → 4.0 et retour arrière

Le code `69e3b9a` (MangaTrack 3.3, schéma v5) a été extrait par `git worktree add --detach` dans le scratchpad, puis retiré
(`git worktree remove`, `prune` : seul `main` reste). La base a été peuplée **par l'API 3.3** : 3 séries locales, achats via la
liste (commande + port + réception, remboursement, achat par passage à « acheté », article libre de 25 €), prix modifié après
réception, commande en cours, commande d'un tome à paraître, 2 prix saisis, 1 exemplaire supplémentaire payé, lectures, prêt,
coffret possédé.

| Contrôle | Résultat |
|---|---|
| Inventaire v5 → v8 | 41 tables identiques en nombre de lignes : volumes 28, todos 6, volume_notes 5, copies 1, local_possessions 11, reads 3, loans 1, boxes 1, local_box_possessions 1, etc. Nouvelles tables : `ledger` 9, `lists` 0, `list_items` 0. `integrity_check` = ok avant et après. |
| Sauvegarde pré-migration | `backups/pre-migration-v5-20261129-171709.db`, **unique après 2 démarrages** (pas de rejeu). Schéma 5, inventaire identique à la source. |
| Registre repris sans double comptage | Attendu (calcul indépendant) **65,10 €**. `/api/ledger` : payé 65,10 € (achats 66,10 + port 2,00 − remboursements 3,00, 9 lignes). Le prix d'exemplaire modifié à 7,50 € après réception n'est **pas** compté en plus. Total identique après redémarrage. |
| Absence de perte | Tomes possédés 11 → 11 (même liste), 6 achats conservés. La commande d'un tome à paraître devient `precommande` (v7, attendu). |
| Évolution visible du budget de novembre | 3.3 : payé 46,00 €, engagé 14,00 €. 4.0 : payé **51,00 €** (l'exemplaire supplémentaire de 5 € entre désormais au registre), engagé **6,50 €** (la précommande est imputée à son mois de sortie, 2027-02). Changement voulu, **à annoncer à l'utilisateur**. |
| Retour arrière par la sauvegarde | Sauvegarde copiée comme base, puis ouverte par le code 3.3 : démarrage OK, mêmes 11 tomes, achats identiques, `/api/budget/overview` **strictement égal** à l'avant-migration. |
| Code 3.3 sur la base migrée v8 | Démarrage OK, possession identique, payé 46,00 €. Le statut `precommande`, inconnu en 3.3, sort de l'engagé. Voir D8 : retour arrière par restauration de la sauvegarde uniquement. |

Limite : données fictives. La copie réelle de la base de production n'a pas été testée (interdit ici) ; c'est la précaution n° 2.

## 4. Chaîne de déploiement (analyse statique)

- **Dockerfile** : `python:3.13-slim`, `COPY app ./app` (récursif, inclut `app/static/v4/**`), utilisateur 10001, `/health`.
  `.dockerignore` exclut `*.md` (dont `app/static/v4/README.md`, sans effet), `tests`, `docs` et `data`.
- **compose.yml** : `name: mangacollec-addon` et volume `manga_data:/data` **inchangés**. `read_only`, `cap_drop: ALL`,
  `no-new-privileges` et le montage `/backups` sont présents. YAML valide.
- **Ansible** (`ANSIBLE/playbooks/docker/projects/mangacollec-addon/`) : `vars.yml` copie `src: …/app/` vers `dest: …/app/`.
  Avec la barre finale, `ansible.builtin.copy` copie récursivement tout le contenu, donc `app/static/v4/**` et les nouveaux
  `app/*.py` (`api_v4.py`, `ledger.py`, `migrations.py`, `sheet.py`, `stats.py`…). Le template Compose utilise
  `build: always` si un fichier source a changé, `state: present`, `remove_orphans: false` et `wait: true`, ce qui conserve les
  volumes. La copie **ne supprime pas** les fichiers retirés : aucun n'est requis par le code actuel (45 fichiers v4 suivis =
  45 sur disque). Les nouveaux fichiers v4 respectent `V4_PUBLIC`/`V4_PRIVATE` (`app/main.py:32-33`), sans liste à tenir à
  jour. YAML valide pour les 4 playbooks.
- **CI** (`.github/workflows/ci.yml`, déclenchée sur tout push) : le job `mangacollec-addon` exécute Python 3.13 et les tests,
  `docker build`, puis `docker run --read-only` avec `/health`. Conforme, mais **résultat inconnu** pour `23f2304`. Le job
  `ansible` ne contrôle pas la syntaxe de `playbooks/docker/projects/**`.
- **Git** : `git ls-files` ne contient ni `.db`, ni capture, ni `.venv`, ni sauvegarde, ni secret sous le projet.
  `git check-ignore` confirme les règles pour `data/`, `*.db-wal`, `backups/`, `.venv/`, `secrets/` et `tests/e2e/screenshots/`.
  `git diff origin/main..HEAD` (35 fichiers, tous sous le projet, +3347/−352) : **aucun secret**, la recherche par motifs ne
  ramène que des commentaires ou de la documentation (« webhook Discord »).
- **Hors diff, préexistant** : voir D4, `DOCKER/projects/mangacollec-addon.zip`.

## 5. Défauts

| # | Gravité | Constat et reproduction | Fichier probable |
|---|---|---|---|
| D1 | P2 | Un prix payé saisi **sans date d'achat** (`PUT /api/volumes/{id}/personal {paid_price}`) entre au registre sans date de débit. Il compte dans Stats (« Payé (total) » 54,40 €), mais ni dans le mois, l'année ou le registre du Budget, ni dans l'Accueil (47,50 €). Les « payé » divergent donc entre écrans. Les prix saisis en 3.3 sans date seront concernés après migration. | `app/ledger.py` (`sync_volume_note`, `booked_on`), `app/purchases.py` (overview), UI du panneau tome |
| D2 | P3 | « Engagé » prend deux sens : Accueil **7,50 €** (toutes commandes et précommandes), Achats › Liste et Budget **0,00 €** (imputé au mois), pour une précommande d'avril 2027. | `app/static/v4/pages/accueil-widgets.js:128` / `achats.js:95` |
| D3 | P2 | `APP_VERSION = "3.3"` et aucune entrée 4.0 dans le CHANGELOG. Le contrôle post-déploiement « version affichée = 4.0 » (devops §3.8) est impossible. | `app/main.py:53`, `CHANGELOG.md` |
| D4 | P2 (préexistant) | `DOCKER/projects/mangacollec-addon.zip` (14 Mo, 3 457 entrées dont 3 368 de `.venv`) est suivi depuis `7d3f3e0`, déjà sur `origin/main`. `TOOLS/secrets/audit.py` : **exit 1**, 21 constats, tous dans ce zip et tous des faux positifs de bibliothèques. Le job CI « Audit des secrets » est donc probablement rouge. | dépôt (retirer le zip après accord) |
| D5 | P3 | La sauvegarde pré-migration est écrite dans `DATA_DIR/backups`, sur le même volume que la base, et non dans `BACKUP_DIR`. Recommandation devops §4 non appliquée. | `app/migrations.py:223` |
| D6 | P3 | La fiche série n'affiche aucun total « payé » de la série. `sheet.spending` existe dans l'API, mais seul le panneau tome montre un montant. Un tome acquis par coffret payé n'a pas de « Payé ». | `app/static/v4/pages/serie.js` |
| D7 | P3 | Recherche globale du profil grand : 1 frappe sur 4 à 185 ms, au-dessus de la cible de 150 ms (médiane 92 ms). | `app/static/v4/main.js` |
| D8 | Info | Si l'on relance le code 3.3 sur la base v8 sans restaurer la sauvegarde, ses écritures n'alimentent pas `ledger`. Au retour en 4.0, `migrations.apply` ne rejoue rien (version ≥ 8), et le registre divergerait (lecture du code, non exécuté). | procédure |
| D9 | Info | Tests locaux exécutés en Python 3.14, CI et image en 3.13. Grammaire 3.13 vérifiée, mais pas d'exécution 3.13 hors CI. | — |
| D10 | Doc | `app/static/v4/README.md` ne liste pas `serie-tome.js` ni `serie-editions.js`. Le handover annonce aussi des modules E2E v4 inexistants (`test_v4_collection`…). | docs |

## 6. Verdict

- **Push sur `main` : GO.** Les tests unitaires et E2E sont verts deux fois, tous les critères mesurables du §6 sont atteints,
  la migration sur une base 3.3 est sans perte ni double comptage, le retour arrière est démontré et le diff ne contient aucun
  secret. Aucun défaut P0 ou P1. D1 à D3 peuvent suivre dans un lot correctif.
- **Tâche Semaphore : NO GO en l'état**, à lever dès que les conditions suivantes sont remplies :
  1. CI du push vérifiée : job `mangacollec-addon` vert (tests 3.13, `docker build`, `/health` en lecture seule). Aucune image n'a été construite ici.
  2. D3 corrigé (version 4.0 affichée), pour prouver que la bonne image tourne.
  3. Procédure de précaution ci-dessous appliquée sur .162 par l'utilisateur.

## 7. Précautions à transmettre à l'utilisateur

1. Avant Semaphore, sur .162 : faire une copie hors volume,
   `docker run --rm -v mangacollec-addon_manga_data:/data -v /root:/out alpine cp /data/mangacollec-addon.db /out/pre-4.0.db`.
   Vérifier que la dernière sauvegarde de `BACKUP_HOST_DIR` date de moins de 24 h, puis taguer l'image courante :
   `docker tag mangacollec-addon:local mangacollec-addon:3.3`.
2. Si possible, rejouer la migration sur une **copie** de la base réelle, sur un poste isolé avec la v4, et comparer
   l'inventaire avant et après ainsi que `/api/ledger`.
3. Après déploiement : `check.yml` OK, version affichée, connexion, synchronisation manuelle, puis comparer le « payé » du mois
   à l'attendu. Le payé de novembre peut **augmenter**, car les exemplaires supplémentaires entrent au registre. L'engagé peut
   **baisser**, car les précommandes sont imputées à leur mois de sortie. Les prix saisis sans date n'apparaissent que dans Stats (D1).
4. Retour arrière : réétiqueter `3.3`, lancer `docker compose up -d --no-build app` et **restaurer `pre-4.0.db`**. Ne pas
   laisser tourner la 3.3 sur la base migrée (D8). La sauvegarde automatique `pre-migration-v5-*.db` est dans le volume (D5) ;
   la copie hors volume reste indispensable.
5. Recharger une fois les navigateurs et la PWA après le déploiement. Le service worker « réseau d'abord » sert la v4 dès qu'il est en ligne.
