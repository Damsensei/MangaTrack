# Besoins 4.1 — demandes de l'utilisateur après la refonte 4.0 (29-30/11/2026)

Document de référence pour les agents. Chaque besoin : demande (reformulée fidèlement), analyse,
décision, statut. Les décisions durables sont aussi reportées dans `docs/DECISIONS.md`.

## A. Recherche et collection
| # | Demande | Décision | Statut |
|---|---|---|---|
| A1 | Les descriptifs des mangas avaient disparu (régression). | Descriptif restauré (`pages/serie-infos.js`), synopsis en cache dans la fiche. | Fait (2b230e2) |
| A2 | La recherche ne couvre que la collection ; comment ajouter une nouvelle série ? La proposer au **suivi** ou aux **achats**, jamais à la collection (= ce que je possède). | Recherche universelle (catalogue local + connecteurs actifs), actions « Suivre » / « Mettre en liste d'achats » / « Je possède déjà des tomes » (explicite). | Fait (2b230e2) |

## B. Prix, budget, valeur
| # | Demande | Décision | Statut |
|---|---|---|---|
| B1 | Voir le budget **réellement payé** et, séparément, la **valeur actuelle** (fictive) de la collection selon des références nationales par catégorie. | Deux montants jamais additionnés : payé (registre) / valeur estimée (prix boutique → Google Books → barème par catégorie, modifiable). `GET /api/valuation`. | Backend fait ; front en cours |
| B2 | Trouver les prix sur les sites configurés (pas MangaCollec) + « résumé Google ». | Relevés sur les boutiques configurées (UA honnête, robots.txt, délai) ; « résumé Google » = API officielle Google Books (quota sans clé nul constaté → clé facultative). Pas de lecture de google.com. | Backend fait ; front en cours |
| B3 | Mode magasin : chercher directement dans la boutique et afficher ce qu'elle a trouvé, sans se faire passer pour un navigateur. | `GET /api/shops/search` (BDfugue, Vinted, Cultura, Decitre) ; refus → lien direct. | Backend fait ; front en cours |
| B4 | Cultura, Amazon, FNAC, Vinted, Leboncoin ont des protections anti-robot : **comment obtenir ces prix ?** | Pas de contournement (décision maintenue). Étudier les voies légitimes : programmes d'affiliation / flux produits (Amazon PA-API, Awin/Effiliation pour FNAC-Cultura), lecture **par l'utilisateur** de la page qu'il consulte (favori « Envoyer à MangaTrack », partage PWA depuis le mobile), saisie assistée. | Backend fait : `GET /capture` (sans écriture), `POST /api/prices/capture`, favori `GET /api/capture/bookmarklet`, `share_target` PWA ; front fait : `#/capture` (`pages/capture.js` : paramètres en texte, tome par ISBN ou sélecteur, `POST /api/prices/capture`, refus 422 lisibles, aucune écriture sans clic) et favori `BookmarkletCard()` dans Paramètres › Budget, prix et boutiques ; E2E `tests/e2e/test_v4_fiche.py` |
| B5 | Dans les achats : une **liste d'achat par priorité** et une **want list** des futurs achats (ex. séries que je n'ai pas encore). | Achats › « Envies » : séries et tomes non possédés avec priorité 1-3, triés par priorité puis date de sortie, coût estimé ; passage en liste d'achats en un geste. | Fait : backend (`GET /api/wishlist`, `PUT /api/wishlist/series/{id}`, migration v11) ; front Achats › Envies (`pages/achats-envies.js`, `#/achats/envies` : tri priorité/sortie/coût, pastille 1-2-3 chiffre + forme, totaux par priorité, priorité et retrait, passage en liste d'achats) et « Ajouter à mes envies » sur la fiche d'une série non possédée (`serie-actions.js › WishButton`) ; E2E `tests/e2e/test_v4_envies.py` |

## C. Statistiques
| # | Demande | Décision | Statut |
|---|---|---|---|
| C1 | Stats « un peu moches », trop semblables, manque de couleur ; une page où l'on choisit ce qu'on veut voir. | Palette catégorielle, formes variées, vue d'ensemble personnalisable (blocs cochables, réordonnables, mémorisés). | En cours |
| C2 | Garder la stat « longueur de la collection ». | Bloc « Longueur d'étagère ≈ X m » visible par défaut. | En cours |
| C3 | Stats par type **shōnen, seinen, shōjo, josei, kodomo**. | Champ `demographic` par série (détecté depuis genres/connecteurs, corrigeable à la main) + `by_demographic` dans `/api/stats`. | Backend fait (détection + correction, filtre `demographic=`, `group=demographie`) ; front : badge corrigeable sur la fiche série fait (`serie-reference.js`), stats : voir lot stats |

