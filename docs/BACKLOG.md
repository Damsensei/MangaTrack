# Backlog (priorisé)

Légende : P0 bloquant · P1 important · P2 confort. Chaque élément a un critère vérifiable.

> **Demandes 4.1 (30/11/2026)** : voir `docs/BESOINS-4.1.md` (prix et valeur, envies par priorité, démographie, fiche façon BetaSeries, couvertures par tome, sources externes) et l'étude `docs/RECHERCHE-SOURCES-4.1.md`.

| Id | Prio | Élément | Critère d'acceptation | Motif du report |
| --- | --- | --- | --- | --- |
| ~~B-01~~ | ✅ | Mode magasin — livré en 3.1.0 / convention : scan ISBN en rafale, panier du jour, total et impact budget en direct | scanner 5 ISBN fictifs → panier avec « déjà possédé / commandé », total, reste du budget ; testé en 390 px | le scanner et la simulation de panier (`/api/plan` `cart`) existent ; reste l'écran dédié |
| ~~B-02~~ | ✅ | Actions groupées par plage — livré en 3.1.0 ; (« posséder t. 3-12 ») depuis la fiche édition | une saisie « 3-12 » marque 10 tomes, un seul enregistrement dans ⇄ | `parse_numbers` prêt, interface à faire |
| B-17 | P1 | Date de lecture au choix lors d'un rattrapage (maintenant / date de sortie / inconnue) | « Lu jusqu'ici » propose la date ; stats par année justes | demande d'interface dédiée |
| B-18 | P2 | Fiche « Auteur » (possédés, lus, manquants, séries non commencées) | clic sur un auteur → fiche | données prêtes (`/api/stats`) |
| B-03 | P1 | Objectifs par série / édition / univers (compléter N séries, budget annuel) | objectif créé, progression affichée à l'accueil | après budget |
| B-04 | P1 | Lecture des coffrets MangaCollec (contenu, prix) | coffrets possédés affichés avec leurs tomes | structure du store MangaCollec non vérifiée sur données réelles |
| B-05 | P1 | Alertes internes et Discord « prix cible atteint » | relevé ≤ cible → une alerte dédoublonnée | dépend du connecteur boutiques activé |
| B-06 | P2 | Liste des exemplaires « à vendre » + export prêt à publier ; prix conseillé | export CSV des copies `a_vendre` | statut déjà géré (`copies`) |
| B-07 | P2 | Cache local facultatif des couvertures (aucune requête navigateur externe) | réglage activé → `img-src 'self'` possible | volumétrie / droits des images à évaluer |
| B-08 | P2 | Inventaire assurance (PDF : valeur, ISBN, photos) | PDF généré hors ligne | photos non gérées |
| B-09 | P2 | Photos d'exemplaire (stockage local) | upload borné, servi authentifié | stockage et sauvegarde à concevoir |
| B-11 | P2 | Web Push | notification reçue sur mobile installé | nécessite HTTPS réel + clés VAPID |
| B-12 | P2 | Sauvegarde WebDAV/Nextcloud native | sauvegarde nocturne déposée et rétention appliquée | secret à fournir par l'utilisateur |
| B-13 | P2 | Étagère virtuelle par emplacement | vue triée par `location` avec trous | après emplacements multiples (`copies`) |
| B-14 | P2 | Découper `app.js` (~1 780 lignes) | modules < 600 lignes, E2E verts | dette, sans impact utilisateur |
| B-15 | P2 | Modifications hors ligne supplémentaires (exemplaires, commandes) | mises en file et rejouées | file limitée aux actions simples pour l'instant |
| B-16 | P2 | Recommandations locales sans AniList (auteurs, genres, éditeurs de la collection) | idées affichées connecteurs coupés | algorithme existant dépend d'AniList pour « fans aiment aussi » |

Réalisé dans ce lot : voir `CHANGELOG.md` 3.0.0 et `docs/PROGRESS.md`.

## Demandes utilisateur après la reprise v4

- Recherche hors collection (ex. Naruto Two Blue Vortex) : proposer un ajout à la liste d’achats et les offres des boutiques configurées. Première version disponible dans Ajouter et Mode magasin. Un titre libre peut être ajouté sans créer la série. Un tome connu par ISBN conserve sa référence. Pour la suite, proposer le choix du tome et de l’édition depuis les résultats catalogue par titre, et permettre de rattacher un article libre à un tome identifié.
- Possession d’un tome supérieur (ex. tome 22) : proposer de cocher ensemble le tome choisi et les précédents manquants de la même édition, après action explicite. Première version dans le panneau du tome. Conserver la distinction possession/lecture et réserver toute écriture comptable au parcours d’achat. Étendre la proposition à l’achat et à la réception, avec validation des cas multiéditions et des commandes.
- Recherche universelle : la barre globale affiche ensemble les résultats de collection et du catalogue local, avec accès à la fiche sans suivre la série. La fiche hors collection permet de choisir un tome et son édition avant comparaison ou ajout à la liste d’achats. AniList complète les résultats à la demande si le connecteur est actif. Pour la suite, vérifier les correspondances des éditions françaises à partir des fiches externes.

