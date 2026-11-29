# Audit 4.0 — Utilisateur geek / auto-hébergeur

## 1. Ce qui a été réellement testé
- Profil `complexe` (40 séries, 716 tomes, 570 possédés, 1 collector, 1 coffret), port 8825, Chromium 1280 et 390 px.
- **HTTP authentifié** (httpx, cookie `mca_session` + `X-Requested-With: fetch`) : ~60 appels. Exports CSV, XLSX, JSON, SQLite ;
  réimport du CSV et du classeur exportés (en aperçu) ; CSV avec conflits, série inconnue, ligne invalide ; ISBN ; XLSX
  « maison » et fichier corrompu ; aller-retour sauvegarde → restauration → nouvel export (comparé table par table) ; .ics ;
  liste cadeaux (titre piégé `<script>`) ; Discord/SMTP sans configuration, webhook non Discord refusé, connecteurs ;
  gabarits de boutiques ; synchro sans source ; rejeu du cookie après déconnexion ; découverte d'API (`/docs`, `/openapi.json`, `/metrics`).
- **Navigateur** : Réglages repliés et tout dépliés, aperçu d'import CSV (conflits), confirmation de restauration,
  page cadeaux publique, mode hors ligne (`set_offline` puis rechargement), version affichée.
- Captures : `tests/e2e/screenshots/avant/utilisateur-geek/` (reglages-tout-ouvert-1280/390, import-csv-apercu, sauvegardes,
  connecteurs, restauration, gift-public, hors-ligne-collection, hors-ligne-reglages, login).
- Non testé : envoi réel Discord/SMTP, connecteurs réseau, `BACKUP_DIR` nocturne (planificateur désactivé en dev).

