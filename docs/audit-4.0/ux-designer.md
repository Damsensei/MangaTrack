# Audit 4.0 — UX/UI designer

## 1. Ce qui a été réellement testé
- Profils `complexe` (570 tomes, 40 séries) puis `grand` (4 515 tomes, 260 éditions), serveur isolé port 8821, Chromium headless (Playwright).
- 11 vues (accueil, collection + modes Couvertures/Liste/Éditions/Tomes, lecture, stats, manquants, sorties, liste & budget, prix, magasin, découvrir, réglages), fiches série/édition/tome (modales), ajout rapide, bascule Collection/Lecture dans les fiches, retour navigateur, conservation du défilement, temps de rendu et taille DOM (`grand`).
- Largeurs 390, 768, 1440, 1920 : 74 captures dans `tests/e2e/screenshots/avant/ux-designer/` (`vue-largeur.png`, `collection-<mode>-*`, `fiche-*`, `grand-collection-*`) et mesures dans `metrics.json` (hauteur, débordements, cibles tactiles < 36 px, erreurs JS).
- Aucune erreur JS relevée. Non testé : scan caméra réel (BarcodeDetector absent en headless), thème sombre, profils vide/petit.

## 2. Problèmes
| Prio | Écran | Problème | Preuve | Proposition |
|---|---|---|---|---|
| P0 | Fiches série/édition, mode « Lecture » | Les tomes possédés non lus (40-42) restent **verts pleins** comme les lus ; seule une pastille ✓ de 12 px distingue « lu ». La légende utilise la même couleur pour « possédé » et « lu ». | `fiche-edition-lecture-1440.png`, `fiche-serie-390.png` | En mode Lecture : lu = plein vert + ✓, possédé non lu = contour neutre, manquant = pointillé ; jeu d'états unique (7 états) avec icône + forme + couleur. |
| P0 | Toutes les fiches | La fiche n'a pas d'URL : clic sur une carte → hash inchangé ; **Retour navigateur quitte l'app** (URL → `/`) et laisse la modale ouverte. Bloquant sur Android. | test `cap2.py` : `#collection` → back → `/`, dialog open | Fiche = page `#/serie/<id>` ; modale réservée aux actions courtes. |
| P0 | Collection → fiche → fermeture | Défilement non conservé : 2 500 → 1 202 px (complexe, 390), 3 000 → 5 396 px (grand) ; tout changement de hash fait `scrollTo(0,0)`. | `app/static/app.js:1792`, `metrics.json` (`scroll-*`) | Mémoriser par vue {scroll, filtres, recherche, mode} et restaurer au retour. |
| P1 | Fiche tome (possédé) | Premier bloc visible = « Où l'acheter » (8 liens boutique) pour un tome **déjà possédé** ; « Mon exemplaire » et « Lu » sous la ligne de flottaison (~1 900 px de contenu à 390). | `fiche-tome-390.png` | Ordonner selon l'état : possédé → exemplaire/lecture ; manquant → acheter/prix. |
| P1 | Navigation | Statistiques et Lecture rangées sous « Collection » ; Mode magasin, Prix et Sorties sous « Achats » (5 sous-onglets, « Mode magasin » hors écran à 390) ; Prêts et Calendrier des sorties dans Réglages ; Import dans Réglages via le bouton « + ». | `reading.js:5-8`, `app.js:1656`, `magasin-390.png`, `reglages-1440.png`, `app.js:1689` | Voir §5. |
| P1 | Mode magasin | Seulement un champ ISBN ; scan visible seulement si BarcodeDetector ; **pas de recherche par titre**, alors que « Prix » a recherche titre + bouton Scanner. Deux outils concurrents pour « je l'ai ? ». | `magasin-390.png`, `boutiques-390.png`, `store.js:27` | Un seul « Mode magasin » : recherche titre/ISBN/scan, verdict immédiat « possédé / manquant / budget restant ». |
| P1 | Liste & budget | Tableau = formulaire par ligne (select statut + 3 boutons + 3 inputs) ; libellés coupés sur 4 lignes ; 140 cibles. Effet back-office. | `todo-1440.png` | Lignes compactes (couverture, titre, prix, état) + actions groupées ; édition en panneau. |
| P1 | Manquants | 625 cibles < 36 px à 390 (pastilles de tome ~28 px) ; page de 9 000 px. | `metrics.json` `manquants-390` | Vue « par série » repliée par défaut, pastilles 40 px, action « tout à la liste » en tête. |
| P1 | Accueil | 4 tuiles chiffrées non cliquables, « Statistiques détaillées » en accordéon (doublon de Stats), 2 boutons texte orphelins en bas ; couvertures vides dans « Derniers ajouts ». | `accueil-1440.png`, `accueil-390.png` | Accueil à widgets actionnables (§8), plus aucune stat détaillée. |
| P1 | Statistiques | 2 cartes seulement (tableau auteur + graphique année) ; graphique à 2 barres occupant 300 px ; aucun filtre période/série/éditeur ; tableau 10 colonnes illisible à 390. | `stats-1440.png`, `stats-390.png` | Espace Stats dédié à onglets + filtres globaux. |
| P2 | Collection | Tri = `select` natif pleine largeur (1 250 px) ; filtres repliés derrière « ▸ Filtres » ; barre de progression = possession seule, lecture en pastille « Lus 39 ». | `collection-1440.png` | Barre outil compacte (recherche, tri, filtres en tiroir, mode, densité) ; double progression. |
| P2 | Grand écran | 1440 et 1920 identiques (conteneur ~1 250 px) : 1920 n'apporte rien, même en grille. | `metrics.json` | Grille fluide jusqu'à 1 680 px, colonnes selon densité. |
| P2 | Barre haute mobile | Pas de recherche globale (seulement dans Collection) ; ⚙ et ◐ en glyphes ~36 px ; bouton thème en premier plan (rarement utile). | `accueil-390.png` | Recherche globale, thème dans Paramètres. |
| P2 | Découvrir | Écran vide tant qu'on n'a pas lancé « Analyser » ; jargon (« profil de lecteur », « 1 série/s »). | `suggestions-1440.png` | Lancer l'analyse en tâche de fond, afficher d'abord « même auteur/univers » (local). |