- Retrait d’une série depuis sa fiche. Après confirmation, elle disparaît de la collection et sa fiche reste accessible depuis le catalogue. La réintégration restaure son affichage et conserve les possessions, la lecture et les achats. Vérifier le cas d’un retrait suivi d’une synchronisation ou d’une restauration de sauvegarde.

## Demandes du 29/11 (après publication de main) — statut

| Demande | Statut | Critère vérifié |
| --- | --- | --- |
| « Les descriptifs des mangas n'existent plus » | ✅ Livré (Claude, non commité) | Fiche série v4 : onglet **Infos et résumé** (`#/serie/<id>/infos`) — résumé Wikipédia FR sinon AniList, note/statut/tomes au Japon, genres et tags, source, Actualiser, correction AniList, ma note et mon avis ; connecteurs coupés → message + cache affiché. Fiche catalogue (série hors données) : résumé en cache + infos repliées. E2E `test_series_infos_tab_shows_cached_synopsis_and_saves_my_review` (390/1440). |
| « La recherche ne prend en compte que ma collection… suivi ou achats, pas collection » | ✅ Livré (Claude, non commité) | Recherche de l'en-tête groupée : *Dans ma collection* · *Suivies ou connues, non possédées* · *Trouvées en ligne* (AniList, lien MangaCollec si actifs ; ISBN inconnu → catalogue puis identification). Aucun connecteur → message + lien Paramètres › Connecteurs + « Créer à la main ». Fiche découverte `#/decouverte/<id>` (recherche, Collection › Idées) : « Suivre cette série », « Ajouter à mes achats » (tomes « 1-3 »), « Je possède déjà des tomes ». Règle collection = possession : Collection › Mes séries ne montre que les séries possédées ; les séries suivies non possédées sont dans **Achats › Suivies**. E2E `test_follow_then_buy_an_online_series_never_enters_the_collection`, `test_disabled_connectors_explain_and_offer_manual_creation`, `test_ideas_open_the_discovery_page_with_actions`. |

