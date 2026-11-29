# Audit 4.0 — Product Owner

## 0. Ce que j'ai réellement testé
- Serveur isolé port 8826, profils **moyen** (641 tomes, 45 séries) puis **complexe** (570 tomes, 40 séries, commandes, prêt, budget annuel 900 €).
- Playwright Chromium, **390 px et 1280 px** (moyen), 1280 px (complexe) : les 11 vues (accueil, collection, lecture, stats, manquants, sorties, todo, boutiques, magasin, suggestions, réglages avec toutes les rubriques dépliées), fiche série, fiche édition, fiche tome, dialogue « ＋ Ajouter », en-tête. Aucune erreur JS relevée.
- Inventaire tiré du DOM rendu (titres, boutons, listes, libellés), pas seulement du code. Captures : `tests/e2e/screenshots/avant/product-owner/` (`moyen-*-390.png`, `moyen-*-1280.png`, `complexe-*-1280.png`).
- Non testé : actions d'écriture (commander, recevoir, scanner caméra), connecteurs actifs, profil grand.

## 1. Inventaire (écran par écran)

Valeur : F/M/f (forte/moyenne/faible). Usage : Q (quotidien) / H (hebdo) / R (rare).

### Navigation globale
| Fonction | Où | Valeur | Usage | Verdict | Raison |
|---|---|---|---|---|---|
| 4 onglets (Accueil, Collection, Achats, Découvrir) | barre bas / haut | F | Q | **Refaire** | Découvrir occupe une place pour un usage rare et dépendant d'AniList ; Statistiques enterrées en 3e sous-onglet de Collection |
| ＋ Ajouter (scanner, série, magasin, importer) | en-tête | F | H | **Garder, promouvoir** en bouton central mobile | « Importer » renvoie vers Réglages : rupture |
| Bouton thème | en-tête | f | R | **Déplacer** (Paramètres seulement) | doublon de Réglages → Apparence, occupe l'en-tête mobile |
| Puce synchro / file hors ligne | en-tête | M | R | Garder (visible seulement si utile) | |
| Sous-navigations (Collection 3, Achats 5) | en haut de page | M | Q | **Simplifier** | à 390 px « Liste & budget » est coupé, défilement horizontal (`moyen-todo-390.png`) |

### Accueil
| Fonction | Valeur | Usage | Verdict | Raison |
|---|---|---|---|---|
| Tuile Valeur de la collection (+ occasion) | M | H | Déplacer vers Stats (widget optionnel) | flatteur, pas actionnable |
| Tuile Séries complètes N/M | M | H | Garder en widget | **incohérent** : 5/45 à l'accueil, puces Collection « Complètes 0 · ★ Intégrales 5 » |
| Tuile À compléter (tomes + coût neuf) | F | H | Garder, lien vers Achats | |
| Tuile Budget du mois (reste) | F | H | Garder | même chiffre que Liste & budget : source unique OK, mais 3e endroit |
| Bientôt en rayon | F | H | Garder | |
| Presque complètes | F | H | Garder, actionnable (« ＋ liste ») | aujourd'hui seulement un lien |
| Derniers ajouts | f | R | Supprimer (ou widget masqué par défaut) | redondant avec tri « Derniers ajouts » de Collection |
| Liens « Statistiques… → », « Ma lecture → » | f | R | Supprimer | béquilles d'une navigation qui cache ces écrans |
| Accordéon « Statistiques détaillées » (2 listes) | f | R | **Supprimer** | doublon direct de Collection → Statistiques |