Performances (`grand`) : rendu des vues ≈ 0,4–0,55 s, 1 300–2 100 nœuds (pagination « voir plus » efficace), recherche ≈ 0,4 s. Acceptable ; le problème est la longueur (40 000 px en mode Tomes à 390), pas la vitesse.

### Nombre d'actions par tâche clé (mesuré/compté)
| Tâche | Actuel | Cible |
|---|---|---|
| Ajouter un manga | + → Ajouter une série → saisir → choisir → valider : 5 | + → saisir → valider : 3 |
| « Je l'ai ? » en librairie | Achats → défiler sous-onglets → Mode magasin → ISBN → Ajouter : 5 (sans titre) | Bouton Magasin (barre) → scan/titre : 2, verdict immédiat |
| Marquer lu | Collection → carte → Lecture → tome : 4 (+ ambiguïté couleur) | Carte → « Lu jusqu'au t.N » (action rapide) : 2 |
| Acheter (manquant → reçu) | Achats → À compléter → À la liste → Liste & budget → Commander → formulaire → Reçu : 7 | Fiche/carte → « Acheté » (prix pré-rempli) : 2 ; ou panier → « Commandé » |
| Voir mon budget | Achats → Liste & budget : 2 (tuile accueil non cliquable) | Widget accueil → tap : 1 |

## 3. Supprimer, fusionner, déplacer
- **Supprimer** : accordéon « Statistiques détaillées » et liens « Statistiques… → / Ma lecture → » de l'accueil ; bouton thème de la barre ; texte d'aide permanent en tête des pages (« Touchez un tome pour sa fiche ») → infobulle/légende unique ; mode collection « Éditions » (redondant avec Liste groupée).
- **Fusionner** : Prix + Mode magasin + Scanner (ajout rapide) → un seul outil « Magasin / Scanner » ; À compléter + Sorties → « À acheter » avec filtre (manquants / à paraître / précommandes) ; fiche série + fiche édition → une page série avec onglet par édition.
- **Déplacer** : Lecture → Bibliothèque (filtre « à lire » + onglet de la fiche) et Stats › Lecture ; Statistiques → menu principal ; Prêts → Bibliothèque (état « prêté ») ; Calendrier des sorties (flux ICS) → Sorties ; Import → Paramètres › Données mais aussi « + Ajouter » sans détour ; Budget → Achats › Budget (onglet premier).

## 4. Cinq recommandations majeures
1. **Fiches en pages routées** (`#/serie/<id>`, `#/tome/<id>`) : règle les P0 retour/URL, permet le partage, le rechargement et la conservation du contexte ; les modales deviennent rares donc lisibles.
2. **Un langage d'état unique** (7 états, icône + forme + couleur + légende) appliqué partout : pastilles de tome, cartes, listes, magasin. Le vert ne signifie qu'une chose par mode.
3. **Navigation par intention, 5 entrées** (§5) avec recherche globale et « + » contextuel ; plus de sous-onglets cachés hors écran.
4. **Restauration d'état systématique** (filtres, recherche, mode, densité, défilement) par vue, en mémoire + `sessionStorage` ; filtres nommés sauvegardés.
5. **Accueil assistant + Achats orientés décision** : chaque chiffre est un widget cliquable qui mène à l'action ; plan d'achat et budget au même endroit, lignes compactes au lieu de formulaires.

