# Mission « Refonte 4.0 » — résumé fidèle de la demande (2026-11-29)

À lire par tous les agents avant d'intervenir. Demande complète de l'utilisateur, condensée.

## Objectif
Une **vraie refonte** (pas seulement CSS / couleurs / quelques boutons) : application moderne,
cohérente, intuitive, performante, agréable au quotidien. L'interface actuelle n'est pas une
contrainte : menus, navigation, structure des pages, composants, présentation des mangas, fiches
séries, tableaux de bord, statistiques, collection, achats, budget, identité visuelle, architecture.

## Équipe (agents réellement sollicités, qui challengent au lieu de confirmer)
Product Owner · Architecte · Dév senior backend · Dév Web senior · DevOps · SecOps ·
Utilisateur simple (débutant, non technique) · Utilisateur avancé (milliers de tomes, éditions,
coffrets, collectors, doublons, précommandes, occasion, prêts, budget mensuel/annuel, objectifs) ·
Utilisateur geek (automatisations, API, imports/exports, sauvegardes, notifications, auto-hébergement,
extensibilité — sans imposer cette complexité aux autres) · UX/UI designer · Graphiste/DA · QA.

## Méthode
Exploration → audits indépendants en parallèle → confrontation → problèmes/opportunités →
conception → plan → implémentation (périmètres de fichiers disjoints) → tests → nouvelle analyse
par les profils utilisateurs → corrections → validation finale → livraison Git.
Audit **dans un navigateur**, sur des jeux de données : vide, 50 tomes, 500 tomes, 2 000–5 000 tomes,
collection complexe (collectors, coffrets, éditions). Captures **avant / après**.

## Exigences fonctionnelles
1. **Tomes : possession ≠ lecture.** En mode lecture, seuls les tomes **lus** sont verts. États
   distincts et harmonisés partout, pas seulement par la couleur (icônes, bordures, légende) :
   lu · possédé non lu · manquant · commandé · précommandé · non paru · prêté.
2. **Statistiques centralisées** dans un espace dédié : vue d'ensemble, collection, finances,
   lecture, auteur, éditeur, genre, édition, temporel, progression ; filtres période / série /
   éditeur / catégorie. Accueil = widgets seulement, sans duplication.
3. **Fiche manga = page dédiée** (URL propre, bouton retour, filtres de la collection préservés),
   sections/onglets : couverture, titres alternatifs, auteurs, éditeur, synopsis, genres, statut,
   progression collection + lecture, tomes possédés/manquants, éditions, coffrets/collectors,
   prochaines sorties, historique d'achats, dépenses de la série, coût pour compléter, séries
   associées, notes. Actions rapides : ajouter un/plusieurs tomes, marquer lu, à la liste
   d'achat, indiquer un achat, priorité, suivre/ne plus suivre, gérer une édition, précommander.
   **Modales réservées** aux actions courtes / confirmations / formulaires simples.
4. **Bibliothèque** pour 10 à 5 000 tomes : modes immersive, grille, compacte, liste détaillée,
   tableau ; densité réglable ; carte = couverture, titre, progression possession et lecture,
   manquants, statut, prochaine sortie. Recherche, tris, filtres combinés et **sauvegardés**,
   collections personnalisées, favoris, actions groupées, chargement progressif, performances ;
   **position de défilement, filtres et recherche préservés** au retour d'une fiche.
5. **Navigation générale** repensée (piste : Accueil, Collection, Achats, Sorties, Découverte,
   Statistiques, Paramètres — à arbitrer). Fonctions techniques accessibles sans encombrer.
   Pas deux applications : avancé disponible à la demande.
6. **Accueil = assistant** : quoi acheter, prochaines sorties, manquants, presque complètes,
   reste à dépenser, engagé, reste à lire, priorités, dernières évolutions. Widgets
   **personnalisables, réordonnables, masquables**, chacun exploitable ou actionnable.
7. **Achats & budget** = valeur ajoutée majeure : budget mensuel/annuel, payé, engagé,
   précommandes, sorties, prévisionnel, coût de complétion, objectifs, priorités, listes de
   courses, paniers simulés, comparaison de prix, lots, frais de port, occasion, historique,
   alertes de dépassement ; plan d'achat **intelligent et explicable**. Calculs vérifiés ;
   ne jamais confondre prix public, prix estimé et montant dépensé ; aucune double comptabilisation.
8. **Nouvelles fonctionnalités** évaluées par valeur / fréquence / maintenance / ergonomie :
   univers, complétion, objectifs, scan ISBN, mode magasin/convention, recommandations, listes
   et collections virtuelles, emplacements, prêts, reventes, doublons, éditions limitées,
   challenges de lecture, factures, valorisation, inventaire assurance, portabilité, hors ligne.
   Développer le pertinent, documenter le reste.
9. **Design system** et identité propre (pas un back-office) : palette, sémantique, typo,
   espacements, titres, boutons, cartes, badges, formulaires, tableaux, graphiques, navigation,
   chargement, états vides, erreurs, notifications, interactions, thèmes clair/sombre.
   Univers manga via les couvertures et la navigation, sans surcharge.
10. **Mobile réel** : tactile, boutons, fiches, recherche, scan, filtres, magasin, budget, ajouts
    rapides, actions groupées. En librairie : « je l'ai déjà ? » et « ça rentre dans mon budget ? » immédiatement.
11. **Autonomie** : aucune dépendance externe obligatoire (MangaCollec, AniList = connecteurs) ;
    collection, achat et budget fonctionnent connecteurs coupés. Aucune API payante.

## Tests avant livraison
Démarrage, auth, création de collection, ajout série/tomes, possession vs lecture, fiche manga,
filtres préservés au retour, éditions, budget, commandes/précommandes, stats, import/export,
connecteurs désactivés, restauration, migrations, mobile, **performance grosse collection**,
**image Docker**. Playwright à **390, 768, 1440, 1920 px** ; erreurs JS, erreurs réseau,
débordements. Ne jamais annoncer un test non exécuté.

## Déploiement & Git
Semaphore déploie `main` (dépôt DMS-PROD) via `ANSIBLE/playbooks/docker/projects/mangacollec-addon`.
Vérifier compose, volumes, migrations, sauvegardes, healthchecks, retour arrière ; ne pas
déclencher la production. Commits cohérents, push autorisé (pas de force push, pas de suppression
de branche, pas de contournement de protection). Ne pas pousser une version avec régression critique.

## Compte rendu final attendu
Problèmes initiaux, agents utilisés, décisions, fonctionnalités ajoutées/améliorées, changements
graphiques, captures avant/après, résultats réels des tests, non résolu, limites, migrations,
commits, branche, dernier hash, état CI, précautions de déploiement.