Suites possibles : choix de l'édition dans « Ajouter à mes achats » quand une série en a plusieurs (l'API accepte `edition_id`, l'interface prend l'édition principale) ; auteurs et éditeur français non fournis par AniList (saisis à la main dans le formulaire prérempli) ; un vrai test réseau AniList reste manuel (connecteur activé par l'utilisateur).

## Régressions 4.1 confirmées le 30 novembre 2026

À reprendre au début du lot 4.2. Les preuves et périmètres figurent dans [HANDOVER-CODEX.md](HANDOVER-CODEX.md).

| Priorité | Sujet | Critère de correction |
| --- | --- | --- |
| P1 | Magasin : prix payé prérempli depuis un prix moyen, catalogue ou offre | Un achat direct ou en panier sans montant payé explicite ne crée aucun débit estimé. Un montant réellement saisi est enregistré une seule fois. L’estimation reste disponible pour la simulation. |
| P1 | Sauvegarde : couvertures téléversées absentes après restauration | Un export applicatif annoncé comme complet permet de retrouver la couverture sur un DATA_DIR vierge. Couvrir SQLite, JSON, sauvegarde automatique et compatibilité avec les anciens fichiers. |
| P2 | Recherche : tome manquant ou ISBN inconnu classé dans la collection | Un tome non possédé apparaît hors collection même si la série est possédée. Un ISBN inconnu reste hors collection. |
| P2 | Recherche : tome perdu à l’ouverture via ISBN hors collection | Le lien vers la fiche conserve l’identifiant du tome et l’édition correspondante est présélectionnée. |
| P2 | Magasin : une ancienne réponse ISBN écrase le dernier verdict | Retarder la réponse A, rechercher B et vérifier que seul B détermine l’affichage après arrivée des deux réponses. |
| P2 | Valorisation : exemplaires supplémentaires omis | Un exemplaire encore marqué possédé reste valorisé quand le tome principal est décoché. |
| P2 | Statistiques : écart entre payé et estimé incohérent après filtre | Pour une période sans dépense, le montant payé et l’écart affichés utilisent le même périmètre. |
| P3 | Envies : tome compté une seconde fois via sa série | Une série de deux tomes et le tome 1 également listé totalisent deux tomes, en cohérence avec le coût déjà dédoublonné. |
| P3 | Panier : échec partiel d’un achat groupé | Si une ligne réussit puis la suivante échoue, l’état du panier et le registre reflètent les réussites. Relancer ne double aucun achat. |

## Audit par profils du 30 novembre 2026

| Priorité | Profil | Critère de correction |
| --- | --- | --- |
| P1 | Collectionneur | Refuser un second tome portant le même numéro dans la même édition, y compris si deux ajouts se chevauchent. Autoriser le même numéro dans deux éditions. Définir le traitement des doublons déjà en base sans perdre leurs données. |
| P1 | Collectionneur | Séparer le retrait de possession du coffret de la correction financière. Décocher un coffret payé 20 € conserve le débit tant qu’aucune correction, revente ou opération de remboursement explicite ne le modifie. |
| P2 | Collectionneur | Garder le numéro 0 lorsqu’il est explicitement saisi. Calculer le prochain numéro seulement si le champ est vide. |
| P2 | Collectionneur | Accepter la plage « 1 - 3 » et signaler les tomes inconnus dans un coffret avant de valider sa composition ou sa possession. |
| P1 | Lecteur geek | Consulter la pile à lire hors ligne après synchronisation, avec la date de la dernière copie et un état explicite si elle est indisponible. Retrouver la version serveur à la reconnexion. |
| P1 | Lecteur geek | Répéter « Marquer lu » sans date conserve la date de lecture existante. Une date explicite peut la modifier. Tester les appels répétés et le rejeu hors ligne. |
| P2 | Lecteur geek | Garder les filtres avancés de bibliothèque dans la recherche locale. Ne proposer ni création de série à partir de « tome:11 », ni envoi de l’expression brute à un connecteur. |
| P2 | Graphiste | Rendre une action de lecture ou un premier tome visible sans défilement aux formats 390 × 844 et 1440 × 900. Revoir la priorité des liens marchands et la composition des chiffres dans le haut de fiche. |
| P2 | Graphiste | À 390 px, signaler que les onglets débordent et faire défiler le conteneur pour rendre tout onglet focalisé entièrement visible. Vérifier Collection, Achats et Statistiques. |
| P3 | Graphiste | Réduire les blancs du tableau de bord desktop et garder le numéro de tome lisible quand le titre d’une sortie est tronqué. |
| P3 | Validation | Rendre chaque test de lecture indépendant de l’état laissé par le précédent. Exécuter simple puis masse, masse puis simple et chaque test seul. |

## Écarts entre sources (26 décembre 2026)

| Prio | Élément | Critère d'acceptation | Motif du report |
| --- | --- | --- | --- |
| P1 | Favori « Envoyer à MangaCollec » : exécuté par l'utilisateur sur mangacollec.com, dans sa session, il applique la liste « À reporter » via le client du site | depuis la liste, un clic sur le favori coche les tomes ; la synchro suivante vide la liste | relever d'abord, avec l'utilisateur, les appels faits par le site quand il coche un tome (sans transmettre de jeton) ; aucune écriture depuis le serveur, aucun contournement |
| P2 | Deuxième source comparable (ex. un autre site de suivi) | une entrée de `sources_diff.SOURCES` avec `snapshot` et `url` ; écarts affichés par source | aucun autre site lu à ce jour |
| ✅ | Indicateur d'écarts à arbitrer dans la navigation | pastille sur « Écarts entre sources » (mode ordinateur) | livré le 26/12 |
| P2 | Rapprocher l'outbox « ⇄ À reporter » (outil MangaCollec) de la liste vérifiée | un seul endroit pour les reports MangaCollec | l'outbox couvre aussi les outils sans synchro (Nautiljon, Manga-news) |

| P2 | Résumé français quand Wikipédia FR n'a pas de page : traduction (connecteur à clé, ex. DeepL) ou résumé saisi à la main | une série sans page Wikipédia FR affiche un résumé français, marqué « traduit » ou « saisi » | service externe et clé à choisir par l'utilisateur |

## Mobile et mises à jour (26 décembre 2026) — voir docs/MOBILE.md

| Prio | Élément | Critère d'acceptation | Motif du report |
| --- | --- | --- | --- |
| P1 | Mode autonome sur téléphone (sans serveur) | collection, lecture, achats utilisables sans serveur sur un téléphone d'entrée de gamme | choix technique (portage JS ou Python en WebAssembly) à faire sur prototype |
| P1 | Synchronisation téléphone ⇄ serveur | journal de changements, appairage par code, conflits présentés comme des écarts | dépend du mode autonome |
| P2 | Applications Android et iPhone (coque native) | publiées sur les stores, scan natif, notifications | comptes développeur à ouvrir |
| P2 | Publier des versions (releases) GitHub numérotées | `GET /api/system/update` trouve la version courante | aucune release ni étiquette publiée à ce jour |
| P2 | Pastille « mise à jour disponible » dans la navigation | visible sans ouvrir Paramètres | le message au démarrage suffit pour l'instant |

## Retours du 26 décembre 2026 (suite)

| Prio | Élément | Critère d'acceptation | Motif du report |
| --- | --- | --- | --- |
| P2 | Bouton « Signaler » sur les écrans d'erreur | ouvre Paramètres › Signaler un problème avec l'erreur préremplie | — |
| P2 | Vérifier le favori sur les vraies pages Amazon, FNAC, BDfugue, Cultura | prix et ISBN reconnus sur une fiche produit de chaque site | à faire par l'utilisateur dans son navigateur |
