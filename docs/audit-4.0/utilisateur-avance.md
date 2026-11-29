# Audit 4.0 — Utilisateur avancé (collectionneur de plusieurs milliers de tomes)

## 1. Ce que j'ai réellement testé
- **Profils** : `grand` (260 séries, 4 515 tomes, 3 836 possédés) puis `complexe` (40 séries, collector, coffret, doublon, commandes/précommandes, prêt, budgets 80 €/mois et 900 €/an). Port 8824, Chromium headless (Playwright Python).
- **Largeurs** : 1440, 1920, puis 390 avec un CPU ralenti 4× et un réseau limité (≈ milieu de gamme Android).
- **Parcours** : connexion → accueil, collection (4 vues), saisie dans la recherche, 24 requêtes de syntaxe avancée × 2 granularités, facettes, « Afficher plus » jusqu'au bout, fiches série/édition/tome, plage de tomes « 22-23 » (appliquée, vérifiée au lancement suivant), sélection multiple → liste, budget + 4 stratégies, statistiques, export xlsx, retour fiche/navigateur.
- Scripts et mesures : dossier scratchpad (`perf.py`, `flows.py`, `bulk.py`, `complexe.py`). 44 captures dans `tests/e2e/screenshots/avant/utilisateur-avance/`.
- **Limite des données fictives** : dans `grand`, tous les tomes coûtent 7,20 €, 97 % n'ont pas de date de sortie, aucune note, aucun prêt. Les tris par prix, l'année et la note n'ont donc pas pu être jugés sur `grand`. Il faudrait enrichir `tools/devdata.py`.

### Mesures (grand, 1440 / 390 avec CPU ralenti 4×)
| Mesure | 1440 | 390 lent |
|---|---|---|
| `/api/data` | 6,86 Mo décodés, 256 Ko gzip, 0,46–0,67 s | — |
| Connexion → accueil affiché | 0,95–1,37 s | 1,84 s |
| `reload()` (téléchargement + indexation + rendu) | 1,28 s | 1,66 s |
| `render()` vue Tomes (150 lignes) | 82–95 ms | **507 ms** à chaque recherche |
| Changement de vue | 69–156 ms | — |
| Les 13 clics « Afficher plus » (tomes) | 196 → **1 245 ms** par clic | — |
| Ensuite : DOM / `render()` | **50 166 nœuds** / 270 ms | — |
| Ouverture d'une fiche tome | **1,47–1,65 s** | — |
| Statistiques | 0,58–0,72 s | 1,24 s |

Sur 6,86 Mo, 3,8 Mo sont des couvertures SVG en `data:` (artefact du jeu fictif). Le reste représente encore environ 2,6 Mo de JSON, rechargé intégralement après **chaque** action (`await reload()` partout).

## 2. Problèmes

