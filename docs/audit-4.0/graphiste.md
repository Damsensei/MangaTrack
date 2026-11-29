# Audit 4.0 — Graphiste / DA (état « avant »)

## 1. Ce qui a été réellement testé
- Serveur isolé port 8822, profils **complexe** puis **moyen**, Chromium headless (Playwright), thèmes **clair et sombre** (`color_scheme`), largeurs **1280** et **390**.
- Vues : connexion, accueil (+ « Statistiques détaillées » dépliées), collection (couvertures, liste, tomes), lecture, statistiques, manquants, sorties, liste & budget, prix, magasin, découvrir, réglages, fiche série (modes Collection et Lecture), fiche tome. Aucune erreur JS.
- Contrastes calculés (formule WCAG) sur les jetons réels de `app/static/style.css`.
- Captures : `tests/e2e/screenshots/avant/graphiste/` (≈ 70 fichiers, ex. `fiche-mixte-lecture-light.png`, `fiche-serie-390-dark.png`, `stats-1280-dark.png`, `moyen-collection-liste-dark.png`).

**Verdict** : c'est propre mais générique — un back-office SaaS habillé (zinc + violet + dégradé violet→magenta, cartes blanches arrondies, pastilles). Rien ne dit « manga » ni « bibliothèque » à part le contenu ; on pourrait y remplacer les couvertures par des factures. La couche « refonte 3.3 » (`style.css:608-691`) surcharge une base v1/v2/v3 empilée : `h3` est redéfini 3 fois (l.39, 444, 620), `.topbar`, `.tile`, `.badge`, `details.filters`, `.shelf-cover` 2 fois chacun.

## 2. Problèmes

