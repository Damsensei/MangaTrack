# Design system MangaTrack 4.0

Source : annexe de `docs/audit-4.0/graphiste.md`, arbitrages de `docs/REFONTE-PLAN.md`.
Implémentation : `app/static/v4/css/tokens.css` (jetons), `base.css`, `components.css`,
composants JS `app/static/v4/core/ui.js` (signatures : `app/static/v4/README.md`).

## 1. Identité

**Une bibliothèque, pas un tableau de bord.** Neutres « papier » chauds, encre presque noire,
un seul indigo réservé à l'action. Les couleurs vives appartiennent aux couvertures et aux
états de tome, jamais au chrome. Motif récurrent : la **tranche de livre** (logo, couvertures
de remplacement, filet vertical des en-têtes de section, jauges segmentées par tome).
Ni dégradé décoratif, ni effet de verre (hors en-tête translucide), ni ombre lourde.

Règles :
1. Toute couleur, taille, espace, rayon ou ombre vient d'un jeton. Valeur littérale = refusée en revue
   (seule exception : les pastilles posées sur une couverture, jetons `--on-cover-*`).
2. `--brand` = action, sélection, focus. Rien d'autre (pas pour un état, pas pour un graphique décoratif).
   Les graphiques ont leur propre palette catégorielle `--viz-*` (§2 bis), jamais `--brand`.
3. Le vert (`--st-read`) signifie **lu**, uniquement.
4. Un état = forme + icône + texte ; la couleur ne fait que renforcer (lisible en niveaux de gris).

## 2. Couleurs

| Jeton | Clair | Sombre | Usage |
| --- | --- | --- | --- |
| `--bg` | #f7f5f1 | #111014 | fond « papier » |
| `--surface` | #ffffff | #1a191f | cartes, panneaux |
| `--surface-2` / `-3` | #efebe4 / #e6e1d8 | #24222a / #2c2a33 | zones secondaires, pistes |
| `--border` | #e4dfd6 | #2e2c35 | séparateurs décoratifs |
| `--border-strong` | #8a8478 (3,7:1) | #6f6b78 (3,4:1) | champs, contours d'état (≥ 3:1, WCAG 1.4.11) |
| `--text` | #1c1b20 | #ecebf0 | texte |
| `--muted` | #5c5866 (6,9:1) | #a19dab (6,6:1) | texte secondaire |
| `--brand` / `--brand-ink` | #3f3cbb / #fff | #9d9bff / #111014 | action |
| `--brand-soft` | #ebeafb | #26244a | sélection, onglet actif |
| `--st-read` | #1e7a4c | #5ccf95 | lu |
| `--st-owned` | #3e4a5c | #b4bfd0 | possédé non lu |
| `--st-missing` | #b9321f | #ff8b78 | manquant, erreur |
| `--st-ordered` | #1d5fbf | #80b4ff | commandé, précommandé |
| `--st-unreleased` | #6a6774 | #9c99a6 | non paru, hors sujet |
| `--st-loan` | #9a5800 | #f0b155 | prêté, avertissement |
| `--st-gold` | #8a6500 | #e9c158 | série complète |
| `--st-*-soft` | 12 % sur `--surface` | 16 % | fonds teintés (Tag, cases) |
| `--on-state` | #fff | #111014 | texte sur aplat d'état (sombre : encre foncée, ≥ 7:1) |