## D. Fiche série et tome (inspiration BetaSeries)
| # | Demande | Décision | Statut |
|---|---|---|---|
| D1 | Chaque tome affiche sa **date de sortie** et son **ISBN** si connus. | Panneau tome. | Backend vérifié (`release_date`, `release_known`, `isbn` dans `/api/data` et la fiche, tomes locaux compris) ; front en cours |
| D2 | Fiche façon BetaSeries : description, **note de référence** (équivalent IMDb pour le manga), statut (en cours / terminé…). | Note : **MangaUpdates** (défaut), **AniList** en repli ; Jikan exclu. Affichée avec sa source et son crédit, jamais mélangée à la note personnelle. `GET /api/series/{id}/reference`. | Fait : backend ; front en-tête de la fiche (`pages/serie-reference.js › ReferenceHead` : note /10, votes, crédit et lien, statut VO, badge démographie corrigeable, description dépliable) ; E2E `tests/e2e/test_v4_fiche.py` |
| D3 | « Où l'acheter » : logos/liens vers les sites qui proposent l'article (FNAC, Amazon, Cultura…) ; voir comment MangaCollec trouve ces liens. | Liens construits depuis l'ISBN pour les boutiques configurées (`shops.links`, Amazon `/dp/{asin}` puis ISBN-10 puis recherche) ; logos = monogrammes locaux (pas d'images tierces). MangaCollec obtient ses offres par partenariats (étude) : non reproductible. | Fait : backend ; front « Où l'acheter » sous l'en-tête (`WhereToBuy` : pastilles monogrammes CSS, fiche produit sinon recherche ISBN, prix relevé affiché) |
| D4 | Onglets façon « saisons / casting / épisodes » → **Tomes · Casting (auteurs, personnages) · Univers / séries liées**. | Onglets de la fiche série. Casting : auteurs (local) + personnages si un connecteur actif les fournit (AniList). | Fait : onglets Tomes · Casting · Univers · Infos (`pages/serie-casting.js` : `GET /api/series/{id}/casting`, portraits AniList ou initiales, invitation à activer AniList ; Univers = `sheet.universe`/`related`) |
| D5 | Couverture de **chaque tome**, au moins pouvoir la choisir. | Couverture par tome dans la grille et le panneau ; choix d'une image (URL https ou fichier local) par tome. | Fait : backend (`field:"image"`, `POST/DELETE /api/volumes/{id}/cover`, `GET /api/covers/{nom}`) ; front panneau tome (couverture du tome sinon d'édition, rubrique « Changer la couverture » : adresse https, fichier PNG/JPEG/WebP ≤ 2 Mo, messages 413/415, « Retirer ») et option « Couvertures des tomes » de la grille de la fiche série (couverture propre si choisie ou différente de celle de l'édition) ; E2E `tests/e2e/test_v4_envies.py` |
| D6 | Si MangaCollec est configuré, indiquer si les informations de la page sont **identiques à MangaCollec** ; idem vers d'autres bases (« mangatech / bdtech »). | Concordance par champ (titre, éditeur, nombre de tomes, dates, ISBN) avec MangaCollec : `GET /api/series/{id}/concordance` ; liens `GET /api/series/{id}/external-links` (MangaUpdates, AniList, Bédéthèque, Manga-News). « mangatech / bdtech » à confirmer avec l'utilisateur. | Fait : backend ; front badge « Identique à MangaCollec » / « N écarts » dans l'en-tête et tableau des écarts + « Sur d'autres sites » dans l'onglet Infos. « mangatech / bdtech » toujours à confirmer |
| D7 | Voir une connexion possible avec **Manga-Sanctuary** (compte non retrouvé). | Aucune API ; CGU interdisant la reprise → **lien de recherche seulement** (dans `external-links`). | Fait (lien « Sur d'autres sites », mention « lien seulement ») |

## E. Documentation
Chaque lot met à jour : ce document (statut), `docs/API-V4.md`, `docs/DECISIONS.md`, `docs/CONNECTORS.md`,
`docs/DATA-MODEL.md` (migrations), `CHANGELOG.md`, `docs/PROGRESS.md`, `app/static/v4/README.md`.
