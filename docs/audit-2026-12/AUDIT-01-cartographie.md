# Audit 2026-12 — 01. Cartographie fonctionnelle (agent 1 : fonctionnel, navigation, UX)

Date : 26/12/2026 · Référence : branche `main`, état Git propre (dernier commit `c74e18e`).
Méthode : lecture du code front réel (`app/static/index.html`, `app/static/v4/main.js`, `core/*.js`, `pages/*.js`)
et parcours d'une instance de test isolée (`tools/devserver.py --profile complexe`, port 8811, données fictives)
avec Playwright en 1440 px (mode « ordinateur ») et 390 px (téléphone, tactile).
Captures et mesures : `C:/Users/Dams/AppData/Local/Temp/claude/s/447787872280/scratchpad/audit-ux/` (`d1440-*.png`, `m390-*.png`,
`crawl-*.json`, `journeys.json`) — dossier temporaire, hors dépôt.

> Limite importante : le jeu `complexe` s'est chargé **partiellement**. `tools/devdata.py:124` plante
> (`sqlite3.OperationalError: table prices has 9 columns but 8 values were supplied`) : 5 séries / 56 tomes
> sont présents, mais **aucun article de liste d'achats, prêt, doublon, envie, série suivie non possédée,
> relevé de prix ni budget** n'a été créé. Les écrans correspondants n'ont été vus qu'**à l'état vide** ; leur
> contenu rempli est décrit d'après le code (marqué « code »).

---

## 1. Arborescence actuelle des menus (vérifiée à l'écran)

### 1.1 Coquille commune (`app/static/index.html`)
- En-tête : logo (→ `#/`), **recherche globale** (titre, auteur, ISBN ; raccourci `/`), **roue Paramètres** (`#settings-link` → `#/parametres`), compteur « ⇄ n » de report (mode avancé seulement, `main.js:260-275`).
- Bouton **＋ Ajouter** (`#add-btn`) → menu (`main.js:38-44`) :
  1. Ajouter une série → `#/ajout`
  2. Scanner un code-barres → `#/magasin?scan=1`
  3. Mode magasin → `#/magasin`
  4. Importer un fichier → `#/parametres/donnees`

### 1.2 Mode ordinateur (≥ 1280 px **et** souris : `core/nav.js:347`) — barre latérale (`core/nav.js:358-401`)
```
[＋ Ajouter]
Accueil                         #/
Collection ▸                    #/collection
   Mes séries · Lecture · Prêts · Doublons · Idées
Achats ▸                        #/achats
   Ma liste · Envies · Budget · Plan d'achat · Calendrier · Séries suivies
Statistiques ▸                  #/stats
   Vue d'ensemble · Collection · Lecture · Finances · Auteurs · Éditeurs · Genres · Éditions · Temps · Progression
────────
Mode magasin                    #/magasin
Écarts entre sources (pastille) #/parametres/ecarts
Paramètres ▸                    #/parametres
   Ma collection et données · Budget, prix et boutiques · Notifications · Connecteurs ·
   Application et mises à jour · Signaler un problème · Apparence · Compte · Avancé
```
Sur ordinateur les onglets internes des pages sont masqués (la barre latérale les remplace) ; la roue de l'en-tête reste affichée (doublon de « Paramètres » de la barre latérale, capture `d1440-accueil.png`).

