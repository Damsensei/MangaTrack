# Validation 4.0 : trois utilisateurs (simple, avancé, geek)

## 0. Conditions
- Build testé : `main` 23f2304, plus les fichiers front en cours de modification dans l'arbre de travail (servis depuis le disque). Le commit 3d7d00f (21:48) est arrivé pendant le test : il corrige le libellé de version et ne modifie aucun des défauts listés ci-dessous. Les trois défauts majeurs (§4) ont été vérifiés à nouveau à la fin, sur l'arbre courant.
- Serveur isolé sur le port 8871, profils `vide`, `petit`, `grand` (260 séries, 4 401 tomes) et `complexe`. Chromium headless (Playwright).
- Largeurs testées : 390 px, 1280, 1440 et 1920 px. À 390 px, mesures faites avec le CPU ralenti 4× et un réseau limité.
- Captures : `tests/e2e/screenshots/validation/utilisateurs/` (préfixes `s`/`p`/`n` simple, `a` avancé, `k` geek, `r` recontrôle).
- Je ne me suis pas fié aux rapports des développeurs : chaque point ci-dessous a été cliqué, mesuré ou relu dans le code.
- Non testé : la caméra (absente en headless), les connecteurs réseau, l'envoi Discord/SMTP, la sauvegarde nocturne.

## 1. Utilisateur simple (vide puis petit, 390 px)

