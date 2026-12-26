# Journal des versions

## Non publié — interface ordinateur, accueil, mises à jour, préparation mobile

- **Un seul prix par tome** (audit 2026-12, lot 3) : catalogue, valeur estimée, statistiques, plan
  d'achat, envies et exports utilisent la même cascade (`Catalog.price_info`) : relevé boutique le plus
  récent → prix saisi pour l'édition → Google Books → tarif BnF de la catégorie → barème fixe par
  catégorie. Stats › Finances n'affiche plus deux valeurs différentes (tuile « Valeur de la
  collection » et « Valeur actuelle estimée ») ; l'en-tête de la bibliothèque donne le même montant.
  **Montants qui changent** : un tome sans prix connu prend le barème de sa catégorie (manga poche
  7,50 € au lieu de 7,20 € ; « Perfect » grand format 12,50 € au lieu de 13,50 €…) ; un prix saisi
  pour une édition compte désormais aussi dans la valeur estimée (source « prix saisi ») ; les
  exemplaires en double comptent dans la valeur du catalogue et des statistiques, comme dans la
  valeur estimée. Le réglage « Mots-clés édition spéciale », devenu sans effet, est retiré.

- **Relevés de prix conformes** (audit 2026-12, lot 2) : toutes les lectures de pages boutiques passent
  par un seul chemin (`app/pricing.py`). robots.txt est lu selon la RFC 9309 (jokers `*` et `$`, règle
  la plus longue : « Disallow: /*?q= » est désormais respecté), chaque redirection est revérifiée (hôte
  exclu, robots.txt de l'hôte d'arrivée, délai par domaine ; 3 au plus) et les adresses non publiques
  sont refusées (boutique saisie en `localhost`, IP privée, `.local`… : refus à l'enregistrement ;
  nom qui se résout vers une adresse interne : refus à la lecture). « Relever les prix » d'un tome
  (`POST /api/prices/check`) et le comparateur « Comparer les prix en boutique » (désormais
  `GET /api/shops/search`, avec `refresh=1` pour « Relancer ») suivent ces règles ; le comparateur
  liste en plus les autres boutiques en lien seulement.
- **Brave Search retiré** : connecteur, clé (interface, `MANGATRACK_BRAVE_API_KEY`, `compose.yml`) et
  repli « via moteur de recherche ». Le lien « Chercher via Google » reste proposé. Une clé déjà
  enregistrée reste en base, inutilisée, et toujours retirée des exports.
- **API retirée** : `POST /api/search` (remplacé par `GET /api/shops/search`). Une ancienne interface
  qui envoie encore `brave_api_key` à `PUT /api/account/integrations` est ignorée sans erreur.
- Accueil, Achats : sans budget mensuel défini, plus de « budget épuisé » ; liens internes corrigés
  (« Définir mon budget », « Dépenses du mois », « tomes à compléter ») et vérifiés par un test.
- Développement : le serveur de démonstration (`tools/devserver.py`) remplit à nouveau ses profils ;
  `pip-audit` signale les dépendances vulnérables en CI.

- **Budget recentré** : Achats › Budget ne parle plus que de ce que vous mettez de côté. La carte « Payé
  réel et valeur estimée » (et sa répartition par source) en est retirée ; son tableau par catégorie,
  série ou éditeur passe dans Statistiques › Finances (« Valeur actuelle par groupe »), qui montrait déjà
  la valeur de la collection. Trois tuiles au lieu de six (payé, engagé, sorties prévues : le budget et le
  reste sont dans l'en-tête) et une carte **« Pour compléter vos séries »** : coût des tomes manquants et
  nombre de mois au budget actuel, avec un lien vers le plan d'achat.

- **Mode ordinateur** (grand écran et souris) : barre latérale complète avec les sous-écrans de Collection,
  Achats, Statistiques et Paramètres (les onglets de page disparaissent), pastille du nombre d'écarts à
  arbitrer, barre qui reste visible au défilement, contenu sur **toute la largeur** de l'écran.
  Tablette et téléphone gardent l'affichage actuel.
- **Détail d'un tome sous la grille** (tablette et ordinateur) : cliquer un tome affiche son détail juste
  sous la grille de son édition, la case du tome est encadrée ; un autre clic change de tome, « ✕ » ferme.
  Sur téléphone, le détail reste un volet qui monte du bas. Les fiches s'ouvrent en pleine page (plus de
  volet latéral).
- **Paramètres › Signaler un problème** : rapport de bug ou idée (titre, description, étapes, résultat
  attendu, informations techniques facultatives et visibles avant l'envoi), gardé dans MangaTrack
  (migration v14, table `bug_reports`, incluse dans les sauvegardes). Chaque rapport, ou tous, se
  télécharge en Markdown, part par e-mail (SMTP configuré, sinon votre messagerie) ou s'ouvre en ticket
  GitHub prérempli ; « Marquer traité » quand c'est corrigé.
- **Calendrier du mois** dans Achats › Calendrier (à côté de la liste sur grand écran, au-dessus sur
  téléphone) et dans le widget d'accueil « Prochaines sorties » : pastilles aux couleurs d'état (à réserver,
  précommandé, commandé), aujourd'hui cerclé, un jour touché filtre la liste. Bouton « Masquer le
  calendrier » mémorisé (`calendar.achats`, `calendar.home` dans les préférences). Composant
  `MonthCalendar` (`core/calendar.js`), utilisable clavier.
- **Prix par défaut fiables, plus modifiables** : un tome sans prix relevé en boutique (ni Google Books)
  prend le **tarif éditeur de sa catégorie**, lu au catalogue de la **BnF** (notice de dépôt légal, zone
  UNIMARC 010 $d ; nouveau connecteur `bnf`, **source de base toujours active**, non désactivable). Le prix
  n'est pas relevé tome par tome : les tomes sont rangés par catégorie (celles du barème) et par éditeur,
  et pour chacune MangaTrack lit **une seule fois** 3 tomes témoins récents ; leur médiane sert à tous les
  tomes de la catégorie. Le planificateur relève chaque jour les catégories qui n'ont pas encore de tarif.
  Seulement en dernier recours : un **barème fixe et daté**. Les prix par type, par éditeur, par défaut, « édition
  spéciale » et le barème ne se règlent plus (anciennes valeurs ignorées) ; restent le coefficient
  d'occasion et les mots-clés « édition spéciale ». Paramètres › Budget, prix et boutiques : carte « Tarif
  éditeur par catégorie (BnF) » (tarifs et témoins, en lecture seule). Migration v15 (`official_prices`).
  Routes `GET /api/prices/official/status`, `POST /api/prices/official/refresh` ; `GET /api/prices/learn`
  retirée. Le relevé des prix lancé par l'utilisateur n'interroge pas la BnF (relevée seule, chaque jour). Nouvelle source de valeur : `editeur`
  (tarif BnF de la catégorie).
- **Relevés de prix avec votre navigateur** : un relevé ou un aperçu lancé par l'utilisateur envoie aux
  boutiques le User-Agent et la langue de son navigateur (MangaTrack agit pour lui), jamais ses cookies
  ni sa session. robots.txt reste lu avec l'identité de MangaTrack et un refus (403, défi anti-robot)
  n'est pas réessayé. Les relevés planifiés gardent l'identité de l'application.
- Boutique **Decitre retirée** (fermée), y compris des listes de boutiques déjà enregistrées.
- Favori « Envoyer à MangaTrack » : lit aussi le prix affiché des pages sans données produit (Amazon,
  FNAC…), l'ISBN dans le texte de la page et l'ASIN dans l'adresse Amazon.
- **Accueil restructuré** : bande de chiffres clés (séries, tomes possédés, à lire, manquants, à paraître),
  puis quatre rubriques titrées : À lire, Budget et achats, Compléter ma collection, Suivi. La
  personnalisation (masquer, réordonner) se fait à l'intérieur de chaque rubrique.
- **Écarts entre sources › « Mettre à jour MangaCollec »** : après confirmation, chaque page MangaCollec à
  modifier s'ouvre à tour de rôle (« C'est fait, suivante »), puis « Synchroniser pour vérifier ».
  MangaTrack n'écrit toujours rien lui-même sur le site.
- **Paramètres › Application et mises à jour** : version installée, vérification des versions publiées
  sur GitHub (nouveau connecteur `github`, désactivé par défaut, au plus une fois par jour, « Vérifier
  maintenant »), message au démarrage quand une nouvelle version existe ; installation sur téléphone ;
  feuille de route mobile (mode autonome, synchronisation téléphone ⇄ serveur, applications Android et
  iPhone : en préparation). Routes `GET /api/system/update`, `POST /api/system/update/check`.
- README et index de la documentation réécrits pour être lus par un utilisateur ; nouveau `docs/MOBILE.md`.

## Non publié — recherche « Boruto tome 4 » et aide du mode magasin

- La recherche comprend un numéro de tome écrit naturellement : « Boruto tome 4 », « Naruto t12 », « vol. 4 »,
  « n°4 », « #4 », « Boruto 4 ». Un titre qui contient lui-même un numéro (« Kaiju n°8 », « Mob Psycho 100 »)
  reste un titre. Les recherches en ligne ne reçoivent que le titre.
- Mode magasin : « Boruto tome 4 » donne directement la réponse pour ce tome (choix si plusieurs éditions) ;
  encadré « Comment ça marche ? » en haut de la page.

## Non publié — résumés en français

- Les résumés de séries et d'œuvres découvertes s'affichent **en français** (Wikipédia FR). Le résumé anglais
  d'AniList n'apparaît plus en repli : sans page Wikipédia FR, la fiche indique qu'il n'y a pas de résumé en
  français et qu'il en existe un en anglais.
- Nouveau réglage **Paramètres › Apparence › Langue des résumés** (Français / Anglais), réglage `content_language`.

## Non publié — écarts entre sources

- **Paramètres › Écarts entre sources** : MangaTrack compare votre collection (tomes possédés, éditions suivies,
  coffrets) à la dernière lecture de chaque site synchronisé (MangaCollec pour l'instant) et liste chaque différence
  avec les deux valeurs.
- Arbitrage écart par écart ou en lot : **Garder MangaTrack** (le changement passe dans « À reporter sur MangaCollec »,
  avec un lien vers la page de la série), **Reprendre MangaCollec** (MangaTrack prend la valeur du site, après
  confirmation si des tomes sortent de la collection), **Ignorer**. Rien n'est écrit sur MangaCollec.
- La synchronisation suivante vérifie les reports : un changement fait sur MangaCollec sort de la liste tout seul
  (« N report(s) vérifié(s) » dans le journal de synchro). Une décision devient caduque si l'élément change dans MangaTrack.
- Migration v13 : table `source_decisions` (sauvegardée dans l'export personnel). API : `GET /api/sources/diff`,
  `POST /api/sources/diff/decisions`.

## Non publié — renommage complet en MangaTrack

- Dépôt autonome `MangaTrack` (sorti de DMS-PROD, historique conservé).
- Identifiants techniques renommés : projet compose et image `mangatrack`, secrets `MANGATRACK_SECRETS_DIR`
  (`/etc/mangatrack`), variables Semaphore `MANGATRACK_*`, base `mangatrack.db`, sauvegardes `mangatrack-*`.
- Compatibilité : `mangacollec-addon.db` est renommée au démarrage si `mangatrack.db` n'existe pas ; les exports
  `mangacollec-addon/personal-v1` à `v3` restent importables. Les anciennes sauvegardes `mangacollec-addon-*` ne sont
  plus concernées par la rotation (à supprimer à la main).
- Déploiement Semaphore : migration automatique des volumes, secrets et sauvegardes (DMS-PROD,
  `ANSIBLE/playbooks/docker/projects/mangatrack`). Mode manuel : le projet compose s'appelle désormais
  `mangatrack` ; copier les volumes `mangacollec-addon_*` vers `mangatrack_*` avant `docker compose up`.

## 4.1.0 — 2026-11-30 (branche main) — prix, valeur, envies, fiche façon BetaSeries

Demandes recueillies dans `docs/BESOINS-4.1.md` ; étude des sources dans `docs/RECHERCHE-SOURCES-4.1.md`.

- **Payé réel et valeur estimée**, côte à côte et jamais additionnés : Budget, Stats, fiche série, panneau tome.
  La valeur vient du prix relevé en boutique, puis de Google Books, puis d'un **barème par catégorie** (poche,
  grand format, kanzenban, collector, coffret, light novel, artbook, manhwa, BD) modifiable dans Paramètres.
  C'est une estimation, présentée comme telle avec sa source et le taux de tomes au prix observé.
- **Mode magasin** : la section « En boutique » interroge directement les boutiques qui le permettent (BDfugue,
  Vinted, Cultura, Decitre) et affiche leurs résultats. L'application se présente sous son propre nom, respecte
  robots.txt et espace ses requêtes. Un refus donne un lien direct, sans contournement.
- **Prix des sites protégés** (Amazon, FNAC, Cultura, Vinted, Leboncoin) : favori « Envoyer à MangaTrack » et
  partage depuis le mobile. Le prix de la page que vous consultez arrive dans un formulaire à confirmer (`#/capture`).
- **Achats › Envies** : séries non possédées et tomes à acheter, classés par priorité (1 à 3), date de sortie ou
  coût, avec totaux par priorité. Une envie n'entre jamais dans la collection.
- **Fiche série façon BetaSeries** : note de référence MangaUpdates (repli AniList) séparée de votre note,
  statut, démographie corrigeable, description repliable, « Où l'acheter », onglets Tomes · Casting · Univers ·
  Infos, concordance avec MangaCollec (« Identique » ou liste des écarts), liens vers d'autres sites
  (Manga-Sanctuary en lien seulement : pas d'API, reprise interdite par ses conditions).
- **Panneau tome** : date de sortie, ISBN copiable, prix et valeur, **couverture propre au tome** (adresse https
  ou fichier PNG/JPEG/WebP ≤ 2 Mo).
- **Statistiques** redessinées : palette catégorielle validée en clair et sombre, anneaux, jauges, aires,
  info-bulles au clavier ; vue d'ensemble **personnalisable** (blocs à choisir, réordonner, masquer) ; retour de
  la **longueur d'étagère** ; répartition et filtre **par démographie** (shōnen, seinen, shōjo, josei, kodomo).
- **Liens Amazon** `/dp/{asin}` (ASIN, puis ISBN-10, puis recherche), y compris pour les ISBN 979.
- **Connecteurs** (désactivés par défaut) : MangaUpdates (note, statut, genres), Google Books (fiche et prix
  catalogue ; une clé facultative `GOOGLE_BOOKS_API_KEY` est conseillée, le quota sans clé étant nul), AniList
  (casting).
- **Migrations** v10 (cache `book_info`), v11 (envie par série, démographie des séries locales), v12
  (`prices.source` : relevé automatique ou capture). Sauvegarde automatique avant chaque migration.

## 4.0.0 — 2026-11-29 (branche main) — refonte complète

Issue d'audits menés en parallèle par des agents dans le navigateur, sur des jeux de 0 à 4 400 tomes
(`docs/audit-4.0/`), puis d'arbitrages (`docs/REFONTE-PLAN.md`) et d'une validation design, QA et utilisateurs.

- **Nouvelle interface** (modules ES sans build, CSP stricte conservée) : navigation Accueil · Collection · ＋ ·
  Achats · Stats, avec barre en bas sur mobile et rail sur ordinateur ; recherche globale dans l'en-tête ;
  Paramètres à part, avec un mode Avancé pour les outils techniques. Design system documenté
  (`docs/DESIGN-SYSTEM.md`), thèmes clair et sombre.
- **Possession ≠ lecture** : 7 états de tome (lu, possédé non lu, manquant, commandé, précommandé, non paru,
  prêté), distingués par la forme et l'icône en plus de la couleur, avec une légende commune. En mode Lecture,
  seuls les tomes lus sont verts.
- **Fiche série en page** (`#/serie/<id>`, bouton Retour, filtres, recherche et défilement de la collection
  conservés) : descriptif, auteurs, éditions, coffrets, prochaines sorties, achats et dépenses, coût pour
  compléter, notes, priorité, favori. Panneau tome (`#/serie/<id>/tome/<vid>`) pour les actions courtes.
- **Collection = ce que je possède** : la recherche globale trouve aussi les séries non possédées (catalogue
  local et connecteurs actifs). Elle propose de les **suivre** ou de les **mettre en liste d'achats**, sans les
  ajouter à la collection. Les séries suivies sont dans Achats › Suivies.
- **Bibliothèque pour les grosses collections** : modes grille, compacte, liste et tableau, densité réglable,
  filtres combinés et sauvegardés, favoris, listes personnelles, actions groupées.
- **Accueil assistant** : widgets actionnables (quoi acheter, sorties, manquants, presque complètes, budget,
  reste à lire) qu'on peut réordonner et masquer.
- **Achats et budget** : registre des dépenses (source unique du « payé », sans double comptage),
  commandes, précommandes imputées à leur mois de sortie, remboursements, frais de port, achat direct, plan
  d'achat expliqué, calendrier des sorties, budgets par série.
- **Statistiques centralisées** : vue d'ensemble, collection, lecture, finances, auteurs, éditeurs, genres,
  éditions, temps, avec filtres de période, éditeur, catégorie et série.
- **Mode magasin** : « Je l'ai déjà ? » et « Ça rentre dans mon budget ? » par titre ou ISBN, avec un panier du
  jour.
- **Performances** : `/api/data` 864 → 115 ms, `/api/plan` 1 112 → 59 ms, `/api/stats` 592 → 83 ms sur
  4 400 tomes ; ETag et réponse 304 sur les données.
- **Migrations** v6 (registre), v7 (précommandes), v8 (listes, priorité, favori), avec sauvegarde automatique
  avant migration. À noter après la mise à jour : le « payé » du mois peut augmenter, car les exemplaires
  supplémentaires entrent au registre. L'« engagé » peut baisser, car une précommande compte au mois de sa sortie.
- **Migration v9** : toute dépense du registre reçoit une date de débit (date d'achat, sinon date de saisie).
  Un prix saisi sans date compte donc désormais dans un mois, et le « payé » est identique dans l'Accueil, le
  Budget, les Stats et la fiche série. La sauvegarde avant migration est écrite dans `BACKUP_DIR` (`/backups`),
  hors du volume de la base, avec repli sur `DATA_DIR/backups`.
- **Budget non défini** : le budget de 60 € n'était qu'une valeur par défaut. Sur une base où il n'a jamais été
  saisi, l'application affiche désormais « Définir mon budget ». Un budget enregistré est conservé.
- **Import CSV** : les colonnes Lu, Prix payé, Emplacement et Note sont reprises. L'aperçu signale les colonnes
  ignorées et les conflits de prix. Réimporter son propre export ne change rien.
- **Hors ligne** : tous les modules sont mis en cache à l'installation. Un écran resté en erreur se recharge
  au retour du réseau.
- **Contrôle automatique** : un test échoue si une classe utilisée par l'interface n'a aucun style
  (`tools/check_css_classes.py`).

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