### 1.3 Téléphone (390 px) — barre basse (`index.html`, capture `m390-*.png`)
`Accueil · Collection · (＋) · Achats · Stats` ; Paramètres uniquement par la roue de l'en-tête ; **Mode magasin uniquement par ＋** (ou le bouton en tête de la page Achats) ; Écarts entre sources uniquement dans la liste des Paramètres.
- Onglets de page (barre défilante horizontale) : Collection 5, Achats 6 (le 4e « Plan d'achat » est coupé à 390 px, `m390-achats.png`), Statistiques 10, Série 4.
- Paramètres : liste de **10 rubriques** (`m390-parametres.png`) puis page de rubrique avec « ‹ Paramètres ».

### 1.4 Rubriques et cartes des Paramètres (`pages/parametres.js:19-30`)
| # | Rubrique (route) | Cartes affichées | Lecture seule ? |
|---|---|---|---|
| 1 | Ma collection et données `#/parametres/donnees` | bandeau « Dans MangaTrack : … » · Importer · Exporter · Sauvegardes (+ base complète repliée) · Partager (Liste cadeaux, Agenda des sorties) | bandeau = info |
| 2 | Budget, prix et boutiques `/prix` | Budget du mois · Tarif éditeur par catégorie (BnF) · Estimation des prix · Barème de dernier recours · Boutiques · Favori « Envoyer à MangaTrack » | BnF et barème = **lecture seule** |
| 3 | Notifications `/notifications` | Discord (webhook + alertes + 3 boutons de test) · E-mail | E-mail = info seule si pas de SMTP |
| 4 | Connecteurs `/connecteurs` | bandeau · Sources de données (interrupteurs) · MangaCollec (si actif ou tomes importés) | — |
| 5 | Écarts entre sources `/ecarts` | bandeau · une carte par source (à reporter / à arbitrer / ignorés) | — |
| 6 | Apparence `/apparence` | Langue des résumés · Thème | — |
| 7 | Application et mises à jour `/application` | Mises à jour · Sur votre téléphone · **Application mobile (feuille de route)** | feuille de route = **info seule** |
| 8 | Signaler un problème `/rapport` | Nouveau rapport · Mes rapports | — |
| 9 | Compte `/compte` | Mon compte (mot de passe) · Session | — |
| 10 | Avancé `/avance` | Options avancées (interrupteur) ; si activé : Système · Journal · Connecteurs : détail · À reporter · Report vers d'autres outils · Clés d'intégration (Brave) · Maintenance | Système, Journal, Connecteurs : détail = **lecture seule** |

Total : **10 rubriques, 23 cartes** en mode normal (+ 7 en mode avancé = 30). Cartes purement informatives : 6 (bandeau Données, BnF, barème, feuille de route mobile, Système, Journal) + Connecteurs : détail (quasi informative, un lien).

Ordre incohérent : `SECTIONS` (parametres.js) place Apparence avant Application ; la barre latérale (`nav.js:390-400`) place Application et Signaler avant Apparence, et n'a pas « Écarts » (sorti au niveau 1).

### 1.5 Accueil (`pages/accueil.js`, `pages/accueil-widgets.js:377-397`)
- Bande de 5 chiffres clés cliquables : Séries → `#/collection` · Tomes possédés → collection `etat:possede` · À lire → collection `lu:non` · Manquants → collection `etat:manquant` · À paraître → `#/achats/calendrier`.
- 4 rubriques, 10 widgets (réordonnables / masquables, bouton « Personnaliser ») :
  - À lire : Continuer ma lecture · Reste à lire
  - Budget et achats : Reste à dépenser ce mois · Engagé · Quoi acheter
  - Compléter ma collection : Presque complètes · Manquants · Prochaines sorties (avec mini-calendrier)
  - Suivi : Priorités et favoris · Dernières évolutions
- Collection vide : écran « premier lancement » en 4 étapes (`accueil.js:68-73`).

---

## 2. Inventaire des fonctionnalités

Légende « utilité réelle » : **Cœur** (usage quotidien), **Utile**, **Ponctuel**, **Expert**, **Faible** (selon parcours et retours utilisateur ; jugement d'usage, pas de télémétrie disponible).

### 2.1 Coquille, recherche, ajout

| Fonctionnalité | Objectif | Route | Accès | Fichiers front | Endpoints (front) | Tables (évidentes) | Similaires | Utilité |
|---|---|---|---|---|---|---|---|---|
| Recherche globale | Trouver une série/tome de la collection, un ISBN, ou en ligne | panneau d'en-tête | en-tête, touche `/` | `main.js:47-255`, `core/search.js` | `/api/catalog/search`, `/api/catalog/anilist`, `/api/isbn/{isbn}`, `/api/isbn/{isbn}/identify` | series, volumes | recherche de la Collection, recherche d'Ajouter, saisie du Mode magasin | Cœur |
| Menu ＋ | Point d'entrée des ajouts | menu | barre basse / haut de barre latérale | `main.js:35-45` | — | — | FirstRun accueil, page Ajout | Cœur |
| Ajouter une série | Suivre une série connue ou créer la sienne (≤ 3 étapes) | `#/ajout` | ＋, recherche (« Voir tous les résultats »), état vide Suivies/Envies | `pages/ajout.js` | `/api/catalog/search`, `/api/catalog/anilist`, `/api/local/series`, `/api/local/series/create`, `/api/connectors` | series, editions, volumes | Fiche découverte, Mode magasin « Ajouter la série » | Cœur |
| Fiche découverte | Œuvre trouvée sur AniList : suivre / acheter / posséder | `#/decouverte/{id}` | recherche globale, Collection › Idées | `pages/decouverte.js`, `serie-actions.js` | `/api/discover/{id}`, `/api/catalog/online/adopt` | series | Ajouter | Utile |
| Capture de prix (favori « Envoyer à MangaTrack » + partage PWA) | Confirmer un prix lu sur une page boutique | `#/capture` | carte de Paramètres › Budget, prix et boutiques ; partage mobile (`manifest.webmanifest:14` share_target) | `pages/capture.js` | `/api/capture/bookmarklet`, `/api/prices/capture` | prices | Relever les prix (tome), Comparer les prix | **Faible** — retrait décidé par l'utilisateur |

### 2.2 Collection et fiches

| Fonctionnalité | Objectif | Route | Accès | Fichiers | Endpoints | Tables | Similaires | Utilité |
|---|---|---|---|---|---|---|---|---|
| Bibliothèque « Mes séries » | Parcourir 10 à 5 000 tomes : 5 modes d'affichage, densité, unité Séries/Tomes, filtres, tris, filtres enregistrés, sélection groupée | `#/collection` | barre / latérale, tuiles accueil | `collection-library.js` (898 l.), `collection-shared.js`, `core/search.js` | `/api/lists`, `/api/series/…`, `/api/todos/bulk`, `/api/editions/…`, `/api/export`, `/api/mail` | series, editions, volumes, lists | Recherche globale, Stats › Collection (tableau par série) | Cœur |
| Lecture (pile à lire) | File de lecture ordonnée, progression | `#/collection/lecture` | onglet | `collection-tabs.js` | `/api/reading`, `/api/reading/queue` | reading_queue | Accueil « Continuer ma lecture », Stats › Lecture | Utile |
| Prêts | Tomes prêtés, « Rendu » | `#/collection/prets` | onglet | `collection-tabs.js` | `/api/loans` | loans | panneau tome « Prêter » | Ponctuel |
| Doublons / à vendre | Exemplaires supplémentaires, mise en vente, vente | `#/collection/doublons` | onglet | `collection-tabs.js` | `/api/copies`, `/api/ledger` | copies, ledger | panneau tome « Exemplaires » | Ponctuel |
| Idées | Recommandations (AniList), « Plus tard » | `#/collection/idees` | onglet | `collection-tabs.js` | `/api/recommendations`, `/api/suggestions/…` | suggestions | Envies, fiche découverte | Utile |
| Fiche série | Tomes (7 états, modes Collection/Lecture), Casting, Univers, Infos (note, Où l'acheter, concordance), éditions, coffrets, favori, priorité, suppression | `#/serie/{id}[/onglet]` | tout lien série | `serie.js`, `serie-editions.js`, `serie-casting.js`, `serie-infos.js`, `serie-reference.js`, `serie-actions.js` | `/api/series/{id}/…`, `/api/editions/…`, `/api/boxes`, `/api/prices/refresh`, `/api/valuation`, `/api/catalog/series/…`, `/api/wishlist/series/{id}` | series, editions, volumes, boxes | — | Cœur |
| Panneau tome | Lu, possédé, acheter, précommander, liste, prix cible, Mon exemplaire, prêter, exemplaires, Où l'acheter (prix et valeur, relevés), couverture, corriger | `#/serie/{id}/tome/{vid}` (feuille) | clic sur un tome | `serie-tome.js` (538 l.) | `/api/volumes/{id}/…`, `/api/copies`, `/api/loans`, `/api/todos`, `/api/prices/check`, `/api/catalog/volume/{id}` | volumes, copies, loans, todos, prices, ledger | Mode magasin (achat), Liste d'achats | Cœur |

### 2.3 Achats

| Fonctionnalité | Objectif | Route | Accès | Fichiers | Endpoints | Tables | Similaires | Utilité |
|---|---|---|---|---|---|---|---|---|
| Ma liste (liste d'achats) | Articles À acheter / Commandé / Précommandé / Reçu, actions explicites, sélection, article libre, comparer les prix (dans le panneau d'article), export Excel / e-mail, **Liste cadeaux** (fenêtre) | `#/achats` | barre / latérale | `achats.js`, `achats-common.js` | `/api/todos…`, `/api/ledger`, `/api/budget/overview`, `/api/export`, `/api/mail`, `/api/gift` | todos, ledger | Envies, Plan, Mode magasin | Cœur |
| Envies | Want list priorisée (séries non possédées + tomes à acheter) | `#/achats/envies` | onglet | `achats-envies.js` | `/api/wishlist`, `/api/wishlist/series/{id}`, `/api/todos/{id}` | wishlist, todos | **Séries suivies**, Ma liste, Idées | Utile |
| Budget | Mois : reste à dépenser, payé, engagé, sorties prévues, coût pour compléter, année, budgets par série, payé 12 mois, registre des dépenses, **Réglages du budget** | `#/achats/budget` | onglet, accueil | `achats-budget.js` | `/api/budget/overview`, `/api/ledger`, `/api/budgets`, `/api/settings` | budgets, ledger, settings | **Paramètres › Budget du mois**, Stats › Finances, widget accueil | Cœur |
| Plan d'achat | Quels tomes acheter avec le budget, 4 stratégies, raisons, écartés | `#/achats/plan` | onglet, Budget « Voir le plan d'achat » | `achats-plan.js` | `/api/plan` | — (calcul) | widget « Quoi acheter », panier du Mode magasin | Utile |
| Calendrier | Sorties à venir, précommande, prévisionnel 12 mois, **abonnement .ics** | `#/achats/calendrier` | onglet, accueil | `achats-calendrier.js`, `core/calendar.js` | `/api/calendar`, `/api/notify/digest` | volumes | widget « Prochaines sorties », **Paramètres › Données › Agenda des sorties** | Utile |
| Séries suivies | Séries suivies sans tome possédé | `#/achats/suivies` | onglet | `achats-suivies.js` | (store) | editions | **Envies** (les inclut) | Faible (doublon) |
| Mode magasin | « Je l'ai déjà ? », panier du jour vs budget, « J'ai acheté », recherche directe en boutique, scan | `#/magasin` | ＋, latérale, bouton Achats | `magasin.js` | `/api/isbn/…`, `/api/plan`, `/api/shops/search`, `/api/volumes/{id}/buy`, `/api/catalog/series/…` | volumes, ledger | Recherche globale (ISBN), panneau tome « Acheter » | Cœur (mobile) |
| Comparer les prix | Prix boutiques d'un tome (relevé, liens, Google Books) | panneau tome › Où l'acheter ; panneau d'article de Ma liste ; Mode magasin « En boutique » | — | `achats-common.js:114` (`PriceCompare`), `serie-tome.js:192`, `serie-reference.js:141` | `/api/volumes/{id}/prices`, `/api/volumes/{id}/shops`, `/api/prices/check`, `/api/shops/search` | prices | 3 présentations différentes | Utile |

### 2.4 Statistiques (`stats.js`, `stats-sections.js`, `stats-blocks.js`)
10 sections (`#/stats/<section>`) avec filtres communs (dates, éditeur, genre, démographie ; feuille « Filtrer » sous 768 px) :
Vue d'ensemble (blocs personnalisables, objectif annuel), Collection, Lecture (objectif de lecture), **Finances** (payé, engagé, prévu, remboursé, revente, prix moyen, coût pour compléter, valeur, payé vs valeur, valeur par groupe, payé par mois / boutique / série, budget du mois), Auteurs, Éditeurs, Genres, Éditions, Temps, Progression.
Endpoints : `/api/stats`, `/api/reading`, `/api/budget/overview`, `/api/ledger`, `/api/valuation` (via `ValueGroupsCard` importé de `achats-valeur.js`), `/api/preferences`. Utilité : Utile (Finances, Vue d'ensemble), Ponctuel (le reste).

### 2.5 Paramètres et administration

| Fonctionnalité | Route | Fichiers | Endpoints | Similaires | Utilité |
|---|---|---|---|---|---|
| Import CSV / Excel / liste d'ISBN avec aperçu | `/parametres/donnees` | `parametres.js:121-200` | `/api/import/{csv,xlsx,isbn}`, `/api/sources` | ＋ « Importer un fichier », Ajout | Ponctuel |
| Export CSV / classeur Excel / e-mail | idem | idem | `/api/export/collection.csv`, `/api/export/workbook.xlsx`, `/api/mail` | export de Ma liste, export de la bibliothèque, Notifications › E-mail « Envoyer le classeur » | Ponctuel |
| Sauvegarde perso .json / restauration / base complète .db | idem | idem | `/api/backup/personal.json`, `/api/backup/restore`, `/api/backup/full.sqlite` | — | Utile |
| Liste cadeaux (page publique `/gift/<jeton>`) | idem (+ Achats › Ma liste, fenêtre) | `parametres.js:giftBlock`, `achats.js:292` | `/api/gift` | **double** | Ponctuel |
| Agenda .ics (`/calendar/<jeton>.ics`) | idem (+ Achats › Calendrier) | `parametres.js:calendarBlock`, `achats-calendrier.js:123-133` | `/api/calendar` | **double** | Ponctuel |
| Budget du mois (4 champs) | `/parametres/prix` | `parametres.js:263-277` | `/api/settings` | **= Achats › Budget › Réglages du budget** (`achats-budget.js:171-196`) | doublon |
| Tarif BnF par catégorie | idem | `parametres.js:315-335` | `/api/prices/official/status` | — | info seule |
| Estimation des prix (coefficient occasion, mots-clés spéciaux) | idem | `parametres.js:281-293` | `/api/settings` | — | Expert |
| Barème de dernier recours | idem | `parametres.js:339-350` | `/api/valuation` | Stats › Finances « Source : barème » | info seule |
| Boutiques (liste, modale d'édition) | idem | `parametres.js:295-310, 352-398` | `/api/settings` | Mode magasin « En boutique », Où l'acheter | Utile |
| Discord (webhook, alertes, tests), E-mail | `/parametres/notifications` | `parametres.js:400-440` | `/api/account/integrations`, `/api/settings`, `/api/notify/{test,releases,budget}` | — | Utile |
| Connecteurs (interrupteurs, santé) + MangaCollec (pseudo, adopter, synchroniser, désactiver) | `/parametres/connecteurs` | `parametres.js:443-486` | `/api/connectors`, `/api/sources`, `/api/sources/mangacollec[/adopt]`, `/api/sync` | Avancé › Connecteurs : détail | Utile |
| Écarts entre sources (arbitrer, reporter guidé, ignorés) | `/parametres/ecarts` (+ entrée latérale propre) | `parametres.js:488-628` | `/api/sources/diff`, `/api/sources/diff/decisions`, `/api/sync` | Avancé › À reporter (⇄) | Utile (si MangaCollec) |
| Apparence : langue des résumés, thème | `/parametres/apparence` | `parametres.js:645-658` | `/api/settings` | — | Utile |
| Mises à jour (GitHub), installation PWA, feuille de route mobile | `/parametres/application` | `parametres.js:770-855` | `/api/system/update[/check]`, `/api/connectors/github` | — | Ponctuel / info |
| Signaler un problème (rapport local, téléchargement .md, e-mail, lien ticket GitHub prérempli) | `/parametres/rapport` | `parametres.js:683-768` | `/api/reports…`, `/api/reports/context` | — | Utile |
| Compte : mot de passe, déconnexion | `/parametres/compte` | `parametres.js:661-680` | `/api/account/password`, `/api/logout` | — | Ponctuel |
| Avancé : système, journal, connecteurs détail, report ⇄ (outils + liste), clé Brave, maintenance (enrichir, réafficher idées écartées, recharger) | `/parametres/avance` | `parametres.js:858-973` | `/api/system/schema`, `/api/status`, `/api/outbox`, `/api/enrich`, `/api/suggestions/restore` | Écarts, Connecteurs | Expert |

### 2.6 Hors interface principale
- `/login`, assistant de première installation (non audité ici), page publique **liste cadeaux** `/gift/<jeton>`, flux **agenda** `/calendar/<jeton>.ics`, PWA (manifest, hors ligne, `core/offline.js`), mise à jour annoncée par toast (`main.js:321-331`), synchronisation suivie par toast (`main.js:279-295`).
- Anciennes ancres 3.x redirigées (`core/router.js:28-32`), dont `#/achats/a-completer` → bibliothèque filtrée `etat:manquant` (`achats.js:40`).

---

## 3. Indicateurs mesurés (existant)

| Indicateur | Valeur | Source |
|---|---|---|
| Motifs de route | 11 | `core/router.js:13-25` |
| Écrans adressables | 41 (Accueil 1 · Collection 5 · Série 4 onglets + panneau tome · Découverte 1 · Achats 6 · Stats 10 · Paramètres 10 + index mobile · Magasin · Ajout · Capture) | routes + onglets |
| Entrées de niveau 1 — barre latérale | 7 (+ bouton Ajouter + roue d'en-tête) | `nav.js:358-401` |
| Sous-entrées barre latérale | 30 (5 + 6 + 10 + 9) | idem |
| Barre basse mobile | 5 (4 liens + ＋) ; menu ＋ : 4 | `index.html`, `main.js:38-44` |
| Onglets de page | Collection 5 · Achats 6 · Stats 10 · Série 4 · Paramètres 10 rubriques | fichiers de page |
| Cartes de Paramètres | 23 (+7 en mode avancé) dont 6–7 purement informatives | § 1.4 |
| Widgets d'accueil | 10 + 5 chiffres clés | `accueil-widgets.js` |
| Endroits affichant « budget / reste du mois » | 4 (Accueil, Achats › Ma liste (encart), Achats › Budget, Stats › Finances) | § AUDIT-02 |
| Endroits où se règle le budget mensuel | 2 formulaires identiques | `parametres.js:263`, `achats-budget.js:171` |
| Endroits « coût pour compléter / manquants » | 4 (Accueil KPI + widget, Achats › Budget, Stats › Finances, Stats › Collection) | idem |
| Liens internes cassés ou périmés | 1 cassé (`#/parametres/boutiques`, `serie-reference.js:153`) + 6 liens vers l'ancienne route `#/achats/a-completer` + 2 liens avec un paramètre ignoré (`?periode=mois`) | § AUDIT-03 |
| Hauteur des pages les plus longues (1440 / 390 px) | Paramètres › Budget, prix et boutiques 2 952 / 3 763 px ; Stats › Vue d'ensemble 2 885 / 5 383 px ; Accueil 2 424 / 4 190 px | `crawl-*.json` |
| Erreurs JS console pendant le parcours des 37 routes | 0 | `crawl-*.json` |
