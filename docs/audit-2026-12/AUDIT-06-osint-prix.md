# AUDIT-06 — Comparaison de prix (« OSINT prix ») : consolidation du POC et intégration cible

Date : 26/12/2026. Consolidation **sans nouveau test réseau** de `poc/prix/` (README, `RAPPORT.md`,
`phase1/rapport.md`, `searxng/`, `connecteurs/`, `extension/`, `archives/`). Chiffres recalculés à partir de
`connecteurs/offers.jsonl` (200 lignes), `connecteurs/requests.jsonl` (295), `searxng/offers.jsonl` (38),
`searxng/requests.jsonl` (65) avec le script `audit-tech/poc_check.py` (lecture seule).
Architecture actuelle des prix et défauts du code : `AUDIT-04-architecture-dette.md` (§0, §3.4, §7).

## 1. Décisions déjà prises par l'utilisateur (à respecter)
1. **BnF = source de base** du prix éditeur, relevée **automatiquement une seule fois par catégorie de prix**
   (catégorie du barème × éditeur, 3 tomes témoins, médiane), **hors du relevé à la demande**. Code conforme [V] :
   `bnf.SAMPLE = 3` (`bnf.py:33`), `bnf._fresh` définitif pour ok/introuvable (`bnf.py:92-96`), `pending_isbns`
   ne lit que les catégories incomplètes (`bnf.py:154-177`), exclusion documentée dans `pricing.refresh_volumes`
   (`pricing.py:371-375`), planificateur `scheduler.py:28-36`.
2. **Pas d'extension navigateur** : le squelette `poc/prix/extension/` reste un livrable facultatif du POC, non intégré.
3. **Le favori « Envoyer à MangaTrack » sera supprimé** (`app/capture.py`, `pages/capture.js`, routes `/capture`,
   `/api/prices/capture`, `/api/capture/bookmarklet`, `share_target`). Conséquence : l'extension du POC, qui ouvre
   `/capture` (`extension/README.md`), **ne fonctionnerait plus** ; et la voie « lien + capture » proposée par le
   POC pour Amazon, Cultura, BDfugue, Leboncoin devient « **lien seulement** ». Les prix déjà capturés
   (`prices.source='capture'`) sont des données : on les conserve.
4. Limite connue : les **20 ISBN** viennent de notices BnF, pas de la base de l'utilisateur.

## 2. Ce que dit le POC (synthèse)
- Aucune solution gratuite ne couvre toutes les boutiques : Cloudflare/DataDome bloquent dès la 1ʳᵉ requête
  Cultura, BDfugue, Decitre, Momox, Recyclivre, Gibert, Place des Libraires, Gallimard, Leboncoin ; robots.txt
  interdit la recherche chez Leslibraires/Librest, Leclerc, Lalibrairie, Chasse-aux-livres, Cdiscount, eBay (HTML),
  Ammareal, Momox rachat.
