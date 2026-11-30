# Recherche sources 4.1 — prix, liens d'achat, notes, démographie, casting

Étude pour `docs/BESOINS-4.1.md` (B4, D2, D3, D4, D6, D7, C3). Consultations du **30/11/2026**.
Légende : **[V]** vérifié (page officielle lue ou appel réel), **[T]** source tierce, **[S]** supposé.
Aucun appel n'a été fait aux boutiques (décision du 29/11) ; aucune authentification.

## 1. Prix Cultura, Amazon, FNAC, Vinted, Leboncoin

### Voies côté serveur
| Source | Constat | Verdict |
|---|---|---|
| Amazon Creators API (remplace PA-API 5) | Compte Partenaires requis + **10 ventes qualifiées sur 30 jours** ; nouvelles clés OAuth2 [V]. PA-API 5 retirée au printemps 2026 [T]. Coût non indiqué [V]. | Inaccessible à un particulier sans audience. Non retenu. |
| FNAC (Awin, programme FR) | Programme sur Awin, comparateurs de prix « autorisés » [V]. Acceptation à la discrétion d'Awin, acompte d'inscription [V, montant non lu]. | Possible en théorie, mais exige un site éditeur ; peu adapté à une appli privée [S]. |
| Cultura (Awin n° 113876) | Programme présent sur Awin, cookie 30 j [V]. Pas trouvé chez Effiliation/Kwanko [T]. | Idem FNAC. |
| Vinted | API « Pro Integrations » réservée à des professionnels sur liste blanche [T]. | Pas de voie publique. |
| Leboncoin | Aucune API publique ; CGU interdisant robots/extraction sans autorisation [T, clause non relue]. | Pas de voie publique. |
| idealo / Ledenicheur | idealo : API réservée aux boutiques partenaires [T]. Ledenicheur : rien de public trouvé ; appartenance de groupe non vérifiée [S]. PriceRunner (Klarna) vend une API de données [V]. | Payant ou fermé. Non retenu. |

Conclusion : **aucune voie serveur gratuite et légitime** pour ces cinq enseignes. L'affiliation n'a de sens que si l'utilisateur publie un site ; elle peut rester une option « clé personnelle » ultérieure.

### Voies côté utilisateur (c'est le navigateur de l'utilisateur qui lit la page qu'il consulte : pas de robot, pas d'usurpation)
1. **Favori « Envoyer à MangaTrack »** (bookmarklet). Il lit dans la page ouverte le JSON-LD `Product`/`Book` (`isbn`, `gtin13`, `offers.price`), à défaut la sélection de texte, puis **navigue** vers `https://<mangatrack>/v4/#/capture?isbn=…&price=…&shop=…&url=…`.
   - CSP des sites : un `javascript:` est normalement soumis à la CSP de la page [V, spéc. CSP3] ; Firefox exempte les bookmarklets depuis la version 69 (bug 1478037 corrigé) [V] ; Chrome ne les bloquait pas [T]. Safari : non vérifié [S].
   - Navigation vers une autre origine : **non restreinte** — `navigate-to` a été retiré de la spéc. et n'a jamais été livré [T concordants] ; `connect-src` ne vise que `fetch`/XHR [S, connaissance générale]. Donc **naviguer** (ou `window.open` sur clic) fonctionne là où un `fetch` vers MangaTrack serait bloqué.
   - Côté MangaTrack : la route de capture **n'écrit rien** en GET ; elle préremplit un formulaire à confirmer (paramètres non fiables, longueurs bornées, prix validé). CSP de MangaTrack inchangée.
   - Limites : JSON-LD absent sur certaines pages [S] → repli sur sélection/saisie ; usage mobile malcommode.
2. **PWA Web Share Target** : `share_target` (GET, `title`/`text`/`url`) ; fonctionne seulement si la PWA est **installée** [V] ; support limité, « pas Baseline » [V] ; Chromium Android oui, iOS/Firefox non [S]. Reçoit l'URL et le titre, **pas le prix** : MangaTrack extrait l'ISBN/ASIN de l'URL (Amazon `/dp/…`) ou du titre, l'utilisateur tape le prix. Nécessite HTTPS [S].
3. **Extension navigateur** : script de contenu sur clic, indépendant de la CSP [T, bug 866522]. La plus robuste, mais il faut la maintenir/installer (non signée = mode développeur).
4. **Saisie assistée** (déjà prévue) : lien direct par ISBN + champ prix mémorisé.

