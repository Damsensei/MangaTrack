# POC « métamoteur » — SearXNG auto-hébergé (méthodes 1 à 3, + 4 sur les résultats)

Date du test : 26/12/2026. Jeu : les 20 ISBN de `../isbns.json`. 60 requêtes SearXNG (3 par ISBN) + 1 requête de test préliminaire.
Fichiers : `poc_searxng.py` (collecte + extraction), `raw/` (60 réponses JSON brutes), `requests.jsonl` (65 lignes),
`offers.jsonl` (38 offres, dont 22 de confiance haute/moyenne), `stats.json` (compteurs par site), `settings.example.yml`.

## 1. Installation (sans Docker ni WSL)

| Étape | Résultat |
|---|---|
| `git clone --depth 1` searxng (commit `9d6818d`, 25/12/2026) | OK, sauf 4 fichiers de modèles uwsgi/nginx/apache dont le nom contient `:` (`searxng.ini:socket`…) : invalides sous Windows, sans effet sur l'appli. |
| venv Python 3.12.16 (3.14 non retenu, Python ≤ 3.13 annoncé dans `setup.py`) + `requirements.txt` | OK (flask, lxml, curl_cffi, msgspec… roues Windows disponibles). `price-parser` installé dans ce même venv uniquement. |
| Lancement `python -m flask --app searx.webapp run --host 127.0.0.1 --port 8890` | **Échec** : `ModuleNotFoundError: No module named 'pwd'` (`searx/valkeydb.py`, ligne 22 — module Unix). |
| Contournement local | Module `pwd.py` de 7 lignes dans `scratchpad/searx-shim` ajouté au `PYTHONPATH` (le code SearXNG n'est pas modifié). `pwd` n'y sert qu'à journaliser un échec Valkey, non configuré ici. Démarrage OK. |
| Config (`settings.example.yml`) | `use_default_settings` + `formats: [html, json]`, écoute 127.0.0.1:8890, limiter désactivé (instance privée), `useragent_suffix` MangaTrack-POC, **`impersonate: none`** sur chaque moteur (voir §2). |

Granian (serveur de prod officiel) n'a pas été testé : le serveur de dev Flask suffit au POC. En production l'image Docker officielle `searxng/searxng` éviterait le problème `pwd` (Linux).
Serveur arrêté à la fin (port 8890 vérifié libre).

## 2. Moteurs et conformité

Constat important : **SearXNG ne passe par aucune API officielle pour la recherche web généraliste ; il lit les pages HTML de résultats.**
Par défaut il imite l'empreinte TLS de Chrome (`DEFAULT_IMPERSONATE = "chrome"`, curl_cffi), certains moteurs envoient un User-Agent de navigateur tiré au hasard (`gen_useragent`, ex. Bing), et le moteur DuckDuckGo est documenté comme conçu autour de la détection de robots de DDG (jeton `vqd`, en-têtes `Sec-Fetch-*`).
C'est précisément un mécanisme pour « ne pas passer pour un robot », contraire à la règle du projet. Pour le POC j'ai donc mis `impersonate: none` sur tous les moteurs (le User-Agent aléatoire de Bing, codé dans le moteur, n'est pas paramétrable sans modifier le code).

Les CGU n'ont pas été relues en ligne pendant ce POC ; ce qui suit est l'état connu, à confirmer avant toute mise en service.

| Moteur | Accès utilisé par SearXNG | Conditions d'utilisation (état connu) | Résultat du test |
|---|---|---|---|
| Google | HTML | CGU : interdiction d'accès automatisé ; API payante (Custom Search) | Sans imitation TLS : URL non résolues (`http:///url?q=<jeton>`), **inexploitable** → désactivé |
| Bing | HTML, UA navigateur aléatoire | Contrat Microsoft : pas d'extraction automatisée ; API Bing Search retirée | Répond, mais **0 résultat pertinent sur 588** (Wikipédia, Doctissimo, Reddit, YouTube…) |
| DuckDuckGo | HTML (html/lite) | Pas d'API de résultats web ; lecture HTML non autorisée explicitement | **Utile** : 347 résultats, 204 contenant l'ISBN |
| Yahoo | HTML (index Bing) | CGU Yahoo : pas d'accès automatisé | **Utile** : 420 résultats, 207 contenant l'ISBN |
| Brave | HTML | API officielle existe mais avec compte/clé (SaaS) | **HTTP 429** dès la 1re requête → noté et désactivé |
| Qwant | API interne non publique | Non autorisé | **access denied** → désactivé |
| Mojeek | HTML | API officielle payante | **access denied** → désactivé |
| Startpage | — | — | Non activé : marqué `inactive` par SearXNG (CAPTCHA « proof of work ») |

Aucun CAPTCHA résolu, aucun proxy, aucun nouvel essai sur un moteur refusé. Aucune page marchande n'a été ouverte : seules les pages de résultats des moteurs ont été lues, donc les robots.txt des boutiques ne sont pas en jeu.
**Conformité : aucun des moteurs ayant fonctionné n'est utilisé dans un cadre explicitement autorisé.** Le volume est minime (≈ 3 requêtes par clic), mais cela reste de la lecture automatisée de pages de résultats.

## 3. Requêtes

Par ISBN : q1 `"ISBN"`, q2 `"ISBN" site:amazon.fr OR site:fnac.com OR … (14 domaines)`, q3 `Série tome N Éditeur prix`. 4 s entre requêtes.
Temps de réponse SearXNG (3 moteurs en parallèle) : **min 476 ms, médiane 544 ms, max 688 ms** ; 60/60 réponses HTTP 200, 0 moteur en échec pendant la série.

| Requête | Résultats | Avec l'ISBN | Couples (ISBN, site cible) trouvés avec ISBN |
|---|---|---|---|
| q1 `"ISBN"` | 394 | 173 | 49 |
| q2 `site: OR` | 330 | 56 | 52 (dont 32 non trouvés par q1/q3) |
| q3 titre + tome | 422 | 59 | 15 |
| Union | 1146 | — | 86 |

DuckDuckGo ignore souvent la requête q2 (8 fois sur 20 sans résultat) ; Yahoo la respecte.

## 4. Extraction et faux positifs

Extraction : domaine → source ; montants « 7,30 € », « 7.30€ », « EUR 7,30 », « 4 € ,82 » dans titre/extrait ; correspondance si ISBN‑13 ou ISBN‑10 présent (URL/titre/extrait), sinon série + tome + édition sans ambiguïté (et aucun autre ISBN dans le résultat), sinon `faible`.
Type : `prix_indexe_possiblement_obsolete`, ou `prix_editeur_indexe` si le site est un éditeur/base (glenat.com, nautiljon…) ou si l'extrait dit « Prix éditeur ».

**Le premier passage naïf était inutilisable : 72 « offres fiables », dont 50 fausses**, corrigées ensuite :
- « Long**ueur** 25.6 cm », « Larg**eur** », « Épaiss**eur** », « Vend**eur** 5 étoiles » lus comme « EUR 25.6 » (frontière de mot manquante) ;
- seuils de livraison (« gratuite dès 19 € d'achat » : 10 fois chez Momox, Kana « 0,01 € dès 35 € ») ; prix HT ; prix EPUB ;
- autre édition : One Piece t.45 « édition originale » (autre ISBN 9782344001899), Spy x Family t.17 **collector** 24,95 € rattaché au tome simple.

Après correction : 38 offres, 22 en confiance haute/moyenne (21 par ISBN, 1 par série+tome). Contrôle face au prix éditeur BnF :
- **10** égaux au prix éditeur (ex. Cultura coffret Spy x Family 39,95 €, Decitre Monster 15,90 €, Nautiljon Shut Hell 14,58 €) ;
- **2** hausses plausibles (Glénat Dragon Ball PE t.21 10,95 € contre 10,75 € BnF ; Decitre One Piece t.45 6,90 € contre 6,50 €, « définitivement indisponible ») ;
- **6** « à partir de » ou occasion, l'état ne pouvant être déterminé (Decitre 4,02/4,99/9,99/9,99 €, AbeBooks 21,53 € et 7,69 €) ;
- **4** inexpliqués, à classer comme suspects : Cultura 4,68 € (Spy x Family t.1, en dessous du prix unique du livre), Cultura 8,69 € (One Piece t.56, « indisponible »), E.Leclerc 4,82 € (One Piece t.45), Glénat 6,99 € (probablement le numérique).
Aucun mauvais livre parmi les 22 après les filtres. Mais aucune date fiable : `publishedDate` est absent dans tous les résultats.

## 5. Matrice par source

« ISBN couverts » = ISBN (sur 20) pour lesquels la fiche du bon tome apparaît (ISBN ou série+tome+édition sans ambiguïté). « Prix » = offres haute/moyenne. Temps de réponse : non mesurable par source (aucune requête vers la boutique) ; voir le temps global au §3. Erreurs HTTP : 0 (côté moteurs : voir §2).

| Source | Résultats | % avec ISBN | ISBN couverts /20 | Prix récupérés | Suspects / faux positifs | Remarque |
|---|---|---|---|---|---|---|
| Amazon.fr | 17 | 41 % | 7 | 0 | 1 montant illisible (« 2 080 730 € »), confiance faible | Extraits sans prix |
| FNAC | 84 | 18 % | 18 | **0** | — | Très bien indexée, jamais de prix dans l'extrait |
| Cultura | 85 | 33 % | 19 | 4 | 2 suspects (4,68 €, 8,69 €), 1 prix EPUB écarté | Meilleure couverture neuf |
| BDfugue | 4 | 25 % | 2 | 0 | — | Peu indexée |
| Decitre | 9 | 100 % | 9 | 8 | 4 « à partir de » (neuf/occasion mêlés) | Seule source neuve où les prix sont réguliers |
| Momox | 11 | 73 % | 8 | 0 | 10 seuils de livraison écartés | Extrait = texte promotionnel |
| Rakuten | 0 | — | 0 | 0 | — | Jamais remonté |
| Recyclivre | 10 | 100 % | 10 | 0 | — | Fiches trouvées, pas de prix |
| Vinted | 2 | 0 % | 1 | 0 | — | Annonces éphémères, peu indexées |
| Leboncoin | 12 | 0 % | 0 | 0 | 12 hors sujet (bruit Bing) | Inexploitable |
| Bazar du Manga | 0 | — | 0 | 0 | — | Jamais remonté |
| AbeBooks | 25 | 100 % | 16 | 2 | — (« à partir de », occasion) | Bonne couverture d'occasion, peu de prix dans l'extrait |
| Leslibraires.fr | 1 | 0 % | 0 | 0 | — | |
| Placedeslibraires | 5 | 20 % | 1 | 0 | 3 dimensions prises pour des prix (1er passage) | |
| *Autres utiles* | | | | | | glenat.com, nautiljon, chasse-aux-livres (prix éditeur exacts) ; e.leclerc (23 résultats, 16 avec ISBN, 1 prix suspect) ; ebay.fr (28 résultats) |

Couverture globale : **17/20 ISBN** ont au moins un prix (haute/moyenne) ; **13/20** ont un prix marchand (hors éditeur) ; **jamais plus de 2 marchands** pour un même ISBN → aucune vraie comparaison possible.
Aucun prix trouvé : Boruto t.18, Frieren t.15, collector Tokyopop.

## 6. Coût, licence, maintenabilité

- **Coût** : 0 € (aucun abonnement, aucune clé). Coût caché : maintenance des moteurs et risque de blocage par les moteurs.
- **Licence** : SearXNG est sous **AGPL‑3.0**. En **service séparé** (conteneur interrogé en HTTP/JSON), MangaTrack n'est pas une œuvre dérivée : seule obligation, publier les sources de SearXNG s'il est modifié et exposé sur le réseau. **L'embarquer** (importer `searx.*` dans MangaTrack) imposerait l'AGPL à MangaTrack → à éviter. price-parser : BSD‑3, sans contrainte.
- **Maintenabilité** : faible. Les moteurs sont des extracteurs HTML corrigés en continu (commit de la veille du test) ; 4 moteurs sur 7 inutilisables dès la 1re requête ; Bing renvoie du bruit sans imitation de navigateur. Sous Windows natif, il faut le contournement `pwd` ; en Docker ça fonctionne directement.

## 7. Verdict

- **Comme source de prix : non retenu.** Prix rares, sans date, avec un état (neuf/occasion) souvent impossible à déterminer. Il faut des filtres stricts pour éviter des erreurs grossières (50 faux sur 72 au premier passage), et on n'obtient jamais plus de 2 marchands par ISBN. Les prix trouvés sont au mieux des `prix_indexe_possiblement_obsolete` à afficher comme indicatifs.
- **Comme « localisateur de fiches » par ISBN : utile.** FNAC 18/20, Cultura 19/20, AbeBooks 16/20, Recyclivre 10/20, Decitre 9/20 en moins d'une seconde. On peut proposer des liens « voir chez… », sans afficher de prix, ou alimenter des connecteurs directs là où ils sont autorisés (voir `../connecteurs/`).
- **Conformité : point bloquant.** Les seuls moteurs qui fonctionnent (DuckDuckGo, Yahoo) sont lus en HTML hors API officielle, et SearXNG est conçu pour échapper à la détection de robots (imitation Chrome par défaut). Cela va à l'encontre de « ne pas contourner ». Si on le garde, c'est seulement en conteneur séparé, à la demande, avec imitation désactivée, sur un volume de 1 à 3 requêtes par clic, et en acceptant que les moteurs puissent le bloquer à tout moment.
- Les **prix éditeur** indexés (Glénat, Nautiljon, Chasse-aux-livres) correspondaient au prix BnF ou à une hausse plausible dans 6 cas sur 7. Le cas restant est le 6,99 € de Glénat, probablement le prix numérique. Ils complètent utilement la référence BnF.