Thème : `<html data-theme="light|dark">` posé par `theme.js` ; sans attribut, le thème suit
`prefers-color-scheme`. Choix dans Paramètres › Apparence (le bouton d'en-tête est supprimé).
Sombre : aucune ombre au repos, séparation par `--border`.

## 2 bis. Palette des graphiques

Une couleur de graphique fait **un seul travail** :

- **État** (lu, à lire, manquant, à paraître, commandé, prêté…) → jetons `--st-*` du §2, avec motif
  (hachures = manquant, points = à paraître) et libellé : le vert ne signifie toujours que « lu ».
- **Identité** d'une série de données (un genre, un éditeur, « tomes ajoutés », « payé ») → palette
  catégorielle `--viz-1` à `--viz-8`, **dans cet ordre fixe**, jamais recyclée : au-delà, la queue est
  regroupée en « Autres » (`--viz-other`, neutre). L'ordre est le mécanisme de sécurité daltonisme.

| Jeton | Teinte | Clair | Sombre | Contraste clair (`--surface` / `--bg`) | Contraste sombre (`--surface` / `--bg`) |
| --- | --- | --- | --- | --- | --- |
| `--viz-1` | bleu | #2a72d4 | #468ce8 | 4,7 / 4,3 | 5,1 / 5,6 |
| `--viz-2` | orange | #e0631c | #e8702e | 3,5 / 3,2 | 5,6 / 6,1 |
| `--viz-3` | sarcelle | #0a8fa3 | #14a3b4 | 3,8 / 3,5 | 5,8 / 6,3 |
| `--viz-4` | ambre | #b98000 | #c98f0c | 3,4 / 3,1 | 6,2 / 6,7 |
| `--viz-5` | magenta | #d14592 | #e25aa6 | 4,2 / 3,9 | 5,2 / 5,6 |
| `--viz-6` | violet | #7552e0 | #9a82f2 | 5,2 / 4,8 | 5,7 / 6,2 |
| `--viz-7` | terre | #9c5a2a | #ad6a3a | 5,4 / 4,9 | 4,1 / 4,4 |
| `--viz-8` | rose | #e0679a | #e3739f | 3,2 / 2,9 | 6,0 / 6,5 |
| `--viz-other` | neutre (« Autres ») | #8a8478 | #7d7987 | 3,7 | 4,1 |
| `--viz-wash` | opacité des aires | 14 % | 20 % | — | — |

Validation (OKLab ×100, simulation Machado 2009, outil de validation de palette du guide dataviz) :
toutes les marques ≥ 3:1 sur `--surface` dans les deux thèmes (sur le fond papier `--bg`, `--viz-8`
clair descend à 2,9:1 : les marques sont posées sur des cartes `--surface`) ; luminance OKLCH dans la
bande (clair 0,43–0,78, sombre 0,48–0,70), chroma ≥ 0,10 ; voisins (y compris 8 → 1 pour l'anneau)
écart daltonien (protan/deutan) ≥ 11,4 (cible 8) et écart en vision normale ≥ 16,7 (plancher 15).
Pas de vert ni de rouge francs dans la palette (réservés à « lu » et « manquant ») ; pas d'indigo
proche de `--brand`.

Règles d'usage (implémentées par `app/static/v4/charts.js`, styles `css/pages/stats.css`) :

- **La couleur suit l'entité, pas son rang** : genres et éditeurs prennent leur teinte selon leur rang
  dans toute la collection (`stableColors`, 5 teintes + « Autres ») ; un filtre ne repeint jamais.
- **Démographies** (shōnen, seinen, shōjo, josei, kodomo, autre, inconnu) : ensemble fermé, teintes fixes
  dans cet ordre (`--viz-1` à `--viz-6`), « Inconnu » en `--viz-other` ; une part filtre la page (filtre
  Démographie des Stats) ; bloc masqué si `/api/stats` ne fournit pas `by_demographic`.
- Un graphique à **une seule série** prend une seule teinte (barres classées, histogramme) ; un
  graphique qui montre déjà des entités colorées garde ses barres à l'encre `--st-owned`.
- **Le texte n'est jamais à la couleur de la série** : valeurs et légendes en `--text` / `--muted`,
  l'identité est portée par une pastille, un trait ou la marque elle-même.
- Formes : barres classées horizontales (auteurs, séries, boutiques), anneau ≤ 6 parts ou barre
  100 % (genres, éditeurs, états), histogramme ou aire (temps), jauge circulaire (complétion,
  objectif), chiffre clé + mini-courbe 12 mois. Barres ≤ 24 px, bout arrondi 4 px, écart 2 px entre
  segments, grille en filets pleins. Période en cours = barre hachurée de la même teinte (« partiel »).
- Chaque graphique : résumé `aria-label`, valeurs en texte (légende chiffrée ou « Voir les valeurs »),
  info-bulle au survol, au toucher et au clavier (focus puis ← →, Début, Fin), état vide dessiné
  (pictogramme + phrase).
- Montants : « payé » (réel, plein) et « valeur estimée » (hachuré, étiquette « estimation » + source)
  ne sont jamais additionnés ni présentés comme un seul total.

## 3. Typographie

Pile système (aucun fichier, aucune dépendance) : `system-ui, "Segoe UI Variable Text", "Segoe UI", Roboto, …`.
Police de titre embarquée non retenue pour l'instant (REFONTE-PLAN §1).

| Jeton | Taille | Usage |
| --- | --- | --- |
| `--fs-xs` | .75rem | tags, méta, légendes |
| `--fs-s` | .875rem | boutons, libellés, corps dense |
| `--fs-m` | 1rem | corps |
| `--fs-l` | 1.2rem | h3, titres de section |
| `--fs-xl` | 1.44rem | h2 |
| `--fs-2xl` | 1.73rem | h1 mobile, grands chiffres |
| `--fs-3xl` | 2.07rem | h1 ≥ 1024 px |

Interlignage 1.5 (corps) / 1.2 (titres). Graisses 400 / 600 / 700 uniquement. Titres :
`letter-spacing -.01em` à `-.02em`. Montants, compteurs, numéros de tome :
`font-variant-numeric: tabular-nums` (classe `.num`).

## 4. Espacements, rayons, ombres, gabarits

- Espaces (base 4 px) : `--sp-1` 4 · `--sp-2` 8 · `--sp-3` 12 · `--sp-4` 16 · `--sp-5` 24 · `--sp-6` 32 · `--sp-7` 48.
- Rayons : `--r-s` 6 px (tomes, tags) · `--r-m` 10 px (boutons, champs, couvertures) · `--r-l` 16 px (cartes, modales). `--r-pill` réservé aux Chip et jauges.
- Ombres : `--sh-1` repos · `--sh-2` survol, menus, modales.
- Cibles : `--tap` 44 px ; `--control-h` 44 px (mobile) / 40 px (≥ 1024 px) ; `--control-h-s` 36 px (dense desktop).
- Case de tome `--tile` 44 px.

## 5. Navigation (coquille)

| Largeur | Navigation | En-tête |
| --- | --- | --- |
| < 768 px | barre du bas : Accueil · Collection · **＋** (bouton central) · Achats · Stats | logo, recherche globale, Paramètres |
| 768–1279 px | rail 88 px (icône + libellé), ＋ en tête | logo + nom, recherche, Paramètres |
| ≥ 1280 px au doigt | barre latérale 232 px, « ＋ Ajouter » en tête | idem |
| ≥ 1280 px **et souris** (mode ordinateur, `core/nav.js`, classe `is-desktop`) | barre latérale complète : groupes repliables avec les sous-écrans (Collection, Achats, Statistiques, Paramètres), Mode magasin, Écarts entre sources (pastille du nombre à arbitrer) ; onglets de page masqués | idem |

Mode ordinateur : contenu sur toute la largeur (pas de `--content-max`), barre latérale collante.
Les fiches s'ouvrent en pleine page. Détail d'un tome (≥ 768 px) : carte `.tome-inline` insérée
sous la grille de son édition, case du tome encadrée (`.is-current`) ; < 768 px : `Sheet` du bas.
(Un volet latéral de fiche a été essayé puis retiré le 26/12/2026 à la demande de l'utilisateur.)

Recherche globale : titres, auteurs, éditeurs, **ISBN** (tome ouvert directement, ou mode magasin
si absent), syntaxe avancée (`core/search.js`). Raccourci `/`. Le menu ＋ propose : Ajouter une
série · Scanner · Mode magasin · Importer. Contenu centré, largeur max 1 680 px ; en mode ordinateur, toute la largeur.

## 6. Les 7 états de tome

Forme = possession · icône = lecture/prêt · couleur en renfort. Composant `VolumeTile`, légende
unique `Legend` (mêmes formes miniatures), libellé complet en `title` et `aria-label`.

| État (`data-state`) | Forme | Fond | Icône | Libellé |
| --- | --- | --- | --- | --- |
| `possede` — possédé non lu | plein, contour 2 px `--st-owned` | `--st-owned-soft` | aucune (pas de ✓ = non lu) | « Possédé · à lire » |
| `lu` | plein | aplat **`--st-read`**, texte `--on-state` | ✓ à côté du numéro | « Lu » |
| `manquant` (paru) | contour **tireté** 2 px `--st-missing` | transparent | « + » en coin | « Manquant » |
| `commande` | contour **plein** 2 px `--st-ordered` | `--st-ordered-soft` | colis | « Commandé » |
| `precommande` | contour **pointillé** 2 px `--st-ordered` | `--st-ordered-soft` | horloge | « Précommandé · date » |
| `non-paru` (date connue ou non) | contour fin `--border-strong` | **hachures** 45° | calendrier | « Non paru · date / date inconnue » |
| prêté (cumulable) | celui de l'état de possession | — | pastille `--st-loan` + flèche sortante | « … · prêté à X » |

**Mode Lecture** (`data-mode="lecture"`) : seul `lu` reste en aplat vert ; possédé non lu =
contour neutre plein sur fond `--surface` ; tout ce qui n'est pas possédé est estompé
(`--st-unreleased`, opacité 50 %). Vérifié automatiquement : 0 tome non lu en vert.

Déduction (`store.volumeState`) : possédé → lu/possédé ; sinon `order_status` du backend
(`precommande`/`commande`), à défaut une ligne de liste d'achats « commandé » ; sinon manquant
si paru ; sinon non paru (`a_paraitre`, `date_inconnue`, `non_suivi`).

## 7. Composants

- **Boutons** : primaire (`--brand`), secondaire (surface + `--border-strong`, défaut), discret (`ghost`), danger (texte `--st-missing`, `--solid` pour une confirmation destructive). Icône 18 px + texte ; icône seule = libellé masqué. Attente : `aria-busy` (indicateur rotatif).
- **Champs** : libellé au-dessus (`--fs-s` 600), aide `--muted` dessous, erreur `--st-missing` + icône ; bordure `--border-strong` ; `Switch` (interrupteur, `role=switch`), `Check`.
- **Tag** (statique) : `--fs-xs` 600, fond `-soft`, texte couleur d'état, **toujours icône + texte** pour un état. **Chip** (interactif, pilule) : filtre, `aria-pressed`, compteur.
- **Couverture** : 2:3, `--r-m`. Absente ou en erreur → couverture typographique : teinte dérivée du titre (`--hue`), initiales, titre, numéro, filets de tranche à gauche.
- **Jauges** : `Meter` (une valeur) ; `Gauge` double possession (encre) / lecture (vert), segmentée par tome jusqu'à 60, légende « 19/20 · lu 18 ».
- **Carte manga** : couverture + pastille d'état sur `rgb(0 0 0/.72)` (Manque N · À jour · Complète ★ · Prêté), titre 2 lignes, double jauge, prochaine sortie. Grille fluide (124 px min mobile, 150 px ≥ 768).
- **Tableaux** : en-têtes `--fs-xs` 600 sans capitales forcées, lignes 44 px, nombres à droite en chiffres tabulaires, filet d'état 3 px à gauche (`td.state-cell[data-tone]`), défilement horizontal dans `.table-wrap`.
- **États** : vide = pictogramme trait (tranches) + phrase + une action primaire ; chargement = squelettes aux dimensions finales (pas de spinner global) ; erreur = carte `--st-missing-soft`, icône, message, « Réessayer ».
- **Toasts** : encre inversée, en bas (au-dessus de la barre mobile), 3 au plus, action facultative (« Annuler »), `role=status` / `alert` pour les erreurs.
- **Onglets** (`Tabs`, soulignement `--brand`, défilement horizontal), **Segmented** (choix exclusif court), **Menu** (clavier ↑ ↓ Échap).
- **Modal** : formulaires courts et confirmations uniquement. **Sheet** : panneau latéral 480 px (≥ 768) / feuille du bas (mobile) — fiche tome. Les deux sont des `<dialog>` modaux.
- **Notice** : message contextuel (info / avertissement / succès). **Section** : titre + filet vertical d'encre + séparateur.
- **Graphiques** (`charts.js`, §2 bis) : `BarChart` (histogramme ou aire, hauteur 200 px), `HBars`, `StackBar` (barre 100 %, règle graduée), `Donut`, `Ring`, `Sparkline`, `StatTile` (+ mini-courbe), `Split` (budget). Libellés 12 px non mis à l'échelle, valeurs inscrites avec parcimonie, grille `--border`. Couleur : `color: 1..8` (palette `--viz-*`) ou un état (`"read"`, `"missing"`…).
- **Calendrier mensuel** (`MonthCalendar`, `core/calendar.js`) : grille lundi → dimanche, jour = bouton ≥ 40 px avec `aria-label` complet, aujourd'hui cerclé d'encre, sélection `--brand-soft` + contour `--brand`, pastilles d'état (à réserver : hachures + contour `--st-unreleased` ; précommandé : pointillé `--st-ordered` ; commandé : plein `--st-ordered`), légende des seuls états présents. Toujours masquable (`CalendarToggle`, choix mémorisé).
- **Stats › Vue d'ensemble** : tableau de bord de blocs choisis, ordonnés et masqués par l'utilisateur (« Personnaliser » : cases, ↑ ↓, glisser-déposer) ; préférence `stats_blocks` de `/api/preferences` (`pages/stats-blocks.js`).

## 8. Interactions

Transitions 160 ms (`--dur`, nulles si `prefers-reduced-motion`). Survol : fond `--surface-2`.
Focus : contour 2 px `--brand` + halo `--focus`. Mise à jour optimiste (le geste répond
immédiatement, retour arrière + toast si le serveur refuse). Retour navigateur = même vue,
mêmes filtres, même position de défilement.

## 9. Contrastes vérifiés (WCAG)

Texte/fond ≥ 4,5:1 pour `--text`, `--muted`, `--brand` et chaque `--st-*` sur `--surface`
et sur leur `-soft` (min. clair 5,3:1, sombre 6,2:1) ; aplats d'état : clair `#fff` ≥ 5,3:1,
sombre `#111014` ≥ 7,7:1 ; contours de champs et pistes ≥ 3:1. Valeurs calculées dans
`docs/audit-4.0/graphiste.md` (annexe A.1).
