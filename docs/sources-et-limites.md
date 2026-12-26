# Sources de données et limites

## MangaCollec

MangaCollec n'offre pas d'API publique documentée. L'addon lit **les mêmes pages publiques
qu'un navigateur non connecté** : chaque page contient l'état de l'application sérialisé
dans `globalThis.APP$SERVERDATA.DATA_STORE` (catalogue normalisé + collection publique).

- Seules les pages `/user/<pseudo>/collection`, `/series/<id>` et `/authors/<id>` sont lues,
  toutes autorisées par le `robots.txt` du site.
- Une requête à la fois, 2 s de pause entre deux pages, cache de 20 h à 14 jours :
  une synchronisation quotidienne lit en général quelques dizaines de pages.
- Le jeton de session présent dans la page n'est **ni extrait ni utilisé** ; aucune API
  privée n'est appelée et rien n'est modifié sur MangaCollec.
- Le profil doit être public. Les lectures, prêts et envies ne figurent pas dans la page
  publique de collection et ne sont donc pas repris.

**Fragilité** : si MangaCollec change la structure de ses pages, la synchronisation
échoue proprement (« Structure de page MangaCollec inattendue ») et les données
précédentes restent consultables. L'adaptation se fait dans `app/mangacollec.py`.

Usage strictement personnel : respecter les conditions d'utilisation de MangaCollec et
ne pas réduire `SYNC_DELAY_SECONDS`.

### Écarts et report vers MangaCollec

Paramètres › Écarts entre sources compare la collection MangaTrack à la dernière copie lue de
MangaCollec (`app/sources_diff.py`) ; aucune requête n'est faite pour cela. **MangaTrack n'écrit
jamais sur MangaCollec** : le site n'a pas d'API d'écriture officielle, et l'API de son application
refuse les clients tiers (en-têtes d'application signés, jeton et épreuve de calcul anti-robot,
constat du projet Librarius en décembre 2026). La reproduire reviendrait à contourner cette
protection, ce que le projet exclut. Les changements « à reporter » sont donc faits par
l'utilisateur sur le site, guidé par la liste et ses liens ; la synchronisation suivante les vérifie.
Piste étudiée ensuite : un favori exécuté par l'utilisateur sur mangacollec.com, dans sa propre
session, qui appliquerait la liste via le client du site (voir `docs/BACKLOG.md`).

## Valeur de la collection

MangaCollec ne publie **aucun prix**. La valeur est une **estimation** :