### Collection → Mes séries
| Fonction | Valeur | Usage | Verdict | Raison |
|---|---|---|---|---|
| Mur de couvertures + badges (Manque N, Lus N, ↻, ★) | F | Q | Garder, refondre la carte | badges empilés, possession/lecture mélangées dans la même pastille |
| Puces d'état (Toutes / À compléter / À jour / Complètes / ★ Intégrales) | F | Q | Simplifier : 3 états + « complète » unique | « Complètes » vs « Intégrales » incompréhensible pour le profil simple |
| Vues Couvertures / Liste / Éditions / Tomes | M | H | Garder, renommer (Couvertures / Liste / Tableau) | « Éditions » et « Tomes » sont des niveaux de données, pas des vues |
| 7 filtres en listes + tri + syntaxe `?` | M | H | Garder, ajouter **filtres sauvegardés** | |
| Menu ⤓ Exporter | f | R | Déplacer (Paramètres → Données) sauf « exporter la sélection » | |
| Liste « Ma collection / abandonnées / Tout » | M | R | Fusionner dans les filtres | |

### Collection → Lecture
| Fonction | Valeur | Usage | Verdict | Raison |
|---|---|---|---|---|
| Ma liste de lecture ordonnée (↑, ✕, ＋ Liste) | M | H | Garder | |
| En cours / Pas commencées avec « ✓ Lu t.N » | F | Q | **Déplacer** : widget Accueil « Reprendre ma lecture » + filtre « À lire » de la bibliothèque | action quotidienne cachée en 2e sous-onglet |
| Tomes lus par mois, Ce que vous lisez, Séries terminées | M | R | **Fusionner dans Statistiques → Lecture** | 3e lieu de statistiques |

### Collection → Statistiques
| Fonction | Valeur | Usage | Verdict |
|---|---|---|---|
| Tableau par auteur/série/éditeur/genre/type (10 colonnes) | M | R | Garder, devient Stats → Collection ; carte au lieu de tableau à 390 px |
| Par année (lus, ajoutés, dépenses, pages, parutions) | M | R | Garder, devient Stats → Temporel |

### Achats → À compléter
| Fonction | Valeur | Usage | Verdict | Raison |
|---|---|---|---|---|
| Manquants par série / liste, tris (proches, coût, épuisement) | F | H | Garder | cœur du produit |
| Grille de tomes cliquable par série | F | H | Garder, mêmes états que partout |
| ＋ À la liste / ＋ Tous à la liste | F | H | Garder |
| « ⌕ Prix du t.N » sur chaque série | M | R | Simplifier (menu ⋯) | bruit visuel répété 40 fois |

### Achats → Sorties
| Fonction | Valeur | Usage | Verdict | Raison |
|---|---|---|---|---|
| Calendrier par mois avec coût mensuel, ＋ liste | F | H | **Fusionner** avec le Prévisionnel 12 mois (même donnée, deux présentations) | |
| Bouton « Discord » | f | R | Supprimer de l'écran (automatique via Alertes) | |

### Achats → Liste & budget (écran le plus chargé)
| Fonction | Valeur | Usage | Verdict | Raison |
|---|---|---|---|---|
| Reste du mois, Payé / Engagé / Sorties estimées | F | H | Garder, en tête | |
| Saisie du budget + Strict + Reporter | M | R | **Déplacer** en Paramètres → Budget | réglage mensuel affiché à chaque visite |
| Plan d'achat 4 stratégies + écartés + comparer | F | H | Garder, simplifier : 1 stratégie par défaut, comparaison repliée | |
| Prévisionnel 12 mois | M | H | Fusionner avec Sorties (vue « Calendrier ») | |
| Budget annuel, coût pour compléter, valeur neuve | M | R | Coût pour compléter → widget ; valeur → Stats | doublon Accueil |
| Budgets annuel/exceptionnel/par série/report | M | R | Déplacer en Paramètres → Budget | |
| Liste cadeaux à partager | M | R | Garder, déplacer dans la liste (action « Partager ») | |
| **Liste d'achats** (tableau 11 colonnes) | F | Q | **Remonter en premier**, cartes en mobile | aujourd'hui tout en bas de la page ; à 390 px tableau illisible |
| Statut en liste déroulante **et** boutons Commander/Reçu/Annuler | F | H | **Supprimer la liste déroulante** de statut | deux commandes pour le même état ; « Acheté » via la liste ne suit pas le même chemin que « Reçu » (risque de double comptabilisation à vérifier par QA) |

