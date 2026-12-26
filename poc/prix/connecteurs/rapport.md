# POC prix — sources directes (méthodes 4, 5, 6) : rapport de faisabilité

Date des tests : 26/12/2026 (03:03 → 03:25, heure de Paris). Exécution manuelle, poste local, IP résidentielle.
User-Agent honnête du README (`MangaTrack-POC/0.1 …`), robots.txt lu avant chaque hôte, ≥ 3,2 s entre deux
requêtes vers un même hôte, aucune redirection suivie sans revérifier robots.txt, aucun changement d'en-tête,
aucun navigateur automatisé, aucun proxy. Jeu de test : les 20 ISBN de `../isbns.json`.

Fichiers : `commun.py` (HTTP poli, analyseur robots.txt RFC 9309 avec jokers, détection de blocage,
extraction extruct JSON-LD/microdonnées/RDFa/OpenGraph), `correspondance.py` (identification sans ISBN),
un module par source accessible (`amazon.py`, `fnac.py`, `abebooks.py`, `vinted.py`, `editeur.py` = BnF,
Open Library, Google Books), `sonde.py` (robots + 1 page par source), `lanceur.py` (20 ISBN), `bilan.py`
(agrégats). Sorties : `offers.jsonl` (200 offres), `requests.jsonl` (journal complet), `stats_final.json`,
`robots/` (robots.txt bruts lus). Dépendances POC uniquement (venv scratchpad) : extruct (BSD-3), price-parser (BSD-3).
L'application est importée en lecture seule (`app/shops.py` : `parse_vinted`, `isbn10_of` ; `app/bnf.py` :
`query_url`, `parse_records`) — aucune modification hors `poc/prix/connecteurs/`.

## 1. Matrice par source

Légende des résultats : *ISBN avec prix* = nombre d'ISBN (sur 20) pour lesquels au moins une offre de confiance
haute/moyenne avec prix a été réellement récupérée. Temps = moyenne de la requête principale (hors délai de politesse).

### Sources accessibles et testées sur les 20 ISBN