**Recommandation** : bookmarklet (≈ 1 j) + route de capture commune (≈ 1 j) + Share Target (≈ 0,5 j une fois la route faite). Extension plus tard si besoin (≈ 3 j).

## 2. Comment MangaCollec trouve ses liens d'achat

Observé sur des pages publiques sans compte (accueil + une page tome) et dans le paquet JS public :
- Chaque tome du `DATA_STORE` porte `isbn` et **`asin`** [V]. Échantillon de 503 tomes : 362 ISBN 978 dont l'ASIN = ISBN-10 ; 4 ISBN 978 avec un autre ASIN ; **136 ISBN 979 avec un ASIN `B0…`** (un ISBN 979 n'a pas d'ISBN-10) ; 1 sans ASIN [V].
- Le store contient des tables `amazonOffers` (clé `asin`), `fnacOffers`, `bdfugueOffers` aux champs `formatted_price`, `availability`, `merchant`, `store_link` — **vides dans le HTML** et chargées ensuite depuis `api.mangacollec.com` [V]. Le panier propose « Choix du libraire en ligne » : BDfugue, Fnac, Amazon [V]. Les éditeurs ont un drapeau `no_amazon` [V].
- Donc MangaCollec ne « construit » pas de liens à l'aveugle : son serveur obtient des **offres** (prix, stock, lien) par des partenariats/flux d'affiliation [S : vraisemblablement API Amazon via ASIN, flux FNAC/BDfugue]. Pas reproductible sans ces accords, et l'API privée reste exclue (DECISIONS 28/11).

**Reproduire des liens fiables depuis l'ISBN** (formats déjà dans `app/db.py`, non revérifiés en ligne) :
| Boutique | Lien direct | Repli |
|---|---|---|
| Amazon | `https://www.amazon.fr/dp/{asin}` si `volumes.asin` connu (MangaCollec le fournit), sinon `/dp/{isbn10}` (ISBN 978 seulement) | `https://www.amazon.fr/s?k={isbn}` |
| FNAC | — | `https://www.fnac.com/SearchResult/ResultList.aspx?Search={isbn}` |
| Cultura | — | `https://www.cultura.com/search/results?search_query={isbn}` |
| BDfugue | — | `https://www.bdfugue.com/catalogsearch/result/?q={isbn}` |
| Decitre | — | `https://www.decitre.fr/rechercher/result?q={isbn}` |

Écart actuel : `shops.links` ignore `volumes.asin` → pas de `/dp/` pour ≈ 27 % des tomes (ISBN 979). Ajouter `{asin}` au gabarit `buy_url` avec priorité asin > isbn10.

## 3. Note de référence (« IMDb du manga »)

| Source | Accès | Note | Couverture titres FR | Conditions | Verdict |
|---|---|---|---|---|---|
| **MangaUpdates** | API officielle `api.mangaupdates.com/v1`, sans compte pour la lecture [V] | `bayesian_rating` /10 (ex. 8,6) [V] | Trouve les titres français testés (« L'Attaque des Titans », « Les Carnets de l'apothicaire », « Ramen Akaneko ») [V] | Créditer MangaUpdates, espacer et mettre en cache, aucune garantie [V] | **Défaut** |
| AniList | GraphQL public (déjà connecteur) | `averageScore`/`meanScore` /100 [V] | 2/3 titres FR ; le petit titre seulement par son nom romaji [V] | 90 req/min (30 en mode dégradé), gratuit sous 150 $/mois de revenus [T concordants ; page officielle 403] | **Repli** (déjà actif) |
| MyAnimeList API v2 | Client ID gratuit | `mean` | non testé | Licence : non commercial OK, extraction hors API interdite, notification si diffusé à d'autres [V] | Option avec clé personnelle |
| Jikan | Non officiel, **scrape** MAL [V] | `score` | injoignable depuis le poste le 30/11 | Contraire à la licence MAL §4(i) [V] | **Exclu** |
| Kitsu | API publique sans compte [V, appel réel] | `averageRating` /100 | non testé en FR | conditions non lues [S] | Non nécessaire |
| Manga-News, Manga-Sanctuary | Pas d'API trouvée | notes de site | excellente | reproduction interdite sans accord (Sanctuary) [V] | Lien seulement |