| Prio | Écran | Problème | Preuve | Proposition |
|---|---|---|---|---|
| P0 | Fiche série, Manquants | **Possédé = vert plein, lu = même vert + pastille ✓ violette de 16 px**. Le ✓ accent (#5b4fe0) sur vert (#1d7a58) : contraste **1,09:1** (sombre 1,44:1) — illisible. En mode « Lecture » la grille **ne change pas** : tous les possédés restent verts, contraire à l'exigence « seuls les lus sont verts ». | `fiche-mixte-lecture-light.png`, `style.css:418,582`, `series.js:26` | Modèle à deux couches (forme = possession, coin = lecture/prêt), mode Lecture qui recolore (voir annexe B). |
| P0 | Grilles de tomes | **Commandé, précommandé, prêté n'existent pas visuellement** : seuls 4 états (`possede/manquant/a_paraitre/date_inconnue`). Un tome commandé apparaît « manquant » rouge, un tome prêté « possédé ». | `app.js:21,156,158` ; classes relevées : `vol possede\|manquant\|a_paraitre\|date_inconnue` | 7 états + combinaisons, icône SVG par état, légende unique partagée. |
| P0 | Sombre, grilles | Texte blanc forcé (`#fff`) sur `--good` sombre #4cc79a : **2,11:1** (échec AA). | `fiche-serie-390-dark.png`, `style.css:418` | En sombre, encre foncée sur aplats clairs (≥ 7:1). |
| P1 | Partout | **Accent violet surchargé** : action primaire, onglet actif, série incomplète (bordure + pastille « Manque »), ✓ lu, « Lus N », barres de graphiques, bannières hors-ligne. L'œil ne sait plus ce qui est cliquable. | `style.css:290,319,507-508,582-585,155,553-555` | Accent = action/sélection uniquement. États = palette sémantique dédiée. |
| P1 | Fiche tome | Même état, deux couleurs : badge « Possédé » **violet** en tête, « ✓ Possédé (saisi ici) » **vert** plus bas. | `fiche-tome-dark.png` | Un composant `StateTag` unique. |
| P1 | Badges | Badges `good`/`warn` à .72rem : **4,30:1** et **4,44:1** (< 4,5). | `style.css:121-124` | Teinte 12 % + encre `-ink` plus sombre, taille ≥ .75rem. |
| P1 | Formulaires | Bordure des champs #e3e6eb sur blanc : **1,25:1** (WCAG 1.4.11 exige 3:1) ; sombre 1,30:1. Pistes de progression 1,23:1. | `style.css:3,129`, `fiche-tome-dark.png` | `--border-strong` ≥ 3:1 pour champs et pistes. |
| P1 | Statistiques | Histogramme « Par année » : 2 colonnes géantes, une barre pleine largeur, libellés à ~20 px (SVG `viewBox` 600 mis à l'échelle), pas d'axe Y ni de valeurs. | `stats-1280-dark.png`, `charts.js:42-63` | Largeur de barre plafonnée (≤ 48 px), hauteur fixe en px, valeurs étiquetées, police d'axe non mise à l'échelle. |
| P1 | Couvertures | Couverture absente = rectangle gris vide, sans titre ni motif (« Derniers ajouts »). | `accueil-1280-light.png`, `app.js:365` | Placeholder typographique « tranche » (titre + n°, teinte dérivée du nom). |
| P1 | Collection | Pastilles « Manque N » violettes posées sur couvertures violettes/bleues : perdues ; rien ne signale la lecture sauf « Lus 39 » violet. | `collection-1280-light.png` | Pastilles sur fond `rgba(0,0,0,.72)` + icône + couleur d'état ; double jauge possession/lecture sous la couverture. |
| P1 | Identité | Dégradé violet→magenta `--hero` (#d946ef) sur la tuile vedette : marque type « template IA », et ce rose n'existe nulle part ailleurs. | `style.css:615,645` | Supprimer ; tuile vedette en encre pleine. |
| P2 | Iconographie | Mélange SVG (nav) + caractères Unicode (⚙ ＋ ↻ ★ ⌕ ↓ ▸ ›) au rendu variable selon l'OS. | `index.html:28,31`, captures | Un jeu SVG unique 24 px trait 1,75 en sprite local. |
| P2 | Typographie | Pile `"Inter", …` : Inter n'est ni embarquée ni présente → Segoe UI sur Windows, Roboto sur Android : rendu différent par appareil, aucune voix propre. Titres en 800 trop gras. | `style.css:31`, `font: Inter…` relevé | Voir annexe A.3. |
| P2 | Collection | Select « Trier » pleine largeur (1 248 px) sous le compteur : rupture de rythme. | `collection-1280-light.png` | Tri dans la barre d'outils, largeur auto. |
| P2 | Fiche tome | Date `mm/dd/yyyy` dans une appli française. | `fiche-tome-dark.png` | `lang="fr"` sur le champ + formatage FR affiché à côté. |
| P2 | Accueil | Tuile « Prêts 0 » orpheline en 2e rangée ; liens « Statistiques… → » en boutons-pilules hors carte. | `moyen-accueil-stats-detaillees-light.png` | Grille de widgets à pas fixe. |
| P2 | Échelle | Rayons 4/6/8/9/10/12/14/16/18/20 px, espacements .1 à 1.6rem sans pas défini, ombres dans 6 variantes. | `style.css` passim | Échelles fermées (annexe A). |

## 3. Supprimer, fusionner, déplacer
- **Supprimer** : `--hero` dégradé ; les redéfinitions successives (`h3` ×3, `.topbar`, `details.filters`, `.shelf-cover border-bottom` puis `::after`) — réécrire une feuille unique en couches `@layer tokens, base, components, views` au lieu d'une « surcharge 3.3 ». Supprimer l'état visuel `date_inconnue` comme état distinct : c'est un « non paru » sans date (même forme, libellé différent).
- **Fusionner** : `.badge`, `.chip`, `.extra`, `.date-pill`, `.mini-stats span`, `.shelf-flag`, `.shelf-read` → 2 composants (`Tag` statique, `Chip` interactif). `.progress`, `.hbar .track`, `.forecast-row .track` → un composant `Meter`. `.row-item`, `.sub-item`, `.journal-item`, `.read-item`, `.plan-item`, `.release` → un `ListRow` avec variantes.
- **Déplacer** : la légende des tomes hors de chaque carte (Manquants la répète) vers un composant fixe/rétractable unique ; les couleurs de séries (`coll-*`) vers des jetons dédiés `--series-*`, distincts des états de tome.

## 4. Cinq recommandations majeures
1. **Un langage d'état de tome à deux couches, non chromatique d'abord** : la *forme* dit la possession (plein / contour plein / tireté / hachuré), un *coin* dit la lecture ou le prêt (✓, flèche). La couleur ne fait que renforcer. Test : la grille doit rester lisible en niveaux de gris (annexe B).
2. **Désaturer l'interface, réserver l'accent** : neutres « papier » chauds, encre presque noire, un seul indigo d'action. Les couleurs vives appartiennent aux couvertures et aux états, pas au chrome.
3. **Identité « bibliothèque »** plutôt que dashboard : motif de tranches (logo actuel, déjà bon) réutilisé pour placeholders, jauges segmentées par tome, en-têtes de section avec filet ; numéros de tome en chiffres tabulaires forts ; pas de dégradés.
4. **Jetons fermés et une seule feuille** : couleurs, typo, espacements (base 4 px), rayons (3 valeurs), ombres (2 valeurs). Toute valeur littérale hors jetons = refusée en revue.
5. **Graphiques sobres et lisibles** : une teinte neutre-encre par défaut, l'accent pour la valeur mise en avant, valeurs étiquetées directement, tailles en px indépendantes du `viewBox`, état vide illustré + action.

---

# Annexe — Design system cible

## A.1 Couleurs (jetons)
| Jeton | Clair | Sombre | Usage |
|---|---|---|---|
| `--bg` | #f7f5f1 | #111014 | fond « papier » |
| `--surface` | #ffffff | #1a191f | cartes |
| `--surface-2` | #efebe4 | #24222a | zones secondaires |
| `--border` | #e4dfd6 | #2e2c35 | séparateurs décoratifs |
| `--border-strong` | #8a8478 (3,7:1) | #6f6b78 (3,4:1) | champs, pistes, contours d'état |
| `--text` | #1c1b20 (17:1) | #ecebf0 (14,7:1) | |
| `--muted` | #5c5866 (6,9:1) | #a19dab (6,6:1) | |
| `--brand` | #3f3cbb (8,2:1) | #9d9bff (7,1:1) | action, sélection, focus — rien d'autre |
| `--brand-ink` | #ffffff | #111014 | texte sur `--brand` |
| `--brand-soft` | #ebeafb | #26244a | fond sélection |
| `--st-read` | #1e7a4c | #5ccf95 | lu |
| `--st-owned` | #3e4a5c | #b4bfd0 | possédé non lu |
| `--st-missing` | #b9321f | #ff8b78 | manquant / erreur |
| `--st-ordered` | #1d5fbf | #80b4ff | commandé, précommandé |
| `--st-unreleased` | #6a6774 | #9c99a6 | non paru |
| `--st-loan` | #9a5800 | #f0b155 | prêté / avertissement |
| `--st-gold` | #8a6500 | #e9c158 | intégrale |
| `--st-*-soft` | `color-mix(in srgb, var(--st-*) 12%, var(--surface))` | idem 16 % | fonds teintés |

Toutes les couleurs d'état ≥ 4,5:1 sur `--surface` (min. clair 5,3, sombre 6,2) et ≥ 4,5 sur leur fond teinté. Règle d'aplat : clair = texte `#fff` sur aplat (≥ 5,3:1) ; **sombre = texte `#111014` sur aplat** (≥ 7,7:1). Graphiques : série par défaut `--st-owned`, valeur mise en avant `--brand`, catégories multiples dans l'ordre read/ordered/loan/gold/missing (jamais plus de 5).

## A.2 Espacements, rayons, ombres
- Espace (base 4) : `--sp-1` .25rem · `--sp-2` .5rem · `--sp-3` .75rem · `--sp-4` 1rem · `--sp-5` 1.5rem · `--sp-6` 2rem · `--sp-7` 3rem.
- Rayons : `--r-s` 6px (tomes, tags) · `--r-m` 10px (boutons, champs, couvertures) · `--r-l` 16px (cartes, modales). Pilule 999px réservée aux `Chip`.
- Ombres : `--sh-1` `0 1px 2px rgb(20 18 30/.06)` (repos) · `--sh-2` `0 8px 24px -8px rgb(20 18 30/.18)` (survol, menus, modales). Sombre : aucune ombre au repos, bordure `--border` + `--sh-2` à `.5` d'opacité.
- Cible tactile ≥ 44 px (mobile), 36 px (desktop dense).

## A.3 Typographie
Pile corps (aucun fichier) : `system-ui, "Segoe UI Variable Text", "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif` — retirer « Inter » non fourni. Chiffres : `font-variant-numeric: tabular-nums` sur montants, compteurs, tomes.
Titres : **option recommandée** embarquer **Bricolage Grotesque** (SIL OFL, variable, sous-ensemble latin en woff2 auto-hébergé dans `app/static/fonts/`, compatible `font-src 'self'`, ~60-90 Ko) pour h1/h2 et grands chiffres uniquement : grotesque à caractère « imprimé », donne une voix éditoriale sans nuire à la lisibilité du corps. `font-display: swap`, repli sur la pile système. À vérifier avant adoption : poids final du sous-ensemble et support des chiffres tabulaires (sinon grands chiffres en pile système). Alternative zéro-fichier : pile système en 650/700 avec `letter-spacing: -.02em`.
Échelle (ratio 1,2, base 1rem = 16 px) : `--fs-xs` .75 · `--fs-s` .875 · `--fs-m` 1 · `--fs-l` 1.2 · `--fs-xl` 1.44 · `--fs-2xl` 1.73 · `--fs-3xl` 2.07rem. Hauteurs de ligne : 1.5 corps, 1.2 titres. Graisses : 400 / 600 / 700 (plus de 800).

## B. Les 7 états de tome (case de grille 44×44 px, `--r-s`)
| État | Forme | Fond | Icône (coin haut-droit, SVG 12 px) | Couleur | Libellé |
|---|---|---|---|---|---|
| Lu | plein | aplat `--st-read` | ✓ coche (dans la case, à côté du n°) | read | « Lu » |
| Possédé non lu | plein | `--st-owned-soft`, contour 2px `--st-owned` | aucune (l'absence de ✓ = non lu) | owned | « Possédé · à lire » |
| Manquant | contour **tireté** 2px | transparent | « + » | missing | « Manquant » |
| Commandé | contour **plein** 2px | `--st-ordered-soft` | colis | ordered | « Commandé » |
| Précommandé | contour **pointillé** 2px | `--st-ordered-soft` | horloge | ordered | « Précommandé · date » |
| Non paru | contour fin `--border-strong` | **hachures** 45° (`repeating-linear-gradient`, 1px/6px) | calendrier | unreleased | « Non paru · date / date inconnue » |
| Prêté | plein, comme possédé | `--st-owned-soft` | flèche sortante, pastille `--st-loan` | loan | « Prêté à … » |

Combinaisons : lu + prêté = aplat lu + pastille prêt. **Mode Lecture** : seul « lu » reste en aplat vert ; possédé non lu = contour neutre plein ; tous les non-possédés passent en `--st-unreleased` à 50 % (hors sujet). Info-bulle et `aria-label` = libellé complet ; légende unique, mêmes formes miniatures, réutilisée sur fiche tome (`StateTag` = même icône + libellé).

## C. Composants
- **Carte manga** : couverture 2:3, `--r-m`, `--sh-1` ; pastille d'état en haut-gauche sur `rgb(0 0 0/.72)` texte blanc + icône (Manque N / À jour / Intégrale ★) ; sous la couverture titre 2 lignes `--fs-s` 600, puis **double jauge** segmentée (possession en `--st-owned`, lecture en `--st-read`), « 19/20 · lu 18 », prochaine sortie en `--muted`. Placeholder sans couverture : fond teinte dérivée du titre (12 % sur `--surface-2`), initiales en titre-police, filets de tranche.
- **Boutons** : primaire (`--brand`), secondaire (surface + `--border-strong`), discret (texte), danger (texte `--st-missing`) ; hauteur 40/32 px ; focus `0 0 0 3px` `--brand` 35 %.
- **Tags** : `--fs-xs` 600, fond `-soft`, texte couleur d'état, **toujours icône + texte**.
- **Formulaires** : champs `--border-strong`, `--r-m`, libellé au-dessus en `--fs-s` `--text`, aide en `--muted`, erreur en `--st-missing` + icône.
- **Tableaux** : en-tête `--fs-xs` 600 sans majuscules forcées, lignes 44 px, nombres alignés à droite en tabulaires, filet d'état de série 3px à gauche.
- **Graphiques** : barres ≤ 48 px de large, hauteur fixe 200 px, libellés 12 px non mis à l'échelle, valeurs inscrites, grille horizontale `--border`, aucune ombre/dégradé.
- **États** : vide = pictogramme trait (tranches de livres) + phrase + 1 action primaire ; chargement = squelettes aux dimensions finales (couverture 2:3, lignes) sans spinner global ; erreur = carte `--st-missing-soft`, icône, message, bouton « Réessayer ».