| Prio | Écran | Problème | Preuve | Proposition |
|---|---|---|---|---|
| P0 | Budget | Le budget ne compte que les achats passés par la liste (`todos.status='achete'`). En novembre, 36 tomes ont un prix payé (84,30 €), mais le budget affiche « Payé 0,00 € · reste 53,40 € ». Côté annuel : 0 € sur 900 € alors que 1 232 € ont été payés en 2026. Les stats (« Dépensé ») et le budget donnent deux vérités. | `app/purchases.py:291`, `complexe-todo-1440.png`, `grand-stats-1920.png` | Une seule source de dépenses : registre d'achats alimenté par le prix payé du tome, de l'exemplaire, du coffret et de la liste. |
| P0 | Sélection → liste | « Tout sélectionner » prend 521 tomes, dont 371 invisibles. L'ajout échoue avec le message brut de Pydantic « List should have at most 500 items… » et 0 ajout. | `app/main.py:542`, `grand-bulk-521-1440.png` | Découper l'envoi côté client ou retirer la limite. Afficher « 521 sélectionnés (150 visibles) ». |
| P1 | Recherche | La syntaxe dépend de la vue. `lu:oui` donne 0 en Séries mais 1 391 en Tomes. `lu:lue` fonctionne en Séries, pas en Tomes. `pret:` ne fonctionne qu'en Tomes. Pas de champ `edition:`, ni `coffret`. `note>7` est accepté mais ne filtre rien. | `app/static/app.js:187-205` (index `_s` différent entre éditions et tomes) | Un seul dictionnaire de champs, avec des valeurs normalisées (`oui/non/en_cours`) quelle que soit la granularité. Afficher les erreurs de syntaxe. |
| P1 | Collection | « Afficher plus » re-rend tout le tableau. Le coût augmente à chaque clic (1,2 s au 13e) jusqu'à 50 000 nœuds. Toute frappe remet la pagination à zéro (`S.limits = {}`). | `app/static/app.js:240,262,1786` | Liste virtualisée (fenêtre de ±100 lignes) ou rendu incrémental en ajout seul. |
| P1 | Mobile | Recherche : 507 ms de rendu à chaque requête. En « À compléter », une carte fait environ 290 px de haut, donc 519 tomes ≈ 150 000 px de défilement. Pas de case « tout sélectionner » à 390 px. | `grand-manquants-selection-390.png` | Une ligne dense par tome, regroupement par série repliable, barre d'actions de sélection fixe. |
| P1 | Retour de fiche | La fiche est une modale sans URL. Les boutons Précédent/Suivant du navigateur ramènent en haut (`scrollTo(0,0)`). La recherche reste, mais rien n'est partageable ni en marque-page. | `app.js:1792`, mesure « after browser back : scroll 0 » | Routes `#/serie/:id` et défilement mémorisé par vue. |
| P1 | Toutes les actions | Chaque mutation (plage, coffret, prêt, lu, suivi) relance `reload()` : 2,6 à 6,9 Mo et environ 1,3 s. | `v3.js:384,389`, `features.js:126,130` | Réponses partielles, avec mise à jour locale de l'index (patch de l'objet tome ou édition). |
| P1 | Fiche tome | 1,5 s d'ouverture (3 requêtes en série), 8 liens boutiques avant « Mon exemplaire ». | `grand-fiche-tome-1920.png` | Requêtes en parallèle. Exemplaire, lecture et prêt en premier ; boutiques repliées. |
| P1 | Prêts / doublons | La liste des prêts est rangée dans **Réglages → Ma collection → Prêts**. Les doublons (« à vendre ») n'apparaissent que tome par tome : aucune vue globale. | `settings.js:8`, `complexe-fiche-tome-doublon-1440.png` | Filtres « Prêtés », « Doublons », « À vendre » dans la bibliothèque. |
| P1 | Sélection | Pas de sélection multiple dans Collection : uniquement dans « À compléter ». Maj+clic ne sélectionne pas de plage. La case d'en-tête se décoche après le rendu. | `app.js:1074`, `bulk.py` | Barre d'actions groupées partout : lu, liste, prêt, emplacement, suivi. |
| P2 | Compteurs | « Complètes 0 » en Couvertures contre « Complètes 24 » en Tomes : les intégrales sont repliées sans explication. | `grand-collection-grille-1440.png` vs `-volumes-` | Définitions et compteurs identiques dans toutes les vues. |
| P2 | Stats | Seulement deux blocs (« Par auteur » + « Par année »). Pas de période, pas de filtre série/éditeur, ni de finances par mois. À 1920 px, le contenu est limité à environ 1 250 px. Le graphique 2025/2026 occupe tout l'écran. | `grand-stats-1920.png` | Espace stats en onglets avec filtres globaux. Mise en page large au-delà de 1600 px. |
| P2 | Budget (grand) | « Calcul du budget… » reste affiché plus de 1,2 s (`/api/plan` 0,57 s + overview 0,30 s en série). | `grand-todo-1920.png` | Lancer les deux appels en parallèle et afficher un squelette. |
| P2 | Vue Tomes | Ligne de 70 px, couverture et ISBN toujours visibles. 3 836 lignes ≈ 270 000 px. | `grand-collection-volumes-1440.png` | Densité réglable, colonnes à choisir. |