Affichage : « 8,6/10 · MangaUpdates (N votes) », jamais fusionnée avec la note personnelle ; AniList ramenée sur 10 si utilisée en repli, source affichée.

## 4. Démographie

`app/demographics.py` existe déjà (correction › `kinds` › AniList › type).
- **MangaCollec** : `series.kinds_ids` = `null` et table `kinds` vide sur les pages consultées [V] → source peu fiable en pratique.
- **AniList** : tags de catégorie « Demographic » = Josei, Kids, Seinen, Shoujo, Shounen [V]. Attention : rang faible possible (Frieren : « Shounen » rang 20) → ne pas filtrer par rang [V].
- **MangaUpdates** : la démographie figure dans `genres` (Frieren : « Shounen ») [V] ; liste complète (Josei, Seinen, Shoujo, Shounen…) [T].
- **MAL** : genres incluant la démographie [S] ; Jikan expose `demographics` [T] mais exclu.

Règle proposée : correction manuelle › genres MangaUpdates › tag AniList « Demographic » › `kinds` MangaCollec › type ; plusieurs valeurs → ambigu → niveau suivant ; « Kids » → `kodomo`. Repli : sélecteur manuel (déjà prévu), suggestion « éditeur/collection » (ex. collection Kurokawa Kids) [S].

## 5. Casting

AniList, sans clé : `staff { edges { role node { name { full } } } }` (rôles « Story », « Art ») et `characters { edges { role node { name image } } }` [V, appel réel]. MangaUpdates donne `authors` (auteur/artiste) [S]. Afficher les images AniList seulement si les images tierces sont acceptées par la CSP ; sinon noms seuls.

## 6. Manga-Sanctuary

Aucune API, aucun export ni partenariat mentionné sur l'accueil [V] ; gestion de collection gratuite depuis 2006 (compte requis) [V]. CGU : reproduction/diffusion du contenu sans accord écrit de Creaserv = contrefaçon ; flux RSS à utiliser « en l'état » ; liens entrants non restreints [V]. Une connexion (identifiants) reviendrait à automatiser un compte : **non**. → **Lien vers la fiche** (recherche par titre) et, éventuellement, demande d'accord écrit à Creaserv.

## 7. « mangatech / bdtech »
Aucun produit de ce nom trouvé [T]. Hypothèses [S] :
- « bdtech » ≈ **Bédéthèque / BDGest** (BDGest Online = logiciel de collection sous licence payante [T]) ; aucune API ni export documenté trouvé.
- « mangatech » ≈ **Manga-News** (gestionnaire de collection en ligne [T]) ou « Mangathèque ». Un jeu de données **Manga-News** sur data.gouv.fr (ODbL, `series.csv`, 11 747 séries, MAJ 04/08/2026, publié par un particulier, collecté sur manga-news.com, non endossé par Manga-News) [V].
- Autres : BDovore (gratuit, gestion BD/manga) [T].
À **confirmer avec l'utilisateur**. En attendant : liens de recherche vers Manga-News, Bédéthèque, Manga-Sanctuary ; concordance (D6) seulement contre MangaCollec, MangaUpdates, AniList. Le CSV data.gouv peut servir de référence hors ligne (attribution ODbL ; provenance à signaler).

## Recommandations

