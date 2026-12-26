# Utilisation

## Navigation

**Téléphone et tablette** : barre du bas (Accueil · Collection · ＋ · Achats · Stats), ou rail à
gauche sur tablette ; les rubriques d'une page sont des onglets en haut de la page.

**Ordinateur** (grand écran et souris) : barre latérale complète. Chaque groupe (Collection, Achats,
Statistiques, Paramètres) se déplie sur ses sous-écrans ; Mode magasin et Écarts entre sources
(avec le nombre d'écarts à arbitrer) sont en bas. Le contenu occupe toute la largeur de l'écran.

Dans une fiche série (tablette et ordinateur), cliquer un tome affiche son **détail juste sous la
grille** de son édition ; cliquer un autre tome change le détail, « ✕ » le ferme. Sur téléphone, le
détail s'ouvre dans un volet qui monte du bas.

En haut : recherche globale (raccourci `/`) et Paramètres ⚙. Le bouton ＋ ajoute une série, scanne
un tome ou importe un fichier. Sur téléphone, « Sur l'écran d'accueil » (iPhone) ou « Installer
l'application » (Android) installe MangaTrack en plein écran (voir [MOBILE.md](MOBILE.md)).

## Structure des pages

Chaque page : **en-tête** (titre, résumé chiffré, menu « ⤓ Exporter » : Excel ou e-mail) →
**recherche** → **Filtres** (repliés par défaut) → contenu. Les filtres en listes (Éditeur, Genre, Type, Parution, Auteur, Suivi…) ne
proposent que des valeurs présentes, avec leur nombre ; les filtres actifs apparaissent
en puces « ✕ » au-dessus du contenu, « Tout effacer » les retire. Ils restent appliqués
en passant de Collection à Manquants ou Sorties.

## Recherche

La barre de recherche filtre l'écran courant (Collection, Manquants, Sorties, Idées,
Budget). Tous les termes doivent correspondre ; les accents et la casse sont ignorés.
La syntaxe ci-dessous reste disponible pour aller plus vite (bouton « ? »).

| Syntaxe | Effet | Exemple |
| --- | --- | --- |
| `mot` | texte libre (titre, édition, éditeur, auteurs, genres, ISBN) | `frieren` |
| `"expression"` | expression exacte | `"one piece"` |
| `-terme` | exclusion | `-statut:terminée` |
| `editeur:` (`ed:`) | éditeur | `editeur:glenat` |
| `auteur:` (`a:`) | auteur | `auteur:toriyama` |
| `genre:` (`g:`) | genre | `genre:seinen` |
| `type:` (`t:`) | type | `type:manhwa` |
| `statut:` (`s:`) | En cours, Terminée, Arrêt de commercialisation, Inachevée | `statut:cours` |
| `suivi:` | suivie, abandonnée, non suivie | `suivi:abandonnée` |
| `annee:` | année de parution du tome | `annee:2025` |
| `isbn:` | ISBN | `isbn:978250508` |
| `serie:` | titre de série | `serie:berserk` |
| `etat:` | Possédé, Manquant, À paraître | `etat:manquant` |
| `categorie:` | catégorie de suggestion | `categorie:univers` |
| `prix>` / `prix<` | prix neuf (tome) ou coût (suggestion) | `prix>10` |
| `tome>` / `tome<` | numéro de tome (ou nombre de tomes) | `tome<4` |

**Un tome précis en langage courant** : `boruto tome 4`, `naruto t12`, `t.4`, `vol. 4`, `volume 4`,
`n°4`, `#4`, ou un nombre en fin de saisie quand le reste désigne une de vos séries (`boruto 4`).
Le numéro n'est décodé que si la saisie entière n'est pas déjà un titre : `Kaiju n°8` ou
`Mob Psycho 100` restent des titres, `Kaiju n°8 tome 3` vise le tome 3. La recherche de l'en-tête
affiche « Tome 4 de « boruto » » et n'envoie que le titre aux recherches en ligne.

## Accueil

En haut, les **chiffres clés** (séries, tomes possédés, à lire, manquants, à paraître) : chacun ouvre
la liste correspondante. Puis quatre rubriques :