### Achats → Prix
| Fonction | Valeur | Usage | Verdict | Raison |
|---|---|---|---|---|
| Recherche ISBN/titre, scanner, liste de tomes, offres par boutique | M | R | **Supprimer comme onglet** ; garder le comparateur dans la fiche tome et le panier | 4e endroit où l'on voit un prix |

### Achats → Mode magasin
| Fonction | Valeur | Usage | Verdict | Raison |
|---|---|---|---|---|
| Scan en rafale, panier « déjà possédé / commandé », total, budget, « J'ai acheté » | F | R (mais critique) | **Garder, promouvoir** : c'est *le* scanner unique | aujourd'hui accessible par subnav **et** ＋ Ajouter, et un 3e scanner existe dans Prix |

### Découvrir
| Fonction | Valeur | Usage | Verdict | Raison |
|---|---|---|---|---|
| Pour vous (AniList) / Mêmes auteurs & univers, filtre France | M | R | **Déplacer** hors barre principale (Collection → Idées) | vide tant qu'on n'a pas lancé l'analyse (constaté : « 0 série analysée ») |
| Profil de lecteur + « Analyser ma collection » | f | R | Fusionner (bouton présent aussi dans Réglages → Connecteurs) | doublon |

### Fiches
| Fonction | Où | Valeur | Usage | Verdict | Raison |
|---|---|---|---|---|---|
| Fiche série (modale) : bascule Collection/Lecture, éditions, à propos, note/avis, sources, gérer | modale | F | H | **Page dédiée** (exigence 3) | |
| Fiche édition : prix unitaire, « Lu jusqu'au tome » (champ numérique), Tout lu, Ne pas suivre, ＋ manquants, mangas liés, grille, plage « Je les ai / Je ne les ai plus », coffrets, autre édition, statut | modale | F | H | **Fusionner dans la page série** (onglet par édition) | le champ « Lu jusqu'au tome » subsiste alors que le brainstorm 3.2 l'annonçait remplacé ; 3 moyens de marquer lu sur un écran |
| Fiche tome : où acheter, prix relevés, relever, comparer, Mon exemplaire (prix payé, date, boutique, état, particularités, emplacement, note), prêt, lecture, exemplaires, corriger | modale | F | H | Garder en panneau latéral / feuille mobile | trop long ; « Je ne l'ai plus » + « Exemplaires » = 2 modèles de possession |

### Réglages (5 rubriques, 17 cartes)
| Fonction | Verdict | Raison |
|---|---|---|
| Import/export CSV, ISBN ; Sauvegardes (.json, .db, restaurer) ; Classeur Excel ; Envoyer le classeur | **Fusionner** en une rubrique « Données » | exports dispersés sur 4 cartes + menus de pages |
| « Autres outils où reporter vos changements » (⇄) | **Supprimer** de l'interface standard (mode geek / API) | jargon, aucune valeur pour simple/avancé |
| Réafficher les suggestions écartées | Déplacer dans Découvrir | |
| **Se déconnecter** dans « Données » | Déplacer (menu compte) | mal rangé |
| Calendrier ICS | Garder (geek) | |
| Prêts | **Déplacer** en filtre bibliothèque « Prêtés » + widget | ce n'est pas un réglage |
| Valorisation (prix par type, coef. occasion, mots-clés), Prix par éditeur | Fusionner en « Prix par défaut » (avancé) | deux cartes pour un même concept |
| Boutiques (aperçu, UA navigateur, relevé auto) | Garder (avancé), masquer « UA navigateur » sous geek | |
| Alertes Discord + webhook rangé dans « Compte et intégrations » | **Fusionner** en « Notifications » | Discord encore coupé en deux malgré la promesse 3.2 |
| Clé Brave Search | Geek | |
| Connecteurs externes, Infos et recommandations | Fusionner | |
| Application mobile, Apparence, À propos | Garder | |

