# Journal des versions

## 3.2.0 — 2026-11-29 (branche feature/standalone-v3)

Issue du brainstorming `docs/BRAINSTORM-3.2.md` (audit collectionneur + comparatif BetaSeries,
Trakt, MyAnimeList, StoryGraph, Letterboxd, BDGest…).

- **Couleurs enfin visibles après déploiement** : adresses des fichiers versionnées
  (`style.css?v=…`) ; un navigateur ne peut plus garder l'ancienne feuille de style.
- **Thème au choix** : automatique / clair / sombre (bouton dans l'en-tête, Réglages → Apparence),
  appliqué avant l'affichage, mémorisé sur l'appareil.
- **Lecture en masse façon « vu jusqu'ici »** : fiche série ou édition en mode *Lecture*,
  toucher le tome N marque 1→N lus ; retoucher un tome lu annule à partir de lui. Fiche tome :
  « ✓ Lu », « Lu jusqu'ici », « Marquer non lu ». Lecture indépendante de la possession.
- **Lu partout** : coche « lu » dans toutes les grilles de tomes, badge « Lus N / Lu » sur le
  mur, filtre « Lecture », recherche `lu:oui`, `lecture:"en cours"`, `note>7`, `prete:oui`.
- **Mur de couvertures** : libellés clairs (« Manque 2 », « Complète »…), tri par titre,
  derniers ajouts, manquants, à lire, valeur.
- **Statistiques** (Collection → Statistiques) : par auteur, série, éditeur, genre, type
  (possédés, lus, à lire, % lu, manquants, à paraître, valeur, payé ; triables, exportables)
  et par année (ajoutés, lus, pages, dépensé, parutions).
- **Auteurs** saisissables à la création manuelle d'une série (réutilise un auteur connu).
- **Découvrir** : « Voir la fiche » remplace la recherche Google — résumé (Wikipédia FR ou
  AniList), infos, pourquoi c'est proposé, où l'acheter, liens, ajout à la collection ou aux envies.
- **Prix** : « N offres dès X € » quand l'aperçu est possible ; pour les sites qui refusent la
  lecture automatique, bouton « Voir les offres sur … » (plus de message « bloqué »).
- **Réglages** en 5 rubriques (Ma collection, Prix et boutiques, Alertes, Connecteurs,
  Compte et appareil) avec sommaire ; les rubriques ouvertes restent ouvertes après une action.

## 3.1.0 — 2026-11-28 (branche feature/standalone-v3, non déployée)

**MangaTrack** : nouveau nom affiché, nouvelle identité visuelle, lecture suivie.

- **Nom** : MangaTrack (titres, logo, manifeste, notifications, calendrier, signature HTTP).
  Identifiants techniques inchangés (projet compose, volume Docker, chemin Ansible, base)
  pour ne pas couper le déploiement ni les données.
- **Palette** sobre neutres « zinc » + accent indigo-violet, clair et sombre ; pictogrammes
  au trait au lieu des émojis ; nouveau logo et icônes PNG (192, 512, maskable).
- **MangaCollec n'est plus qu'un connecteur** : liens, popularité, synchronisation, pseudo et
  adoption n'apparaissent que s'il est actif ; l'outil de report « MangaCollec » est inactif
  par défaut ; rien à « reporter » tant qu'aucun outil n'est actif.
- **Lecture** (Collection → Lecture) : pile à lire, ma liste de lecture ordonnée, en cours,
  pas commencées, « ✓ Lu t.N » ; statistiques (lus, % de la collection, pages, rythme
  mensuel, durée estimée pour finir la pile, genres et auteurs lus, séries terminées,
  historique 12 mois). Lectures datées tome par tome (migration v5, reprise de « lu jusqu'au tome N »).
- **Installer l'application** : bouton « Installer l'app » (Chrome, Edge, Android) et
  marche à suivre iPhone/iPad dans Réglages → Application mobile.
- **Base tarifaire** : prix moyen **par éditeur** (proposé depuis vos prix payés et relevés,
  médiane, à valider) ; **achat direct** : bouton « Acheter sur Amazon » vers la fiche produit par ISBN.
- **Mode magasin** (Achats → Mode magasin, ou ＋ Ajouter) : ISBN au clavier, à la douchette
  ou à la caméra en rafale, panier « il vous manque / déjà possédé / déjà commandé », total,
  budget restant, « J'ai acheté ces tomes » (ajoutés à la collection et au budget).
- **Posséder une plage de tomes** (« 3-12, 15 ») depuis la fiche édition.
- Correctifs : compte rendu d'import qui disparaissait au rechargement ; panier du mode
  magasin écrasé par un rendu plus ancien lors d'un scan rapide.

## 3.0.0 — 2026-11-28 (branche feature/standalone-v3, non déployée)

Application autonome : la collection ne dépend plus d'aucun site.

- **Migrations versionnées** (`app/migrations.py`, schéma v4) : sauvegarde automatique
  `backups/pre-migration-vN-*.db`, une transaction par migration, retentative après échec.
- **Corrections manuelles verrouillées** des séries, éditions et tomes MangaCollec (date,
  ISBN, titre…) : prioritaires sur les synchronisations, annulables. Écriture directe pour les séries locales.
- **Connecteurs** : registre avec capacités, activation individuelle, état de santé
  (Réglages → Connecteurs externes). Installation neuve : aucun appel réseau externe.
- **Exemplaires multiples** (doublons volontaires, revente), **coffrets** (contenu, possession → tomes possédés),
  **nouvelle édition** d'une série existante.
- **Commandes** : Commander (montant engagé, port, référence) → Reçu (tome possédé une seule
  fois) → Remboursement ; Annuler ; **prix cible**. « Acheté » rend désormais le tome possédé.
- **Budget** calculé par le serveur : payé / engagé / estimé, remboursements, revente, report,
  budget strict, annuel, exceptionnel, par série, prévisionnel 12 mois avec prix estimés signalés.
- **Plan d'achat** à 4 stratégies (équilibré, ne rien rater, compléter, économies),
  justification par tome, éléments écartés, comparaison, simulation de panier.
- **Imports prévisualisés** (aucune écriture avant confirmation) ; un « non possédé » ne retire
  plus un tome possédé sans case explicite (**changement de comportement**) ; limites de taille.
- **PWA hors serveur** : service worker (coquille), instantané IndexedDB par compte,
  modifications en file rejouées au retour, conflits visibles, purge à la déconnexion.
- Tome sans date : état « Date inconnue » (plus compté manquant) ; séries saisies à la main :
  tomes « parus, date inconnue » (plus de fausses « sorties du mois » ni d'alertes jour J).
- Correctifs : sauvegarde personnelle `personal-v2` incluant les séries créées localement
  (la v1 les perdait à la restauration) ; adoption MangaCollec copiant aussi les coffrets ;
  import Excel depuis l'interface (le fichier était envoyé vide).
- Qualité : 103 tests (dont 7 navigateur Playwright, 1280 et 390 px, réseau externe bloqué), `pip-audit` sans alerte.

## 2.2.0 — 2026-11-28

Interface simplifiée : moins d'écrans, l'essentiel d'abord.

- **4 onglets** au lieu de 8 : Accueil, Collection, **Achats** (À compléter, Sorties,
  Liste & budget, Prix réunis avec compteurs), Découvrir ; Réglages derrière ⚙.
- Bouton **＋ Ajouter** global : scanner un tome, ajouter une série, importer.
- **Collection en mur de couvertures** (état en couleur, progression), puces d'état en
  langage courant, filtres repliés, exports dans un menu « ⤓ Exporter ».
- **Accueil épuré** : 4 chiffres clés, sorties à venir, séries presque complètes,
  derniers ajouts ; statistiques détaillées repliées.
- Fiche série : tomes et actions d'abord, infos AniList/Wikipédia ensuite.
- **Réglages en accordéon** ; anciennes adresses (`#manquants`…) conservées.

## 2.1.0 — 2026-11-28

L'addon devient la référence de la collection ; les sites sont des connecteurs.

- **＋ Ajouter une série** : catalogue connu, AniList (pré-remplissage), lien MangaCollec,
  création manuelle ; tome scanné inconnu → identification Open Library / Google Books.
- **Retirer de ma collection** (toute source, survit aux synchros, annulable) ; séries
  locales : nouveau tome, suppression.
- **Sources et connecteurs** : MangaCollec activable, **adoption** en local, import CSV /
  Excel / liste d'ISBN avec rapprochement et création, **export CSV réimportable**,
  historique des imports.
- **⇄ À reporter** : propagation assistée des changements vers les autres outils
  (MangaCollec, Nautiljon, Manga-news, configurables), regroupée par série.

## 2.0.0 — 2026-11-28

Fonctions issues de l'analyse comparative (`docs/comparatif.md`).

- **Infos de série** : note et popularité AniList, statut et nombre de tomes au Japon
  (« N à venir » en France), genres et thèmes, résumé Wikipédia FR ; correspondance
  AniList contrôlée et corrigeable.
- **Les fans aiment aussi** : recommandations de la communauté AniList agrégées sur toute
  la collection, pondérées par vos notes ; profil de lecteur.
- **Ma note et mon avis** par série.
- **Mon exemplaire** : prix payé, date, boutique, état, particularités (EO, collector,
  dédicace…), emplacement, note ; **prêts** ; **historique des prix**.
- **Mode local** : posséder / ne plus posséder, suivre une édition ou une série par son
  lien MangaCollec, fonctionnement sans profil MangaCollec.
- **Scanner ISBN** (caméra) : « Vous l'avez déjà ! », « Il vous manque », achat immédiat.
- **Liste cadeaux** publique en lecture seule, partageable par lien.
- **Sauvegardes** : base complète, données personnelles (JSON), restauration, sauvegarde
  nocturne vers un dossier (NAS) avec rétention.
- Boutiques Cultura et Decitre (liens).

## 1.3.0 — 2026-11-28

- Structure de page commune : en-tête (titre, résumé, actions), recherche intégrée à la page,
  panneau **Filtres** en listes déroulantes (éditeur, genre, type, parution, auteur, suivi)
  avec compteurs et filtres actifs retirables.
- **Fiche série** au clic : éditions en grilles de tomes, univers (extras et dérivés avec
  leurs grilles), extras à trouver.
- **Manquants groupés par série** (par défaut) avec grille, coût, épuisement et tri ; vue liste conservée.
- Accueil allégé : répartitions et classements regroupés dans deux cartes à sélecteur.
- « Éditeur inconnu » au lieu de « ? ».
- `docs/PROMPT-PRODUIT.md` : prompt produit évolutif.

## 1.2.0 — 2026-11-28

- Onglet « Budget » : budget mensuel, dépenses réelles (date d'achat), commandé, sorties du
  mois, reste, prévisionnel 6 mois, historique 12 mois.
- Plan d'achat automatique dans le budget : sorties du mois, risque d'épuisement, éditions
  presque complètes, rattrapage ; ajout en un clic à la liste.
- Badge « ⚠ épuisement » sur les tomes manquants des éditions en arrêt de commercialisation.
- Pile à lire : « lu jusqu'au tome N » par édition, nombre et valeur des tomes non lus.
- Calendrier des sorties (.ics) sur une adresse secrète révocable.
- Discord : récapitulatif budget le 1er du mois.
- États de collection : ★ collection complète (série + databooks, guides, hors-séries,
  dérivés), ✓ série complète, ↻ à jour, ◌ incomplète ; filtres avec compteurs, badges,
  bande de couleur ; extras rangés sous leur série principale avec la liste de l'univers.

## 1.1.0 — 2026-11-27

- Assistant de première installation (compte, pseudo, Discord) ; aucun secret à préparer.
- Collection regroupée par série, dépliable pour voir les éditions.
- Fiche d'édition : mangas liés avec l'état dans la collection ; idées marquées « déjà possédé ».
- Accueil : évolution des achats (jour, semaine, mois, année ; tomes ou €), cumul, journal des ajouts.
- Onglet « Prix » : recherche multi-boutiques par ISBN ou « série tome N » avec aperçu
  (BDfugue, Vinted), repli par moteur (API Brave, opérateurs `site:`/guillemets) pour les
  sites bloqués, lien « Chercher via Google », filtre regex ISBN / tome, cache 6 h.

## 1.0.0 — 2026-11-27

Première version.

- Synchronisation du profil public MangaCollec (collection, séries, auteurs) avec cache et planification nocturne.
- Tableau de bord : valeur neuf/occasion, complétion, rythme, répartitions et classements.
- Collection, manquants, planning des sorties, idées de séries, liste d'achats.
- Recherche par mots-clés et filtres `champ:valeur`, `prix>`, `tome<`.
- Exports Excel par tableau et classeur complet ; envoi par e-mail (SMTP).
- Liens boutiques et relevé de prix à la demande (JSON-LD).
- Alertes Discord : rappels de sortie, nouveaux tomes, planning.
- Connexion par mot de passe, HTTPS Caddy, interface mobile installable.
