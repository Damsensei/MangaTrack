# Plan de refonte 4.0 — décisions après confrontation des audits

Sources : `docs/audit-4.0/*.md` (ux-designer, graphiste, product-owner, utilisateur-simple,
utilisateur-geek, architecte-backend, devops-secops ; utilisateur-avance en cours).
Arbitrages du responsable de projet, documentés ici (pas de validation intermédiaire demandée).

## 1. Arbitrages (désaccords entre agents)
| Sujet | Positions | Décision |
| --- | --- | --- |
| Navigation | UX : Accueil·Bibliothèque·Achats·Sorties·Stats ; PO : Accueil·Collection·[＋]·Achats·Stats ; mission : 7 rubriques | **Barre (mobile) / rail (desktop) : Accueil · Collection · ＋ · Achats · Stats.** En-tête : recherche globale, Paramètres. Sorties = onglet d'Achats (« Calendrier »), avec le prévisionnel. Découvrir = onglet « Idées » de Collection. ＋ = Ajouter une série / Scanner / Mode magasin. |
| Fiches | modales partout aujourd'hui | **Page dédiée `#/serie/<id>`** (onglets Tomes · Infos · Achats · Univers), barre d'actions rapides. Fiche tome = **panneau latéral** court (`#/serie/<id>/tome/<vid>`), jamais une page de liens boutiques en tête. Modales = formulaires courts et confirmations. |
| Thème | bouton en-tête (3.2) vs PO : à retirer | Bouton retiré de l'en-tête ; **Paramètres → Apparence** (auto/clair/sombre). |
| Statistiques | dispersées (Accueil, Collection→Stats, Lecture, Budget) | **Espace Stats unique** (Vue d'ensemble · Collection · Lecture · Finances · Auteurs · Éditeurs · Genres · Éditions · Temps) avec filtres période/éditeur/genre/série. Accueil = widgets qui renvoient vers Stats. |
| « Je l'ai » | 5 chemins | **Un geste** : toucher un tome dans la grille (mode Collection) ou bouton principal du panneau tome. Exemplaires supplémentaires dans le panneau. |
| Lecture | « lu jusqu'au tome N », boutons, mode lecture | Mode Lecture de la grille (toucher N = 1→N lus, retoucher = annuler) + bouton du panneau. **Champ numérique supprimé.** |
| Prix | 6 endroits, onglet Prix | Onglet Prix supprimé : comparateur dans le panneau tome et dans le mode magasin. |
| Liste d'achats | tableau 11 colonnes sous le budget | **Achats → Liste** en premier, cartes groupées par statut (À acheter · Commandé · Précommandé · Reçu), statut changé par actions explicites uniquement (liste déroulante supprimée). |
| Mode expert | geek : page Système ; PO : mode Expert | **Paramètres → Avancé** (interrupteur) : Système (version, journal, connecteurs, sauvegardes, jetons d'API, report ⇄). Rien de cela visible sinon. |
| Police | graphiste : pile système + option Bricolage Grotesque | Pile système soignée (aucune dépendance) ; police de titre non retenue pour l'instant (poids/licence à vérifier, gain faible). |

## 2. États d'un tome (convention unique, partout)
Forme = possession, icône = lecture/prêt, jamais la couleur seule (cf. graphiste §annexe) :
| État | Rendu |
| --- | --- |
| Possédé non lu | case pleine neutre (encre sur papier) |
| Lu | case pleine **verte** + icône ✓ (en mode Lecture, seul état vert) |
| Manquant (paru) | contour tireté rouge |
| Commandé | contour plein bleu + icône camion |
| Précommandé | contour pointillé bleu + icône horloge |
| Non paru / date inconnue | contour pointillé gris, date au survol |
| Prêté | icône flèche sortante en coin (cumulable) |
Légende cliquable unique (composant `Legend`), affichée sur la fiche série et la bibliothèque.

## 3. Contrat d'API (backend ↔ front) — à implémenter par le backend
- `GET /api/data` conservé (store principal) ; chaque tome expose en plus `order_status`
  (`null|commande|precommande`), `loaned_to`, `read`, `read_at` ; ETag + 304.
- `GET /api/series/{id}/sheet` : série (titres alt., auteurs+rôles, genres, statut, synopsis en cache),
  éditions → tomes (états complets), coffrets, univers/séries liées, prochaines sorties,
  historique d'achats et dépenses de la série (registre), coût pour compléter, note/avis/priorité/favori.
- `PUT /api/series/{id}/personal` : `rating`, `note`, `priority` (1-3), `favorite`.
- Achats : machine à états unique `a_acheter → commande|precommande → recu` (+ `annule`, `rembourse`).
  `POST /api/todos/{id}/order` (précommande si tome non paru), `POST /api/volumes/{id}/buy`
  (achat direct : possession + registre en une fois). PATCH de statut retiré.
- **Registre des dépenses** (`ledger`, migration v6) : source unique de « payé » (liste d'achats,
  prix saisi sur un exemplaire, coffret, frais de port, remboursements négatifs) ; date de débit ;
  reprise de l'existant **sans double comptage**. Budget, stats et fiche série lisent le registre.
- Précommande (v7) : engagée sans être payée ; débitée à la réception, au mois de réception.
- Listes (v8) : `lists(id, kind: favoris|collection|filtre, name, payload)`, `list_items` ;
  `GET/POST/PUT/DELETE /api/lists…` ; préférences `PUT /api/preferences` (widgets ordre/masqués,
  vue de bibliothèque, densité).
- `GET /api/stats?from=&to=&publisher=&kind=&series=` : sections `overview, collection, finance,
  reading, by_author, by_publisher, by_kind, by_edition, timeline, progression`.
- Sécurité : sessions révocables (version de session en base, incrémentée à la déconnexion et au
  changement de mot de passe) ; import xlsx borné (lignes/cellules, exécution hors boucle async) ;
  avertissement + exclusion optionnelle des secrets dans la sauvegarde .db ; instantané avant restauration.
- Export CSV complet (édition, lecture, prix payé, état, notes ; jamais la date sentinelle) ; import qui
  respecte la colonne Édition.
- Perf : `unit_price` mémorisé ; `related/universe` seulement dans la fiche ; Catalog réutilisé par requête.

## 4. Front 4.0 (architecture)
Modules ES natifs (`<script type="module" src="/assets/v4/main.js">`, compatibles CSP vérifiés),
sans build. `app/static/v4/` : `core/` (api, router hash `#/…`, store, ui composants, format),
`pages/` (accueil, collection, serie, achats, stats, parametres, magasin), `css/` (tokens, base,
composants). Les anciens scripts (`app.js`, `v3.js`, …) sont retirés une fois la parité atteinte.
État de bibliothèque (vue, densité, filtres, recherche, défilement) conservé par vue et restauré au retour.

## 5. Lots et responsables
| Lot | Agent | Fichiers (disjoints) |
| --- | --- | --- |
| L1 Backend & données (contrat §3, migrations v6-v8, sécurité, perf, CI build image) | dév senior backend | `app/*.py`, `tests/test_*.py`, `.github/`, CI monorepo job |
| L2 Socle front + design system (core, CSS, shell, navigation, composants, page Paramètres) | dév web senior + graphiste | `app/static/v4/core/`, `app/static/v4/css/`, `app/static/index.html`, `docs/DESIGN-SYSTEM.md` |
| L3 Collection + fiche série + panneau tome + Idées | dév web | `app/static/v4/pages/collection*.js`, `serie*.js` |
| L4 Accueil widgets + Stats | dév web | `app/static/v4/pages/accueil.js`, `stats.js` |
| L5 Achats (liste, budget, plan, calendrier) + Magasin + Ajout | dév web | `app/static/v4/pages/achats*.js`, `magasin.js`, `ajout.js` |
| L6 Validation | QA + utilisateurs + designer + graphiste | rapports `docs/audit-4.0/validation-*.md` |
Ordre : L1 ∥ L2 → L3 ∥ L4 ∥ L5 → L6 → corrections → livraison.

## 6. Critères de sortie mesurables
- Possession ≠ lecture : en mode Lecture, 0 tome possédé non lu en vert (test E2E sur couleurs calculées).
- Fiche série en page : URL `#/serie/<id>`, Retour navigateur revient à la collection avec filtres, recherche et défilement identiques (écart ≤ 50 px).
- « Je l'ai ? » en librairie : ≤ 2 actions depuis l'accueil mobile ; recherche ISBN trouvée dans la recherche globale.
- Budget : un seul « payé » cohérent entre Accueil, Achats, Stats, fiche série (test croisé) ; précommande jamais comptée deux fois.
- Grande collection (4 515 tomes) : affichage bibliothèque < 1 s, frappe de recherche < 150 ms.
- 0 erreur JS / réseau, 0 débordement à 390, 768, 1440, 1920 px sur toutes les pages.
- Tests unitaires + E2E verts ; image Docker construite par la CI.

## 7. Compléments (audit utilisateur avancé)
- Actions groupées : sélection limitée aux éléments **visibles/filtrés**, Maj+clic, lots découpés côté client (ou limite serveur relevée à 5 000) ; erreurs Pydantic jamais affichées brutes.
- **Recherche unifiée** : même syntaxe et mêmes résultats quelle que soit la vue (`lu:`, `pret:`, `edition:`, `coffret`, `note>`, `isbn:`) — implémentée une seule fois dans `core/search.js`.
- Plus de rechargement complet après chaque action : mise à jour locale du store + revalidation ETag en arrière-plan.
- Vues dédiées : Doublons/revente, Prêts (hors Paramètres), emplacements filtrables ; filtres sauvegardés.
- `tools/devdata.py` enrichi : prix variés, dates de sortie réelles, notes, prêts, emplacements (pour juger tris et stats).
