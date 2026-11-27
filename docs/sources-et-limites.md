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

## Valeur de la collection

MangaCollec ne publie **aucun prix**. La valeur est une **estimation** :

1. prix neuf relevé en boutique pour ce tome (le plus bas, s'il existe) ;
2. sinon prix unitaire saisi pour l'édition ;
3. sinon prix « édition spéciale » si le titre d'édition contient un mot-clé ;
4. sinon prix moyen du type (manga, manhwa, roman…) ;
5. la valeur d'occasion applique un coefficient (0,55 par défaut) faute de relevé.

C'est un ordre de grandeur pour l'assurance ou le budget, pas une cote : les éditions
épuisées, collectors ou premières impressions peuvent valoir bien plus.

## Boutiques (Amazon, FNAC, Bazar du Manga, Leboncoin, Vinted…)

- Les **liens** fonctionnent toujours : recherche par ISBN pour le neuf, par « série tome N »
  pour l'occasion.
- Le **relevé de prix** est lancé **à la demande** (bouton) sur les boutiques cochées
  « auto », 15 tomes maximum par lot. Il lit uniquement les données produit standard
  (JSON-LD schema.org `Product`/`Offer`, microdonnées `itemprop="price"`).
- Plusieurs sites protègent leurs pages contre les robots (Cloudflare, DataDome…) :
  Bazar du Manga répondait HTTP 503 lors de la conception, et Leboncoin et Vinted en font
  autant en pratique. Le résultat est alors « bloqué (anti-robot) » : **aucun contournement
  n'est tenté**, le lien reste disponible.
- Sur une page de résultats, le prix retenu est le plus bas trouvé : vérifier qu'il s'agit
  bien du bon produit avant d'acheter.

Pour des prix fiables et automatiques, une source sous contrat serait nécessaire (par
exemple l'API Amazon Product Advertising, qui exige un compte affilié actif).

## Suggestions

Les idées viennent du catalogue MangaCollec déjà lu : auteurs (via les rôles « auteur »,
« scénario », « dessin », « auteur original »…) et titres d'une même franchise. Une série
sans lien d'auteur ni titre commun (suite par un autre auteur sous un autre nom) ne sera
pas trouvée. L'idée peut être écartée ou ajoutée à la main dans À faire.