| Rubrique | Contenu |
| --- | --- |
| **À lire** | Continuer ma lecture (prochain tome de chaque série, bouton « Lu »), reste à lire et durée estimée |
| **Budget et achats** | Reste à dépenser ce mois, engagé (commandes et précommandes non payées), quoi acheter en priorité |
| **Compléter ma collection** | Séries presque complètes, tomes manquants et leur coût estimé, prochaines sorties |
| **Suivi** | Priorités et favoris, dernières évolutions (30 jours) |

« Personnaliser » permet de masquer ou réordonner les blocs à l'intérieur de chaque rubrique.

**Prochaines sorties** affiche un **mini-calendrier** du mois : une pastille marque chaque jour de
sortie (contour neutre hachuré = à réserver, pointillé bleu = précommandé, plein bleu = commandé ;
un chiffre si plusieurs tomes sortent ce jour-là), aujourd'hui est cerclé. Toucher un jour montre
ses sorties ; le toucher à nouveau, ou « Les 14 prochains jours », revient à la liste habituelle.
**Masquer le calendrier** / **Afficher le calendrier** : le choix est mémorisé (préférences du
compte, ou de l'appareil si le serveur est injoignable).
Les statistiques détaillées sont dans **Statistiques**.

## Collection

- **Couvertures / Liste / Éditions / Tomes** : bascule l'affichage. **Couvertures** (par
  défaut) montre une vignette par série : liseré et pastille de couleur = état (rouge
  « −3 » = 3 tomes à compléter, bleu ↻ à jour, vert ✓ complète, or ★ intégrale), barre
  de progression et « possédés / parus ». **Liste** : une ligne par série avec ses extras.
- Puces d'état au-dessus : **Toutes, À compléter, À jour, Complètes, ★ Intégrales**.
- **Fiche série** (toucher une série, ou « ← Série et univers » depuis une édition) :
  possédés / manquants / à paraître / valeur, puis chaque **édition en grille de tomes**
  (plein = possédé, pointillé rouge = manquant, pointillé orange = à paraître ; toucher un
  tome ouvre ses prix), puis l'**univers** : chaque extra ou dérivé possédé avec sa propre
  grille, et la liste « À trouver » (liens MangaCollec). « ＋ manquants à la liste » en bas.
- **Filtres → Afficher** : Ma collection, Séries abandonnées (éditions que vous ne
  suivez plus) ou Tout.
- **État de collection** (filtres avec compteurs, badge et bande de couleur sur chaque ligne) :

  | État | Signification |
  | --- | --- |
  | ★ **Collection complète** (or) | série finie, tous les tomes **et** tous les extras de son univers : databooks, guides, hors-séries, fanbooks, artbooks, anime comics, romans, séries dérivées |
  | ✓ **Série complète** (vert) | série finie et tous ses tomes, mais des extras manquent (« 2 extras à trouver ») |
  | ↻ **À jour** (bleu) | série en cours, tous les tomes parus possédés |
  | ◌ **Incomplète** (rouge) | au moins un tome paru manquant (« 3 manquants ») |

  Une série à plusieurs éditions est incomplète dès qu'une édition l'est. En mode
  Éditions et Tomes, seuls les trois derniers états s'appliquent (l'univers concerne la série).
- **Extras rangés sous leur série** : en mode Séries, « Bleach - Official Bootleg » ou
  « Bleach 13th Blades » n'ont pas de ligne propre, ils sont comptés dans « Bleach »
  (badge « +3 extras »). En dépliant la série, la liste **Univers** montre chaque extra :
  ✓ possédé, ◐ commencé, ○ à trouver (lien MangaCollec). Un extra que vous ne voulez pas
  (« Pas intéressé » dans Idées) n'est plus exigé pour la collection complète.
- L'univers est déduit des titres MangaCollec connus (nom de la franchise commun) : un
  extra au titre très différent n'est pas détecté ; une synchronisation complète lit les
  pages auteurs et enrichit ce catalogue.
- Recherche : `etat:complète`, `etat:incomplète`, `etat:"à jour"`.
- Toucher une ligne ouvre la **fiche** : grille des tomes (vert = possédé, pointillés
  rouges = manquant, orange = à paraître), valeur, coût pour compléter.
