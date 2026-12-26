# Rapport de faisabilité — comparaison de prix à la demande (POC du 26/12/2026)

Rapports détaillés : `phase1/rapport.md` (open source), `connecteurs/rapport.md` (accès directs),
`searxng/rapport.md` (métamoteur), `archives/rapport.md` (Common Crawl, Wayback), `extension/README.md`.
Données brutes : `*/offers.jsonl` (238 offres), `*/requests.jsonl`. Jeu de test : `isbns.json` (20 ISBN réels,
notices BnF ; pas la base personnelle MangaTrack). Tests depuis un poste personnel (IP résidentielle) :
**non testé depuis l'IP du serveur Docker**.

## 1. Conclusion

- **Aucune solution gratuite ne couvre toutes les sources.** Les sites qui protègent leurs pages
  (Cloudflare, DataDome) les protègent aussi contre un moteur auto-hébergé : rien à faire sans contournement.
- **Trois sources donnent un prix marchand vérifié par ISBN, gratuitement, sans contournement** dans ce test :
  **AbeBooks** (16/20, neuf et occasion, frais de port), **FNAC** (17/20), **Vinted** (12/20, occasion,
  par titre seulement). Leurs conditions d'utilisation restent à valider (voir §4).
- **BnF** (19/20) reste la base du prix éditeur ; attention, c'est le prix au dépôt légal (4 écarts sur 13 avec
  le prix actuel, ex. Boruto t.2 : 5,45 € → 7,30 €).
- **SearXNG** retrouve les fiches (Cultura 19/20, FNAC 18/20) mais pas de prix fiable, et il lit les pages
  de résultats des moteurs contre leurs conditions : **non retenu** pour les prix, au plus pour des liens.
- **Archives** : prix datés de mois/années, couverture aléatoire : repli « dernier prix archivé » au mieux.
- Pour Amazon, Cultura, BDfugue, Bazar du Manga, Leboncoin : **lien + capture par le navigateur**
  (favori existant, ou extension MV3 facultative du POC).

## 2. Matrice par source

| Source | Méthodes testées | Recherches OK | ISBN avec prix | Correspondance ISBN | Faux positifs | Temps moyen | Erreurs HTTP / blocage | Coût | Conditions | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| BnF (API SRU) | API officielle | 20/20 | 19/20 | 100 % | 0 | 2,1 s | — | 0 | données ouvertes | **Exploitable** (prix éditeur, daté du dépôt légal) |
| AbeBooks | page ISBN `/products/isbn/` + JSON-LD | 20/20 | 16/20 (93 offres) | 100 % | 0 | 0,44 s | — | 0 | CGU à lire | **Conditionnel** |
| FNAC | recherche ISBN + fiche, ISBN vérifié | 20/20 | 17/20 (21 offres : 15 Fnac neuf, 6 marketplace occasion) | 100 % | 0 (après correctif neuf/occasion) | 0,8 s | DataDome présent, aucun défi sur ~85 requêtes | 0 | CGU à lire ; peut bloquer depuis un serveur | **Conditionnel** |
| Vinted | recherche par titre + tome | 20/20 | 12/20 (51 annonces) | sans ISBN (titre) | 3 repérés puis déclassés | — | — | 0 | CGU à lire | **Conditionnel**, confiance moyenne |
| Amazon.fr | fiche `/dp/<ISBN-10>` | 20/20 | 13/20 | 100 % | 0 | — | — | 0 | **CGU interdisent l'extraction automatique** | **Lien seulement** |
| SearXNG (DuckDuckGo, Yahoo) | métamoteur auto-hébergé | 60/60 | 13/20 (22 offres fiables sur 38) | partielle | 16 écartées | 0,54 s | Brave 429, Qwant/Mojeek refus, Google inutilisable | 0 | lit les pages de résultats (non conforme) | **Non retenu** pour les prix |
| Common Crawl / Wayback | index d'archives | instable (504) | 0/1 pour Boruto 18 | URL exacte | — | lent | 504 / « offline » fréquents | 0 | OK | Repli daté seulement |
| Google Books | API sans clé | 0/1 | 0 | — | — | — | 429 (quota 0) | 0 avec clé gratuite | OK | Avec clé : prix e-book seulement |
| Open Library | API | 20/20 | 0 | — | — | 0,7 s | 404 ×15 | 0 | OK | Pas de prix |
| Cultura, BDfugue, Decitre, Momox, Recyclivre, Gibert, Place des Libraires, Gallimard | page directe | 0 | 0 | — | — | — | Cloudflare (1re requête) | — | — | **Lien + capture** |
| Leboncoin | page directe | 0 | 0 | — | — | — | DataDome | — | — | **Lien + capture** |
| Leslibraires/Librest, Leclerc, Lalibrairie, Chasse-aux-livres, Cdiscount, eBay (pages), Ammareal | — | — | — | — | — | — | interdit par robots.txt | — | — | Non |
| Bazar du Manga | page directe | 0 | 0 | — | — | — | 503 (maintenance) | — | — | Lien |
| Rakuten France | — | — | — | — | — | — | **marketplace fermée le 30/09/2026** | — | — | À retirer |
| Decitre | — | — | — | — | — | — | Cloudflare ; magasins et Decitre Pro fermés (11/2026) | — | — | Déjà retirée |