### Doublons repérés (synthèse)
- **Budget** : Accueil (tuile), Liste & budget (×3 blocs), Mode magasin (budget restant), Discord (récap), Prévisionnel ≈ Sorties.
- **« Je l'ai »** : grille de tomes (mode Collection), plage « Je les ai » (édition), « Je ne l'ai plus » + exemplaires (tome), « J'ai acheté ces tomes » (magasin), « Reçu » **et** statut « Acheté » (liste).
- **Prix** : onglet Prix, fiche tome (où acheter + relevés + comparer), « ⌕ Prix du t.N » (À compléter), « ⌕ » (plan d'achat), prix unitaire (édition), Valorisation + Prix par éditeur (Réglages).
- **Lu** : bascule Lecture (série et édition), « Lu jusqu'au tome » + « Tout lu » (édition), « ✓ Lu » (tome), « ✓ Lu t.N » (Lecture).
- **Statistiques** : 4 tuiles Accueil + accordéon Accueil, Collection → Statistiques, Lecture (3 blocs), Liste & budget (coût pour compléter, valeur neuve).
- **Scanner** : ＋ Ajouter, Prix, Mode magasin. **Analyser ma collection** : Découvrir et Réglages. **Thème** : en-tête et Réglages.

## 2. Vision produit
1. MangaTrack répond en 3 secondes à : *je l'ai ? je l'ai lu ? je l'achète maintenant et ça rentre dans mon budget ?*
2. La collection est la source de vérité locale ; sites et connecteurs ne sont que des fournisseurs facultatifs.
3. Une seule application : le simple voit 5 rubriques claires, l'avancé déplie, le geek active un mode « Expert ».
4. Chaque chiffre est actionnable et vient d'un seul calcul serveur (jamais de prix estimé confondu avec une dépense).
5. Le mobile en librairie est l'usage de référence, le bureau est l'usage de gestion.

**Profils et jobs to be done**
| Profil | Jobs |
|---|---|
| Simple (50–300 tomes) | « Quand je finis un tome, je le coche en 1 geste » · « En magasin, je sais si je l'ai déjà » · « Je vois ce qui sort ce mois-ci » · « J'ajoute une série sans formulaire » |
| Avancé (1 000–5 000 tomes, éditions, coffrets, précommandes, prêts, budget) | « Je décide quoi acheter ce mois-ci sans dépasser » · « Je suis mes commandes jusqu'à réception, sans double comptage » · « Je retrouve mes filtres et collections perso » · « Je sais qui a mon tome et où il est rangé » · « Je vois combien coûte la complétion d'une série » |
| Geek (auto-hébergeur) | « Je sauvegarde/restaure et migre sans perte » · « J'exporte/importe et j'automatise (API, ICS, webhooks) » · « Je branche ou coupe des connecteurs et vois leur santé » · « Rien de tout ça n'encombre l'écran des autres » |

## 3. Organisation cible (je tranche)
La piste à 7 rubriques est **refusée** : 7 entrées ne tiennent pas en barre mobile, et Sorties/Découverte ne justifient pas une entrée chacune.

**Barre du bas mobile (5) :** `Accueil · Collection · [＋ Scanner] · Achats · Stats`
- **Accueil** : widgets personnalisables (Reprendre ma lecture, Sorties à venir, Presque complètes, Reste du budget, Commandes en attente, Prêts en cours, Objectif). Plus aucune statistique détaillée.
- **Collection** : bibliothèque (couvertures / liste / tableau), bascule **Possession ↔ Lecture** globale, filtres sauvegardés, collections perso, favoris, prêtés, « Idées » (ex-Découvrir) en dernier onglet. Page série dédiée.
- **＋ (central)** : scanner unique = ajouter / mode magasin (panier, « déjà possédé », budget) / saisie manuelle / ajouter une série. Supprime les 3 scanners actuels.
- **Achats** : 1) Ma liste (commandes, précommandes, à acheter) en premier, 2) Plan du mois, 3) Calendrier (sorties + prévisionnel fusionnés), 4) À compléter. Les réglages de budget partent en Paramètres.
- **Stats** : Vue d'ensemble, Collection, Lecture, Finances, Temporel, avec filtres période/série/éditeur/genre.
- **Paramètres** : icône compte en en-tête (pas dans la barre) : Budget, Prix par défaut, Boutiques, Notifications, Données (import/export/sauvegardes), Connecteurs, Apparence, Mode expert.
- Bureau : barre latérale avec les mêmes 5 + Paramètres.
- Alternative envisagée et écartée : Lecture en 5e entrée à la place de Stats. Écartée parce que la lecture est un *état* de la bibliothèque (bascule) et une *action* de l'Accueil, pas une destination.