- **Prix unitaire** : remplace le prix moyen pour toute l'édition (utile pour les
  perfect editions, coffrets, imports). « Prix par défaut » annule la saisie et revient au prix
éditeur officiel (BnF), sinon à une estimation (voir Paramètres › Budget, prix et boutiques).
- **Mangas liés** (bas de la fiche) : séries des mêmes auteurs ou du même univers, avec
  « ✓ Dans la collection · N tomes » ou « Pas dans la collection ». Une série possédée
  ouvre sa fiche ; sinon, sa page MangaCollec.
- Toucher un tome ouvre ses **liens boutiques** et **prix relevés**.

## Achats → À compléter

Tomes parus non possédés des éditions suivies (« Inclure les tomes à paraître » dans les
Filtres pour élargir).

- **Par série** (par défaut) : une carte par édition avec la grille complète (ce que vous
  avez et ce qui manque), « Manquent : t. 6–13 », le nombre et le coût, et les actions
  « Tous à la liste », « Prix du t.N » ; toucher le titre ouvre la fiche série. Tri : les plus proches d'être
  complètes, coût, risque d'épuisement d'abord, alphabétique.
- **Liste** : un tome par ligne, sélection multiple, relevé de prix par lot.
- L'export Excel donne toujours la liste des tomes, dans l'ordre affiché. **⚠ épuisement** signale un tome d'une édition en arrêt de commercialisation :
son stock ne sera pas renouvelé. Cocher des lignes puis :

- **Ajouter à la liste** : crée les éléments dans À faire (sans doublon) ;
- **Relever les prix** : interroge les boutiques « auto » (15 tomes maximum par lot).

## Achats → Sorties

Tomes à paraître des éditions suivies sur l'horizon choisi (90 jours par défaut),
regroupés par mois avec le budget mensuel. **＋** ajoute un tome à la liste ;
**Envoyer sur Discord** publie le planning des 30 prochains jours.

**Calendrier du mois** (Achats › Calendrier) : au-dessus de la liste sur téléphone, à côté sur
grand écran. Flèches pour changer de mois, « Ce mois-ci » pour revenir. Les pastilles reprennent
les états de tome (à réserver, précommandé, commandé). Toucher un jour filtre la liste sur ses
sorties (« Sorties du 21 janvier 2027 ») ; un second toucher ou « Toutes les sorties » retire le
filtre. Au clavier : flèches (jour, semaine), Début / Fin (semaine), Page préc. / suiv. (mois),
Entrée pour choisir. **Masquer le calendrier** le replie ; le choix est mémorisé.

## Découvrir

| Catégorie | Règle |
| --- | --- |
| Mêmes auteurs | autres séries d'un auteur (scénariste, dessinateur, auteur original…) d'une de vos séries |
| Même univers | titre contenant le nom de la franchise d'une de vos séries |
| Éditions liées | édition rattachée à une édition suivie (variante, spécial) |
| Autres éditions | rééditions, perfect, deluxe… de séries que vous avez déjà — **masquée par défaut** |

Chaque idée indique si la série est déjà dans la collection (et combien de tomes, cas
des autres éditions) ; « Seulement les séries non commencées » masque les autres.
Le score favorise les liens multiples puis la popularité. **Pas intéressé** écarte une
idée (Réglages → « Réafficher les suggestions écartées » pour annuler).

## Infos de série, note et avis

