# Audit 2026-12 — 03. Navigation, ergonomie et cohérence (agent 1)

Base : code `main` (`c74e18e`) + instance de test (1440 px souris, 390 px tactile, thème clair et sombre).
Les clics sont **mesurés** par Playwright (`journeys.py`, `j2.py`, résultats `journeys.json`) sauf mention « estimé (code) ».

## 1. Arborescence actuelle (résumé — détail dans AUDIT-01 § 1)

```
Ordinateur (barre latérale)                         Téléphone
[＋ Ajouter] ─ menu : série · scanner · magasin · import   barre basse : Accueil · Collection · ＋ · Achats · Stats
Accueil                                              roue ⚙ en-tête → Paramètres (liste de 10)
Collection ▸ Mes séries · Lecture · Prêts · Doublons · Idées
Achats ▸ Ma liste · Envies · Budget · Plan d'achat · Calendrier · Séries suivies
Statistiques ▸ 10 sections
── Mode magasin
── Écarts entre sources (= #/parametres/ecarts)
── Paramètres ▸ 9 rubriques (+ Écarts hors menu)
roue ⚙ de l'en-tête (en plus)
```

## 2. Problèmes constatés

### 2.1 Navigation et liens
| # | Problème | Preuve | Prio |
|---|---|---|---|
| N1 | Lien cassé « Paramètres › Boutiques » : la rubrique `boutiques` n'existe pas → ordinateur : affiche « Ma collection et données » ; téléphone : liste des rubriques | `serie-reference.js:153` ; `crawl-d1440.json` `/parametres/boutiques` = cartes Importer… ; `crawl-m390.json` = index | P1 |
| N2 | 6 liens internes visent la route périmée `#/achats/a-completer` (redirigée vers la bibliothèque filtrée) | `accueil-widgets.js:242,256`, `stats-blocks.js:34`, `stats-common.js:91`, `stats-sections.js:48,135`, `achats.js:40` | P2 |
| N3 | « Dépenses du mois » (accueil) passe `?periode=mois`, ignoré par Stats : ouvre Finances sans filtre de période | `accueil-widgets.js:93,113` ; `stats.js:28-33` | P2 |
| N4 | « Définir mon budget » mène à Paramètres depuis l'accueil, le premier lancement et le mode magasin, mais défile vers le formulaire d'Achats › Budget depuis Achats : deux destinations pour la même action | `accueil.js:72`, `accueil-widgets.js:93`, `magasin.js:296,415` vs `achats-budget.js:68` | P1 (lié à R1) |
| N5 | « Préparer mes achats » (widget Quoi acheter) mène à Budget, pas au Plan d'achat que le widget résume | `accueil-widgets.js:136` | P3 |
| N6 | Écarts entre sources : entrée latérale **et** rubrique de Paramètres = même page ; absente de la barre basse mobile (seulement Paramètres) | `nav.js:389`, `parametres.js:24` | P2 (R2) |
| N7 | Ordre des rubriques de Paramètres différent entre la liste mobile (`SECTIONS`) et la barre latérale (`TREE`) | `parametres.js:19-30` vs `nav.js:390-400` | P3 |
| N8 | Mode magasin : 1 clic sur ordinateur, 2 touches sur téléphone (seulement via ＋ ou le bouton de la page Achats) — alors que c'est l'usage mobile principal | `index.html` barre basse ; `main.js:41` | P4 (acceptable) |
| N9 | Roue ⚙ visible en même temps que l'entrée Paramètres de la barre latérale | `d1440-accueil.png` | P4 |
| N10 | Achats compte 6 onglets : à 390 px le 4e (« Plan d'achat ») est coupé, Suivies hors écran ; trois onglets avec la même icône étoile | `m390-achats.png`, `achats.js:21-28` | P2 (R7) |
| N11 | Statistiques : 10 onglets ; à 390 px la barre défile sur ~3 écrans ; la Vue d'ensemble fait 5 383 px de haut | `crawl-m390.json` | P3 |
| N12 | `docs/utilisation.md` décrit encore l'ancienne structure (« Achats → À compléter », « Achats → Sorties », « Découvrir », « Réglages ») | `docs/utilisation.md` titres l.125, 141, 154, 228 | P2 (doc) |

### 2.2 Erreurs et incohérences affichées
| # | Constat | Preuve | Prio |
|---|---|---|---|
| E1 | Texte **« null »** affiché sous le mini-calendrier du widget « Prochaines sorties » quand aucune sortie n'est prévue dans les 14 jours | `d1440-accueil.png` (sous « Décembre 2026 ») ; rendu `accueil-widgets.js:172-206` (cause exacte non isolée : un enfant `null` passé à `replaceChildren`/`h`) | P1 |
| E2 | « Votre budget du mois est épuisé » alors qu'aucun budget n'est défini | `d1440-accueil.png` ; `accueil-widgets.js:131-133` | P1 |
| E3 | « Disponible en décembre 0,00 € » sur Achats › Ma liste quand le budget n'est pas défini | `m390-achats.png` ; `achats.js:85-95` | P2 |
| E4 | Deux « valeurs de la collection » différentes : 403 € (tuile Finances, en-tête bibliothèque) et 420 € (« Valeur actuelle estimée ») | `d1440-stats_finances.png`, `d1440-collection.png` | P1 (R11) |
| E5 | Même champ « Frais de port par commande » avec deux aides contradictoires | `parametres.js:270` vs `achats-budget.js:175` | P2 (R1) |
| E6 | Panneau tome : deux listes successives des mêmes boutiques (« Prix et valeur » puis « Où l'acheter ») | `j-d1440-comparer-prix.png` | P2 (R12) |
| E7 | Une capture du parcours automatique a montré la rubrique « Données » sous le titre « Budget, prix et boutiques » (rendu de la rubrique précédente encore à l'écran pendant ~1 s) ; **non reproduit** au second passage. La rubrique Prix charge deux appels l'un après l'autre (`parametres.js:311` : `await officialCard()` puis `await referenceCard()`) | `d1440-parametres_prix.png` (1er passage) vs `d1440-parametres_prix-bis.png` | P3 (à vérifier) |

### 2.3 Paramètres (retours utilisateur vérifiés)
- Carte « Budget du mois » = mêmes champs que « Réglages du budget » d'Achats : **confirmé** (R1).
- Cartes en lecture seule : tarif BnF, barème, feuille de route mobile, Système, Journal, Connecteurs : détail, bandeau Données : **confirmé** (7 cartes, R17-R19, R3).
- Avancé › Connecteurs : détail double Connecteurs : **confirmé** (R3).
- « Écarts entre sources » dans la barre latérale et dans les Paramètres : **même page** (R2).
- Clé Brave cachée sous Avancé (+ interrupteur à activer) ; Google Books non saisissable : **confirmé** (R4).
- La rubrique « Budget, prix et boutiques » est la plus longue de l'application après les stats (2 952 px à 1440 px, 3 763 px à 390 px) : 3 des 6 cartes n'ont rien à régler ou font doublon.

## 3. Arborescence cible

Principes : une fonction = un emplacement principal ; les raccourcis renvoient vers cet emplacement ; pas de nouveau menu ; rien de supprimé hors décision utilisateur.

```
Ordinateur (barre latérale)                          Téléphone
[＋ Ajouter] ─ série · scanner · magasin · import (inchangé)  barre basse inchangée : Accueil · Collection · ＋ · Achats · Stats
Accueil                                               ⚙ (pastille si écarts à arbitrer) → Paramètres (8)
Collection ▸ Mes séries · Lecture · Prêts · Doublons · Idées   (inchangé)
Achats ▸ Ma liste · Envies* · Budget* · Plan d'achat · Calendrier*
Statistiques ▸ 10 sections (inchangé ; regroupement optionnel § 3.3)
── Mode magasin
── Écarts entre sources (affiché seulement si une source synchronisée existe)
── Paramètres ▸
     1. Collection et données      import · export · sauvegardes · partage (liens vers Achats)
     2. Prix et boutiques           Boutiques · Estimation · « Comment la valeur est estimée » (BnF + barème, replié)
     3. Connecteurs et clés API     interrupteurs + détails repliables · MangaCollec (→ Voir les écarts) · Clés API et jetons (Brave, Google Books, GitHub)
     4. Notifications               Discord · état e-mail
     5. Apparence                   thème · langue des résumés
     6. Compte                      mot de passe · déconnexion
     7. Aide et diagnostic          Signaler un problème (issue GitHub directe) · Télécharger le diagnostic (.zip) · Mises à jour · Installer sur le téléphone · Système et journal (repliés)
     8. Avancé                      report ⇄ (outils + à reporter) · maintenance
(*) Envies absorbe Séries suivies ; Budget est le seul endroit des réglages de budget ; Calendrier porte l'abonnement agenda.
```

### 3.1 Correspondance anciennes → nouvelles pages et justification

| Ancien emplacement | Nouvel emplacement | Justification |
|---|---|---|
| Paramètres › Budget, prix et boutiques › Budget du mois | Achats › Budget › Réglages du budget (existant) | doublon exact (R1) ; le budget se consulte et se règle au même endroit |
| Paramètres › Budget, prix et boutiques (reste) | Paramètres › **Prix et boutiques** | la rubrique ne contient plus de budget |
| Tarif BnF + Barème (2 cartes) | 1 carte repliée « Comment la valeur est estimée » dans Prix et boutiques | info utile mais non modifiable (retour utilisateur) |
| Favori « Envoyer à MangaTrack » | retiré (décision utilisateur) ; `#/capture` selon décision sur le partage mobile | R20 |
| Paramètres › Écarts entre sources (rubrique) | entrée latérale conditionnelle + bouton « Voir les écarts » dans Connecteurs › MangaCollec ; route inchangée | une seule entrée de menu (R2) |
| Avancé › Connecteurs : détail | lignes repliables dans Connecteurs | doublon (R3) |
| Avancé › Clés d'intégration (Brave) | Connecteurs et clés API › Clés API et jetons (+ Google Books, + jeton GitHub) | rubrique unique des clés (demande utilisateur) |
| Avancé › Système, Journal | Aide et diagnostic (repliés) + contenu du ZIP | informations de diagnostic, pas des réglages |
| Application et mises à jour | Aide et diagnostic | rubrique d'assistance unique ; 10 → 8 rubriques |
| Application › Feuille de route mobile | une ligne + lien `docs/MOBILE.md` | info seule (retour utilisateur) |
| Signaler un problème (rapport local + .md + e-mail + lien ticket prérempli) | Aide et diagnostic › Signaler un problème : « Créer l'issue sur GitHub » (jeton saisi dans Clés API) ; repli « Télécharger le rapport » si pas de jeton ; bouton **« Télécharger le diagnostic (.zip) »** | choix validé par l'utilisateur |
| Notifications › E-mail « Envoyer le classeur » | Collection et données › Exporter (existant) ; Notifications garde l'état SMTP | doublon (R14) |
| Achats › Séries suivies | Achats › Envies, filtre « Séries suivies » ; `#/achats/suivies` redirigé | sous-ensemble (R7) |
| Liste cadeaux (Paramètres + fenêtre Achats) | composant unique, principal dans Achats › Ma liste, lien depuis Paramètres | R5 |
| Agenda .ics (Paramètres + Calendrier) | composant unique, principal dans Achats › Calendrier, lien depuis Paramètres | R6 |
| Stats › Finances › carte Budget du mois | tuile-lien vers Achats › Budget | doublon (R9) |
| Liens `#/achats/a-completer`, `#/parametres/boutiques`, `?periode=mois` | `#/collection?q=etat:manquant`, `#/parametres/prix`, `?from=…&to=…` | liens cassés/périmés (N1-N3) |

### 3.2 Fonctionnalités conservées
Toutes les fonctionnalités de l'inventaire (AUDIT-01) restent accessibles. Seules disparitions : le **favori** (décision utilisateur) et, **si l'utilisateur le décide**, le partage mobile vers `#/capture`. Les données (prix capturés, rapports, budgets) ne sont pas touchées.

### 3.3 Option à valider : regrouper les Statistiques (P3)
10 → 6 sections : Vue d'ensemble · Collection (+ Éditions, Progression) · Lecture · Finances · Répartition (Auteurs, Éditeurs, Genres) · Temps. Gain : barre d'onglets mobile lisible ; risque : pages plus longues. Non recommandé avant d'avoir vu l'usage réel ; à décider par l'utilisateur.

### 3.4 Comparatif avant / après

| Indicateur | Avant | Cible |
|---|---|---|
| Entrées de niveau 1 (barre latérale) | 7 (+ roue en double) | 7 (Écarts conditionnel ; roue masquée sur ordinateur) |
| Sous-entrées de la barre latérale | 30 | 27 (Achats 5, Paramètres 8 ; Stats 10, ou 6 avec l'option 3.3 → 23) |
| Barre basse mobile / menu ＋ | 5 / 4 | 5 / 4 (inchangé) |
| Onglets Achats | 6 | 5 |
| Rubriques de Paramètres | 10 | 8 |
| Cartes de Paramètres (mode normal) | 23 | 19 (−Budget du mois, −Favori, −BnF/barème fusionnées, −feuille de route ; +Clés API, +Diagnostic) |
| Cartes en lecture seule non repliées | 7 | 0 (toutes repliées ou dans Aide et diagnostic) |
| Formulaires de budget | 2 | 1 |
| Endroits où saisir une clé API | 1 caché (Brave) + 0 (Google Books) | 1 rubrique, 3 clés |
| Liens internes cassés / périmés | 1 / 8 | 0 / 0 |
| Valeurs de collection différentes affichées | 2 | 1 |
| Écrans adressables | 41 | 38 (−Suivies, −Écarts comme rubrique, −Application fusionnée ; capture selon décision) |

## 4. Parcours principaux — nombre de clics

Clics = clics ou touches ; saisies et touche Entrée comptées à part ; départ : Accueil.

| Parcours | 1440 px (mesuré) | 390 px (mesuré) | Chemin | Cible | Amélioration |
|---|---|---|---|---|---|
| Ajouter une série (création manuelle) | 4 + 2 saisies | 4 + 2 saisies | ＋ › Ajouter une série › (titre, Entrée) › Créer moi-même › (tomes) › Valider | 4 | déjà court ; garde-fou « Cette série existe déjà » vu (`j-m390-ajouter-serie.png`) |
| Ajouter un tome à une série existante | 3 + 1 saisie | 3 + 1 saisie | recherche › série › tome › Marquer possédé | 3 | — |
| Rechercher un ISBN | 0 + saisie + Entrée → `#/magasin?isbn=` | idem | recherche globale | idem | — |
| Scanner un code-barres | 2 (＋ › Scanner) puis caméra | 2 | — | 2 | **non vérifié** : caméra indisponible en navigateur automatisé (« Le scan caméra n'est pas pris en charge par ce navigateur ») |
| Voir les tomes manquants | 1 (tuile Manquants) | 1 | — | 1 | — |
| Acheter en mode magasin | 3 + saisie (Mode magasin › Chercher/Entrée › J'ai acheté › Enregistrer) | 4 + saisie (＋ › Mode magasin › …) | — | 4 mobile | acceptable ; option : appui long sur ＋ = mode magasin (P4) |
| Comparer les prix d'un tome | 3 + saisie (recherche › série › tome › Où l'acheter) + défilement | 3 + saisie | — | 2 + saisie | liste boutiques unique dans le panneau (R12) supprime le défilement ; onglet « Prix » visible d'emblée |
| Consulter la collection | 1 | 1 | — | 1 | — |
| Statistiques › Finances | 2 | 2 | — | 2 | — |
| Gérer les envies | 2 | 2 | Achats › Envies | 2 | les séries suivies y sont aussi (R7) |
| Définir le budget mensuel | 1 + saisie + Enregistrer (widget → Paramètres) ; depuis Achats : 4 (Achats › Budget › Définir mon budget (défilement) › Enregistrer) | idem | — | 3 depuis Achats (formulaire ouvert sous l'en-tête quand le budget n'est pas défini) ; 2 depuis l'accueil | un seul formulaire |
| Changer de thème | 3 | 3 | ⚙ › Apparence › Sombre | 3 | — |
| Activer un connecteur | 3 | 3 | ⚙ › Connecteurs › interrupteur | 3 | — |
| Saisir la clé Brave | 4 + saisie (⚙ › Avancé › interrupteur Options avancées › Enregistrer) | 4 + saisie | — | 3 (⚙ › Connecteurs et clés API › Enregistrer) | R4 |
| Saisir la clé Google Books | impossible dans l'interface | impossible | — | 3 | R4 |
| Signaler un problème avec ticket | 4 + saisies (⚙ › Signaler › Enregistrer le rapport › Ticket GitHub, puis formulaire GitHub dans un autre onglet) — estimé (code) | idem | — | 3 (⚙ › Aide et diagnostic › Créer l'issue) | demande utilisateur |
| Arbitrer un écart MangaCollec | 1 (ordinateur) / 2 (⚙ › Écarts) | 2 | — | 1 / 3 (⚙ › Connecteurs › Voir les écarts) ou 2 via pastille | R2 |

## 5. Cohérence visuelle et ergonomique

| Thème | Constat | Preuve | Proposition | Prio |
|---|---|---|---|---|
| Boutons | Hiérarchie primaire/secondaire/fantôme cohérente (`Button` de `core/ui.js`). Exception : « Définir mon budget » d'Achats › Budget occupe toute la largeur alors qu'ailleurs les primaires sont compacts | `d1440-achats_budget.png` | aligner sur le style compact | P4 |
| Cartes | Composant `card` homogène ; titres h3 ; les cartes informatives ont le même poids visuel que les formulaires | `d1440-parametres_prix-bis.png` | repli (`details.disclosure`, déjà utilisé pour « Base complète ») pour toutes les infos | P2 |
| Modales | `Modal`, `Sheet` (tome sur mobile, filtres Stats), `confirmDialog` cohérents ; garde-fou de doublon à la création | captures `j-*` | — | — |
| Messages | Toasts homogènes ; « pensez à enregistrer » pour les boutiques (édition en 2 temps : Valider dans la modale puis « Enregistrer les boutiques ») | `parametres.js:357,378` | enregistrer à la validation de la modale | P3 |
| Chargements | Squelettes partout (`Skeleton`), dimensions stables ; rubrique Prix lente (2 appels successifs) | `parametres.js:311` | charger en parallèle (agent 2) | P3 |
| Terminologie | « Stats » (barre basse) / « Statistiques » (latérale, titre) ; « Séries suivies » (latérale) / « Suivies » (onglet) ; « Ma liste » / « liste d'achats » / « À faire » (export) ; « Mes séries » (latérale) / « Séries » ; « Mode magasin » / « magasin » ; « Paramètres » / « Réglages » (docs, ancienne ancre) | `nav.js`, `achats.js:22-27`, `achats.js:119`, `docs/utilisation.md` | glossaire unique dans `docs/DESIGN-SYSTEM.md` ; « Stats » accepté en barre basse faute de place | P3 |
| Icônes | Étoile utilisée pour Envies, Plan d'achat, Suivies, Presque complètes, Priorités, Favori, Idées réaffichées | `achats.js:22-28`, `accueil-widgets.js` | icône distincte pour Plan (ex. `list`/`sliders`) | P4 |
| Responsive | Pas de défilement horizontal parasite sur les 37 routes à 390 px (`hscroll=false`) ; onglets Achats/Stats tronqués (défilement horizontal voulu) ; bande de chiffres clés de l'accueil en carrousel (Manquants, À paraître hors écran) | `crawl-m390.json`, `dark-m390_.png` | réduire Achats à 5 onglets ; chiffres clés sur 2 lignes à 390 px (option) | P3 |
| Thèmes | Clair et sombre corrects sur Accueil, Budget, Paramètres ; pas de contraste défaillant repéré à l'œil (pas de mesure outillée) | `dark-m390_*.png` | — | — |
| Accessibilité | Lien d'évitement, `aria-current`, combobox de recherche avec `aria-activedescendant`, libellés des boutons icône, `aria-live` des toasts : présents. Champs de date affichés `mm/dd/yyyy` dans le navigateur de test (dépend de la langue du navigateur, non concluant) | `index.html`, `main.js` | audit outillé (axe) à faire par l'agent QA | — |
| Hauteur des pages | Vue d'ensemble des stats 5 383 px à 390 px ; accueil 4 190 px ; Prix 3 763 px | `crawl-m390.json` | regroupements R19, option 3.3 | P3 |

## 6. Améliorations concrètes (récapitulatif priorisé)
1. **P1** — corriger E1 (« null »), E2 (budget épuisé sans budget), E4/R11 (deux valeurs), N1 (lien `#/parametres/boutiques`) ; supprimer le doublon de formulaire budget (R1, N4) ; rubrique unique des clés API avec Google Books saisissable (R4).
2. **P2** — Envies ⊃ Suivies (R7) ; Écarts : une entrée (R2) ; Connecteurs : détail fusionné (R3) ; carte Budget retirée de Finances (R9) ; liens `a-completer` et `?periode` (N2, N3) ; boutiques en double dans le panneau tome (R12) ; Système/Journal vers Aide et diagnostic + ZIP (R17) ; BnF + barème repliés (R19) ; retrait du favori (R20) ; mise à jour de `docs/utilisation.md` (N12).
3. **P3** — composants uniques Liste cadeaux / Agenda (R5, R6) ; e-mail (R14) ; ordre des rubriques (N7) ; glossaire ; option Statistiques à 6 sections.
4. **P4** — roue masquée sur ordinateur, icônes, largeur du bouton budget, appui long ＋.

## 7. Non vérifié
- Écrans remplis de : Ma liste, Envies, Suivies, Prêts, Doublons, Idées, Plan d'achat (jeu de test incomplet, bug `tools/devdata.py:124`).
- Scan caméra, installation PWA, partage mobile (`share_target`), notifications Discord/e-mail, synchronisation MangaCollec, page publique `/gift/<jeton>`, flux `.ics`, mode hors ligne.
- Tablette (768-1279 px, rail) et 1920 px non parcourus.
- Mesure de contraste outillée et lecteur d'écran.