Maintenabilité : AbeBooks (JSON-LD standard) bonne ; FNAC et Vinted moyenne (HTML/JSON propres au site, à
surveiller) ; BnF très bonne.

## 3. Types de prix (à afficher distinctement)

| Type | Sources | Fraîcheur affichée |
|---|---|---|
| Prix éditeur | BnF (dépôt légal) | date de la notice ; « peut avoir changé » |
| Prix marchand vérifié | FNAC, AbeBooks, Vinted (relevé à la demande) | date et heure du relevé |
| Prix indexé, possiblement obsolète | SearXNG, Brave, archives | date de capture si connue, sinon « date inconnue » |
| Prix capturé dans le navigateur | favori / extension | date de la capture, confirmée par vous |

## 4. Points à valider par vous avant intégration

1. **Conditions d'utilisation** de la FNAC, d'AbeBooks et de Vinted : le test montre que c'est techniquement
   possible et poli (robots.txt respecté, ≥ 3 s, User-Agent honnête), pas que c'est autorisé par leurs CGU.
   Amazon est exclu car ses conditions l'interdisent explicitement.
2. **Depuis le serveur** : la FNAC (DataDome) peut bloquer une IP d'hébergement ; à tester sur votre VM.
3. **Extension MV3** : prête mais facultative (vous l'aviez refusée) ; le favori existant fait la même chose.

## 5. Défauts trouvés dans le code actuel (à corriger quoi qu'il arrive)

- `app/pricing.py` utilise `urllib.robotparser`, qui **ignore les jokers `*` et `$`** de robots.txt : certaines
  interdictions ne sont pas vues. Le POC a son propre analyseur (`connecteurs/commun.py`).
- Une redirection doit être revérifiée contre robots.txt (bug rencontré puis corrigé dans le POC).
- **Rakuten** (marketplace fermée) est encore dans les boutiques par défaut.
- Brave Search : les conditions interdisent de stocker les résultats ; MangaTrack les met en cache.

## 6. Proposition d'intégration (après votre validation)

**Architecture** — réutilise `pricing.py`, `shops.py`, `capture.py`, `connectors.py` :

- `app/offers/` (nouveau) : un module par source retenue (`bnf` existant, `fnac`, `abebooks`, `vinted`), même
  interface `search(isbn, volume) -> [Offer]`, chacun déclaré dans `connectors.py` (désactivable ; BnF de base).
- Accès réseau uniquement via `pricing.polite_get` (robots.txt corrigé avec jokers, redirections revérifiées,
  ≥ 3 s par hôte, User-Agent honnête, arrêt au premier blocage, aucune nouvelle tentative avec un autre en-tête).
- Extraction : JSON-LD/microdonnées existants de `shops.py` + `price-parser` (BSD-3) pour les prix en texte.
  extruct non nécessaire (dépendances lourdes, gain faible).
- Correspondance stricte : ISBN exact, sinon série + tome + édition sans ambiguïté, sinon offre écartée.
- Stockage : table `offers` (migration v16) avec les champs de la phase 4 + `type_prix`, `confiance`,
  `methode` ; historique dans `price_history` existant. Cache configurable (défaut 6 h).
- API : `POST /api/volumes/{id}/compare` lance la recherche parallèle (une tâche par source) ;
  `GET /api/volumes/{id}/compare` renvoie l'état et les offres au fur et à mesure (interrogation courte).
- Interface : bouton **« Comparer les prix »** sur la fiche tome ; résultats progressifs par source (neuf /
  occasion, prix + port = total, vendeur, état, fraîcheur, badge du type de prix) ; une source bloquée affiche
  « Voir sur le site » + rappel du favori.
- Sécurité : URL construites seulement à partir des modèles des connecteurs (pas d'URL fournie par
  l'utilisateur côté serveur), https et hôtes de la liste blanche, protection SSRF (refus des IP privées
  après résolution DNS), limites de taille et de temps.
- Aucune collecte planifiée pour les boutiques (décision du 26/12 : la BnF, source de base, reste relevée automatiquement chaque jour et ne fait pas partie du relevé ni de la comparaison à la demande).
- Tests : unitaires sur des pages enregistrées (`poc/*/raw` anonymisés), aucun réseau ; un test d'intégration
  facultatif (`INTEGRATION=1`) ; documentation Docker (aucune nouvelle dépendance système).
- SearXNG : non intégré. Option possible plus tard : liens « voir chez… » depuis un conteneur séparé.

Estimation : 2 à 3 jours de développement pour FNAC + AbeBooks + Vinted + interface, tests compris.