- Prix marchands vérifiés par ISBN, gratuits, sans contournement (IP résidentielle) : **FNAC 17/20**,
  **AbeBooks 16/20**, **Amazon 13/20** (mais CGU interdisant l'extraction → lien seulement) ; **Vinted 12/20**
  par titre (confiance moyenne).
- BnF 19/20 (prix **au dépôt légal** : 4 écarts sur 13 avec le prix neuf actuel, ex. Boruto t.2 5,45 → 7,30 €).
- SearXNG : localise bien les fiches (Cultura 19/20, FNAC 18/20) mais **n'est pas une source de prix**
  (17/20 ISBN avec un prix quelconque, 13/20 avec un prix marchand, jamais plus de 2 marchands par ISBN, 50 faux
  sur 72 au premier passage) et lit des pages de résultats hors API officielle → **non retenu**.
- Archives (Common Crawl, Wayback) : prix datés, couverture aléatoire, souvent 504 → repli daté seulement.
- Open source (phase 1) : rien à importer comme solution complète ; `price-parser` (BSD-3) et `extruct` (BSD-3,
  lourd) possibles ; SearXNG (AGPL) seulement en conteneur séparé ; Scrapy/Playwright surdimensionnés ou exclus.
  **MangaTrack n'a pas de fichier `LICENSE`** (prérequis avant de copier du code LGPL/Apache avec mention).

## 3. Vérification des chiffres et incohérences relevées

Chiffres **confirmés** par les fichiers bruts : 238 offres (200 + 38) ; BnF 19 offres/19 ISBN ; FNAC 21 offres
(15 neuf, 6 occasion) sur 17 ISBN, 87 requêtes toutes HTTP 200 (« ≈ 85 ») ; AbeBooks 93 offres (9 neuf, 84 occasion,
toutes avec port) sur 16 ISBN ; Amazon 13 offres/13 ISBN, 7 pages vides ; Vinted 51 offres moyenne (23 « neuf »,
28 occasion) sur 12 ISBN + 3 reclassées faibles ; SearXNG 22 offres fiables/16 faibles, 17 ISBN avec un prix ;
journal connecteurs 295 lignes (« ≈ 300 »).

| # | Incohérence | Où | Constat |
|---|---|---|---|
| 1 | « **Rakuten** est encore dans les boutiques par défaut » / « à retirer de `shops.py` » | `RAPPORT.md` §5, `connecteurs/rapport.md` §3 | **Faux pour le code** : 0 occurrence de « rakuten » dans `app/` ; les boutiques par défaut (`db.py:151-172`) sont BDfugue, Amazon, FNAC, Bazar du Manga, Vinted, Leboncoin, Cultura. Possible seulement dans la liste **enregistrée** en base de production (non vérifié) → si oui, l'ajouter à `db.RETIRED_SHOPS` (`db.py:252`) suffit. |
| 2 | Proposition d'intégration réutilisant `capture.py`, le favori et l'extension | `RAPPORT.md` §1, §4.3, §6 ; `phase1/rapport.md` §3.5 | Contredit les décisions 2 et 3 (§1). |
| 3 | Nouvelle table `offers` (migration v16) + package `app/offers/` | `RAPPORT.md` §6 | Crée un **second stockage de prix** à côté de `prices`/`price_history` ; contraire à « pas de système parallèle ». Voir §5 (extension de `prices`). |
| 4 | Google Books « 0/1 » | `RAPPORT.md` §2 | `connecteurs/rapport.md` dit 0/2 ; le journal contient 2 appels API (429) + 2 lectures de robots.txt (404). Écart de présentation. |
| 5 | AbeBooks « Recherches OK 20/20 » | `RAPPORT.md` §2 | `connecteurs/rapport.md` : 19/20 + 1 refus robots (redirection `/products/isbn/9782300016929` → `/servlet/SearchResults`, journal 302 puis `refus_robots`). Le chiffre juste est **19/20**. |
| 6 | Vinted « HTTP 200 ×20 », aucun blocage | `connecteurs/rapport.md` §1 | Le journal contient aussi, lors de la sonde (03:05:59), `robots.txt 200 Cloudflare` classé `bloque` puis « robots.txt illisible : page non lue ». Non bloquant pour le lanceur, mais à signaler (Vinted est derrière Cloudflare). |
| 7 | Politesse du POC ≠ production | `README.md` (≥ 3 s, UA `MangaTrack-POC/0.1`) vs `pricing.DOMAIN_DELAY = 2.0` (`pricing.py:41`) et décision du 26/12 (relevé lancé par l'utilisateur = **User-Agent du navigateur transmis**, `shops.VISITOR`, `main.py:98-106`) | Les mesures du POC (UA honnête, 3,2 s) ne décrivent pas le comportement de production. La transmission de l'UA du navigateur est **contraire à la règle du POC** « aucun changement d'en-tête » : décision à confirmer (§7). |
| 8 | Biais du jeu de test | `isbns.json` | ISBN tirés de notices BnF : la couverture BnF (19/20) est **surestimée par construction** ; aucun ISBN 979 récent hors BnF, aucune édition locale. |
| 9 | Reproductibilité | `archives/rapport.md` | Scripts `scripts/cc.py`, `scripts/rob.py` « hors dépôt » : non rejouables. |
| 10 | Pages brutes absentes | `connecteurs/` | Seuls les robots.txt (`robots/`) sont conservés ; aucune page FNAC/AbeBooks/Vinted enregistrée → **pas de fixtures** pour les tests unitaires de l'intégration (à capturer une fois, anonymisées). `searxng/raw/` contient les JSON SearXNG. |
| 11 | Bugs de production annoncés | `RAPPORT.md` §5 | Confirmés : jokers robots.txt ignorés (test local `audit-tech/robots.py`), redirection non revérifiée (`pricing.py:137-143`), cache Brave (`main.py:510-525`). **Non signalé par le POC** et plus grave : `/api/prices/check` et `/api/search` ne lisent pas du tout robots.txt (AUDIT-04 constat 1). |

## 4. Matrice consolidée par source

Temps = requête principale (rapport connecteurs). « ISBN avec prix » = ISBN (sur 20) avec au moins une offre
haute/moyenne avec prix (recalculé).

| Source | Méthode | Recherches réussies | ISBN avec prix | Prix récupérés | Correspondance ISBN | Faux positifs | Temps moy. | Erreurs HTTP / blocage | Limites | Coût | Licence / conditions | Maintenabilité | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **BnF** (SRU) | API officielle, UNIMARC 010 $d | 20/20 | 19/20 | 19 | 100 % | 0 | 2,1 s | aucune | prix au dépôt légal (4/13 écarts) | 0 | données ouvertes | très bonne (déjà en prod) | **Source de base, inchangée** (hors comparaison à la demande) |
| **FNAC** | recherche ISBN + fiche (EAN vérifié) | 20/20 | 17/20 | 21 (15 neuf, 6 occasion marketplace) | 100 % (fiche) | 0 après correctif neuf/occasion | 0,8 s (+ fiche ≈ 1,5 s) | DataDome présent, 0 défi sur 87 requêtes | 2 requêtes/ISBN ; IP de serveur **non testée** ; seul le meilleur vendeur marketplace visible | 0 | CGU à lire (extraction probablement interdite) ; robots.txt autorise | moyenne (HTML) | **Conditionnel** (CGU + test depuis le serveur) |
| **AbeBooks** | `/products/isbn/` (JSON-LD Book + attributs `data-csa-c-*`) | 19/20 | 16/20 | 93 (9 neuf, 84 occasion, port inclus) | 100 % | 0 | 0,44 s | 1 refus robots (redirection vers `/servlet/`) | vendeurs souvent étrangers, port > prix | 0 | CGU (groupe Amazon) à lire | bonne | **Conditionnel** (meilleur résultat technique pour l'occasion) |
| **Vinted** | catalogue `?search_text=` + `shops.parse_vinted` | 20/20 | 12/20 | 51 (confiance moyenne) | 0 % (titre + tome) | 3 reclassés + ambiguïté d'édition (Berserk 2) | 0,44 s | Cloudflare sur robots.txt lors de la sonde | jamais dans la valeur ; « annonce à vérifier » | 0 | CGU à lire | moyenne | **Conditionnel**, affichage indicatif |
| **Amazon.fr** | `/s?k=ISBN` (autorisé par robots.txt) | 20/20 | 13/20 | 13 | 100 % (ASIN) | 0 | 0,7 s | aucune | résultats instables (7 vides) | 0 | **CGU interdisent l'extraction** | moyenne | **Lien seulement** (inchangé : `buy_url` `/dp/{asin}`) |
| Google Books | API `q=isbn:` | 0/2 | 0 | 0 | — | — | 0,6 s | 429 sans clé | prix e-book surtout avec clé | 0 (clé gratuite) | CGU Google APIs | — | Garder (avec clé saisissable, AUDIT-04 §9.1) |
| Open Library | API | 20/20 | 0 | 0 | 5/20 notices | 0 | 0,7 s | 404 ×15 | pas de prix | 0 | CC0 | — | Non (prix) |
| SearXNG | métamoteur auto-hébergé | 60/60 | 13/20 marchand (17/20 tout prix) | 22 fiables / 38 | partielle | 16 écartées (50/72 au 1er passage) | 0,54 s | Brave 429, Qwant/Mojeek refus, Google inutilisable | prix sans date, ≤ 2 marchands/ISBN | 0 (+ conteneur) | AGPL (service séparé) ; lit les pages de résultats (non conforme) | faible | **Non retenu** |
| Brave Search (déjà dans l'app) | API officielle | non testé (POC : 429 via SearXNG) | — | — | regex | extraits non fiables | — | — | stockage interdit ; plus de palier gratuit | **payant** | conditions Brave | — | À décider : retirer le cache, ou retirer le repli |
| Archives (CC, Wayback) | index | instable | 0/1 (Boruto 18) | 0 | URL exacte | — | lent | 504 fréquents | mois/années | 0 | OK | — | Repli daté au mieux, non prioritaire |
| Cultura, BDfugue, Decitre, Momox, Recyclivre, Gibert, Place des Libraires, Gallimard, Leboncoin | page directe | 0 | 0 | 0 | — | — | — | Cloudflare / DataDome dès la 1ʳᵉ requête | — | — | — | — | **Lien seulement** (plus de capture) |
| Leslibraires/Librest, Leclerc, Lalibrairie, Chasse-aux-livres, Cdiscount, eBay HTML, Ammareal, Momox rachat | — | — | — | — | — | — | — | robots.txt interdit | eBay : API Browse officielle non testée | — | — | — | Non |
| Bazar du Manga | page directe | 0 | 0 | — | — | — | — | 503 | lien via Google (`db.py:162-164`) | — | — | — | Lien |
| Rakuten | — | — | — | — | — | — | — | marketplace fermée (30/09/2026) | absente du code (§3 n° 1) | — | — | — | Rien à faire dans le code |

## 5. Architecture cible « Comparer les prix » (réutilisation, pas de système parallèle)

### 5.1 Principe
Un bouton **« Comparer les prix »** sur la fiche tome déclenche, à la demande, un relevé des boutiques
**activées et autorisées** pour ce tome, avec le **même moteur** que la valorisation (`pricing`), le **même stockage**
(`prices` + `price_history`) et le **même point de lecture** (`GET /api/volumes/{id}/prices`). La BnF reste hors
du relevé (affichée comme « prix éditeur » de référence). Aucune collecte planifiée des boutiques.

### 5.2 Ce qui est réutilisé tel quel [V]

| Besoin | Fonction existante |
|---|---|
| URL d'une boutique pour un tome (gabarits `{isbn}`, `{isbn10}`, `{query}`, `buy_url`) | `shops.links` (`shops.py:102-121`), `shops.isbn10_of`, `shops.query_for` |
| Lecture polie (robots.txt, délai par hôte, statut `refuse`, exclusions MangaCollec/Google) | `pricing.polite_get` (`pricing.py:128-148`), `pricing.Polite` (`:57-72`), `excluded`, `link_only` |
| Extraction JSON-LD / `itemprop` / Vinted | `shops.parse_products` (`:184`), `shops.parse_offers` (`:160`), `shops.parse_vinted` |
| Correspondance stricte par ISBN (pas de prix approximatif) | `pricing._pick` (`:168-184`), `shops.relevant` (`:329`) |
| Relevé d'une boutique qui ne lève jamais | `pricing.scan_shop` (`:187-204`) |
| Cache par TTL, sémantique `refresh` None/False/True, pool ≤ 6 fils, en-têtes visiteur propagés | `pricing.shop_prices` (`:240-272`), `shops.bound` |
| Écriture sans écraser un prix valide + historique | `pricing._store_shop` (`:225-237`) → `prices`, `price_history` |
| Statuts communs `ok/introuvable/refuse/erreur/desactive/non_releve` | `pricing.STATUSES`, `normalize_status` |
| Tâche de fond + progression + 409 si déjà en cours | `pricing.start_refresh`, `job_status`, routes `POST/GET /api/prices/refresh` |
| Lecture pour l'affichage (cache seul, aucun réseau) + valeur retenue + barème | `valuation.volume_prices`, `GET /api/volumes/{id}/prices?refresh=0` (`api_v4.py:315-319`) |
| Activation globale, santé, aucune requête si désactivé | `connectors.is_enabled("shops")`, `connectors.report` |
| Liste des boutiques par utilisateur (`auto`, `preview`, `search_url`, `buy_url`), boutiques retirées | réglage `shops` (`db.py:151-172`), `db.RETIRED_SHOPS`, `ShopInput` (`main.py:697-706`) |

### 5.3 Ce qui manque (par ordre de dépendance)

| # | Manque | Proposition minimale | Prio |
|---|---|---|---|
| 1 | robots.txt RFC 9309 (jokers) + redirections revérifiées | Porter l'analyseur de `poc/prix/connecteurs/commun.py` dans `pricing.robots_allows` ; `shops._fetch` avec un `HTTPRedirectHandler` qui revérifie hôte, schéma https et robots.txt à chaque saut | P1, prérequis |
| 2 | Routes legacy hors règles | Basculer `serie-tome.js:434` (`/api/prices/check`) et `achats-common.js:121` (`/api/search`) sur `pricing` ; retirer ou aliaser les routes | P1, prérequis |
| 3 | SSRF | Dans `polite_get` : résolution DNS, refus des IP non publiques (`is_global`), refus des redirections hors hôte ; tests | P2, prérequis |
| 4 | Parseurs par source | Étendre le champ `preview` (`ShopInput.preview: Literal["", "jsonld", "vinted"]`) avec `fnac` et `abebooks` ; `scan_shop` choisit le parseur selon `preview` : FNAC = recherche puis fiche (vérifier l'EAN, distinguer « Vendu et livré par » = marketplace/occasion), AbeBooks = `/products/isbn/` (`parse_products` doit accepter le type `Book` et `AggregateOffer`), Vinted = règles de `poc/prix/connecteurs/correspondance.py` (lots, coffrets, édition) | P2 |
| 5 | Données d'offre plus riches | Migration v16 : colonnes **facultatives** de `prices` : `shipping`, `total`, `seller`, `price_type` (`prix_marchand_verifie`, `annonce`…), `confidence` ; `price_history` + `shipping`. Valeur de la collection : seulement `neuf` + `confidence='haute'` (règle actuelle « ISBN exact » conservée). Une ligne par (tome, boutique, état) = meilleure offre ; si l'affichage de **toutes** les offres AbeBooks est souhaité → décision (§7) | P2 |
| 6 | Affichage progressif | Dans `shop_prices`, écrire chaque résultat dès qu'il arrive (`as_completed`) au lieu d'attendre tout le pool ; le front interroge `GET /api/volumes/{id}/prices?refresh=0` toutes les 1–2 s tant que la tâche tourne. Pas de nouvel endpoint `/compare` | P2 |
| 7 | Une tâche par tome | `pricing._job` est **global** (un seul relevé dans toute l'application) : clé par tome (ou file courte) ; 409 seulement si le même tome est déjà en cours | P2 |
| 8 | Concurrence globale | Sémaphore partagé des requêtes sortantes (ex. 4) entre `pricing` et `bnf` ; délai par hôte : passer `DOMAIN_DELAY` à 3 s comme le POC (décision) | P2 |
| 9 | Délais | 8 s par requête (existant) + **budget total** par comparaison (ex. 30 s), comme `SEARCH_BUDGET` pour le mode magasin | P2 |
| 10 | Erreurs par source | Déjà portées par `prices.status` + `detail` par boutique ; ajouter le `detail` à la ligne stockée et l'afficher (« Bloqué par le site – ouvrir le lien ») ; `connectors.report("shops")` reste agrégé | P3 |
| 11 | Activation par source | Recommandé : **un seul connecteur `shops`** + bascule par boutique (`auto`) dans la liste existante (pas de nouveau menu), avec mention « conditions à vérifier » pour FNAC/AbeBooks/Vinted. Alternative du POC : un connecteur par source dans `connectors.py` (plus visible, plus de lignes de réglages) | P3 (décision) |
| 12 | Fraîcheur | Afficher `checked_at` et le type de prix ; « Comparer » force le relevé (`refresh=True`) mais pas plus d'une fois par heure et par tome (anti-martèlement) ; la valorisation garde `PRICE_TTL_DAYS = 7` | P3 |
| 13 | Brave | Supprimer le stockage `brave:` ; décider du maintien (payant, extraits non fiables) | P2 |
| 14 | Historique | `price_history` existant (aucune nouvelle table) ; courbe déjà alimentée par `_store_shop` | — |
| 15 | Tests | Fixtures HTML **à capturer une fois** (FNAC recherche + fiche, AbeBooks fiche, Vinted catalogue), anonymisées, dans `tests/fixtures/` ; `opener` injecté (patron existant, aucun réseau) ; tests robots jokers, redirection interdite, IP privée refusée, « échec n'efface pas un prix », progression ; test d'intégration réseau facultatif `INTEGRATION=1` | P2 |
| 16 | Docker / docs | Aucune dépendance système ni Python nouvelle (JSON-LD stdlib suffisant ; `price-parser` seulement si les prix en texte deviennent nécessaires) ; documenter dans `CONNECTORS.md` et `installation.md` que la FNAC peut bloquer une IP de serveur (non testé) ; mettre à jour `DECISIONS.md` (favori supprimé, comparaison à la demande) | P3 |
| 17 | Rakuten | Rien dans le code ; si la liste enregistrée en production la contient, ajouter `"rakuten"` à `db.RETIRED_SHOPS` | P4 |

### 5.4 Schéma de flux
```text
Fiche tome ──POST /api/prices/refresh {volume_ids:[id], force:true}──► pricing.start_refresh (tâche par tome)
   │                                                                    └─ shop_prices → scan_shop ×N (≤ 6 fils, sémaphore global)
   │                                                                         └─ polite_get (robots RFC 9309, redirections, SSRF, délai/hôte)
   │                                                                         └─ parseur selon shop.preview → _pick (ISBN strict) → _store_shop (prices + price_history)
   └─ GET /api/volumes/{id}/prices?refresh=0 (toutes les 1–2 s) ──► valuation.volume_prices (cache seul) : lignes par boutique + BnF + barème
```

### 5.5 Estimation
Prérequis P1 (robots, redirections, bascule des routes legacy) : ≈ 1 jour avec tests. Comparaison (parseurs FNAC,
AbeBooks, Vinted, migration v16, progression, interface) : ≈ 2 à 3 jours, cohérent avec le POC, **après** validation
des CGU et un essai depuis le serveur.

## 6. Risques et limites
- Conditions d'utilisation FNAC, AbeBooks, Vinted **non lues** (POC : robots.txt seulement) ; Amazon exclu par ses CGU.
- Mesures depuis une IP résidentielle ; l'IP du serveur Docker n'a pas été testée (DataDome FNAC, Cloudflare Vinted).
- Les sélecteurs FNAC/Vinted sont fragiles (HTML propre au site) : prévoir des statuts `erreur` explicites et ne
  jamais casser la fiche.
- Échantillon de 20 ISBN, biaisé vers la BnF, pas la collection de l'utilisateur ; à rejouer sur ~20 tomes réels de
  sa base (sans écriture) avant de conclure.
- Le prix BnF est celui du dépôt légal ; le prix neuf vérifié (FNAC) corrige les hausses éditeur, mais seulement à
  la demande.

## 7. Décisions à valider par l'utilisateur
1. Lire et accepter les CGU de FNAC, AbeBooks, Vinted (ou en retenir une partie) ; Amazon reste un lien.
2. Tester une fois depuis le serveur (FNAC/Vinted) avant d'activer.
3. Activation : une bascule par boutique dans la liste existante (recommandé) ou un connecteur par source.
4. Stockage : meilleure offre par boutique dans `prices` étendue (recommandé) ou liste complète des offres (nouvelle
   table, plus lourde).
5. User-Agent : conserver la transmission de l'UA du navigateur (décision du 26/12) ou revenir à l'UA honnête de
   l'application utilisé par le POC ; délai par hôte 2 s ou 3 s.
6. Brave Search : supprimer le cache (obligatoire si conservé) et décider s'il reste (payant).
7. Suppression du favori : ordonnancer avant ou avec la comparaison (les deux touchent la fiche tome et `prices`).