## 4. Backlog priorisé de la refonte

### P0 — sans quoi la 4.0 n'est pas une refonte
| Id | Problème | Profil | Solution | Critère d'acceptation vérifiable |
|---|---|---|---|---|
| R-01 | Navigation : 3 niveaux, Stats et Lecture cachées, Découvrir en 1re ligne | tous | Barre 5 entrées ci-dessus, Paramètres en en-tête | à 390 px, 5 entrées visibles sans défilement ; chaque écran actuel joignable en ≤ 2 gestes ; anciennes URL `#manquants`, `#todo`… redirigées |
| R-02 | Possession et lecture confondues visuellement | simple, avancé | 7 états normalisés (lu, possédé non lu, manquant, commandé, précommandé, non paru, prêté) avec icône + bordure + légende, bascule globale | en mode Lecture, seuls les tomes lus sont verts ; test E2E sur grille série, mur et magasin |
| R-03 | Fiches en modales empilées (série → édition → tome) | avancé | Page série `#/serie/{id}` avec onglets (Tomes, Éditions & coffrets, Achats, Infos, Notes) ; tome en panneau | URL partageable, « Retour » restaure filtres + défilement de la collection (test E2E) |
| R-04 | Un seul geste « Je l'ai » | tous | Possession = exemplaire ; supprimer la liste déroulante de statut de la liste d'achats, garder Commander → Reçu ; plage « 3-12 » dans la page série | aucune double voie : recevoir une commande crée 1 exemplaire et 1 dépense ; test de non-double comptage |
| R-05 | Statistiques en 4 endroits | tous | Rubrique Stats unique ; supprimer accordéon Accueil, blocs stats de Lecture, valeur/coût de Liste & budget | `grep` : aucun graphique hors Stats et widgets ; un chiffre = un endpoint |
| R-06 | Liste d'achats enterrée sous budget/plan/cadeaux ; tableau 11 colonnes en mobile | avancé | Achats ouvre sur « Ma liste » en cartes, actions par glissement/menu | à 390 px, aucune table, 1re commande visible sans défilement |
| R-07 | Scanner ×3 | simple | Bouton central unique, mode magasin intégré | 1 seul composant de scan dans le code ; « déjà possédé ? » répond < 1 s sur 5 000 tomes |
| R-08 | « Complètes 0 » vs « Séries complètes 5 » | simple | Un seul vocabulaire : Incomplète / À jour / Complète (★ univers complet en badge secondaire) | même nombre à l'Accueil, dans les filtres et dans Stats |

### P1 — valeur forte
| Id | Problème | Profil | Solution | Critère |
|---|---|---|---|---|
| R-09 | Accueil figé | tous | Widgets réordonnables/masquables, chacun avec une action | ordre mémorisé côté serveur ; masquer « Valeur » persiste après rechargement |
| R-10 | Sorties et Prévisionnel = même donnée | avancé | Vue Calendrier unique (mois, coût, dépassement budget en rouge) | un seul écran, total mensuel identique à l'ancien prévisionnel |
| R-11 | Réglages budget affichés à chaque visite | avancé | Paramètres → Budget (mensuel, annuel, strict, report, exceptionnel, par série) | Liste & budget ne contient plus aucun champ de saisie de budget |
| R-12 | Réglages : exports ×4, Discord ×2, déconnexion dans « Données », Prêts comme réglage | tous | Rubriques Données / Notifications / Compte ; Prêts → filtre bibliothèque | chaque réglage existe à un seul endroit (liste de contrôle QA) |
| R-13 | Pas de filtres sauvegardés ni collections perso | avancé | Filtres sauvegardés (nom, épinglables) + collections manuelles + favoris ★ | créer « Seinen à compléter », le retrouver après reconnexion, ≤ 2 gestes |
| R-14 | Onglet Prix redondant | avancé | Supprimer l'onglet ; comparateur dans le panneau tome et dans le panier | aucune régression des liens boutiques ; `#boutiques` redirigé |
| R-15 | Objectifs (B-03) | avancé | Objectifs : compléter N séries, lire N tomes/an, budget annuel ; ton neutre | objectif créé, progression dans un widget, aucun message « en retard » |
| R-16 | « Lu jusqu'au tome » numérique subsiste | simple | Le retirer ; « lu jusqu'ici » sur la grille + date au choix (B-17) | plus de champ numérique ; date « maintenant / sortie / inconnue » proposée |
| R-17 | Mode Expert | geek | Masquer ⇄ outils de report, UA navigateur, clé Brave, ICS, API derrière un interrupteur | simple ne voit aucune de ces cartes par défaut |