Dans la fiche série, l'encadré d'infos montre : note de la communauté AniList (/100),
nombre de lecteurs, statut **au Japon** et nombre de tomes japonais — d'où « France : 20
parus → 8 à venir » —, années, genres et thèmes, résumé **Wikipédia FR** (sinon le résumé
anglais d'AniList), et le carrousel **« Les fans de cette série aiment aussi »**.

- **Ma note** (0-10) et **Mon avis** : affichés dans la Collection (★), ils pèsent sur
  les recommandations (8-10 renforcent, 0 exclut la série des calculs).
- « Sources et correction » : si la correspondance AniList est fausse ou incertaine,
  coller le bon lien `https://anilist.co/manga/<id>` ; « Recherche automatique » annule.
- Données mises en cache 30 jours ; enrichissement automatique chaque nuit (40 séries).

## Idées : « Les fans aiment aussi »

Onglet par défaut des Idées. Les recommandations votées par les lecteurs AniList pour
chacune de vos séries sont additionnées : une série recommandée par les fans de
plusieurs de vos séries passe en tête (« Les fans de Arslān, Berserk l'adorent »).
Votre **profil de lecteur** (genres et thèmes dominants) s'affiche au-dessus.
« Analyser ma collection » enrichit tout de suite (≈ 1 série par seconde).
« Édité en France » = série retrouvée dans le catalogue MangaCollec connu localement
(＋ À la liste) ; sinon « Chercher en France ».

## Mon exemplaire et prêts

Fiche d'un tome → **Mon exemplaire** : ✓ Je l'ai / Je ne l'ai plus (mode local), prix
payé, date d'achat, boutique, état, particularités (EO, collector, dédicacé, ex-libris…),
emplacement (étagère, carton), note. Le total « Payé réel » apparaît sur l'Accueil.
**Prêt** : « Prêter à… » (un tome ou toute l'édition), « Rendu » ; liste des prêts en
cours dans Réglages. **Historique des prix** relevés et meilleur prix vu.

## Votre collection, indépendante des sites

L'addon est la **référence** : tout ce que vous y faites prime sur les sources et survit
aux synchronisations. MangaCollec n'est qu'un connecteur, facultatif.

### Ajouter une série

Collection → **＋ Ajouter une série** :

1. **Rechercher** dans le catalogue connu (séries lues sur MangaCollec, créations locales) :
   « ✓ Dans la collection » ou **＋ Suivre** (les tomes sont récupérés automatiquement).
2. Pas trouvé ? **Chercher sur AniList** → « Créer à partir de cette fiche » (titre,
   nombre de tomes, couverture, statut pré-remplis).
3. **Coller un lien MangaCollec** d'une série.
4. **Créer la série à la main** : titre, éditeur, type, statut, tomes parus, tomes
   possédés (« 1-5, 7 »), ISBN du tome 1, couverture.

Un tome scanné inconnu (Prix → 📷) propose « ＋ Créer ce tome » : l'ISBN est identifié
via Open Library (puis Google Books) et pré-remplit la création.

### Gérer, retirer, supprimer

Fiche série → **Gérer la série** :

- **Retirer de ma collection** (toute série) : elle disparaît, même si MangaCollec la
  contient encore ; « Annuler » juste après pour revenir en arrière.
- Séries créées dans l'addon : **＋ Nouveau tome** (ISBN, date, possédé) et **Supprimer la série**.
- Fiche d'un tome → « ✓ Je l'ai / Je ne l'ai plus », « ＋ Suivre » sur une édition.

### Sources et connecteurs (Réglages, en tête)

- **MangaCollec** : actif ou désactivé ; **Adopter en local** copie suivis et possessions
  dans la collection locale → vous pouvez ensuite désactiver MangaCollec sans rien perdre
  (son catalogue public reste utilisé pour les nouveaux tomes des séries suivies).
  Désactiver sans adopter retire ses tomes de la collection (réversible).
- **Importer** un CSV ou Excel (colonnes Série, Tome, ISBN, Possédé, Éditeur — export
  d'un autre site ou votre tableur) : rapprochement par ISBN puis par « série + tome »,
  création des séries inconnues (case à cocher) et rapport des lignes non reconnues.
  Ou coller une **liste d'ISBN** (tomes possédés).
- **Exporter toute la collection** en CSV réimportable (y compris prix payé, état,
  emplacement, note) : votre collection vous appartient.

### À reporter sur vos autres outils (⇄)

Chaque changement fait dans l'addon (ajout, retrait, tome possédé, création, import)
alimente la liste **⇄ À reporter** (badge en haut). Pour chaque outil actif, un bouton
ouvre la bonne page (la série sur MangaCollec, une recherche sur Nautiljon ou Manga-news…)
puis **✓** quand c'est reporté ; « Tout fait » solde la ligne. Les changements successifs
d'une même série sont regroupés. Outils et liens se règlent dans Réglages → Sources
(`{query}` = titre, `{mangacollec}` = page MangaCollec de la série).
Écrire automatiquement chez eux demanderait leurs API privées et vos identifiants :
la propagation reste donc assistée, en un clic par outil.

## Application et mises à jour

**Paramètres › Application et mises à jour** : version installée et vérification des nouvelles
versions publiées sur GitHub (à activer ; une fois par jour au plus, ou « Vérifier maintenant »).
Quand une version plus récente existe, un message s'affiche au démarrage avec un lien vers ses
notes ; la mise à jour se fait ensuite sur le serveur ([installation](installation.md#mise-à-jour)).
La même page explique l'installation sur téléphone et ce qui est en préparation pour le mobile.

## Signaler un problème

**Paramètres › Signaler un problème** : choisissez « Un problème » ou « Une idée », donnez un titre et
une description (les étapes et le résultat attendu sont facultatifs). « Joindre les informations
techniques » ajoute la version, l'appareil, la taille d'écran, la page et les dernières erreurs ;
« Voir les informations jointes » les montre avant l'enregistrement (jamais de mot de passe ni le
contenu de votre collection). Les rapports restent dans « Mes rapports » : **Télécharger** (fichier
Markdown), **E-mail** (par le serveur si l'e-mail est configuré, sinon votre messagerie), **Ticket
GitHub** (prérempli, compte GitHub nécessaire), **Marquer traité** une fois corrigé. « Tout
télécharger » regroupe tous les rapports dans un seul fichier.

## Mode magasin

Pour la librairie, une convention ou un salon (menu ＋ › Mode magasin) : savoir en quelques
secondes si vous avez déjà un tome et si l'achat rentre dans le budget. L'encadré « Comment ça
marche ? » le rappelle en haut de la page (ouvert jusqu'à ce que vous le refermiez).

1. **Cherchez** : scannez le code-barres (ISBN) ou tapez le titre, avec le numéro pour un tome
   précis (« Boruto tome 4 » donne directement la réponse pour ce tome ; plusieurs éditions → choix).
2. **Lisez la réponse** : Déjà possédé, Il vous manque, Déjà commandé ou Pas encore paru ; pour une
   série, la liste des tomes manquants.
3. **Ajoutez au panier** : total, port et reste du budget du mois.
4. **« J'ai acheté »** : le tome entre dans la collection avec le prix payé (compté dans le budget).

« En boutique » montre les prix des sites configurés. Le panier reste sur l'appareil, même sans
réseau, et il est effacé à la déconnexion.

## Scanner un tome

Prix → **📷 Scanner** (Chrome ou Edge sur Android ; ailleurs, saisir l'ISBN) : visez le
code-barres. Verdict immédiat — « ✓ Vous l'avez déjà ! », « Il vous manque : à prendre ! »,
« À paraître », « Inconnu » — avec « Je viens de l'acheter », « À la liste », « Fiche
série » ou « Comparer les prix ». Idéal en boutique ou en convention pour éviter les doublons.

## Liste cadeaux

Budget → **🎁 Liste cadeaux à partager** → « Créer » : une page en lecture seule, sans
connexion, à envoyer à la famille (« Partager » utilise le partage du téléphone). Elle
contient les éléments « À acheter » cochés 🎁 dans la liste d'achats, avec couverture,
prix indicatif, ISBN et liens boutiques. « Nouvelle adresse » révoque l'ancienne.

## Sauvegardes

Réglages → **Sauvegardes** : « Sauvegarde personnelle (.json) » (liste, notes,
exemplaires, prêts, mode local, réglages, prix), « Base complète (.db) », et restauration
d'une sauvegarde personnelle. Sauvegarde automatique chaque nuit dans le dossier
`mangatrack_backup_dir` (NAS possible), 14 conservées.

## Prix (comparateur de boutiques)

- Saisir un **ISBN**, un titre ou **« Série tome N »** : la saisie propose vos tomes
  manquants et à paraître (avec leur ISBN), vos séries et les idées. Les raccourcis
  « À acheter » lancent directement la recherche des prochains tomes.
- Depuis la fiche d'un tome : **⌕ Comparer les boutiques**.
- Chaque boutique à recherche directe affiche ses résultats (titre, prix) lus dans le respect
  de son robots.txt ; une boutique qui refuse, ou sans recherche directe, donne le lien direct
  (« Autres boutiques »). « Chercher via Google » ouvre la requête `site:` dans votre navigateur.
- Les résultats d'un autre tome (lots, numéro différent) sont grisés « autre tome ? ».
  « Moins cher trouvé » ne retient que les résultats conformes.
- **Actualiser** ignore le cache de 6 h.

Détails, constats par site et limites : [sources-et-limites](sources-et-limites.md).

Quand vous lancez un relevé ou un aperçu, MangaTrack se présente aux boutiques avec **votre navigateur**
(son identité et sa langue, jamais vos cookies). Un site qui refuse quand même reste un lien : ouvrez-le,
puis utilisez le favori ci-dessous.

### Prix par défaut : tarif éditeur par catégorie (BnF)

Quand aucun prix n'est relevé en boutique, MangaTrack prend le **prix public fixé par l'éditeur**
(en France, le prix du livre est unique), lu au catalogue de la **Bibliothèque nationale de France**.
Ce prix n'est pas cherché tome par tome : chaque tome est rangé dans une catégorie (manga poche,
grand format, collector…) et par éditeur, et MangaTrack lit **une seule fois** le prix de trois tomes
récents de chaque catégorie. Le tarif obtenu (par exemple « Manga poche · Kana : 7,10 € ») sert à tous
les tomes et séries de la catégorie. C'est une source de base, automatique : une nouvelle catégorie
(nouvel éditeur, nouveau format) est relevée au passage quotidien suivant. Paramètres › Budget, prix
et boutiques › **Tarif éditeur par catégorie (BnF)** affiche les tarifs. Ce relevé ne fait pas partie
du relevé des prix en boutique que vous lancez (bouton « Relever les prix ») : il n'y a rien à déclencher.

**Un seul prix par tome**, le même partout (valeur de la collection, statistiques, en-tête de la
bibliothèque, plan d'achat, envies, exports), pris dans cet ordre : dernier prix neuf relevé en
boutique ; prix saisi pour l'édition (fiche série › Prix unitaire) ; prix Google Books du tome ;
tarif BnF de sa catégorie ; en dernier recours un **barème fixe** par catégorie (affiché, daté, non
modifiable — 7,50 € pour un manga poche). Seul le coefficient d'occasion se règle encore. Les
exemplaires en double possédés comptent chacun dans la valeur.

### Envoyer un prix depuis la page d'une boutique (favori « Envoyer à MangaTrack »)

Amazon, FNAC, Cultura, Vinted et Leboncoin refusent les programmes : MangaTrack ne lit donc pas
leurs pages. À la place, **c'est vous** qui consultez la page produit dans votre navigateur, et
un favori transmet à MangaTrack ce que la page affiche déjà.

1. Récupérer le code du favori : `GET /api/capture/bookmarklet` (connecté) renvoie `bookmarklet`,
   une adresse `javascript:…` propre à votre installation (elle contient l'adresse de MangaTrack).
2. Créer un favori (clic droit sur la barre de favoris → Ajouter une page), nom « Envoyer à
   MangaTrack », adresse = ce code (un lien à glisser dans la barre sera proposé dans Réglages
   quand l'écran sera livré).
3. Sur la page d'un manga chez une boutique configurée, cliquer le favori : il lit les données
   produit publiques de la page (JSON-LD `Product`/`Offer` : prix, devise, `gtin13`/`isbn` ;
   à défaut les balises `product:price:amount` / `og:title`), puis **ouvre** MangaTrack
   (`/capture?url=…&price=…&isbn=…`) dans un nouvel onglet.
4. MangaTrack affiche le tome reconnu (par ISBN, sinon à choisir), la boutique et le prix :
   **rien n'est enregistré tant que vous n'avez pas confirmé**.

Pourquoi ce n'est pas du scraping : aucune requête n'est faite par le serveur MangaTrack vers la
boutique, aucun robot, aucun en-tête déguisé ; le favori ne fait aucun appel réseau (`fetch`), il
ouvre seulement une page. C'est l'équivalent d'une saisie manuelle pré-remplie. Le prix est
accepté seulement pour une boutique configurée (domaine de la page), en https, entre 0 et 1 000 €.

Limites : certaines pages n'ont pas de JSON-LD (prix à saisir) ; Safari peut bloquer un favori
`javascript:` sur les sites à politique de sécurité stricte (non vérifié) ; Firefox et Chrome
l'acceptent.

**Sur mobile** (PWA installée, Android/Chrome) : depuis la page produit, **Partager → MangaTrack**.
Le partage transmet l'adresse et le titre (pas le prix) : MangaTrack reconnaît l'ISBN ou l'ASIN
Amazon dans l'adresse, vous saisissez le prix puis confirmez. iOS et Firefox ne proposent pas
encore cette cible de partage.

## Budget (et liste d'achats)

Le budget, c'est ce que vous mettez de côté pour compléter votre collection, pas ce
qu'elle vaut aujourd'hui (cette valeur est dans Statistiques › Finances).

**En-tête du mois** : **reste à dépenser** = budget − payé − engagé, puis le reste après
les sorties prévues (rouge si dépassement). **Trois tuiles** : payé ce mois (registre des
dépenses), engagé (commandes en cours et précommandes du mois, pas encore payées), sorties
prévues (tomes suivis à paraître ce mois, pas encore commandés).

**Pour compléter vos séries** : coût des tomes manquants (prix publics ou estimés) et,
si un budget mensuel est défini, le nombre de mois qu'il faut pour tout compléter, hors
nouvelles sorties ; lien vers le plan d'achat.

**Plan d'achat du mois** : remplit le budget disponible (budget − dépensé − commandé),
par priorité :

1. **Sortie du mois** — nouveautés des éditions suivies, pour ne pas décrocher ;
2. **Risque d'épuisement** — tomes manquants d'éditions en arrêt de commercialisation ;
3. **Presque complète** — éditions avec le moins de tomes manquants, puis **Rattrapage**.

Dans une édition, l'ordre des tomes est respecté (un tome hors budget bloque les suivants).
« Ajouter le plan à la liste » crée les éléments en priorité haute ; ⌕ compare les prix.

**Prévisionnel** : coût des sorties suivies sur 6 mois, comparé au budget (rouge si les
seules sorties le dépassent). **Dépenses réelles** : 12 derniers mois.

**Liste d'achats** : statut, priorité, prix, boutique, note, modifiables en ligne. Passer
un élément à « Acheté » enregistre la date du jour (modifiable) : son prix entre alors
dans les dépenses du mois. Le 1er de chaque mois, Discord reçoit le récapitulatif budget.

## Pile à lire

Dans la fiche d'une édition : **Lu jusqu'au tome N** (« Tout lu » prend le dernier tome
possédé, « Ne pas suivre » retire l'édition du calcul). L'Accueil affiche le nombre et la
valeur des tomes possédés non lus, pour les éditions suivies en lecture.

## Calendrier des sorties

Réglages → **Calendrier des sorties** → « Créer l'adresse d'abonnement », puis « S'abonner »
(ou copier l'adresse dans Google Agenda / Outlook / l'agenda du téléphone). Un événement
par tome à paraître des éditions suivies, avec éditeur, prix estimé et ISBN. L'adresse est
secrète et révocable (« Nouvelle adresse »). Le certificat HTTPS étant local, installer
sa racine sur le téléphone pour que l'agenda accepte l'abonnement.

## Exports et e-mail

- **⤓ Excel** exporte le tableau courant **tel qu'affiché** (recherche, filtres et tri
  appliqués), avec en-têtes figés, filtres automatiques et montants en euros.
- **✉ E-mail** envoie ce même fichier en pièce jointe (SMTP requis ; sinon le fichier est
  téléchargé).
- **Réglages → Classeur Excel complet** : onglets Éditions, Tomes possédés, Manquants,
  À paraître, Suggestions, À faire.

## Synchronisation

Automatique chaque nuit (`SYNC_HOUR`). Manuelle dans Réglages :

- **Rapide** : une page (possessions et suivis) — après un achat ;
- **Complète** : + pages série et auteur périmées (nouveaux tomes, éditeurs, idées) ;
- **Tout relire** : force la relecture de toutes les pages.

Les modifications se font toujours sur MangaCollec ; l'addon est en lecture seule.
