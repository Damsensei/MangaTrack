# Phase 1 — Étude des projets open source (comparaison de prix manga FR)

Date de l'étude : 26/12/2026. Méthode : métadonnées GitHub/GitLab/PyPI via API publiques, clonage en lecture seule
(scratchpad, rien n'a été exécuté), lecture du code. Aucune requête vers les boutiques n'a été faite dans cette phase.

**Licence de MangaTrack** : aucun fichier `LICENSE` ; le README indique « À définir avant publication ». Conséquence :
tant que la licence n'est pas fixée, n'**importer** que des bibliothèques MIT/BSD/Apache (ou LGPL utilisées comme
bibliothèque) et ne **copier** aucun code GPL/AGPL. Un service AGPL (SearXNG) lancé dans **son propre conteneur** et
interrogé en HTTP reste un programme séparé : pas de contamination de MangaTrack (obligation AGPL seulement de
fournir les sources de SearXNG si on le modifie et l'expose à des tiers).

**Existant MangaTrack (lecture seule)** : `app/shops.py` extrait déjà JSON-LD `Offer`/`Product` et `itemprop=price`
par regex (stdlib) + cartes Vinted ; `app/pricing.py` fait déjà robots.txt (cache 24 h), délai par domaine, UA honnête,
statut `refuse` sans contournement, Google Books API ; `app/capture.py` = bookmarklet de capture de la page consultée ;
`app/connectors.py` = registre activation/santé. `requirements.txt` ne contient **aucune** dépendance de scraping
(fastapi, uvicorn, openpyxl, tzdata) : toute nouvelle dépendance doit se justifier.

## 1. Tableau récapitulatif

| Projet | Licence (vérifiée) | Maintenance | Python 3.12+ | Sources FR couvertes | Méthode | Conforme à nos contraintes ? | Réutilisable ? |
|---|---|---|---|---|---|---|---|
| searxng/searxng | AGPL-3.0 | Très active (commit 25/12/2026, 40,8 k★) | Oui (≥3.11) | Aucune boutique FR ; moteurs web génériques | Métamoteur ; la plupart des moteurs (Google, Bing, DDG, Brave, Startpage, Mojeek) **scrapent les pages de résultats**, Google avec UA « Samsung » usurpé | **Partiel** : conteneur OK, mais seuls les moteurs à API officielle (Wikidata, Qwant*, YaCy, Mwmbl, Marginalia) sont propres ; scraper Google/Bing = contraire à leurs CGU | Oui **comme service séparé** (API JSON à activer) ; ne pas copier le code |
| FabianFig/BookPriceFinder | MIT | Faible (dernier commit 01/05/2026, 0★, 20 commits) | Oui (≥3.10) | Aucune FR (AbeBooks.com, ThriftBooks, WoB, HPB…) | httpx + BS4 ; Playwright **+ playwright-stealth** ; UA aléatoire | **Non** (stealth, UA tournant) ; adaptateur générique schema.org seul acceptable | Idée de l'adaptateur générique configurable par URL ; code trivial, rien à importer |
| vindarel/bookshops | LGPL-3.0 | GitHub = miroir figé (2020/2022) ; **GitLab actif** (commit 08/12/2026, v0.8) ; PyPI figé en 0.2.1 (2016) | Douteux : dépendances épinglées anciennes (requests 2.21, bs4 4.7.1, clize 3, sigtools 0.1b2), restes Python 2 | Librairie de Paris, Chez mon libraire, Librairies Nouvelle-Aquitaine (même moteur `listeliv.php`), Momox (DVD), AbeBooks.com, Bookfinder ; Dilicom/FEL (pro, identifiants) ; Filigranes (BE), lelivre.ch (CH) | Scraping HTML (BS4, sélecteurs CSS) ; SOAP Dilicom avec compte pro | **Partiel** : UA honnête « Abelujo » par défaut, mais **pas de robots.txt ni de délai** ; lelivre/discogs avec UA navigateur | Idées et sélecteurs (avec mention LGPL) ; ne pas importer tel quel |
| ImJustHenry/Bookmark | **Aucune licence** (tous droits réservés) | Projet étudiant terminé (08/12/2025) | 3.11+ | Aucune FR (AbeBooks.com, TextbookX, VitalSource…) | Scraping, **faux UA** (`GetFakeUserAgent`), Gemini pour recommandations | **Non** | **Non** (pas de licence) |
| Glitchero/dataprice | Apache-2.0 | **Abandonné** (19/10/2018) | Java 8 | Aucune (supermarchés mexicains) | PhantomJS (mort) + **proxy anti-blocage** | **Non** | Non |
| scrapy/scrapy | BSD-3 | Très active (2.20.0, 06/11/2026) | Oui (≥3.11) | Aucune (framework) | Framework de crawl ; `ROBOTSTXT_OBEY`, AutoThrottle | Oui si bien configuré | Possible mais **surdimensionné** (Twisted, orienté crawl de masse) ; `pricing.py` couvre déjà le besoin |
| microsoft/playwright (+ playwright-python) | Apache-2.0 | Très active (1.66.1, 18/12/2026) | Oui (≥3.10) | Aucune (outil) | Navigateur automatisé | **Non pour la collecte** (règle POC : pas de navigateur automatisé sur les boutiques) ; OK pour les tests e2e existants | Déjà utilisé pour les tests ; ne pas l'utiliser pour relever des prix |
| scrapinghub/extruct | BSD-3 | Active (commit 15/10/2026 ; release PyPI 0.18.0 du 08/11/2024) | Oui (classifiers 3.12) | Aucune (bibliothèque) | Extraction JSON-LD, Microdata, RDFa, OpenGraph, microformats, Dublin Core | Oui (n'accède pas au réseau) | **Oui**, mais lourd : lxml, rdflib, pyrdfa3, mf2py, w3lib, html-text, jstyleson |
| scrapinghub/price-parser | BSD-3 | Active (0.5.1, 19/03/2026 ; commit 02/11/2026) | Oui (3.9→3.14) | — | Normalisation « 7,20 € » → Decimal + devise | Oui | **Oui**, très léger (dépend seulement d'`attrs`) |
| scrapy/w3lib | BSD-3 | Active (2.6.0, 05/11/2026) | Oui (≥3.11) | — | Utilitaires URL/HTML (canonicalisation, `get_base_url`, entités) | Oui | Optionnel (dépendance d'extruct) |
| dgtlmoon/changedetection.io | Apache-2.0 | Très active (25/12/2026, 36,6 k★) | Oui | Générique (toute page produit) | Surveillance planifiée ; prix/stock via extracteur JSON-LD/OpenGraph/microdata **pur Python** puis repli extruct + price-parser | Code OK ; usage planifié = hors contrainte « pas de collecte quotidienne » | **Oui (code de référence)** : `processors/restock_diff/pure_python_extractor.py` (Apache-2.0, réutilisable avec mention) |
| jez500/pricebuddy (+ extension) | GPL-3.0 (extension : non déclarée) | Active (21/12/2026) | PHP/Laravel | Générique | Suivi planifié ; propose ScrapingBee/ZenRows/proxy « pour les sites qui bloquent », IA optionnelle | **Non** (fournisseurs anti-blocage, planification) | Non (GPL, PHP) ; seulement des idées d'UX |
| Cybrarist/Discount-Bandit | **Pas de licence** détectée par GitHub | Active (26/10/2026) | PHP | Amazon, eBay, AliExpress… | Scraping planifié | Non | Non |
| vindarel/abelujo | AGPL-3.0 | Moyenne (28/03/2025 sur GitHub) | Django | Utilise bookshops | Logiciel de gestion de librairie | — | Non (AGPL, appli complète) |
| pgrimaud/decitre-scrapper | MIT | Abandonné (2019, PHP) | PHP | Decitre (sélecteur `.final-price`) | Scraping HTML | À vérifier (robots.txt Decitre) | Non (obsolète) |
| xlcnd/isbnlib | LGPL-3 (déclarée hors fichier standard) | Faible (2024 ; release 04/2023) | Oui | — (métadonnées : Google Books, Open Library, Wikipedia) | API publiques | Oui | Validation ISBN : la stdlib suffit (déjà dans MangaTrack) |
| Métamoteurs alternatifs : YaCy (GPL-2, actif), Mwmbl (AGPL, actif), Marginalia (licence mixte, actif), LibreY (AGPL, PHP), Whoogle (MIT, **archivé**), Stract (AGPL, **archivé**) | voir colonne | | | Index généralistes, quasi aucune page produit FR indexée avec prix | API propres (YaCy local, Mwmbl, Marginalia) ou scraping Google (Whoogle, LibreY) | YaCy/Mwmbl/Marginalia oui ; Whoogle/LibreY non | Pas de gain par rapport à SearXNG |

\* Qwant : SearXNG le déclare « API officielle » mais c'est l'API interne du site, fréquemment protégée par CAPTCHA.

## 2. Analyse projet par projet

**SearXNG** (https://github.com/searxng/searxng, AGPL-3.0, très actif). C'est le seul « Google dork » auto-hébergeable
crédible : un conteneur Docker, une API `/search?q=...&format=json` (le format `json` doit être ajouté à
`search.formats` dans `settings.yml`, désactivé par défaut ; `limiter` est désactivé par défaut). Une requête du type
`"9782505000000" site:bdfugue.com` est transmise aux moteurs actifs. Limites mesurables dès maintenant à la lecture
du code : (1) les moteurs majeurs (`google`, `bing`, `duckduckgo`, `brave`, `startpage`, `mojeek`) déclarent
`use_official_api: False` et scrapent les pages de résultats ; le moteur Google envoie un UA « SAMSUNG-GT-S5230 » et
détecte la page `/sorry` (blocage) ; c'est contraire aux CGU de Google/Bing, donc **non conforme** à la contrainte
« respect des CGU » si on s'en sert comme moteur principal ; (2) le résultat générique ne contient **pas de prix** —
seul le gabarit `products` (moteur eBay, inactif par défaut, `ebay.com`) en remplit un ; le prix devra donc être lu
dans l'extrait (snippet) des résultats, ou en allant ensuite sur la page (ce qui revient à interroger la boutique) ;
(3) le moteur `google_cse` ne passe pas par l'API officielle, et l'API Custom Search JSON officielle est fermée aux
nouveaux clients et **s'arrête le 01/01/2027** ; Brave Search API n'a plus de palier gratuit depuis 02/2026 (crédit
mensuel de 5 $ avec carte bancaire) ; (4) moteurs propres utilisables : Wikidata, YaCy (index local), Mwmbl,
Marginalia (clé gratuite) — mais leur couverture des fiches produit FR est très faible. Verdict : utile pour
**trouver l'URL** d'une fiche (puis lecture polie de la page via `pricing.py`), peu fiable pour obtenir directement
un prix ; à tester en Phase 2 sans les moteurs Google/Bing ou en signalant clairement le risque.

**FabianFig/BookPriceFinder** (https://github.com/FabianFig/BookPriceFinder, MIT, 20 commits, dernier 01/05/2026).
Application FastAPI/CLI proche de MangaTrack dans l'esprit (SQLite, historique, « deal score »), mais orientée
marché US/UK : AbeBooks.com, ThriftBooks, World of Books, HPB, PangoBooks, Open Library, Gutenberg. Aucune source FR.
Méthode non conforme : `adapters/base.py` choisit un User-Agent au hasard, `_browser.py` utilise Playwright avec
`playwright-stealth` (masquage de l'automatisation). Seul élément intéressant : `adapters/generic.py`, un adaptateur
« tout site schema.org » configuré par gabarit d'URL dans `config.toml` — MangaTrack a déjà l'équivalent
(`shops.parse_products` + boutiques configurables).

**vindarel/bookshops** (miroir GitHub https://github.com/vindarel/bookshops figé ; dépôt réel
https://gitlab.com/vindarel/bookshops, LGPL-3.0, actif en novembre-décembre 2026). Bibliothèque au cœur d'Abelujo
(logiciel libre pour libraires). Sources FR réellement gérées : `librairiedeparis` (http://www.librairie-de-paris.fr,
`listeliv.php`), `chezmonlibraire` (https://www.chez-mon-libraire.fr/listeliv.php?base=paper&mots_recherche=),
`nouvelleaquitaine` (https://www.librairies-nouvelleaquitaine.com/listeliv.php?...) : trois portails de librairies
indépendantes qui partagent **le même moteur `listeliv.php`** (même structure HTML : `item_prix`, `livre_titre`), ce
qui suggère qu'un seul analyseur couvre une famille de sites de libraires indépendants (plateforme commune à vérifier
en Phase 3, avec leur robots.txt). Également : Momox (momox-shop.fr, catégorie DVD uniquement), AbeBooks (abebooks.com,
pas .fr), Bookfinder.com, Dilicom/FEL Search (SOAP professionnel, identifiants de libraire obligatoires — inutilisable
pour un particulier), ISBNdb (API payante). Aucun connecteur Amazon, FNAC, Cultura, BDfugue, Decitre, Rakuten,
Recyclivre, Vinted, Leboncoin ou Bazar du Manga. Méthode : `requests` + BeautifulSoup, UA honnête « Abelujo » par
défaut (`utils/baseScraper.py`), mais aucun respect de robots.txt ni délai ; certains modules (lelivre, discogs)
envoient un UA Firefox. Installation non viable en Python 3.12 (dépendances épinglées de 2019, `clize==3`, traces
Python 2) et version PyPI obsolète (0.2.1 de 2016). Réutilisation : reprendre l'**idée** et les sélecteurs du moteur
`listeliv.php` (si on copie du code, le fichier reste LGPL et doit le mentionner) dans un connecteur MangaTrack qui
passe par `pricing.polite_get`.

**ImJustHenry/Bookmark** (https://github.com/ImJustHenry/Bookmark). Projet étudiant Flask/Socket.IO (manuels
scolaires US) ; faux User-Agent, recommandations via Gemini. **Aucune licence** : légalement non réutilisable. Aucune
source FR.

**Glitchero/dataprice** (https://github.com/Glitchero/dataprice, Apache-2.0). Java 8 + MySQL + PhantomJS,
supermarchés mexicains, proxy « pour éviter le blocage d'IP », dernier commit 2018. Abandonné et non conforme.

**scrapy/scrapy** (https://github.com/scrapy/scrapy, BSD-3, 2.20.0). Référence du crawl Python, respecte robots.txt
(`ROBOTSTXT_OBEY`) et sait ralentir (AutoThrottle). Mais il impose Twisted et un modèle de crawl de masse ; pour
quelques requêtes à la demande, `pricing.py` (stdlib) fait déjà robots.txt, délai par domaine et refus propre. Non
recommandé pour MangaTrack.

**microsoft/playwright** (https://github.com/microsoft/playwright, Apache-2.0 ; binding
https://github.com/microsoft/playwright-python). Déjà utilisé pour les tests e2e de MangaTrack. Pour la collecte de
prix, la règle commune du POC exclut le navigateur automatisé (et il est l'outil typique de contournement, cf.
BookPriceFinder + stealth). À garder pour les tests uniquement.

**scrapinghub/extruct** (https://github.com/scrapinghub/extruct, BSD-3). La bibliothèque de référence pour extraire
JSON-LD, Microdata, RDFa, OpenGraph, microformats d'un HTML déjà téléchargé ; pas d'accès réseau. Compatible 3.12.
Inconvénient : chaîne de dépendances lourde (lxml, rdflib, pyrdfa3, mf2py…) et consommation mémoire lxml (changedetection
l'exécute en sous-processus pour cette raison). Dernière release PyPI de 2024 bien que le dépôt reste actif.

**scrapinghub/price-parser** (https://github.com/scrapinghub/price-parser, BSD-3). Transforme un texte de prix
(« 7,20 € », « EUR 12.50 », « 1 234,56 € ») en montant `Decimal` + devise, gère séparateurs FR/EN. Seule dépendance
`attrs`. Idéal pour les extraits de moteurs (SearXNG) et les pages sans JSON-LD.

**scrapy/w3lib** (https://github.com/scrapy/w3lib, BSD-3). Utilitaires URL/HTML ; seulement utile si extruct est
adopté (il en dépend).

**dgtlmoon/changedetection.io** (https://github.com/dgtlmoon/changedetection.io, Apache-2.0). Auto-hébergé, Docker,
très maintenu. Son processeur « restock & price » montre l'approche la plus mûre : extracteur pur Python
(JSON-LD, OpenGraph, microdata, « couvre 80 %+ des cas » selon le code) puis repli extruct + price-parser. Il est conçu
pour une surveillance planifiée (hors contrainte), mais son extracteur est une bonne référence pour compléter
`shops.py` (microdata/OpenGraph, `priceSpecification`, `AggregateOffer`).

**jez500/pricebuddy** (https://github.com/jez500/pricebuddy, GPL-3.0, PHP). Suivi de prix planifié ; propose
explicitement ScrapingBee/ZenRows/proxy pour les sites qui bloquent, et une extension Chrome (dépôt
https://github.com/jez500/pricebuddy-browser-extensions, licence non déclarée). Non conforme et non réutilisable.

**Cybrarist/Discount-Bandit** (https://github.com/Cybrarist/Discount-Bandit). PHP, scraping planifié Amazon/eBay ;
pas de licence détectée. Écarté.

**pgrimaud/decitre-scrapper** (https://github.com/pgrimaud/decitre-scrapper, MIT, PHP, 2019). Recherche
`decitre.fr/rechercher/result?q=<EAN>` puis `.final-price`. Montre seulement que Decitre accepte la recherche par EAN ;
à revérifier (robots.txt, JSON-LD) en Phase 3.

**isbnlib** (https://github.com/xlcnd/isbnlib, LGPL-3). Validation/conversion ISBN et métadonnées (Google Books,
Open Library, Wikipedia), pas de prix. MangaTrack fait déjà la validation ISBN : inutile.

**Métamoteurs alternatifs.** YaCy (https://github.com/yacy/yacy_search_server, GPL-2, Java, actif) : index à
construire soi-même par crawl, donc hors sujet pour une recherche à la demande. Mwmbl (AGPL, https://github.com/mwmbl/mwmbl)
et Marginalia (https://github.com/MarginaliaSearch/MarginaliaSearch) : index non commerciaux, quasi aucune fiche
produit. Whoogle (MIT, **archivé**) et LibreY (AGPL) : relais de Google par scraping, même problème de CGU que
SearXNG/Google. Stract : archivé.

**Extensions navigateur open source.** Aucune extension open source de comparaison de prix de **livres FR** trouvée.
Kobo Price (https://github.com/fotonmoton/koboprice) : Kobo uniquement, sans licence. BiblioScan, Book Hunter,
FindBook : non open source. L'extension PriceBuddy Companion n'a pas de licence déclarée. MangaTrack a déjà le
mécanisme le plus simple et conforme : le bookmarklet de `app/capture.py` (l'utilisateur consulte lui-même la page).

**Flux publics et API officielles (pistes à vérifier en Phase 2/3, non testées ici).**
- Amazon : PA-API 5 remplacée par la **Creators API** (dépréciation annoncée pour mai 2026) ; exige un compte
  Partenaires et, d'après la documentation Amazon, au moins 10 ventes qualifiantes sur 30 jours → inaccessible à un
  usage personnel.
- Google Custom Search JSON API : fermée aux nouveaux clients, arrêt le 01/01/2027 → à exclure.
- Brave Search API : plus de palier gratuit (crédit 5 $/mois, carte bancaire) → exclu par « aucun abonnement ».
- Google Books API (déjà utilisée) et notices BnF (prix au dépôt légal, déjà utilisées pour `isbns.json`) : prix
  éditeur officiels, gratuits — à classer `prix_editeur`.
- Flux d'affiliation (Awin, Effiliation…) des grandes enseignes : nécessitent une inscription éditeur avec site
  validé ; non vérifié, probablement hors cadre d'un usage personnel.

## 3. Ce qu'on peut réutiliser concrètement

1. **Rien à importer comme « solution complète »** : aucun projet ne couvre les sources FR demandées de façon
   conforme. Les projets qui « marchent » sur Amazon & co le font par UA aléatoire, stealth ou proxy, exclus ici.
2. **Extraction (recommandé)** :
   - garder l'extracteur JSON-LD stdlib de `app/shops.py` comme premier passage ;
   - ajouter **price-parser** (BSD-3, dépendance `attrs` seule) pour normaliser les prix textuels (extraits SearXNG,
     pages sans JSON-LD, `itemprop`) ;
   - **extruct** (BSD-3) en option, dans le POC d'abord, pour mesurer le gain Microdata/OpenGraph/RDFa sur les vraies
     pages FR ; ne l'intégrer en production que si le gain est réel (dépendances lourdes) ;
   - s'inspirer de `changedetection.io/.../pure_python_extractor.py` (Apache-2.0, réutilisable avec attribution)
     pour compléter le parseur stdlib (OpenGraph `product:price:amount`, microdata, `AggregateOffer`).
3. **Recherche « type dork »** : SearXNG en conteneur séparé (aucune contamination AGPL), API JSON, requêtes
   `"<ISBN13>" site:<domaine>` ; usage pour **localiser l'URL** de la fiche, le prix éventuel du snippet étant
   marqué `prix_indexe_possiblement_obsolete`. Préférer les moteurs à API officielle ; documenter le risque CGU si
   Google/Bing sont activés.
4. **Librairies indépendantes** : reprendre l'idée de bookshops (LGPL) — un connecteur unique pour la famille de sites
   `listeliv.php` (Librairie de Paris, Chez mon libraire, Librairies Nouvelle-Aquitaine…) recherchant par EAN, en
   passant par `pricing.polite_get` (robots.txt, délai, UA honnête), après vérification des robots.txt en Phase 3.
5. **Capture navigateur** : le bookmarklet existant (`app/capture.py`) reste la voie conforme pour Amazon/FNAC/Vinted
   & co ; aucune extension open source à reprendre.
6. **À ne pas reprendre** : BookPriceFinder (stealth), Bookmark (sans licence), dataprice (abandonné, proxy),
   PriceBuddy (GPL, fournisseurs anti-blocage), Discount-Bandit (sans licence), Whoogle/LibreY (scraping Google),
   Scrapy et Playwright pour la collecte (surdimensionné / navigateur automatisé exclu).

## 4. Sources

- https://github.com/searxng/searxng — `searx/settings.yml`, `searx/engines/{google,google_cse,ebay,…}.py`,
  `searx/templates/simple/result_templates/products.html`
- https://github.com/FabianFig/BookPriceFinder — `LICENSE`, `pyproject.toml`, `bookfinder/adapters/{base,_browser,generic}.py`
- https://github.com/vindarel/bookshops et https://gitlab.com/vindarel/bookshops — `setup.py`, `bookshops/frFR/*`,
  `bookshops/all/*`, `bookshops/utils/baseScraper.py`
- https://github.com/ImJustHenry/Bookmark — `README.md`, `src/fetch_html.py`, `src/parsers/`
- https://github.com/Glitchero/dataprice — `README.md`, `LICENSE`
- https://github.com/scrapy/scrapy, https://pypi.org/project/Scrapy/
- https://github.com/microsoft/playwright, https://github.com/microsoft/playwright-python, https://pypi.org/project/playwright/
- https://github.com/scrapinghub/extruct, https://pypi.org/project/extruct/
- https://github.com/scrapinghub/price-parser, https://pypi.org/project/price-parser/
- https://github.com/scrapy/w3lib
- https://github.com/dgtlmoon/changedetection.io — `requirements.txt`, `changedetectionio/processors/restock_diff/`
- https://github.com/jez500/pricebuddy, https://github.com/jez500/pricebuddy-browser-extensions
- https://github.com/Cybrarist/Discount-Bandit
- https://github.com/vindarel/abelujo
- https://github.com/pgrimaud/decitre-scrapper
- https://github.com/xlcnd/isbnlib
- https://github.com/yacy/yacy_search_server, https://github.com/mwmbl/mwmbl, https://github.com/MarginaliaSearch/MarginaliaSearch,
  https://github.com/Ahwxorg/LibreY, https://github.com/benbusby/whoogle-search, https://github.com/StractOrg/stract
- https://github.com/fotonmoton/koboprice, https://addons.mozilla.org/fr/firefox/addon/biblioscan/
- https://developers.google.com/custom-search/v1/overview (API fermée aux nouveaux clients, arrêt 01/01/2027)
- https://affiliate-program.amazon.com/creatorsapi/docs/en-us/paapiv5-deprecation (PA-API 5 → Creators API)
- https://brave.com/search/api, https://api-dashboard.search.brave.com/app/plans (fin du palier gratuit)