| Recommandation | Effort | Dépendance | Conformité |
|---|---|---|---|
| `buy_url` Amazon via `{asin}` puis `{isbn10}`, repli recherche | 0,5 j | `volumes.asin` (déjà en base) | Liens simples, aucun appel |
| Connecteur `mangaupdates` (note bayésienne, genres/démographie, auteurs) | 1,5 j | API officielle, cache 30 j | Crédit + espacement exigés |
| Note AniList en repli + casting (staff, personnages) | 1 j | connecteur `anilist` existant | API publique, < 90 req/min |
| Démographie : MangaUpdates + tags AniList « Demographic » | 0,5 j | `demographics.py` | Sans réseau à l'affichage |
| Route `#/capture` (préremplissage, confirmation) | 1 j | — | GET sans écriture |
| Favori « Envoyer à MangaTrack » (JSON-LD → navigation) | 1 j | route capture | Lecture par l'utilisateur |
| Web Share Target (PWA) | 0,5 j | HTTPS, PWA installée | Idem |
| Liens externes Manga-Sanctuary / Manga-News / Bédéthèque | 0,5 j | — | Liens seuls |
| MAL API v2 (clé personnelle) | 1 j | Client ID utilisateur | Licence non commerciale |
| Extension navigateur | 3 j | — | Lecture par l'utilisateur |
| Affiliation Awin / Amazon | — | statut éditeur, ventes | Hors portée |

### Ordre d'implémentation
1. `{asin}` dans les liens Amazon (`shops.links`, `db.py`), tests sans réseau.
2. Connecteur `mangaupdates` (désactivé par défaut) : note, genres, auteurs, lien fiche.
3. Fiche : note de référence MangaUpdates › AniList avec source et nombre de votes.
4. Démographie : niveaux MangaUpdates et tags AniList « Demographic ».
5. Onglet Casting depuis AniList.
6. Route de capture + favori « Envoyer à MangaTrack ».
7. `share_target` dans le manifeste.
8. Liens externes (Manga-Sanctuary, Manga-News, Bédéthèque) ; confirmer « mangatech/bdtech » avec l'utilisateur.
9. Plus tard / optionnel : MAL avec clé, extension.

## Sources (consultées le 30/11/2026)
- Amazon Creators API : https://affiliate-program.amazon.com/creatorsapi/docs/en-us/introduction ; dépréciation PA-API : https://affiliate-program.amazon.com/creatorsapi/docs/en-us/paapiv5-deprecation ; https://dev.to/th3nate/amazon-pa-api-v5-is-shutting-down-april-30-2026-here-is-what-changes-at-the-auth-layer-22ek
- Awin FNAC : https://ui.awin.com/merchant-profile-terms/12665 ; Cultura : https://ui.awin.com/merchant-profile-terms/113876/affiliate ; https://affi.io/m/cultura ; CG Awin : https://awin.com/docs.awin.com/Legal/Publisher+Terms/2025/FR_Awin+AG+Publisher+terms_2025.pdf
- Vinted : https://friptadium.com/blogs/actualites/api-vinted-officielle-risques ; Leboncoin : https://macmyths.com/how-to-scrape-leboncoin-fr-in-2026-rules-risks-and-authorized-options/
- idealo : https://idealo.github.io/partner-web-service/docs/v2 ; PriceRunner : https://www.pricerunner.com/register/api
- CSP : https://www.w3.org/TR/2023/WD-CSP3-20230411/ ; https://bugzilla.mozilla.org/show_bug.cgi?id=1478037 ; https://bugzilla.mozilla.org/show_bug.cgi?id=866522 ; https://content-security-policy.com/navigate-to/ ; https://bugzilla.mozilla.org/show_bug.cgi?id=1918347
- Share Target : https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Manifest/Reference/share_target
- MangaCollec (pages publiques + paquet JS) : https://www.mangacollec.com/ ; https://www.mangacollec.com/volumes/016a2df6-20e3-4b03-bd11-acd5800a7840
- MangaUpdates API : https://api.mangaupdates.com/ (+ appels `POST /v1/series/search`)
- AniList : https://anilist.gitbook.io/anilist-apiv2-docs/docs/guide/terms-of-use ; https://docs.anilist.co/guide/rate-limiting (+ appels `graphql.anilist.co`)
- MAL licence : https://myanimelist.net/static/apiagreement.html ; Jikan : https://github.com/jikan-me/jikan-rest ; Kitsu : appel `https://kitsu.app/api/edge/manga`
- Manga-Sanctuary : https://www.manga-sanctuary.com/ ; https://www.manga-sanctuary.com/conditions.php
- Manga-News (data.gouv) : https://www.data.gouv.fr/datasets/manga-news ; BDGest : https://www.bdgest.com/news?IdNews=79 ; applis : https://apps.apple.com/mx/app/bdovore/id1519677181