| Source | Méthodes testées | Recherches réussies | ISBN avec prix | Offres retenues | Correspondance ISBN | Faux positifs | Temps moy. | HTTP | Limitations | Coût | Conditions / licence | Maintenabilité |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **BnF** (SRU, `app/bnf.py`) | API publique officielle, UNIMARC 010 $d | 20/20 | **19/20** | 19 (prix éditeur) | 100 % (010 $a) | 0 | 2 141 ms | 200 ×20 | Prix **au dépôt légal** : 4/13 diffèrent du prix actuel (Boruto 2 : 5,45 → 7,30 €) ; Berserk 2 sans prix | 0 € | Données ouvertes BnF, API officielle | Très bonne (format stable, déjà en prod) |
| **Open Library** | API JSON `/isbn/…json` | 20/20 | 0/20 | 0 | 5/20 notices | 0 | 705 ms | 404 ×15, 200 ×5 | Aucun champ prix ; couverture manga FR faible | 0 € | API publique, données CC0 | — (inutile pour les prix) |
| **Google Books** (sans clé) | API volumes `q=isbn:` | 0/2 | 0 | 0 | — | — | 567 ms | **429** dès la 1ʳᵉ requête (×2 au total) | Quota anonyme épuisé, arrêt immédiat | 0 € (clé gratuite possible) | API Google, CGU Google APIs | Non évaluable |
| **Amazon.fr** | Page résultats `/s?k=ISBN` (autorisée par robots.txt pour `*`) ; carte `data-asin` = ISBN-10 | 20/20 | 13/20 | 13 (neuf) | 13/13 via ASIN | 0 | 703 ms | 200 ×20 | 7 vides dont des titres récents en stock (Spy x Family 17, Frieren 15) : résultats instables ; vendeur non affiché ; port conditionnel (0,01 € dès 35 €) | 0 € | **CGU Amazon : interdisent robots / data mining / extraction** ; API officielle (PA-API) réservée aux affiliés avec ventes | Moyenne (HTML change souvent) |
| **FNAC** | Page recherche `ResultList.aspx?Search=ISBN` (autorisée) + fiche `/aNNN` (JSON-LD/texte EAN) pour vérifier l'ISBN | 20/20 | **17/20** | 21 (15 neuf Fnac, 6 occasion marketplace) | 17/17 confirmés sur la fiche | 0 après correction (voir §4) | 839 ms (+ fiche ≈ 1,5 s) | 200 ×~85 | DataDome présent (en-têtes) mais aucun défi sur ~85 requêtes ; marketplace : seul le moins cher est visible ; port affiché seulement pour les vendeurs partenaires | 0 € | CGU Fnac à vérifier (extraction automatisée probablement interdite) ; robots.txt autorise la recherche | Moyenne (sélecteurs HTML) |
| **AbeBooks.fr** | Fiche `/products/isbn/ISBN` (autorisée ; `/servlet/` et `/search/` interdits) : JSON-LD Book + AggregateOffer, liste HTML des offres | 19/20 (+1 refus robots : redirection vers `/servlet/SearchResults`) | **16/20** | **93** (9 neuf, 84 occasion) | 100 % (JSON-LD `isbn` + `isbn13=` du lien panier) | 0 | 436 ms | 200 ×19, 302 ×1 | Vendeurs surtout étrangers (DE, CH) → port souvent > prix ; ISBN rares absents | 0 € | CGU AbeBooks (groupe Amazon) : à vérifier ; aucune API publique gratuite | Bonne (JSON-LD + attributs `data-csa-c-*` explicites : prix, port, état, devise) |
| **Vinted** | Catalogue public `?search_text=ISBN` (autorisé ; `Content-Signal: search=yes`), `parse_vinted` existant | 20/20 | 12/20 | 51 (23 neuf, 28 occasion) | **0 %** (aucun ISBN dans les annonces) : série + tome + édition | 110 annonces écartées sur 161 brutes (lots, autres tomes, collectors…) ; 2 faux positifs résiduels trouvés à la revue (boîte/coffret vide) + ambiguïté d'édition sur Berserk 2 (9 annonces) | 437 ms | 200 ×20 | Correspondance par titre seulement ; prix = particulier, « total » inclut la protection acheteurs, pas le port | 0 € | CGU Vinted à vérifier ; robots.txt interdit l'IA (`ai-input` autorisé, `ai-train=no`) | Moyenne (texte `alt` des cartes) |

### Sources non exploitables en accès direct (arrêt à la 1ʳᵉ ou 2ᵉ requête)