### P2 — confort / différenciation
| Id | Problème | Profil | Solution | Critère |
|---|---|---|---|---|
| R-18 | Découvrir vide sans AniList | simple | Idées locales (auteurs, éditeurs, univers) connecteurs coupés (B-16) ; déplacé dans Collection | ≥ 1 idée affichée avec connecteurs désactivés |
| R-19 | Emplacements | avancé | Étagère virtuelle par emplacement (B-13) | filtre « Emplacement : Salon » + trous visibles |
| R-20 | Reventes / doublons | avancé | Filtre « Doublons » et « À vendre », export CSV (B-06) | export des copies `a_vendre` |
| R-21 | Challenges de lecture | simple | Uniquement comme objectif de lecture (R-15) ; pas de badges | — |
| R-22 | Inventaire assurance | avancé | PDF hors ligne valeur + ISBN (B-08) | PDF généré sans réseau |

### Nouvelles fonctionnalités évaluées
| Fonction | Valeur | Fréquence | Coût | Décision |
|---|---|---|---|---|
| Filtres sauvegardés | F | H | faible | **P1** |
| Collections personnalisées | M | H | moyen | P1 (avec filtres sauvegardés : une collection = filtre ou liste manuelle) |
| Favoris | M | H | faible | P1 (simple étoile, filtre) |
| Objectifs | M | H | moyen | P1 |
| Emplacements / étagère | M | R | moyen | P2 (champ existant, vue à faire) |
| Challenges de lecture | f | R | moyen | **Non** comme module ; absorbé par Objectifs |
| Gamification / badges | f | — | moyen | **Non** (déjà écarté en 3.2, je confirme) |
| Valorisation / assurance | M | R | moyen | P2 |
| Factures (pièces jointes) | f | R | élevé (stockage, sauvegarde) | **Non** pour la 4.0 |
| Photos d'exemplaire | f | R | élevé | Non pour la 4.0 |
| Web Push | M | H | élevé (HTTPS, VAPID) | Reporter |
| WebDAV natif | M (geek) | R | moyen | Reporter, Semaphore couvre déjà les sauvegardes |
| Paniers simulés multiples | M | R | moyen | Non : un panier (magasin) + plan suffisent |

## 5. À supprimer (liste ferme)
1. Accordéon « Statistiques détaillées » et liens « Statistiques → / Ma lecture → » de l'Accueil.
2. Tuile « Derniers ajouts » par défaut (widget optionnel au mieux).
3. Onglet **Achats → Prix** (comparateur conservé dans la fiche tome).
4. Liste déroulante de statut de la liste d'achats (garder le flux Commander → Reçu → Rembourser).
5. Champ « Lu jusqu'au tome » de la fiche édition.
6. Bouton thème de l'en-tête.
7. Bouton « Discord » de l'écran Sorties.
8. Carte « Autres outils où reporter vos changements » hors mode Expert.
9. Le 2e bouton « Analyser ma collection » (Réglages) et la carte « Valorisation » séparée de « Prix par éditeur ».
10. Découvrir comme entrée de navigation principale.
