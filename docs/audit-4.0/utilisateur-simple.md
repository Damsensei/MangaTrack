# Audit 4.0 — utilisateur-simple (collectionneur occasionnel, sans compétence informatique)

## 1. Ce qui a été réellement testé
- Serveur isolé port 8823 (MangaTrack 3.3 · 92f1d28140), Playwright Chromium headless.
- Profil `vide` puis `petit`, largeur 390 px surtout, puis 1440 px (accueil, Liste & budget, fiche série, mode magasin).
- Les 8 tâches ont été faites en cliquant. Captures dans `tests/e2e/screenshots/avant/utilisateur-simple/` (00 à 53).
- Pas testé : la caméra (scan du code-barres), parce que Chromium headless n'a pas de caméra.

| # | Tâche | Clics / écrans | Résultat ressenti |
|---|---|---|---|
| 1 | Collection vide | 0 | Clair : un message et deux boutons (01). |
| 2 | Ajouter une série (t.1-5) puis le t.6 | 6 clics + 1 formulaire de 10 champs ; t.6 : 3 clics + défilement | Réussi, mais j'ai hésité à 4 endroits (03-12). |
| 3 | Ce que je possède / ce qui me manque | 0-1 | Bien sur l'accueil, mais les chiffres se contredisent (voir P1). |
| 4 | Quoi acheter, combien il me reste ce mois-ci | 1 clic (tuile Budget) | Le montant restant est bien visible. L'écran est trop chargé (33, 51). |
| 5 | Marquer les tomes 1-3 comme lus | 3 clics | Très bien (16). |
| 6 | Prochaines sorties | 0 (accueil) | Bien, mais 5 sorties sur l'accueil et 3 dans l'onglet Sorties (34). |
| 7 | En librairie : ISBN et budget | 3 clics, onglet caché | Le panier est excellent (37). La recherche par ISBN dans la collection échoue (38). |
| 8 | Changer le budget | 3 actions | Facile à faire. Difficile à trouver (absent des Réglages). |

## 2. Problèmes