Ce qui fonctionne : plage « 22-23 » (appliquée), coffret possédé, collector en seconde édition, exemplaire supplémentaire, prévisionnel sur 12 mois, export xlsx (0,1 s), facettes avec compteurs croisés, frappe sans blocage sur desktop (debounce de 120 ms, environ 40–90 ms par rendu).

## 3. Supprimer, fusionner, déplacer
- **Fusionner** « Collection → Tomes » et « Achats → À compléter » : c'est la même table avec un filtre `etat:` différent. Une seule bibliothèque avec des filtres enregistrés (« Manquants », « À lire », « Prêtés », « Doublons »).
- **Déplacer** les Prêts hors des Réglages, vers la bibliothèque (filtre) et la fiche tome.
- **Fusionner** les deux comptabilités (stats « Dépensé » et budget « Payé ») en un registre unique.
- **Supprimer** la pagination « Afficher plus » (150/120 + 300/240) au profit d'une liste virtualisée.
- **Supprimer** le texte d'aide permanent (« Commander engage… », « Relevé automatique… ») ; le remplacer par une aide contextuelle.
- **Déplacer** les liens des 8 boutiques de la fiche tome dans un repli « Acheter ».
- **Supprimer** les vues Couvertures, Liste et Éditions en tant que modes séparés : en faire des densités d'une même bibliothèque.

## 4. Fonctions manquantes (valeur × fréquence pour un gros collectionneur)
| Fonction | Valeur | Fréquence | Verdict |
|---|---|---|---|
| Filtres/recherches sauvegardés | forte | quotidienne | **Indispensable** |
| Actions groupées partout (lu, liste, emplacement, prêt) | forte | hebdo | **Indispensable** |
| Registre d'achats unique (neuf, occasion, coffret, frais de port) | forte | hebdo | **Indispensable** |
| Vue Doublons / À vendre / Revente | moyenne | mensuelle | Oui |
| Emplacements (étagère, carton) filtrables | moyenne | mensuelle | Oui (le champ existe déjà, `features.js:101`, mais il n'est pas filtrable) |
| Objectifs (compléter X séries, lire N tomes/an, budget annuel suivi) | moyenne | mensuelle | Oui, en widget d'accueil |
| Valeur d'assurance (export PDF/xlsx avec prix payé, valeur actuelle, état) | forte, mais rare | annuelle | Oui, sous forme d'export |
| Collections personnalisées / étiquettes | moyenne | occasionnelle | Étiquettes plutôt que dossiers |
| Favoris | faible | — | Couvert par la note et les étiquettes |
| Historique d'achats par série + coût total | forte | hebdo | Dans la fiche série |

## 5. Mes 5 recommandations majeures
1. **Index client léger et patchable.** `/api/data` doit devenir un index compact (id, série, numéro, état, lu, prix, éditeur, sans couverture ni champs inutiles, avec ETag), avec des mutations qui renvoient le delta. Recharger 2,6 à 6,9 Mo et 1,3 s après chaque clic est le premier frein à 5 000 tomes.
2. **Une bibliothèque unique virtualisée.** Une seule table/grille (séries ↔ éditions ↔ tomes) avec virtualisation, densité réglable et colonnes à choisir, une barre d'actions groupées avec Maj+clic, une sélection « N visibles / N au total », et des filtres sauvegardés qui remplacent les pages « À compléter », « Lecture » et les prêts rangés dans les réglages.
3. **Une syntaxe de recherche unifiée et validée.** Mêmes champs et mêmes valeurs dans toutes les vues ; ajouter `edition:`, `coffret:`, `doublon:`, `emplacement:`, `achete:2026-11`, `paye>` ; afficher les puces de filtre et les erreurs ; filtres enregistrables.
4. **Un registre financier unique.** Toute saisie de prix payé (tome, exemplaire, coffret, commande reçue) alimente budget, statistiques et assurance. Sans cela, le budget mensuel et annuel est faux dès qu'on achète hors de la liste. C'est le cas le plus fréquent en boutique.
5. **Des fiches routées et un état conservé.** `#/serie/:id` en page dédiée ; retour avec défilement, filtres et pagination conservés ; les modales réservées aux saisies courtes. Ajouter l'historique d'achats et le coût pour compléter dans la fiche série.
