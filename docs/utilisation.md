# Utilisation

## Navigation

Sur téléphone, les sections sont dans la barre du bas ; sur ordinateur, en haut. La
pastille en haut à droite indique la dernière synchronisation (ou sa progression).
Sur téléphone, « Ajouter à l'écran d'accueil » installe l'application en plein écran.

## Recherche

La barre de recherche filtre l'écran courant (Collection, Manquants, Sorties, Idées,
À faire). Tous les termes doivent correspondre ; les accents et la casse sont ignorés.

| Syntaxe | Effet | Exemple |
| --- | --- | --- |
| `mot` | texte libre (titre, édition, éditeur, auteurs, genres, ISBN) | `frieren` |
| `"expression"` | expression exacte | `"one piece"` |
| `-terme` | exclusion | `-statut:terminée` |
| `editeur:` (`ed:`) | éditeur | `editeur:glenat` |
| `auteur:` (`a:`) | auteur | `auteur:toriyama` |
| `genre:` (`g:`) | genre | `genre:seinen` |
| `type:` (`t:`) | type | `type:manhwa` |
| `statut:` (`s:`) | En cours, Terminée, Arrêt de commercialisation, Inachevée | `statut:cours` |
| `suivi:` | suivie, abandonnée, non suivie | `suivi:abandonnée` |
| `annee:` | année de parution du tome | `annee:2025` |
| `isbn:` | ISBN | `isbn:978250508` |
| `serie:` | titre de série | `serie:berserk` |
| `etat:` | Possédé, Manquant, À paraître | `etat:manquant` |
| `categorie:` | catégorie de suggestion | `categorie:univers` |
| `prix>` / `prix<` | prix neuf (tome) ou coût (suggestion) | `prix>10` |
| `tome>` / `tome<` | numéro de tome (ou nombre de tomes) | `tome<4` |

## Accueil

Tuiles de synthèse puis graphiques ; survoler (ou toucher) une barre affiche sa valeur.

- **Valeur estimée** : somme des prix des tomes possédés (méthode dans [sources-et-limites](sources-et-limites.md)).
- **Complétion** : tomes possédés / (possédés + manquants parus) des éditions suivies.
- **Rythme** : moyenne mensuelle des 12 derniers mois, d'après la date d'ajout sur MangaCollec.
  Le premier import massif apparaît comme « record ».
- **Popularité / confidentialité** : nombre d'utilisateurs MangaCollec qui suivent l'édition.

## Collection

- **Éditions / Tomes** : bascule la granularité ; **Suivies / Abandonnées / Toutes** filtre
  selon le suivi MangaCollec (« abandonnée » = édition que vous ne suivez plus).
- Toucher une ligne ouvre la **fiche** : grille des tomes (vert = possédé, pointillés
  rouges = manquant, orange = à paraître), valeur, coût pour compléter.
- **Prix unitaire** : remplace le prix moyen pour toute l'édition (utile pour les
  perfect editions, coffrets, imports). « Prix par défaut » annule la saisie.
- Toucher un tome ouvre ses **liens boutiques** et **prix relevés**.

## Manquants

Tomes parus non possédés des éditions suivies (« Inclure les tomes à paraître » pour
élargir). Cocher des lignes puis :

- **Ajouter à la liste** : crée les éléments dans À faire (sans doublon) ;
- **Relever les prix** : interroge les boutiques « auto » (15 tomes maximum par lot).

## Sorties

Tomes à paraître des éditions suivies sur l'horizon choisi (90 jours par défaut),
regroupés par mois avec le budget mensuel. **＋** ajoute un tome à la liste ;
**Envoyer sur Discord** publie le planning des 30 prochains jours.

## Idées

| Catégorie | Règle |
| --- | --- |
| Mêmes auteurs | autres séries d'un auteur (scénariste, dessinateur, auteur original…) d'une de vos séries |
| Même univers | titre contenant le nom de la franchise d'une de vos séries |
| Éditions liées | édition rattachée à une édition suivie (variante, spécial) |
| Autres éditions | rééditions, perfect, deluxe… de séries que vous avez déjà — **masquée par défaut** |

Le score favorise les liens multiples puis la popularité. **Pas intéressé** écarte une
idée (Réglages → « Réafficher les suggestions écartées » pour annuler).

## À faire

Liste d'achats modifiable en ligne : statut, priorité, prix, boutique, note. Les
modifications sont enregistrées immédiatement. Le budget restant additionne les éléments
« à acheter » et « commandés ».

## Exports et e-mail

- **⤓ Excel** exporte le tableau courant **tel qu'affiché** (recherche, filtres et tri
  appliqués), avec en-têtes figés, filtres automatiques et montants en euros.
- **✉ E-mail** envoie ce même fichier en pièce jointe (SMTP requis ; sinon le fichier est
  téléchargé).
- **Réglages → Classeur Excel complet** : onglets Éditions, Tomes possédés, Manquants,
  À paraître, Suggestions, À faire.

## Synchronisation

Automatique chaque nuit (`SYNC_HOUR`). Manuelle dans Réglages :

- **Rapide** : une page (possessions et suivis) — après un achat ;
- **Complète** : + pages série et auteur périmées (nouveaux tomes, éditeurs, idées) ;
- **Tout relire** : force la relecture de toutes les pages.

Les modifications se font toujours sur MangaCollec ; l'addon est en lecture seule.