1. prix neuf relevé en boutique pour ce tome (le plus bas, s'il existe) ;
2. sinon prix unitaire saisi pour l'édition ;
3. sinon prix « édition spéciale » si le titre d'édition contient un mot-clé ;
4. sinon prix moyen du type (manga, manhwa, roman…) ;
5. la valeur d'occasion applique un coefficient (0,55 par défaut) faute de relevé.

C'est un ordre de grandeur pour l'assurance ou le budget, pas une cote : les éditions
épuisées, collectors ou premières impressions peuvent valoir bien plus.

## Boutiques et onglet « Prix »

Recherche par **ISBN** (neuf) ou par **« série tome N »** (occasion : les annonces citent
rarement l'ISBN). Ordre de recherche pour chaque boutique :

1. **Visite directe** (aperçu dans l'application) si le site l'autorise ;
2. sinon **repli par moteur de recherche** avec opérateurs : `"ISBN" (site:fnac.com OR site:amazon.fr …)`
   pour le neuf, `série tome N (site:vinted.fr OR site:leboncoin.fr)` pour l'occasion —
   deux requêtes au plus, quel que soit le nombre de sites bloqués ;
3. **toujours** : « Ouvrir sur le site » et « Chercher via Google » (mêmes opérateurs),
   ouverts dans votre navigateur.

Chaque résultat passe un **filtre regex** : l'ISBN-13 ou l'ISBN-10 complet (tirets
acceptés) pour le neuf, le numéro de tome (« tome 5 », « T05 », « t.5 », « vol. 5 », sans
confondre avec 15 ou 50) pour l'occasion. Les annonces non conformes (lots, autre tome)
restent visibles mais grisées « autre tome ? » et ne comptent pas dans « Moins cher trouvé ».
Résultats gardés 6 h. Une fiche trouvée par ISBN pour un tome de la collection enregistre
son prix neuf (valorisation).

### Constat lors de la conception (27/11/2026, requêtes depuis le réseau domestique)

| Site | Requête automatique | Traitement |
| --- | --- | --- |
| BDfugue | fiche produit exacte par ISBN (JSON-LD), mais **403** avec l'User-Agent de l'application | aperçu si « UA navigateur » est coché, sinon repli moteur |
| Vinted | page de résultats lisible (annonces : image, titre, état, prix, prix avec frais) | aperçu direct |
| Amazon | 202 + page de vérification | lien + repli moteur |
| FNAC, Leboncoin, Cultura | 403 (anti-robot) | lien + repli moteur |
| Bazar du Manga | 503 | lien + repli moteur |
| Google (page de résultats) | page JavaScript / consentement, inexploitable | lien « Chercher via Google » seulement |
| DuckDuckGo (HTML) | fonctionne quelques requêtes avec un UA navigateur, puis 202 anti-robot | non utilisé (pas fiable) |

Ces comportements évoluent : un site peut s'ouvrir ou se fermer sans préavis.

### Pas de moteur de repli

L'API Google Custom Search est fermée aux nouveaux clients (arrêt le 1er janvier 2027) et
la page Google n'est pas lisible par un programme. Le repli par l'API Brave Search a été
**retiré le 26/12/2026** (audit 2026-12, décision D4) : il ne donnait en général qu'un
titre et un extrait, rarement un prix. Pour une boutique qui refuse la lecture, le lien
direct et « Chercher via Google » (ouvert dans votre navigateur) restent proposés.

### Règles de lecture des pages boutiques

Un seul chemin (`app/pricing.py`) pour le relevé d'un tome, le relevé de série et la
recherche en boutique : robots.txt lu selon la RFC 9309 (jokers `*` et `$`, règle la plus
longue, Allow à égalité) et mis en cache 24 h ; 2 s au moins entre deux requêtes vers un
même domaine ; redirections suivies à la main (3 au plus), chacune revérifiée (hôte exclu,
robots.txt de l'hôte d'arrivée) ; adresses non publiques refusées (garde SSRF) ; un refus
n'est jamais réessayé autrement.

### Option « UA navigateur »

Par défaut, l'application s'annonce honnêtement (`MangaTrack/1.0`). Une boutique
peut être réglée pour utiliser un User-Agent de navigateur (case « UA navigateur »,
désactivée par défaut) : c'est **votre choix**, à faire en connaissance de cause et dans
le respect des conditions du site. Aucun autre mécanisme de protection n'est contourné.

### Relevé de prix

Le bouton « Relever les prix » (Manquants, fiche d'un tome) interroge les boutiques
cochées « relevé de prix auto », 15 tomes maximum par lot, et lit uniquement les données
produit standard (JSON-LD schema.org `Product`/`Offer`, microdonnées `itemprop="price"`).
Vérifier qu'il s'agit du bon produit avant d'acheter.

## AniList et Wikipédia (infos de série, recommandations)

- **AniList** (API GraphQL publique, sans clé) : note moyenne, popularité, statut et tomes
  au Japon, genres, thèmes (hors spoilers), résumé anglais, **recommandations votées par
  la communauté**. Une requête toutes les 1,2 s au plus (limite publique ≈ 90/min), cache 30 jours.
- **Correspondance** : AniList connaît surtout les titres japonais/anglais. L'addon essaie
  le titre, le titre sans accents puis le nom de franchise, et calcule un score ; sous
  0,75 il signale « incertaine », sous 0,6 la série n'alimente pas les recommandations.
  Si le nom de franchise n'apparaît dans aucun titre AniList, le score est divisé par deux
  (évite d'associer « Bleach - Official Bootleg » à un autre manga). Un extra (guide,
  databook) est rattaché à l'œuvre mère, ce qui est voulu. Correction manuelle possible.
  Mesuré sur la collection réelle : Arslān → Arslan Senki, Tsugai → Yomi no Tsugai,
  Captain Tsubasa - Olive et Tom → Captain Tsubasa ; les anime comics et certains hors-séries
  n'ont pas d'équivalent AniList.
- **Wikipédia FR** (API MediaWiki + REST) : résumé de la page dont le titre contient le
  nom de la franchise, sinon rien (pas de page approximative). Wikipédia limite vite le
  débit (HTTP 429 constaté après quelques requêtes) : le résumé n'est demandé qu'à
  l'ouverture d'une fiche, jamais en lot, et retenté plus tard en cas de refus.
- « Recommandé par les fans de… » reflète les goûts de la communauté AniList (surtout
  internationale), pas forcément la disponibilité en France : d'où « Édité en France »
  (catalogue MangaCollec connu localement) ou « Chercher en France ».

## Suggestions

Les idées viennent du catalogue MangaCollec déjà lu : auteurs (via les rôles « auteur »,
« scénario », « dessin », « auteur original »…) et titres d'une même franchise. Une série
sans lien d'auteur ni titre commun (suite par un autre auteur sous un autre nom) ne sera
pas trouvée. L'idée peut être écartée ou ajoutée à la main dans À faire.
