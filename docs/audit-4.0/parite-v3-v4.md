# Parité fonctionnelle v3 → v4 (QA)

Date : 29/11/2026. Base : `main` à `0354b04` **plus la copie de travail** (modifications non commitées d'un autre agent, voir §0).
Serveur : `tools/devserver.py --profile complexe --port 8851` (40 séries locales, 642 tomes, connecteurs tous inactifs).
Navigateur : Playwright/Chromium, 1440×900 et 390×844.

## 0. Méthode, preuves et limites

- **Inventaire v3** : lecture de `app.js`, `features.js`, `library.js`, `v3.js`, `series.js`, `reading.js`, `stats.js`, `store.js`, `discover.js`, `settings.js` et `offline.js` (ordre de chargement de l'ancien `index.html` : les fichiers suivants surchargent `VIEWS`/`openVolume`/`openEdition`). Les appels API des deux fronts ont été comparés par recherche dans le code.
- **Vérification v4** : scripts Playwright conservés hors dépôt, dans le dossier scratchpad de la session.
  - **E** (`explore.py`) : 31 routes à 1440 et 390 px. Résultat : **0 erreur JS ou HTTP et 0 débordement horizontal** sur les 62 rendus.
  - **T1/T4** (`t_func1.py`, `t_serie2.py`, `t_infos.py`) : fiche série, panneau tome, mode Lecture, onglet Infos.
  - **T2** (`t_func2.py`) : parcours d'achats (article libre → commande → réception → remboursement), budget, plan, calendrier.
  - **T3** (`t_func3.py`) : mode magasin, ajout, Idées, Paramètres, collection et pile de lecture.
  - **S** (`t_search.py`) : syntaxe de recherche et recherche globale.
  - **G** : vérification par lecture du code, sans exécution.

  Les captures sont dans `tests/e2e/screenshots/parite/` (ignoré par Git). Leur nom est `<desktop|mobile>-<route>.png`.
- **Connecteurs** : tous désactivés pendant les tests, sans aucun appel réseau externe. Le comportement avec un connecteur actif a été vérifié uniquement par lecture du code (G).
- **Travaux concurrents** : pendant l'audit (16 h 41-16 h 45), un autre agent a modifié `serie.js` et ajouté `serie-infos.js`, `serie-actions.js`, `decouverte.js` et `achats-suivies.js` (non suivis par Git). Mes premiers tests de la fiche série (T1) portaient sur la version commitée. À ce moment-là, la fiche ne contenait ni onglet Infos, ni descriptif, ni note. La vérification refaite ensuite (T4) montre l'onglet « Infos et résumé ». Les lignes concernées portent la mention « **copie de travail** ». Elles restent P0 tant que ce travail n'est ni commité ni couvert par un E2E.
- **Non vérifié** : le mode hors ligne réel (serveur coupé) et la caméra (BarcodeDetector est absent de Chromium headless, le message de repli s'affiche). Les connecteurs actifs n'ont pas été testés.

Statuts : **OK** (existe et fonctionne), **partiel**, **absent**, **cassé**. Gravité : **P0** bloque la livraison, **P1** régression à corriger avant livraison, **P2** confort ou plus tard. « — » : rien à corriger.

## 1. Tableau de parité

### A. Coquille, navigation, recherche

| # | Fonction v3 | Où en v4 | Statut | Preuve | Grav. | Correctif suggéré (fichier) |
|---|---|---|---|---|---|---|
| 1 | Onglets Accueil/Collection/Achats/Découvrir + Réglages | Rail/barre Accueil · Collection · ＋ · Achats · Stats, ⚙ Paramètres | OK | E, `desktop-accueil.png` | — | — |
| 2 | Recherche avancée (`editeur:`, `auteur:`, `genre:`, `statut:`, `isbn:`, `prix<`, `note>`, `lu:`, `pret:`, négation `-`) | Barre de la collection (`core/search.js`) | OK | S : `lu:non` 36, `editeur:Kumo` 10, `pret:oui` 3, `isbn:` 1, `note>5` 11, `auteur:Ueda` 9, `-genre:Seinen` 24, `statut:terminée` 14 | — | — |
| 3 | Aide de la syntaxe (bouton ?) | Bouton « Aide de la recherche » | partiel | S : bouton présent ; contenu du panneau non capturé | P2 | vérifier dans E2E (`collection-library.js`) |
| 4 | Filtres à facettes avec compteurs, puces actives, « Tout effacer » | Collection › Filtres | OK | E, `desktop-collection.png` | — | — |
| 5 | Bouton ＋ (scanner, série, magasin, import) | Menu ＋ | OK | G `main.js` | — | — |
| 6 | Recherche globale (séries, tomes, ISBN) | En-tête, + catalogue local | OK (mieux) | S : ISBN trouvé → tome ; « Lame » → 4 séries | — | — |
| 7 | Puce ⇄ « À reporter » : liste, liens outils, « Tout fait » (`/api/outbox`, `/api/outbox/{id}/done`) | Avancé n'affiche que la configuration des outils | **absent** | G : aucun appel à `outbox/{id}/done` ; liste jamais affichée | P1 | `parametres.js` (Avancé : liste + « fait ») + compteur dans `main.js`/`index.html` |
| 8 | Puce de synchronisation en direct + toast de fin | Avancé › Système (état statique) | partiel | G | P2 | `main.js` |
| 9 | Bouton thème en en-tête | Paramètres › Apparence (décision du plan) | OK | E | — | — |
| 10 | Installer l'app (bouton + aide iOS) | Paramètres › Compte | OK | E | — | — |
| 11 | Hors ligne : instantané, file d'attente, conflits, purge à la déconnexion | `core/offline.js` | non vérifié | G (file `read`, `read-until`, …) | P2 | E2E hors ligne à porter |
| 12 | Collection vide → appels à l'action | Accueil « Bienvenue » | OK | G `accueil.js` | — | — |
| 13 | Export Excel/e-mail **par tableau** (`POST /api/export`, `/api/mail` avec `sheet`) | Seulement CSV/classeur global dans Paramètres | partiel | G : `/api/export` jamais appelé | P2 | `collection-library.js` (vue Tableau), `stats-table.js` |

### B. Accueil

| # | Fonction v3 | Où en v4 | Statut | Preuve | Grav. | Correctif |
|---|---|---|---|---|---|---|
| 14 | « Bonjour », compteurs, date de synchro | Titre « Accueil » | partiel | E | P2 | `accueil.js` |
| 15 | Tuile valeur neuf/occasion | Stats › Collection | OK (déplacé) | E | — | — |
| 16 | Tuile séries complètes | Stats | OK | E | — | — |
| 17 | Tuile « À compléter » (tomes, coût) | Widget Manquants | OK | E | — | — |
| 18 | Tuile budget (calcul serveur) | Widget « Reste à dépenser » | OK | E : −82,80 € identique dans Achats | — | — |
| 19 | Bientôt en rayon | Widget Prochaines sorties | OK | E | — | — |
| 20 | Presque complètes | Widget | OK | G | — | — |
| 21 | Derniers ajouts (bande de couvertures) | Widget « Dernières évolutions » | partiel | G | P2 | `accueil-widgets.js` |
| 22 | Stats détaillées (rythme, étagère, pile, payé réel, prêts) | Stats › Vue d'ensemble/Collection | OK | E | — | — |
| 23 | Évolution des achats : pas jour/semaine/mois/année, tomes/€, cumul, masquer les imports en masse | Stats › Temps (par mois) | partiel | G : aucun équivalent de `hideBulk` ni sélection du pas | P2 | `stats-sections.js` |
| 24 | Journal des ajouts par jour | — | absent | G | P2 | `stats-sections.js` |
| 25 | Répartition et classements (popularité, séries confidentielles) | Stats Éditeurs/Genres/Auteurs | partiel | E | P2 | — |

### C. Collection

| # | Fonction v3 | Où en v4 | Statut | Preuve | Grav. | Correctif |
|---|---|---|---|---|---|---|
| 26 | Modes Couvertures/Liste/Éditions/Tomes | Immersif/Grille/Compact/Liste détaillée/Tableau, unité Séries/Tomes | OK (vue Éditions absente) | T3 : menu des modes | P2 | `collection-library.js` |
| 27 | Puces d'état (À compléter, À jour, Complètes, ★ Intégrales avec univers) | Préréglages Incomplètes/À lire/Prêtées/Favoris + badges | partiel (« Intégrale » absente) | G | P2 | `collection-library.js` |
| 28 | Tri du mur (titre, ajouts, manquants, à lire, valeur) | 9 tris + inversion | OK | E | — | — |
| 29 | Résumé « N séries · tomes · valeur » | « 40 séries » | partiel | S | P2 | `collection-library.js` |
| 30 | Filtres sauvegardés | « Enregistrer ce filtre » | OK (nouveau) | E | — | — |
| 31 | Retour à la collection avec la recherche conservée | Routeur | OK | T1 : `#/collection?q=Forge` restauré | — | — |

### D. Fiche série

| # | Fonction v3 | Où en v4 | Statut | Preuve | Grav. | Correctif |
|---|---|---|---|---|---|---|
| 32 | Fiche en modale | Page `#/serie/<id>`, onglets « Tomes · Infos et résumé » | OK (mieux) | T4 | — | — |
| 33 | Grilles par édition + légende | Idem | OK | `desktop-serie_multi.png` | — | — |
| 34 | Mini-stats : possédés/parus, manquants + **coût**, à paraître, **valeur** | Jauge possédés/lus + « Manque N » | partiel | T1 : `completion_cost` présent dans `/sheet` mais pas affiché | P2 | `serie.js` |
| 35 | **Descriptif** : résumé Wikipédia FR ou AniList (anglais) | Onglet Infos (`serie-infos.js`) | **OK, copie de travail** ; absent dans le commit | T1 (avant) : ni onglet ni texte ; T4 : « Aucun descriptif en cache et les connecteurs AniList / Wikipédia sont désactivés » + lien Paramètres | **P0** tant que non commité | commiter `serie-infos.js` et `serie.js` + E2E |
| 36 | Infos AniList : score, popularité, statut au Japon, tomes JP/FR, années, genres et tags | Onglet Infos | OK, copie de travail (connecteur actif : G) | G `serie-infos.js` (`JP_STATUS`, `popularity`) | P0 (idem 35) | idem |
| 37 | Avertissement « correspondance AniList incertaine » | Onglet Infos | OK, copie de travail (G) | G | — | — |
| 38 | **Ma note 0-10 et mon avis** (`PUT /personal`) | Onglet Infos | **OK, copie de travail** | T4 : note 8 et avis enregistrés, relus après rechargement | P0 (idem 35) | idem |
| 39 | Correction AniList (lien), recherche automatique, Actualiser, AniList ↗ | Onglet Infos › « Sources et correction » | OK, copie de travail | T4 : lien invalide → 422, message clair « Lien AniList attendu : https://anilist.co/manga/<id> » | — | — |
| 40 | « Les fans de cette série aiment aussi » | Onglet Infos (G : `recommendations`) | non vérifié (connecteur coupé) | G | P2 | — |
| 41 | **Univers** (extras, dérivés, « À trouver », complets) + mangas liés | — (`#/serie/<id>/univers` affiche Tomes) | **absent** | T4 : routes `/univers` et `/achats` → onglet Tomes | P2 | `serie.js` (données déjà dans `/sheet` `universe`, `related`) |
| 42 | « ＋ N manquants à la liste » (série et édition) | — (seulement par Collection › Sélection) | **absent** | T1 | **P1** | `serie.js` (`addTodos` de `collection-shared.js`) |
| 43 | « ＋ Suivre » une édition non suivie (`PUT /editions/{id}/follow`) | — | **absent** | G : endpoint jamais appelé | **P1** | `serie.js` |
| 44 | Lien MangaCollec ↗ (connecteur) | — | absent | G | P2 | `serie.js` |
| 45 | Retirer de la collection + annuler | « Retirer cette série » / « Réintégrer » | OK | HANDOVER + E | — | — |
| 46 | Supprimer définitivement une série locale (`DELETE /api/local/series/{id}`) | — | absent | G | P2 | `serie.js` |
| 47 | **Ajouter un nouveau tome à une série locale** (`POST /api/local/editions/{id}/volumes`, ISBN, date, possédé) | — | **absent** | G : endpoint jamais appelé. Toutes les séries du profil sont locales, donc une série ne peut plus recevoir de nouveau tome | **P0** | `serie.js` (nouveau module d'outils d'édition) |
| 48 | Grille en mode **Lecture** : toucher N marque 1→N lus, retoucher annule (`read-until`) | Segment « Lecture » présent | **cassé** | T1/T4 : en mode Lecture, toucher le t.9 ouvre le panneau, rien n'est marqué (lus inchangés 1-7). `VolumeTile` reçoit toujours `href` | **P1** (critère du plan §1) | `serie.js` : en mode lecture, `onClick` → `POST /volumes/{id}/read-until` |
| 49 | Favori (accueil : « Marquez une série en favori depuis sa fiche ») | `setFavorite` existe mais n'est jamais appelé | **absent** (consigne d'interface fausse) | G : aucun appelant de `setFavorite` | **P1** | `serie.js` (bouton étoile) |

### E. Fiche édition (v3 `openEdition`)

| # | Fonction v3 | Où en v4 | Statut | Preuve | Grav. | Correctif |
|---|---|---|---|---|---|---|
| 50 | Fiche édition (statut, possédés/parus, à paraître, complétion) | Bloc par édition dans la fiche série | partiel | E | P2 | — |
| 51 | Tuiles valeur neuf/occasion, pour compléter, popularité | — | absent | G | P2 | `serie.js` |
| 52 | **Prix unitaire de l'édition** + « Prix par défaut » (`PUT /editions/{id}/price`) | — | **absent** | G | **P1** (valorisation, plan et budget fondés sur l'estimation) | module d'outils d'édition (`serie.js`) |
| 53 | Lu jusqu'au tome N / Tout lu / Ne pas suivre (`PUT /editions/{id}/reading`) | Remplacé par le mode Lecture (cassé, #48) | partiel | T1 | P1 (via #48) | — |
| 54 | Plage « 3-12 » → je les ai / je ne les ai plus (`owned-range`) | Seulement « Marquer ce tome et les précédents » | partiel | T1 : 15 manquants → 0 | **P1** | module d'outils d'édition |
| 55 | **Coffrets** : liste, possédé oui/non, ajout (`/api/boxes`) | — | **absent** | G : `/api/boxes` jamais appelé (le handover le classe prioritaire) | **P1** | module d'outils d'édition |
| 56 | Créer une autre édition (collector, perfect…) (`POST /series/{id}/editions`) | — | **absent** | G | **P1** | module d'outils d'édition |

### F. Fiche et panneau tome

| # | Fonction v3 | Où en v4 | Statut | Preuve | Grav. | Correctif |
|---|---|---|---|---|---|---|
| 57 | Fiche tome : sortie, ISBN, prix | Panneau `#/serie/<id>/tome/<vid>` | OK | `desktop-panneau-possede.png` | — | — |
| 58 | Je l'ai / je ne l'ai plus | « Marquer possédé » / « Retirer de la collection » | OK | T1 | — | — |
| 59 | « ↺ Comme la source » (possession locale annulée) | — | absent | G | P2 | panneau |
| 60 | **Où l'acheter** : « Acheter sur X », liens boutiques (`/volumes/{id}/shops`) | Absent du panneau (comparateur seulement dans Magasin/Ajout/fiche hors collection) | **absent** | T1 : panneau possédé = Fermer, Retirer, Marquer lu | **P1** (plan §1 : « comparateur dans le panneau tome ») | panneau → `ShoppingSearch` (`achats-common.js`) |
| 61 | Prix relevés + « Relever les prix » (`/api/prices/check`) + historique et meilleur prix | — | absent | G | P2 (connecteur boutiques) | panneau |
| 62 | **＋ À la liste** pour un tome manquant | — | **absent** | T1 : panneau manquant = « Marquer possédé » seulement | **P1** | panneau |
| 63 | Tome **à paraître** : ajout à la liste ou précommande | Panneau vide | **absent** | T1 : seul le bouton « Fermer » | **P1** | panneau (`/api/todos` puis `order`) |
| 64 | **Mon exemplaire** : prix payé, date, boutique, état, particularités, emplacement, note (`/volumes/{id}/personal`) | — | **absent** | G | **P1** | panneau |
| 65 | **Prêter** (à qui) / « Toute l'édition » (`POST /api/loans`) | — | **absent** ; Prêts › vide affiche « « Prêter » se trouve dans son panneau » (faux) | G : aucun `POST /api/loans` | **P1** | panneau ; texte dans `collection-tabs.js` |
| 66 | Rendu d'un prêt | Collection › Prêts « Rendu » | OK | E | — | — |
| 67 | ✓ Lu / non lu (avec date) | « Marquer lu » | OK | T1 : `read=True`, `read_at=2026-11-29` | — | — |
| 68 | « Lu jusqu'ici (t.1 → N) » | — | absent | T1 | P1 (avec #48) | panneau |
| 69 | **Exemplaires** : ajouter un doublon, statut possédé/à vendre/vendu, supprimer (`/api/copies`) | Doublons : « Mettre en vente », « Vendu… » ; ajout et suppression absents. Doublons › vide renvoie à « Exemplaires » dans le panneau (inexistant) | partiel | E (`desktop-collection_doublons.png`), G | **P1** | panneau ; texte dans `collection-tabs.js` |
| 70 | « Je l'ai (avec prix, état…) » | Magasin « J'ai acheté » (`/buy`, registre) | OK (mieux) | T3 | — | — |
| 71 | **Corriger date, ISBN, titre** + annuler mes corrections (`/api/catalog/volume/{id}`) | — | **absent** | G ; ex. Lame Sakura Collector : « Sortie — · ISBN — » sans moyen de saisie | **P1** | panneau |

### G. Achats : manquants, sorties, prix

| # | Fonction v3 | Où en v4 | Statut | Preuve | Grav. | Correctif |
|---|---|---|---|---|---|---|
| 72 | « À compléter » groupé par série (t. x–y, coût, ⚠ épuisement, 4 tris) | Widgets Manquants/Presque complètes, Collection Incomplètes + tri | partiel (pas de ⚠ épuisement ni de vue dédiée) | E, G | P2 | `accueil-widgets.js`/`collection-library.js` |
| 73 | « Tous à la liste » par série | Sélection en Collection | partiel | G `addTodos` | P1 (avec #42) | — |
| 74 | Relever les prix d'une sélection (≤ 15) | — | absent | G | P2 | — |
| 75 | Inclure les tomes à paraître | Calendrier | OK | E | — | — |
| 76 | Sorties par mois (horizon, coût) | Achats › Calendrier (semaine/mois) | OK | `desktop-achats_calendrier.png` | — | — |
| 77 | ＋ À la liste depuis une sortie | « Précommander » | OK (mieux) | T2 : +1 précommande | — | — |
| 78 | Envoi Discord du planning (`/api/notify/digest`) | — | absent | G | P2 | `achats-calendrier.js` |
| 79 | Comparateur (titre/ISBN, aperçus, moins cher, Brave, Google) | `ShoppingSearch` dans Magasin, Ajout et fiche hors collection | partiel (plus d'onglet dédié) | T3 | P2 | — |
| 80 | Raccourcis « À acheter » dans le comparateur | — | absent | G | P2 | — |

### H. Liste et budget

| # | Fonction v3 | Où en v4 | Statut | Preuve | Grav. | Correctif |
|---|---|---|---|---|---|---|
| 81 | Tuiles budget (reste, strict, report, payé, engagé, estimé, inconnues) | Achats › Budget | OK | E, T2 | — | — |
| 82 | Plan d'achat : 4 stratégies, comparer, écartés, « ajouter le plan » | Achats › Plan | OK | T2 : 25 tomes / 220,55 €, bouton « Ajouter 24 tomes à ma liste » (clic non exécuté) | — | — |
| 83 | Prévisionnel 12 mois | Calendrier › Prévisionnel | OK | G | — | — |
| 84 | Budgets annuel, exceptionnel, par série, suppression | Budget | OK | T2 (dialogues) | — | — |
| 85 | Historique payé par mois | « Payé sur 12 mois » | OK | E | — | — |
| 86 | Liste cadeaux (créer, titre, partager, aperçu, nouvelle adresse, désactiver) | Achats › Liste cadeaux + Paramètres | OK | T2 | — | — |
| 87 | Élément libre + prix | « Article libre » | OK | T2 : article créé à 20 € | — | — |
| 88 | Commander (date, prix, port, boutique, référence, état) | Dialogue Commander | OK | T2 : statut `commande` | — | — |
| 89 | Reçu (tome possédé, dépense) | « Reçu » → « Marquer reçu » | OK | T2 : statut `achete` | — | — |
| 90 | Annuler la commande | « Annuler » (confirmation) | OK | G | — | — |
| 91 | Remboursement | « Rembourser » (plafond affiché) | OK (mieux) | T2 : remboursement de 5 € | — | — |
| 92 | Prix cible | Menu ⋯ « Prix cible » | OK | T2 | — | — |
| 93 | Priorité, cadeau, boutique, note, date d'achat (en ligne) | Menu ⋯ + « Détails et prix » | OK (non saisi intégralement) | T2 | — | — |
| 94 | Supprimer | Menu ⋯ | OK | T2 | — | — |
| 95 | Export et e-mail de la liste | — | absent | G | P2 | `achats.js` |
| 96 | Statut par liste déroulante | Retiré (décision du plan, actions explicites) | OK | — | — | — |
| 97 | Registre des dépenses (saisie manuelle, revente) | Budget › Ajouter une dépense | OK (nouveau) | T2 | — | — |

### I. Mode magasin, scanner, ajout

| # | Fonction v3 | Où en v4 | Statut | Preuve | Grav. | Correctif |
|---|---|---|---|---|---|---|
| 98 | ISBN en rafale + caméra | Magasin (Chercher/Scanner) | OK (caméra non testable) | T3 : message de repli clair | — | — |
| 99 | Verdict possédé, manquant, commandé ou inconnu | Magasin | OK | T3 : « Déjà commandé », « Déjà possédé et lu », « Pas dans votre collection » | — | — |
| 100 | Panier, total, budget restant après | « Panier du jour » | OK (présent) | E | — | — |
| 101 | J'ai acheté ces tomes / mettre à la liste / vider / retirer | Magasin | OK (présent) | G | — | — |
| 102 | ISBN inconnu → identifier et créer (`/isbn/{}/identify`) | « Identifier en ligne » | OK | T3 : connecteurs coupés → « Introuvable (ou sources en ligne désactivées dans Paramètres › Connecteurs) » | — | — |
| 103 | Scanner (modale) avec « Je viens de l'acheter », « À la liste », « Fiche » | Magasin `?scan=1` | OK | G | — | — |
| 104 | Recherche dans le catalogue local + Suivre | Ajout | OK | T3 | — | — |
| 105 | Coller un lien MangaCollec (`POST /api/local/series`) | Ajout (copie de travail) | OK (G) | G `ajout.js:50` | — | — |
| 106 | Chercher sur AniList + créer depuis la fiche | Ajout | OK | T3 : désactivé → « Activez AniList dans Paramètres › Connecteurs… » | — | — |
| 107 | Création manuelle complète | Ajout | OK | T3 (champs) | — | — |
| 108 | Titre hors catalogue → liste d'achats et comparateur | Ajout | OK (nouveau) | T3 | — | — |

### J. Lecture, Découvrir, Statistiques

| # | Fonction v3 | Où en v4 | Statut | Preuve | Grav. | Correctif |
|---|---|---|---|---|---|---|
| 109 | Tuiles pile, lus, ce mois, séries | Collection › Lecture | OK | E | — | — |
| 110 | Liste de lecture : ajouter, monter, retirer | « Pile à lire » : Monter, Descendre, Retirer | OK | T3 | — | — |
| 111 | En cours avec « ✓ Lu t.N » | Idem | OK | E | — | — |
| 112 | Pas encore commencées | Widget accueil (G `not_started`) | partiel | G | P2 | `collection-tabs.js` |
| 113 | Tomes lus par mois, genres et auteurs lus, séries terminées | Stats › Lecture/Temps, « Terminées (4) » | OK | E | — | — |
| 114 | Pour vous (AniList) + profil + « Analyser ma collection » | Collection › Idées | OK ; **message trompeur** | T3 : connecteur coupé → texte clair, mais « Lancer l'analyse » affiche « Analyse lancée : revenez dans quelques minutes » | P2 | `collection-tabs.js` (vérifier `/api/connectors` avant) |
| 115 | « Seulement édités en France » | — | absent | G | P2 | `collection-tabs.js` |
| 116 | Mêmes auteurs et univers : catégories, masquer adulte, non commencées, « Pas intéressé », « À la liste » | Idées « Suggestions du catalogue », « Plus tard » | partiel (filtres de catégorie et adulte non retrouvés ; profil sans suggestions) | G | P2 | `collection-tabs.js` |
| 117 | Fiche découverte AniList (résumé, où acheter, ajouter) | `#/decouverte/<id>` (copie de travail) | non vérifié (connecteur coupé) | G | P2 | — |
| 118 | Réafficher les suggestions écartées | Avancé › Maintenance | OK | G | — | — |
| 119 | Stats par auteur/série/éditeur/genre/type, triables | Stats (sections + tableau triable) | OK (type et export absents) | E `desktop-stats_auteurs.png` | P2 | `stats-table.js` |
| 120 | Stats par année (5 mesures) | Stats › Temps « Année » | OK | E | — | — |

### K. Paramètres

| # | Fonction v3 | Où en v4 | Statut | Preuve | Grav. | Correctif |
|---|---|---|---|---|---|---|
| 121 | MangaCollec : activer, désactiver, adopter en local | Connecteurs | OK | G | — | — |
| 122 | Import CSV/XLSX avec aperçu, conflits, créer les inconnues | Données | OK | E, G | — | — |
| 123 | Import d'une liste d'ISBN avec aperçu | Données « Vérifier la liste » | OK | E | — | — |
| 124 | Export CSV réimportable + classeur Excel | Données | OK | E | — | — |
| 125 | Historique des imports | Données (G `imports`) | OK (G) | G | — | — |
| 126 | Outils de report (configuration) | Avancé | OK | G | — | — |
| 127 | Mot de passe | Compte | OK (profil « secret » : message) | E | — | — |
| 128 | Pseudo MangaCollec, webhook Discord, clé Brave (+ retirer) | Notifications/Connecteurs/Avancé | OK | E | — | — |
| 129 | Synchronisation rapide / complète / tout relire + journal | « Synchroniser » (mode complet seulement) + journal Avancé | partiel | G `parametres.js:447` | P2 | `parametres.js` |
| 130 | Alertes Discord (jours, horizon, nouveaux tomes, test, alertes dues, récap budget) | Notifications | OK | T3 | — | — |
| 131 | Valorisation (prix par type, défaut, éditions spéciales, coefficient d'occasion, mots-clés) | Budget, prix et boutiques | OK | T3 | — | — |
| 132 | Prix par éditeur | Idem | OK | T3 | — | — |
| 133 | « Proposer depuis mes prix payés » (`/api/prices/learn`) | — | absent | G | P2 | `parametres.js` |
| 134 | Boutiques (aperçu, auto, UA navigateur, URL d'achat) | Idem | OK | T3 | — | — |
| 135 | Calendrier .ics (créer, copier, s'abonner, renouveler, désactiver) | Données/Calendrier | OK | E | — | — |
| 136 | Prêts en cours | Collection › Prêts | OK | E | — | — |
| 137 | Enrichir maintenant | Avancé › Maintenance | OK | G | — | — |
| 138 | Sauvegarde perso/.db, restauration | Données | OK | E | — | — |
| 139 | Envoyer le classeur par e-mail | Données (SMTP absent : message clair) | OK | E | — | — |
| 140 | Connecteurs on/off + santé | Connecteurs + Avancé | OK | T3 (10 connecteurs « Inactif ») | — | — |
| 141 | Apparence, version, déconnexion | Apparence, Avancé › Système, Compte | OK | E | — | — |

### L. Défauts v4 relevés en passant (pas des régressions v3)

| # | Constat | Preuve | Grav. | Correctif |
|---|---|---|---|---|
| 142 | Le texte « null » s'affiche sur Achats › Budget (mois courant) : `host.replaceChildren(…, null, …)` convertit `null` en texte | T2 : nœud texte « null » sous `.stack.budget` | P2 | `achats-budget.js:43` (filtrer les `null`) |
| 143 | « 87 tome manquants » (accord) | T2 | P2 | `achats-budget.js:105` (`plural(n, "tome manquant", "tomes manquants")`) |
| 144 | Routes `#/serie/<id>/achats` et `/univers` acceptées mais sans contenu (onglets prévus par le plan) | T4 | P2 | `serie.js` |

Bilan : 141 fonctions v3. 89 sont OK, dont 6 seulement dans la copie de travail. Les autres : 19 partielles, 29 absentes, 1 cassée et 3 non vérifiées. Les absences se concentrent sur la **fiche série/édition** et le **panneau tome**.

## 2. Régressions P0/P1 à corriger avant livraison (par fichier v4)

Découpage proposé pour éviter les conflits : le panneau tome sort de `serie.js` vers un nouveau module. Les outils d'édition passent eux aussi dans un module dédié. Une seule personne touche `serie.js`, pour brancher ces deux modules.

**Lot S0 : `app/static/v4/pages/serie.js` + `serie-infos.js` (copie de travail, autre agent)**
- P0 #35-#38 : commiter l'onglet « Infos et résumé » (descriptif, infos AniList, note et avis, correction AniList) et ajouter un E2E : connecteurs coupés → message, note enregistrée puis relue.
- P1 #48 : mode Lecture de la grille. Toucher N déclenche `POST /api/volumes/{id}/read-until {read: !v.read}` au lieu d'ouvrir le panneau.
- P1 #49 : bouton Favori (`setFavorite` de `collection-shared.js`). Sinon, corriger le texte du widget accueil.
- P1 #42 : « ＋ N manquants à la liste » via `addTodos` de `collection-shared.js`.

**Lot S1 : nouveau `app/static/v4/pages/serie-editions.js` (appelé par `serie.js` dans l'en-tête de chaque édition)**
- **P0 #47** : « Nouveau tome » pour une édition locale (`POST /api/local/editions/{id}/volumes` : ISBN, date, possédé).
- P1 #43 : suivre une édition non suivie (`PUT /api/editions/{id}/follow`).
- P1 #52 : prix unitaire d'édition et retour au prix par défaut (`PUT /api/editions/{id}/price`).
- P1 #54 : plage « 3-12 », possédés ou retirés (`POST /api/editions/{id}/owned-range`).
- P1 #55 : coffrets (`GET/POST /api/boxes`, `PUT /api/boxes/{id}/owned`).
- P1 #56 : autre édition (`POST /api/series/{id}/editions`).

**Lot S2 : nouveau `app/static/v4/pages/serie-tome.js` (contenu du `Sheet` de `update()` dans `serie.js`)**
- P1 #62/#63 : tome manquant → « Ajouter à la liste ». Tome à paraître → « Précommander » ou « Ajouter à la liste » (même parcours que `achats-calendrier.js`).
- P1 #60 : « Où l'acheter » + comparateur (`ShoppingSearch({ volume })` de `achats-common.js`, `GET /api/volumes/{id}/shops`).
- P1 #64 : « Mon exemplaire » (`GET/PUT /api/volumes/{id}/personal`).
- P1 #65 : Prêter un tome ou toute l'édition (`POST /api/loans`).
- P1 #69 : exemplaires supplémentaires : ajout `POST /api/copies`, statut `PATCH`, suppression `DELETE`.
- P1 #71 : corrections date/ISBN/titre (`PUT /api/catalog/volume/{id}`, `DELETE …/corrections`).
- P1 #68 : « Lu jusqu'ici ».

**Lot S3 : `app/static/v4/pages/parametres.js` + `app/static/v4/main.js`**
- P1 #7 : liste « À reporter » (`GET /api/outbox`, `POST /api/outbox/{id}/done {tool}`) dans Avancé, avec un compteur ⇄ discret en en-tête.

**Lot S4 : `app/static/v4/pages/collection-tabs.js`** (texte seulement, après S2)
- P1 #65/#69 : les états vides Prêts et Doublons renvoient à des boutons « Prêter » et « Exemplaires » à créer dans S2. Les textes ne sont justes qu'après S2.

Tests à ajouter dans `tests/e2e/test_e2e.py` : mode Lecture 1→N, panneau manquant → liste, nouveau tome local, coffret possédé → tomes possédés, prêt puis Rendu, correction de date.

## 3. Ce que la v4 fait mieux
- Page série dédiée, retour navigateur fidèle (recherche restaurée) et URL du panneau tome partageable.
- Achats en machine à états explicite (commander, précommander, reçu, annuler, rembourser avec plafond), registre unique du payé, précommandes engagées puis débitées à la réception. Mode magasin « J'ai acheté » qui alimente le registre.
- Recherche globale unifiée (collection, catalogue, ISBN), filtres sauvegardés, 5 modes d'affichage, densité réglable.
- Statistiques filtrables (période, éditeur, genre), 10 sections, valeurs consultables sous les graphiques.
- Accueil en widgets personnalisables, avec réponses « Combien puis-je dépenser ? » et « Quoi lire ensuite ? ».
- Messages clairs quand un connecteur est coupé (Ajout, Magasin, Infos série). Paramètres en 7 rubriques, options techniques derrière « Avancé ».
- 0 erreur console ou HTTP et 0 débordement horizontal sur 31 routes à 390 et 1440 px (E).