| Source | Méthode tentée | Constat exact | Verdict |
|---|---|---|---|
| Cultura | robots.txt | **403** `cf-mitigated: challenge` (Cloudflare) dès robots.txt | Non (bloqué) |
| BDfugue | robots.txt | **403** Cloudflare, page CAPTCHA | Non (bloqué) |
| Decitre | robots.txt, fiche `/livres/ISBN.html` | **403** Cloudflare CAPTCHA dès robots.txt. Presse : magasins fermés (31/10/2026), decitrepro.fr fermé le 17/11/2026 ; site grand public non vérifiable (bloqué) | Non |
| Momox Shop (momox-shop.fr) | robots.txt | **403** Cloudflare CAPTCHA | Non |
| Momox (rachat, momox.fr) | robots.txt | Disallow pour `*` sur `/` | Non (robots) |
| Rakuten France | robots.txt, `/search/ISBN` | robots.txt et recherche renvoient la page « **La marketplace Rakuten France a cessé son activité le 30 septembre 2026** » | Non (fermé) |
| Recyclivre | robots.txt | **403** `cf-mitigated: challenge` | Non (bloqué) |
| Leboncoin | robots.txt (OK, pas de groupe `*`), `/recherche?text=` | **403 DataDome** à la 1ʳᵉ page | Non (bloqué) |
| Bazar du Manga | robots.txt ×2 | **503** deux fois → robots illisible, aucune page lue | Non (indisponible) |
| AbeBooks recherche `/servlet/SearchResults` | robots.txt | Disallow `/servlet/` pour `*` (Googlebot seul autorisé) | Non — utiliser `/products/isbn/` |
| Leslibraires.fr / Librest | robots.txt | Disallow `/recherche/` ; Librest : `listeliv.php` → 301 puis connexion fermée | Non (robots) |
| Place des Libraires, Librairie Gallimard | robots.txt | 200 mais **`cf-mitigated: challenge`** (page de défi Cloudflare) | Non (bloqué) |
| Mollat | robots.txt OK, `/Recherche?query=` | Page 200 mais résultats chargés par un POST AJAX interne (non utilisé : endpoint privé) | Non (sans ISBN → URL de fiche) |
| Chasse-aux-livres (comparateur) | `/prix/ISBN` | 302 vers `/search?query=…` **interdit** par robots.txt (voir incident §4) | Non (robots) |
| E.Leclerc (culture) | robots.txt | Disallow `/recherche` | Non (robots) |
| Gibert | robots.txt | **403** Cloudflare CAPTCHA | Non (bloqué) |
| Lalibrairie.com | robots.txt | `Disallow: /` pour `*` | Non (robots) |
| Cdiscount, eBay, Ammareal | robots.txt | Disallow des pages de recherche (`/search/`, `/sch/`, `/recherche`) | Non (robots) ; eBay : API Browse officielle gratuite avec compte développeur (non testée, hors périmètre sans clé) |
| Label Emmaüs | `/fr/catalogsearch/result/?q=` | 200, résultats rendus en JavaScript (« Aucun résultat » côté serveur) | Non (sans navigateur) |
| Furet du Nord | robots.txt | Erreur TLS : chaîne de certificat incomplète côté serveur (`CERTIFICATE_VERIFY_FAILED`) | Non testé (groupe Nosoli en redressement, cf. Decitre) |
| Mangastore.fr | robots.txt | Domaine non résolu (DNS) | Non (inexistant) |
| BDnet / BubbleBD | URL de recherche | 404 (BDnet redirige vers canalbd.net) | Non concluant (URL non trouvée, pas d'insistance) |

## 2. Prix éditeur vs prix marchand

- **Prix éditeur (BnF, `type_prix: prix_editeur`)** : 19/20, fiable sur l'identité (ISBN exact) mais **figé à la date
  du dépôt légal**. Sur 13 comparaisons neuf vérifiées par ISBN, Amazon et Fnac affichent **exactement le même prix**
  (prix unique du livre, loi Lang) et ce prix diffère de la BnF dans 4 cas (hausses éditeur : Boruto 18 7,10→7,30 ;
  Boruto 2 5,45→7,30 ; Spy x Family 1 6,90→7,30 ; Dragon Ball Perfect 21 10,75→10,95). 18/26 offres neuves = prix BnF.
- **Prix marchand vérifié (`prix_marchand_verifie`, confiance haute)** : Fnac (ISBN confirmé sur la fiche),
  Amazon (ASIN = ISBN-10), AbeBooks (ISBN dans JSON-LD et dans l'offre). Pour le neuf, Fnac donne le **prix éditeur
  courant** sur 15 ISBN : c'est la meilleure correction du prix BnF.
- **Occasion** : AbeBooks (84 offres, vendeur + état + port + total) et Fnac marketplace (meilleure offre seule)
  sont vérifiés par ISBN ; Vinted (28 occasion + 23 « neuf » de particuliers) est **confiance moyenne** (titre seul).
- **Aucun prix indexé ni capturé** dans ce lot (relève des autres dossiers du POC).

## 3. Verdict par source

| Source | Verdict | Motif |
|---|---|---|
| BnF | **Exploitable** | API officielle ouverte ; base du prix éditeur (déjà en prod) ; à compléter par un prix courant |
| Fnac | **Conditionnel** | Fonctionne (17/20, 0 faux positif, ISBN vérifié) ; conditionné à la lecture des CGU Fnac et à l'absence de défi DataDome (aucun constaté). Usage à la demande, 2 requêtes/ISBN |
| AbeBooks | **Conditionnel** (meilleur résultat technique) | 16/20, 93 offres complètes (prix, port, total, état, vendeur) ; conditionné aux CGU AbeBooks |
| Vinted | **Conditionnel** | 12/20 mais aucune preuve ISBN : affichage « annonce à vérifier », confiance moyenne, jamais dans un calcul de valeur |
| Amazon.fr | **Non** (en relevé automatique) | Techniquement 13/20, mais les CGU interdisent l'extraction automatisée ; garder le **lien** seulement (comme aujourd'hui) |
| Open Library | **Non** (prix) | Pas de prix |
| Google Books sans clé | **Non** | 429 immédiat ; conditionnel avec clé API gratuite (prix ebook surtout) |
| Cultura, BDfugue, Decitre, Momox, Recyclivre, Leboncoin, Gibert, Place des Libraires, Gallimard | **Non** | Anti-robot (Cloudflare / DataDome) dès la 1ʳᵉ requête → lien seulement, ou capture navigateur (extension, autre lot) |
| Rakuten | **Non** | Marketplace fermée le 30/09/2026 : à retirer de `shops.py` |
| Leslibraires/Librest, Leclerc, Lalibrairie, Chasse-aux-livres, Cdiscount, eBay (HTML), Ammareal, Momox rachat | **Non** | robots.txt interdit la recherche |
| Bazar du Manga, Furet, Mollat, Label Emmaüs | **Non / à revoir** | 503, TLS, recherche en AJAX/JS |

## 4. Incidents, limites et honnêteté des mesures

- **Chasse-aux-livres** : lors de la toute première sonde, `urllib` a suivi automatiquement la redirection 302
  `/prix/ISBN` → `/search?query=…`, chemin interdit par robots.txt : **1 page interdite lue** (aucune donnée exploitée).
  Corrigé aussitôt : redirections désormais suivies à la main avec revérification de robots.txt (refus constaté ensuite).
- La première sonde utilisait `urllib.robotparser`, qui **ignore les jokers `*`/`$`** (insuffisant pour Amazon,
  Leslibraires…) ; remplacé par un analyseur RFC 9309. Seule Amazon avait été lue avec l'ancien analyseur, et son URL
  `/s?k=` reste autorisée avec le nouveau. **Point d'attention : `app/pricing.py` utilise aussi `urllib.robotparser`**
  (même limite en production).
- Faux positifs de détection : l'en-tête `Server: cloudflare` seul ne signifie pas un blocage (Vinted) ; seul
  `cf-mitigated`, une page de défi ou un 401/403/429/503 comptent.
- **FNAC, 1ʳᵉ passe** : le parseur attribuait à « Fnac / neuf » le prix d'un vendeur partenaire d'occasion quand Fnac
  n'a pas de stock (One Piece 56 : 23,08 € ; Blame! 1 : 50,99 €). Corrigé (« Vendu et livré par … », état, port),
  offres FNAC supprimées puis **relance complète des 20 ISBN** (≈ 40 requêtes supplémentaires). Les chiffres ci-dessus
  sont ceux de la 2ᵉ passe.
- **Vinted** : 1 lot (« One Piece 114 mangas », 430 €) et 2 boîtes/coffrets vides ont été reclassés `faible` à la revue
  manuelle (règles renforcées dans `correspondance.py`) ; les 9 annonces Berserk 2 restent ambiguës sur l'édition.
- Google Books : 2 requêtes au total (sonde + lanceur), 429 les deux fois, arrêt.
- Volume total ≈ 300 lignes de journal ; FNAC ≈ 85 requêtes (le plus sollicité), toutes en 200.
- Mesure à un instant donné, depuis une IP résidentielle : un hébergement serveur (Docker sur VPS/IP de datacenter)
  peut déclencher DataDome/Cloudflare là où ce test est passé (FNAC en particulier) — **non testé**.
- Les CGU n'ont pas été lues en détail dans ce lot (robots.txt seulement) : verdicts « conditionnels » à valider.
