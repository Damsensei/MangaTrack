# Brainstorm 3.2 — lecture en masse, fiche série, stats, Découvrir, Réglages

Entrées : demande utilisateur du 2026-11-28, audit « collectionneur » (lecture du code),
étude comparative (BetaSeries, Trakt, MyAnimeList, MangaUpdates, Goodreads, StoryGraph,
Hardcover, Letterboxd, BDGest/Bedetheque, Calibre, Libib). On reprend des **mécanismes**,
pas des interfaces.

## Ce que font les autres, et ce qu'on en retient

| Mécanisme observé | Chez | Décision MangaTrack |
| --- | --- | --- |
| « Vu cet épisode et les précédents » (appui long), recliquer annule | BetaSeries, Trakt | ✅ Mode **Lecture** de la grille de tomes : un clic sur t.N = lus 1→N ; clic sur un tome déjà lu = non lus N→fin. Annulable. |
| Possession et lecture sont deux axes séparés | BDGest, Calibre ; manque reproché à Hardcover/StoryGraph | ✅ Un tome peut être lu sans être possédé (emprunt). La grille montre les deux : remplissage = possession, coche = lu. |
| Progression en fraction « 12/20 lus · 15 possédés » | MyAnimeList | ✅ Mur de couvertures et fiche série. |
| Statut de parution distinct des états utilisateur | MyAnimeList | ✅ Déjà le cas (en cours / terminée / arrêt) ; on ne le mélange pas avec « à lire ». |
| Date de lecture au choix (maintenant / inconnue) | Trakt, Goodreads | ⏳ Backlog B-17 : date choisie lors d'un rattrapage. Aujourd'hui : date du jour, ou inconnue pour les reprises. |
| Statistiques à facettes + filtre de période | StoryGraph | ✅ Page **Statistiques** : par auteur, série, éditeur, genre, année (achats, dépenses, lectures). |
| Bilan annuel rejouable | Trakt, Hardcover | ✅ Sélecteur d'année sur la page Statistiques (calculé depuis les dates). |
| Objectif annuel souple | Goodreads (le « en retard » démotive) | ⏳ B-03 objectifs, ton neutre. |
| Libraires déclarés une fois, affichés partout | Letterboxd | ✅ Boutiques des Réglages réutilisées dans Découvrir et la fiche tome. |
| Réglages en rubriques nommées | Letterboxd | ✅ 5 rubriques : Ma collection, Prix et boutiques, Alertes, Connecteurs, Compte et appareil. |
| Thème auto / clair / sombre appliqué avant affichage | (StoryGraph critiqué pour le flash blanc) | ✅ Livré : bouton dans l'en-tête, script dans `<head>`. |

## Irritants retenus (audit) et traitement

| Écran | Irritant | Traitement 3.2 |
| --- | --- | --- |
| Mur | badge « −N » cryptique, pas d'état de lecture | libellés clairs + « lus x/y » + filtre lecture |
| Fiche série/édition | deux grilles différentes, « lu » invisible, champ numérique « lu jusqu'au tome » | une grille par édition, mode Collection / Lecture, clic façon BetaSeries |
| Fiche tome | pas de bouton « Lu » | bouton Lu / Non lu |
| Réglages | 14 cartes à plat, MangaCollec à 4 endroits, Discord coupé en deux | 5 rubriques, chaque réglage à un seul endroit |
| Découvrir | « Chercher en France » = Google site:mangacollec | fiche découverte : résumé, infos, où acheter, liens ; plus de Google |
| Prix | « bloqué » alors que le lien marche | « Voir les offres ↗ » pour les sites qui refusent les robots ; « N offres dès X € » quand l'aperçu est possible |
| Recherche | pas de `lu:`, `note:`, `prete:` | ajoutés à la syntaxe et aux filtres |

## Écarté (et pourquoi)
- Simuler un navigateur pour lire les prix des sites qui refusent les robots : conditions
  d'utilisation, et inefficace (défis JavaScript). Le lien direct reste la voie fiable.
- Badges / gamification : hors du besoin « décider vite » du collectionneur.