## 5. Architecture de navigation cible
Barre basse mobile (5) / barre latérale desktop : **Accueil · Bibliothèque · Achats · Sorties · Stats**. Barre haute : recherche globale (titres, auteurs, ISBN, commandes), « + » (scan, série, import), Magasin (icône scan), avatar → Paramètres. « Découvrir » = onglet de Bibliothèque et widget accueil (usage peu fréquent).

| Menu | Sous-sections | Fonctions actuelles reprises |
|---|---|---|
| Accueil | widgets | tuiles accueil, bientôt en rayon, presque complètes, derniers ajouts |
| Bibliothèque | Séries · Tomes · À lire · Prêts · Découvrir · Collections perso | collection (4 modes), lecture, prêts (réglages), suggestions |
| Achats | Budget & plan · À acheter · Liste/Panier · Commandes & précommandes · Prix | liste & budget, manquants, todo, boutiques, plan d'achat, liste cadeaux |
| Sorties | Calendrier · À paraître suivis · Flux ICS | sorties, calendrier (réglages) |
| Stats | Vue d'ensemble · Collection · Lecture · Finances · Auteurs/Éditeurs/Genres · Temps | stats, stats accueil |
| Paramètres (avatar) | Compte · Apparence · Données (import/export/sauvegardes) · Prix & boutiques · Connecteurs · Alertes · Avancé (API, intégrations) | réglages actuels |
| Magasin (plein écran) | scan rafale, titre, panier, verdict budget | mode magasin + prix + scanner |

## 6. Fiche manga en page dédiée
- URL `#/serie/<id>` (option `?ed=<edition>&tab=tomes`), retour = historique (contexte bibliothèque restauré) ; tome : `#/serie/<id>/tome/<n>` en panneau latéral desktop / feuille mobile.
- **En-tête** : couverture, titre + titres alternatifs, auteurs, éditeur, statut de parution, genres ; deux barres (possédé x/y, lu x/y) ; prochaine sortie.
- **Actions rapides** (barre collante en bas sur mobile) : + Ajouter tome(s) · Lu jusqu'à… · À la liste / Acheté · Priorité ★ · Suivre/Ne plus suivre · ⋯ (précommander, gérer édition, corriger la source).
- **Onglets** : Tomes (grille par édition, sélecteur Collection/Lecture, sélection multiple) · Éditions & coffrets (simple, collector, coffrets, doublons) · Achats (historique, dépensé, coût pour compléter, précommandes) · À propos (synopsis, AniList, séries associées, univers) · Notes (note, avis, emplacement).
- Modales seulement pour : saisir un achat, confirmer « Je ne l'ai plus », prêter.

## 7. Bibliothèque
- Barre : recherche · tri · Filtres (tiroir : état, lecture, éditeur, genre, statut, suivi, prix) · filtres sauvegardés (puces nommées) · mode · densité (S/M/L).
- **Modes** : Immersive (grandes couvertures, 2 col. mobile / 6-8 desktop) · Grille (défaut, 3/8-10 col.) · Compacte (couverture 48 px + ligne) · Liste détaillée (progressions, manquants, prochaine sortie, prix restant) · Tableau (colonnes choisies, tri, export, actions groupées ; desktop).
- **Carte type** : couverture, badge d'état (complète / manque N / à jour / prêté), titre, double barre possédé/lu, « t.N le 12 déc. » si sortie ; appui long = sélection.
- Chargement progressif par tranches de 60 (fenêtrage au-delà de 1 000) ; actions groupées en barre flottante (marquer lu, à la liste, suivre, collection perso).
- État conservé par vue (mode, densité, filtres, recherche, défilement, élément focalisé) ; retour depuis la fiche = même position, élément mis en surbrillance.

## 8. Accueil à widgets
Réordonnables, masquables (« Personnaliser »), chacun cliquable :
| Widget | Répond à | Action |
|---|---|---|
| Budget du mois | Combien puis-je encore dépenser ? (payé / engagé / restant, alerte dépassement) | → Achats › Budget |
| Quoi acheter | Les 3-5 tomes prioritaires du plan, avec la raison | Ajouter au panier / tout ajouter |
| Bientôt en rayon | Sorties des 30 jours suivis, précommandes | Précommander / → Sorties |
| Presque complètes | Séries à 1-2 tomes de la fin, coût | → À la liste |
| À lire ensuite | Prochain tome possédé non lu par série en cours | « Lu » en un tap |
| Commandes en attente | Ce qui doit arriver, retards | Marquer reçu |
| Derniers ajouts | Ce que j'ai acheté récemment | → fiche |
| Prêts en cours | Qui a quoi depuis quand | Rendu |
| Découvrir | 3 suggestions locales (auteur/univers) | → fiche / À la liste |
| Progression | Objectif annuel (tomes lus / complétées) — chiffre unique, détails dans Stats | → Stats |