**Ce qui marche bien** : l'aller-retour JSON personnel est exact (32 tables, aucun écart) ; l'aperçu d'import est
honnête (conflits « non possédé » jamais appliqués sans case explicite) ; le CSV exporté et réimporté est neutre ;
l'injection de formules est neutralisée ; le .ics est propre (19 événements, jeton révocable, 404 sinon) ; la page
cadeaux échappe le HTML ; le hors-ligne ouvre la collection sur un instantané avec un bandeau daté ; le registre des
connecteurs (capacités, conditions d'usage, « jamais utilisé », inactif par défaut) est un bon modèle.

## 2. Problèmes
| Prio | Écran | Problème | Preuve | Proposition |
|---|---|---|---|---|
| P0 | Import CSV/XLSX | La colonne **Édition** est exportée mais **ignorée à l'import** : `Lame Sakura;Collector;12;oui` est rapproché de la **simple** t.12 (aperçu : `added: 1`). Sur une instance vide, collector et simple fusionnent en une seule série (regroupement par titre). Le « CSV réimportable » perd la structure dès qu'un tome n'a pas d'ISBN. | `app/library.py:378` (HEADERS sans `edition`), `:470` (`to_create` groupé par série) | Mapper `edition` (+ éditeur) dans la clé de rapprochement ; créer une édition par valeur distincte. |
| P1 | Export CSV | 697 lignes sur 716 ont `Date de sortie = 0001-01-01` (sentinelle interne `PAST`) | `export.csv`, `app/catalog.py:13` | Vider la cellule quand la date est la sentinelle (CSV, XLSX, API). |
| P1 | Export « Classeur Excel » | Le classeur n'est **pas réimportable** : feuille active « Éditions » sans colonne Tome → aperçu 0 rapproché, 40 « non reconnus ». | appel `POST /api/import/xlsx?preview=true` | Lire la feuille « Tomes possédés » si elle existe, ou l'annoncer comme « lecture seule ». |
| P1 | CSV | Le CSV n'aller-retourne que la **possession** : lecture, prix payé, état, emplacement, note sont exportés mais ignorés à l'import ; exemplaires/doublons et commandes absents. | `export_rows` / `import_rows` | Assumer deux formats : CSV « tableur » (lisible, documenté comme partiel) et JSON = la seule vraie sauvegarde. Le dire dans l'interface. |
| P1 | Sécurité / API | Sessions sans état : **cookie rejoué après déconnexion → 200** (valide 14 j) ; un changement de mot de passe ne révoque rien. Aucun jeton d'API : un script doit stocker le mot de passe et simuler le navigateur. | test de rejeu ; `app/auth.py` `read()` | Compteur de révocation (`session_epoch` en meta) ; jetons d'API nommés, hachés, révocables (cf. §4). |
| P1 | Sauvegarde .db | La base complète contient le webhook Discord, les jetons calendrier/cadeaux, le hash du compte et, en mode assistant, `session_secret` (signature des cookies) → qui détient le .db peut forger une session. Rien ne le signale. | `meta` du .db téléchargé | Avertir sur le bouton ; exclure `session_secret` de la copie (ou le régénérer à la restauration). |
| P1 | Journal de synchro | Invisible en mode autonome : il est dans la carte MangaCollec, `hidden` quand le connecteur est inactif. Une synchro sans source répond `ok, 0 pages lues`. | `app/static/app.js:1508`, `GET /api/status` | Page « Système » : journal unifié (synchro, enrichissement, sauvegarde nocturne, notifications, imports). « Ignoré : aucune source » au lieu de « ok ». |
| P1 | Sauvegarde nocturne | `last_backup` est écrit mais **jamais affiché** ; aucune alerte si `BACKUP_DIR` est absent ou en échec (seulement un log). | `app/backup.py:106` | Afficher « Dernière sauvegarde : … » et notifier un échec. |
| P2 | Restauration | Une seule `confirm()` native (« Remplacer… ? »), sans aperçu ni sauvegarde automatique de l'état courant ; restaurer écrase aussi réglages et connecteurs. | capture restauration-1280 | Aperçu (comptes par table, date, version) + instantané automatique avant de remplacer. |
| P2 | Réglages | Gabarit de boutique inconnu (`{nimporte}`) et clé inconnue (`{"foo":1}`) acceptés en 200 sans erreur ; `buy_url`/`{isbn10}` n'existent que dans l'API. | `PUT /api/settings` | Valider les jetons de gabarit ; `extra="forbid"` ; aperçu du lien généré avec un ISBN d'exemple. |
| P2 | API | Aucune documentation (`docs_url=None`, `openapi_url=None`), aucun `/api/version` ; `/api/data` pèse 1 Mo pour 716 tomes (≈ 6 Mo pour 4 500). | `app/main.py:65` | OpenAPI accessible **après connexion** ; endpoints paginés/filtrés pour les scripts. |
| P2 | Réglages | Mobile tout déplié = **9 457 px** ; 15 cartes ; « Prêts », « Données > Réafficher les suggestions écartées » et « Se déconnecter » mélangés à l'import ; « Adopter en local » est du jargon visible par tous ; « 41 édition suivies, 570 tome possédés ». | reglages-tout-ouvert-390, carte Import | Voir §3. |
| P2 | Hors ligne | Les Réglages s'affichent hors ligne avec des boutons d'export ou d'import qui échouent (« Serveur injoignable » en erreur JS) | hors-ligne-reglages-1280 | Désactiver les actions serveur hors ligne, avec une explication. |

## 3. Supprimer, fusionner, déplacer
- **Fusionner** « Import et export », « Sauvegardes » et « Données » en une seule page **Données** avec trois blocs : *Importer* (assistant avec aperçu),
  *Exporter* (CSV tableur, Excel, JSON), *Sauvegarder/Restaurer* (JSON + .db, dernière sauvegarde auto).
- **Déplacer** « Prêts » vers la collection/fiche, « Se déconnecter » vers le menu compte, « Réafficher les suggestions écartées » vers Découvrir.
- **Fusionner** « Alertes Discord », SMTP (aujourd'hui une simple pastille dans « Données ») et le webhook (dans « Compte ») en **Notifications** :
  canaux (Discord, e-mail, plus tard webhook générique) puis événements. Aujourd'hui, la config Discord est dans une carte et l'usage dans une autre.
- **Supprimer** de la vue standard : « Adopter en local », les cases « UA navigateur » et le type d'aperçu des boutiques, les gabarits `{query}`/`{mangacollec}`,
  la clé Brave. Les **déplacer** en mode avancé.
- **Supprimer** le doublon « Connecteur MangaCollec : synchronisation » : sa ligne doit vivre dans le registre des connecteurs (santé, dernier appel, journal).
- **Supprimer** l'export « Classeur Excel » de la liste des formats réimportables (ou le rendre réimportable, cf. P1).

## 4. Cinq recommandations majeures
1. **Mode avancé à la demande, pas une seconde application.** Un interrupteur unique (Paramètres > Avancé, mémorisé par compte) révèle une page
   **Système** : version et schéma (`/api/system/schema` existe déjà), journal unifié, santé des connecteurs, sauvegardes, jetons d'API, gabarits.
   Désactivé, l'utilisateur classique voit 5 rubriques courtes. Coût faible (affichage conditionnel), risque nul.
2. **Formats de données assumés.** JSON = sauvegarde intégrale et versionnée (déjà fiable). CSV = format tableur *complet* : édition, lecture, prix payé, état,
   emplacement ; import avec rapprochement par édition. Ajouter un **schéma documenté** (`docs/formats.md`) et un champ `app_version` dans le JSON.
   Valeur haute, coût moyen, risque faible (aperçu déjà en place).
3. **Jetons d'API personnels + OpenAPI après connexion.** Jetons nommés, portée lecture seule ou lecture-écriture, stockés hachés, révocables, date de dernière
   utilisation ; `Authorization: Bearer` exempté de `X-Requested-With`. Débloque Home Assistant, scripts cron, raccourcis iOS et `curl`
   sans stocker le mot de passe. Valeur haute, coût moyen ; risque **moyen** : portée minimale par défaut, journal d'usage, limitation de débit.
   Ajouter en même temps la révocation des sessions (P1).
4. **Webhooks sortants génériques plutôt que d'autres intégrations codées en dur.** Événements : `volume.released`, `volume.added`, `order.received`,
   `budget.exceeded`, `backup.failed`, `sync.failed`. Charge JSON signée HMAC, HTTPS seul, liste d'hôtes **refusant les IP privées sauf option explicite** (SSRF),
   journal des envois avec rejeu. Discord devient un gabarit de ce mécanisme ; ntfy, Gotify et Home Assistant sont couverts sans code dédié.
   Valeur haute, coût moyen, risque moyen (SSRF à maîtriser). Pas de moteur de règles : le filtrage par événement suffit et reste maintenable.
5. **Observabilité minimale pour l'auto-hébergeur** : `/health` enrichi (version, schéma, dernière synchro et sauvegarde, état de la file),
   `/metrics` Prometheus optionnel protégé par jeton, alerte si la sauvegarde nocturne échoue ou a plus de 48 h. Tableau de bord : réutiliser
   les widgets réordonnables de l'accueil demandés par la mission, plutôt qu'un éditeur de tableaux de bord (coût élevé, faible valeur ici).

**À ne pas faire** : plugins de code tiers (risque élevé, contraire au registre fermé des connecteurs), moteur de règles
« si… alors » (maintenance élevée), multi-utilisateur pour la liste cadeaux (la page publique en lecture seule suffit ;
ajouter seulement « je l'offre » anonyme si besoin).