| # | Tâche | 3.3 (ancien rapport) | 4.0 | Ressenti |
|---|---|---|---|---|
| 1 | Collection vide | 0 | 0 | Accueil « Bienvenue » en 4 étapes : clair (s01). Mais la Collection vide affiche déjà 9 tris, des filtres et « Sélectionner » (s02). |
| 2 | Ajouter « 1-5 », puis le t.6 | 6 clics + 10 champs ; t.6 : 3 clics + défilement | **3 clics + 2 champs** (titre pré-rempli) ; t.6 : 2 clics, « Marquer possédé » **en haut** du panneau | Net progrès (s07, s10, s11). |
| 3 | Ce que je possède / ce qui manque | 0-1, chiffres contradictoires | 0 (accueil : « 6 tomes possédés », « Manquants 6 · 43 € ») | OK, mais « Voir les manquants » ouvre une liste **vide** (P1 ci-dessous). |
| 4 | Quoi acheter, reste à dépenser | 1 clic, écran chargé | 0 (widgets de l'accueil) | Montant visible, mais budget de 60 € jamais saisi. |
| 5 | Marquer lus 1-3 | 3 clics | 3 clics (fiche → « Lecture » → t.3), toast « Lus : tomes 1 à 3. » | Très bien (s13, s14). |
| 6 | Prochaines sorties | 0 | 0 (accueil) ou 2 clics (Achats › Calendrier) | Bien. Le calendrier propose « Envoyer sur Discord » sans Discord configuré. |
| 7 | En librairie : ISBN et budget | 3 clics, onglet caché, ISBN introuvable | **Achats › Mode magasin** (bouton visible) ou recherche d'en-tête. L'ISBN 9794944899549 est trouvé partout (p03-p07). Le panier affiche « Budget restant après 52,80 € · ça rentre » et le prix payé est modifiable (p09, p10). | Excellent. |
| 8 | Changer le budget | 3 actions, introuvable dans les Réglages | 3 actions depuis **Paramètres › Budget, prix et boutiques** ; « Budget enregistré » | Réglé. Dans Achats › Budget, le champ est à 1 960 px de haut sur mobile. |
| 9 (nouveau) | Chercher une série que je n'ai pas, la suivre, l'ajouter à mes achats | — | 4 clics + 2 saisies : recherche « Frieren » → « Créer « Frieren » à la main (la série sera suivie, sans entrer dans la collection) » → « Créer la série » → « Ajouter à mes achats » → « 1-3 ». **Absente de la collection** (« 6 séries · 1 série suivie hors collection : voir Achats › Suivies »), présente dans Ma liste et dans Suivies (n01-n07). | Réussi, et l'interface explique bien où va la série. |

**Résolu par rapport à 3.3 :** recherche ISBN (P0) ; action principale du panneau tome en haut (P0) ; mode magasin accessible directement, avec prix payé modifiable ; formulaire de création réduit à l'essentiel (« Tomes parus » facultatif, titre pré-rempli, un seul bouton « Créer ») ; légende sans chiffres ; budget dans les Paramètres ; budget mis à jour par un achat en magasin (Payé 6,50 €).

**Reste ou nouveau :**

| Prio | Écran | Problème | Preuve | Proposition |
|---|---|---|---|---|
| P1 | Accueil → « Voir les manquants », Stats → « Manquants (parus) » | Le lien ouvre `#/collection?q=etat:manquant` en vue **Séries**. Résultat : « 0 série sur 40 · 0 tome possédé », alors que le widget annonce 6 (petit), 87 (complexe) ou 468 (grand) manquants. | r01, a17 ; `core/search.js` `seriesIndex.state` (« a completer incomplete ») | Forcer `unit=tomes` dans le lien, ou faire accepter `etat:manquant` à l'index des séries. |
| P1 | Accueil, budget | 60 € affichés comme un vrai budget (« 60,00 € à dépenser sur 60 € ») alors que l'utilisateur ne l'a jamais saisi. L'accueil vide disait pourtant « Facultatif : définir mon budget ». L'état « Non défini » existe dans le front mais n'est jamais atteint. | s07/p01 ; `app/db.py:115` `"monthly_budget": 60.0` | Valeur par défaut 0, ou un indicateur « budget saisi ». |
| P2 | Ajout / recherche | « Créer « Frieren » à la main » reste proposé alors que Frieren existe déjà ; `#/ajout?creer=1` crée un **doublon** sans avertir (deux « Frieren » dans Suivies). | n08 | Avertir « Déjà suivie : ouvrir la fiche » et désactiver la création. |
| P2 | Création sans tome | Si « Tomes parus » reste vide, la série a « 1 tome paru ». L'aide (« le plus grand tome possédé ») n'a pas de sens quand on ne possède rien. | n08 | Aide adaptée, ou 0 tome affiché comme « inconnu ». |
| P2 | Filtres Collection | Une case libellée **« null »** apparaît dans « Prêts et favoris ». | p14, r02 | Libellé manquant. |
| P2 | Ajout | « Chercher sur AniList » est affiché alors qu'aucun connecteur n'est actif ; il répond « Activez AniList… ». | s06 | Masquer quand AniList est inactif (la recherche d'en-tête le fait déjà). |
| P2 | Achats (390) | Les onglets défilent : « Suivies » se termine à 574 px pour un écran de 390. Sans indice, on ne trouve pas où sont les séries suivies. | p02 | Indice de défilement, ou un menu. |
| P2 | Jargon | « Engagé », « Rattrapage · prix estimé (moyenne), à vérifier » répété à chaque ligne, « Plan d'achat », « Envoyer sur Discord », « 3 tome(s) ajouté(s) », « Presque complète (2 manquant(s)) », « environ 14 **moiss** de lecture ». Sur une ligne de liste, trois prix : 8,50 € estimé, « Prix prévu 7,20 € » et « Prix estimé 8,50 € ». | p01, a22 | Pluriels corrects ; un seul prix par ligne ; « estimé » indiqué une seule fois. |
| P2 | Accueil | Le badge « Quoi acheter » vaut 5 alors que le texte dit « 6 tomes dans le plan » (profil vide). L'accueil fait 3 585 px de haut à 390 px (11 widgets). | s07 | Badge égal au total ; widgets repliés par défaut. |

**Verdict (simple) :** oui, je l'utiliserais au quotidien. Les tâches de base sont plus courtes que dans 3.3, et la librairie (ISBN, panier, budget) fonctionne. Il faut d'abord corriger le lien « Voir les manquants » vide et le faux budget de 60 €.

## 2. Utilisateur avancé (grand à 1440/1920 et 390, complexe)

**Mesures (grand, 4 401 tomes) :**

| Mesure | 3.3 | 4.0 |
|---|---|---|
| Connexion → accueil chiffré (1440) | 0,95–1,37 s | **0,35 s** (F5 : 0,15 s) |
| Connexion → accueil (390, CPU 4×, réseau limité) | 1,84 s | 2,08 s |
| Ouverture d'une fiche série / d'un panneau tome | 1,47–1,65 s | **0,09 s / 0,03 s** |
| Recherche à 390 avec CPU 4× | 507 ms | **100–370 ms** |
| Changement de vue | 69–156 ms | 80–180 ms |
| Après « Marquer lu » | `reload()` bloquant d'environ 1,3 s | Mise à jour immédiate (optimiste), puis **GET /api/data de 6,47 Mo** en arrière-plan |
| Défilement du tableau | 13 clics « Afficher plus », jusqu'à 1,2 s et 50 000 nœuds | Chargement continu : 900 lignes ≈ 11 800 nœuds, fluide |

**Résolu :**
- Filtres **sauvegardés**, côté serveur (`/api/lists` kind=filtre), retrouvés après F5 (a03, a04).
- Maj+clic sélectionne une plage (10 tomes).
- « Tout (3 063) » → « Lu » : confirmation « 2 437 tomes possédés non lus », puis « 2 437 tomes marqués lus ». Ajout de 3 063 éléments à la liste : 1 POST 201, sans la limite de 500.
- Vue **Tableau** (séries et tomes, colonnes triables).
- Retour de fiche : position de défilement restaurée (6 588 px), routes `#/serie/:id/tome/:vid`.
- Onglets **Prêts** et **Doublons** (exemplaire à vendre, séries en plusieurs éditions).
- Coffrets dans les outils d'édition.
- Budget mensuel et annuel (900 €, payé 1 056,66 €, reste −156,66 €). « Payé (registre) » inclut les achats faits hors de la liste : l'ancien P0 est corrigé.
- Commandes, précommandes et réception : séparées. « Reçu » demande le prix et la date, et le tome devient possédé (9,70 € avec le port).
- Statistiques en 10 onglets, avec période, éditeur et genre dans l'URL (a15, a16). Mise en page large (1 680 px).

**Reste ou nouveau :**

| Prio | Écran | Problème | Preuve | Proposition |
|---|---|---|---|---|
| P1 | Sélection groupée | La barre d'actions (« N sélectionnés · Tout · Lu · Liste d'achats ») est en `position: static`, **après** la liste à chargement continu. À 1440, elle est à 3 761 px pour un écran de 900, puis à 4 090 px après défilement (la liste s'allonge). À 390, elle est à 10 189 px. En pratique, elle est inaccessible sans tout charger. | a14, r03 ; `collection-library.js:794`, `css/pages/collection.css:15` | Barre collante en bas (`position: sticky`), comme `achats.css:66`. |
| P1 | Recherche avancée | Une seule implémentation, mais une sémantique différente selon la vue. `etat:manquant` : 0 série / 87 tomes. `lu:lue` : 4 séries / 0 tome. `coffret:oui` : **0 partout**, alors qu'un coffret existe (champ annoncé dans l'aide ; `v.box` est absent de `/api/data`). `suivi:oui` : 0 partout (valeurs « suivie »). `lecture:en_cours` : 0 (le `_` n'est pas normalisé). `etat:commande` compte aussi les précommandes (5 au lieu de 4). `foo:bar` donne 0 résultat **sans message d'erreur**. | g3, c5 ; `core/search.js` `volumeIndex`/`seriesIndex` | Valeurs normalisées et communes à toutes les vues ; `coffret` alimenté ; puce « champ inconnu ». |
| P2 | Données | `/api/data` pèse toujours 6,47 Mo (plus 515 Ko pour `/api/reading`) et est rechargé après chaque écriture. Une sélection de 2 437 tomes envoie 237 POST `read-until` (7 s). | g1, g2, g8 | Delta ou ETag ; un point d'API groupé. |
| P2 | Stats › Finances filtrées | Avec « Éditeur = Kumo », « Prévu (12 mois) 2 101 € » n'est pas filtré (même valeur que sans filtre). | a16 | Appliquer le filtre ou indiquer « hors filtres ». |
| P2 | Lecture « lu:non » (Tomes) | Renvoie aussi les tomes manquants et non parus (3 063 tomes dont 2 437 possédés). | g5 | `lu:non` limité aux tomes possédés. |
| P2 | Échap sur un panneau tome | L'URL passe à `#/serie/:id`, puis Retour saute directement à la collection. Cohérent, mais l'historique est surprenant. | g9 | — |

**Verdict (avancé) :** oui, sous réserve. L'application est rapide, avec des filtres enregistrés, un budget juste, des commandes et un tableau. Mais les actions groupées sont inutilisables tant que leur barre est hors de l'écran, et la syntaxe de recherche reste piégeuse (`coffret`, `suivi`, `etat` en vue Séries).

## 3. Utilisateur geek (complexe)

**Résolu :**
- CSV : la colonne **Édition est prise en compte à l'import**. `Lame Sakura;Collector;3;oui` rend possédé le t.3 **Collector**, pas l'édition simple (k3). La date sentinelle `0001-01-01` a disparu (0 occurrence).
- Classeur Excel réimportable : l'aperçu lit « Tomes possédés » (« 0 tome deviendra possédé · 533 déjà possédés »).
- Sauvegarde JSON sans secret (0 occurrence de token, webhook, hash ou session).
- Base .db téléchargée **expurgée** : `meta` = `schema_version` seul, `account` vide.
- Restauration précédée d'un **instantané** `backups/pre-restore-*.db` (vérifié sur disque).
- Cookie rejoué après déconnexion : **401**.
- Page Paramètres › Avancé (interrupteur) : version, schéma v8, journal, santé des connecteurs, report ⇄ (MangaCollec, Nautiljon, Manga-news), clé Brave, maintenance.
- Notifications regroupées (Discord + e-mail) ; connecteurs inactifs par défaut, avec leurs conditions d'usage.

**Reste ou nouveau :**

| Prio | Écran | Problème | Preuve | Proposition |
|---|---|---|---|---|
| P1 | Hors ligne | Seuls les modules **déjà visités en ligne** sont en cache. Hors ligne, la Collection s'ouvre bien (bandeau daté), mais Paramètres affiche « Failed to fetch dynamically imported module …/parametres.js » et la fiche série n'affiche aucun tome. Au tout premier lancement (page non contrôlée), le rechargement hors ligne échoue avec `ERR_FAILED`. Au retour en ligne, l'erreur reste affichée (pas de nouvelle tentative). | k11, k12 ; `app/static/sw.js` (pas de précache des pages `v4/pages/*.js`) | Précacher la liste des modules à l'installation ; nouvelle tentative au retour du réseau. |
| P1 | Import CSV | Seule la possession revient. **Lu, Prix payé, Emplacement et Note sont ignorés**, sans aucun signal : l'aperçu annonce seulement « 1 tome deviendra possédé ». Vérifié : t.2 édité « lu=oui, payé 6,5, Carton 9, note 8 » → inchangé. | k3, k4 | Importer ces colonnes, ou les annoncer comme ignorées dans l'aperçu (« 4 colonnes non importées »). |
| P2 | Base .db | Le texte dit « contient aussi les secrets (webhook Discord, clés) », alors que le fichier en est expurgé. | k06 | Aligner le texte sur ce que contient le fichier. |
| P2 | Restauration | La confirmation ne montre ni la date ni les comptes de la sauvegarde, et ne mentionne pas l'instantané automatique (pourtant réel). | k07 | Aperçu (date, version, nombre de tomes) et « un instantané sera créé ». |
| P2 | API | Pas d'OpenAPI après connexion, pas de jeton d'API, pas de `/api/version` (404) ; seul `/api/system/schema` répond. | k8 | Inchangé depuis 3.3 : à planifier. |
| P2 | Sauvegarde nocturne | `last_backup` est écrit (`backup.py:151`) mais n'est affiché nulle part, Système compris. | grep | Ligne « Dernière sauvegarde » dans Système. |
| P2 | Version | Système affichait « 3.3 · e931daa4b1 ». Corrigé pendant le test (3d7d00f, `APP_VERSION = "4.0"`). | k10 | — |

**Verdict (geek) :** oui pour l'auto-hébergement : les sauvegardes sont saines (instantané, expurgation, révocation des sessions). Non pour le « CSV éditable » promis tant que lecture et prix sont ignorés en silence. Le hors-ligne reste partiel.

## 4. Corrections indispensables avant livraison (par priorité)
1. **P1, barre d'actions groupées collante** (`collection-library.js:794` / `collection.css:15`). Sans elle, la sélection multiple ne sert à rien sur une grande collection.
2. **P1, liens « Voir les manquants » / « Manquants (parus) »**. Ils ouvrent une liste vide : forcer la vue Tomes ou rendre `etat:` valable en vue Séries.
3. **P1, budget fictif de 60 €** (`db.py:115`). Aucun budget tant que l'utilisateur ne l'a pas saisi.
4. **P1, recherche** : `coffret:`, `suivi:`, `lecture:en_cours`, `etat:commande`, et un avertissement sur les champs inconnus.
5. **P1, import CSV** : importer lu, prix payé, emplacement et note, ou le dire dans l'aperçu.
6. **P1, hors ligne** : précacher les modules de page et réessayer au retour du réseau.
7. P2 rapides : libellé « null » dans les Filtres, « moiss », pluriels « (s) », doublon de série à la création, bouton AniList inactif, texte de la base .db.