| Prio | Écran | Problème | Preuve | Proposition |
|---|---|---|---|---|
| P0 | Collection, recherche | La barre affiche « Rechercher un titre, un auteur, un ISBN… ». Je tape l'ISBN d'un tome que je possède : « Aucune série ne correspond » et toutes les catégories passent à 0. Ça ne marche qu'en mode « Tomes ». En librairie, je conclus que je n'ai pas le tome. | 38 ; essai avec 9794944899549 | Une recherche ISBN doit toujours ouvrir le tome trouvé, quel que soit le mode d'affichage. |
| P0 | Fiche tome | Le bouton « ✓ Je l'ai » est en bas, sous 8 liens de boutiques, « Prix relevés », « Relever les prix » et un texte sur les « anti-robot ». C'est pourtant l'action principale. Le bouton existe aussi en double plus bas (« ＋ Je l'ai (avec prix, état…) »). | 10, 11 | Mettre l'état et le bouton « Je l'ai / Lu » tout en haut, et le reste en « Acheter ». Un seul bouton. |
| P1 | Accueil, budget | Le budget est déjà à 60 € alors que je ne l'ai jamais saisi. On présente comme réel un chiffre inventé. | 07, 30 | Afficher « Définir mon budget » tant que l'utilisateur ne l'a pas saisi. |
| P1 | Achats (390) | « Prix » et « Mode magasin » sortent de l'écran. Les onglets défilent sans aucun indice : je n'ai pas trouvé le mode magasin par les onglets. | 33 (bord droit ≈ 451 et 583 px pour un écran de 390) | Mettre le mode magasin en gros bouton (c'est la tâche en librairie) et limiter les onglets à 3. |
| P1 | Ajout de série | « catalogue connu », « AniList (si activé) ». Le bouton « Chercher sur AniList » est proposé même désactivé, puis répond « Connecteur « AniList » désactivé (Réglages → Sources et connecteurs) ». Il y a 2 boutons « créer à la main », et le second ne pré-remplit pas le titre. | 03, 04, 05b | Une seule recherche, avec un seul choix « Créer moi-même » pré-rempli. Cacher les sources désactivées. |
| P1 | Formulaire de création | 10 champs, dont « ISBN du tome 1 », « Couverture (lien https) », « Arrêt de commercialisation ». Je ne connais pas le nombre de « tomes parus en France » (champ obligatoire). | 04, 06 | Garder 3 champs (titre, nombre de tomes, tomes possédés « 1-5 ») et ranger le reste dans « Plus ». |
| P1 | Chiffres incohérents | Dragon du Sabre est « ↻ À jour 10/10 · +2 » mais compte parmi les « Séries complètes 0/6 ». One Piece (5/107) figure dans « Presque complètes » avec 102 tomes manquants. Le badge Sorties indique 5 alors que la page en liste 3. | 30, 31, 07, 34 | Une seule définition de « complète », « à jour » et « presque », expliquée en une phrase. Les badges doivent donner le même compte que la page. |
| P1 | Liste & budget | Un seul écran contient tout : 5 cartes, le plan d'achat avec 4 stratégies, « Écartés », « Comparer les stratégies », le prévisionnel 12 mois (11 mois à 0), la liste cadeaux, les budgets annuel, exceptionnel, par série et report. La vraie **liste d'achats** est tout en bas. | 33, 51 | En haut, le reste à dépenser et ma liste. Plan, prévisionnel et cadeaux dans des pages à part. |
| P1 | Fiche série | Les numéros de la légende (1 possédé, 2 manquant, 3 à paraître…) ressemblent aux tomes. J'ai touché le « 3 » de la légende en croyant marquer le tome 3, et il ne s'est rien passé. | 14, 15 | Une légende avec des couleurs sans chiffres, ou affichée seulement dans l'aide. |
| P2 | Fiche série / édition | On passe de la série à l'« édition » et c'est le même écran, avec « Fiche › » et « ← Série et univers ». Je ne sais plus où je suis. | 09, 12 | Supprimer le niveau « édition » quand il n'y a qu'une édition. |
| P2 | Jargon | « addon » dans le message « Collection mise à jour (dans l'addon) », « Possédé (saisi ici) », « ↺ Comme la source », « univers », « Connecteurs », « Strict », « Reporter le reste », « Engagé », « tomes suivis du mois », « Écartés », « ★ Intégrales », « À jour », « Éditions / Tomes », « ⇄ » (reste caché). Aide de recherche : `editeur: note>7 prete:oui`. | 11, 31, 33 | Remplacer par des mots du quotidien et réserver la syntaxe avancée aux experts. |
| P2 | Mode magasin | Le texte dit « scannez », mais il n'y a pas de bouton caméra sur l'écran (seulement un champ ISBN). « J'ai acheté ces tomes » enregistre le prix estimé (7,20 €) sans demander le prix payé. | 35, 37, 53 | Un gros bouton caméra, et le prix payé modifiable au moment de valider. |
| P2 | Accueil | Les liens se répètent : « Statistiques par auteur… », « Statistiques détaillées », « Ma lecture → », ainsi que les onglets Lecture et Statistiques de Collection. | 30, 50 | Un seul accès. |
| P2 | Fiche série | Sur une série locale : « Aucune correspondance AniList trouvée : la coller ci-dessous ». | 52 | Masquer pour un utilisateur sans connecteur. |
| P2 | Achats › À compléter | La grille complète des 107 tomes, avec la légende « lu », apparaît sur un écran consacré aux achats. | 20-achats | N'afficher que les tomes manquants, sous forme de liste. |

## 3. À supprimer, fusionner ou déplacer
- **Supprimer** : le bouton AniList quand il est désactivé ; le doublon « Créer la série à la main » ; le doublon « Je l'ai » ; la légende chiffrée ; « Comme la source », « saisi ici » et « addon » ; le budget fictif de 60 €.
- **Fusionner** : la série et l'édition unique en un seul écran ; les 3 liens Statistiques en un seul ; « À compléter » et la liste d'achats.
- **Déplacer** : le budget vers un réglage visible (« Mon budget ») en gardant la tuile de l'accueil ; le mode magasin hors des onglets (gros bouton dans Achats et dans ＋) ; le plan d'achat, le prévisionnel 12 mois et la liste cadeaux vers une sous-page « Avancé » ; les liens boutiques et les relevés de prix sous « Acheter » dans la fiche tome.

## 4. Ce qui m'a plu
- L'écran de collection vide est clair, et le menu ＋ est très lisible (Scanner, Ajouter une série, Mode magasin, Importer).
- Le champ « Tomes possédés : ex. 1-5, 7 » est malin.
- L'onglet Lecture (« touchez le dernier tome lu ») est parfait : 3 clics.
- Le panier du mode magasin : « Déjà possédé » en orange, « Il vous manque », et le « Budget restant après » affiché tout de suite (37).
- L'accueil met l'essentiel en tuiles : valeur, budget, sorties avec date, séries presque complètes. La tuile Budget mène directement au réglage, et le changement est confirmé (« Budget enregistré »).
- La version 1440 px est aérée et lisible (50).

## 5. Cinq recommandations pour la refonte
1. **La fiche tome commence par l'action.** En haut : « Je l'ai », « Lu », et le prix payé. Les boutiques et les relevés de prix passent en dessous, repliés. Aujourd'hui, la tâche la plus fréquente demande de défiler.
2. **Une recherche qui trouve toujours.** Un ISBN ou un titre doit afficher le tome ou la série, quel que soit le mode d'affichage. En librairie, une réponse fausse comme « Aucune série » fait acheter des doublons.
3. **Le mode magasin en accès direct.** C'est le scénario téléphone par excellence. Il faut un bouton visible dans Achats, plus la caméra et le prix payé sur le même écran, pas un 5e onglet hors de l'écran.
4. **Des chiffres honnêtes et cohérents.** Pas de budget inventé. Une seule définition de « complète », « à jour » et « presque complète » (sans One Piece 5/107). Des badges qui donnent le même nombre que la page. Signaler les prix estimés une seule fois, pas à chaque ligne.
5. **Un niveau simple et un niveau avancé.** Retirer le vocabulaire technique (édition, univers, connecteur, AniList, engagé, strict, report, stratégies, syntaxe `champ:`) de l'écran par défaut. Le budget se résume à « Il me reste X € » et ma liste ; le reste passe en « Avancé ».
