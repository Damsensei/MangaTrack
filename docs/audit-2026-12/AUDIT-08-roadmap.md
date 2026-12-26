# Audit 2026-12 — 08. Feuille de route

Lots indépendants autant que possible, chacun validable seul (tests et critères d'acceptation, AUDIT-07).
Rien n'est commencé : chaque lot attend la validation de l'utilisateur. Estimations en jours de travail,
tests compris. Références : R = redondance fonctionnelle, T = technique (AUDIT-02), E/N = erreurs et liens
(AUDIT-03 §2), A/B = nouveautés (AUDIT-05).

## Vue d'ensemble

| Ordre | Lot | Prio | Contenu | Charge | Type |
|---|---|---|---|---|---|
| 0 | Outillage | P2 | seed du jeu de test réparé, `pip-audit` en CI, captures de référence | 0,5 j | prérequis |
| 1 | Corrections visibles | P1 | « null », « budget épuisé » sans budget, « Disponible 0 € », liens cassés et périmés | 0,5 j | **quick win** |
| 2 | Relevés de prix conformes | P1 | robots.txt RFC 9309, redirections, bascule des 2 routes anciennes, Brave sans cache, SSRF | 1,5 j | structurant |
| 3 | Un seul prix par tome | P1 | une fonction de prix, un barème, une valeur partout | 1,5 j | structurant |
| 4 | Paramètres, clés API, diagnostic | P1/P2 | 10 → 8 rubriques, clés dans l'interface, issue GitHub directe, ZIP, retrait du favori | 2,5 j | structurant |
| 5 | Navigation | P2 | Envies ⊃ Suivies, Écarts, Finances sans carte budget, liste boutiques unique, composants cadeaux/agenda | 1,5 j | rationalisation |
| 6 | Sécurité des sauvegardes | P2/P3 | secrets des sauvegardes automatiques (décision), purge pré-migration, garde de version, proxy | 0,5 j | sécurité |
| 7 | Dette technique | P3/P4 | front v3 retiré, client HTTP commun, tâche de fond commune, utilitaires front, docs | 2 j | maintenance |
| 8 | Comparer les prix | P2 | FNAC, AbeBooks, Vinted à la demande (après CGU et essai serveur) | 2 à 3 j | évolution |
| 9 | Petites évolutions | P3/P4 | alerte prix cible, mode inventaire, Annuler, pastille, rééditions, jeton d'API | à chiffrer | évolutions |

Ordre recommandé : 0 → 1 → 2 → 3 → 4 → 5 → 6, puis 8 (dépend de 2 et 3), 7 et 9 au fil de l'eau.
Aucun P0 n'a été trouvé.

## Lot 0 — Outillage (P2)
- **Description** : corriger `tools/devdata.py:124` (insertion dans `prices`, 9 colonnes) ; ajouter `pip-audit -r requirements.txt` au job CI (`tests.yml`) ; captures 390/1440 de référence.
- **Justification** : sans gros jeu de test, aucun calcul financier ni performance ne peut être vérifié (AUDIT-04 constat 8).
- **Fichiers** : `tools/devdata.py`, `.github/workflows/tests.yml`.
- **Acceptation** : `devserver --profile grand` démarre sans erreur ; CI verte avec `pip-audit`.

## Lot 1 — Corrections visibles (P1, quick win)
- **Description** : E1 « null » sous le mini-calendrier (`accueil-widgets.js:172-206`) ; E2 « budget épuisé » sans budget (`accueil-widgets.js:131-133`) ; E3 « Disponible 0,00 € » (`achats.js:85-95`) ; N1 lien `#/parametres/boutiques` (`serie-reference.js:153`) ; N2 six liens `#/achats/a-completer` ; N3 `?periode=mois` ignoré par Stats.
- **Fichiers** : `accueil-widgets.js`, `achats.js`, `serie-reference.js`, `stats-blocks.js`, `stats-common.js`, `stats-sections.js`.
- **Risques** : nuls. **Tests** : E2E accueil sans budget, sans sortie ; lien Finances du mois.
- **Acceptation** : aucun « null » ni message de budget faux ; 0 lien interne cassé (vérifié par un parcours automatique de toutes les ancres `#/`).

## Lot 2 — Relevés de prix conformes (P1)
- **Description** : porter l'analyseur robots.txt du POC (`poc/prix/connecteurs/commun.py`) dans `pricing.py` ; suivre les redirections à la main en revérifiant hôte et robots.txt ; faire appeler `pricing` par la fiche tome (`serie-tome.js:434`) et la recherche (`achats-common.js:121`) puis retirer `shops.check`/`preview_all` ; Brave : tester l'activation avant tout, plus aucun stockage (décision : garder Brave, devenu payant ?) ; SSRF : IP non publiques et redirections hors hôte refusées.
- **Justification** : AUDIT-04 constats 1, 2, 4, 5 ; contradiction avec `DECISIONS.md` et `SECURITY.md`.
- **Fichiers** : `pricing.py`, `shops.py`, `main.py` (routes `/api/prices/check`, `/api/search`, `ShopInput`), `serie-tome.js`, `achats-common.js`, tests.
- **Risques** : moins de prix trouvés (voulu) ; format de réponse côté front.
- **Acceptation** : tests robots (jokers, `$`, redirection), SSRF (IP privées), Brave jamais stocké ; plus aucun appel boutique hors `pricing`.

## Lot 3 — Un seul prix par tome (P1)
- **Description** : une fonction serveur unique (cascade : boutique → Google Books → prix saisi pour l'édition → tarif BnF de la catégorie → barème par catégorie) utilisée par le catalogue, la valorisation, le plan d'achat et les exports ; un seul barème (`price_reference`), `price_by_type` lu seulement pour compatibilité.
- **Justification** : R11/T3 — deux valeurs (403 € / 420 €) sur le même écran.
- **Fichiers** : `catalog.py`, `valuation.py`, `purchases.py`, `db.py`, `stats-sections.js` (tuile), tests de valorisation.
- **Risques** : montants qui changent pour certains tomes → note de version. **Dépend** du lot 0 (test croisé profil grand).
- **Acceptation** : même valeur sur la tuile, l'en-tête de la bibliothèque et `/api/valuation` ; prix saisi pour une édition pris en compte partout.

## Lot 4 — Paramètres, clés API, diagnostic (P1/P2)
- **Description** :
  1. Table déclarative unique des secrets (lue par `runtime`, `backup`, `/api/status`) — **en premier**.
  2. Rubrique « Connecteurs et clés API » : Brave, Google Books, jeton GitHub ; détails des connecteurs repliables (R3).
  3. Rubrique « Aide et diagnostic » : issue GitHub directe (A1), ZIP de diagnostic sur liste blanche avec aperçu (A2), mises à jour, installation sur téléphone, Système et Journal repliés (R17), feuille de route mobile réduite à un lien (R18).
  4. Retrait de la carte « Budget du mois » (R1), du favori (A4, T19), de l'envoi e-mail en double (R14) ; BnF et barème : retirés ou repliés (décision D5).
  5. Pseudo MangaCollec expurgé des messages d'erreur et du contexte des rapports.
- **Fichiers** : `parametres.js` (à découper par rubrique : 970 lignes), `main.py` (`IntegrationsInput`), `runtime.py`, `backup.py`, `reports.py`, `mangacollec.py`, `capture.py`, `pages/capture.js`, `manifest.webmanifest`, tests.
- **Risques** : fuite de clé si l'étape 1 est oubliée ; expurgation incomplète du ZIP.
- **Acceptation** : 8 rubriques ; 0 carte en lecture seule dépliée ; 3 clés saisissables en 3 clics ; ZIP sans aucune valeur piégée semée dans le jeu de test ; issue créée avec un client GitHub simulé.

## Lot 5 — Navigation (P2)
- R7 Envies absorbe Séries suivies (6 → 5 onglets, route redirigée) ; R2 Écarts : une entrée conditionnelle + pastille mobile (B5) ; R9 carte Budget retirée de Finances ; R10 liens « coût pour compléter » cohérents ; R12 liste « Prix et où l'acheter » unique dans le panneau tome ; R5/R6 composants Liste cadeaux et Agenda uniques ; constantes de routes (évite les liens cassés).
- **Acceptation** : écrans adressables 41 → 38 ; toutes les capacités de la matrice AUDIT-07 vérifiées en E2E.

## Lot 6 — Sécurité des sauvegardes et exploitation (P2/P3)
- Décision D3 sur les secrets des sauvegardes automatiques ; purge des `pre-migration-*` ; refus de démarrer sur une base plus récente que le code ; `--forwarded-allow-ips` limité au réseau Docker ; `POST /api/calendar` typé.

## Lot 7 — Dette technique (P3/P4)
- Front v3 retiré (T14, 3 817 lignes, 82 `innerHTML`) ; `PUT /api/editions/{id}/reading` déprécié (T13) ; module `http.py` commun avec contrôle SSRF (T7, T8) ; classe `Job` commune (T9) ; utilitaires front mutualisés (T16–T18) ; `read_upto` dérivé (T12) ; User-Agent construit depuis `APP_VERSION` (T20) ; `main.py` découpé par domaine ; docs obsolètes mises à jour (`architecture.md`, `DATA-MODEL.md`, `SECURITY.md`).

## Lot 8 — Comparer les prix (P2, après décisions D1, D2)
- Détail : AUDIT-06 §5. Parseurs FNAC, AbeBooks, Vinted sur `pricing` ; colonnes facultatives dans `prices` (migration v16, pas de nouvelle table) ; affichage progressif ; une bascule par boutique ; aucun relevé planifié des boutiques.
- **Dépend** des lots 2 et 3 ; capturer une page de chaque source pour les tests (aucune conservée par le POC).

## Lot 9 — Petites évolutions (P3/P4)
- B2 alerte prix cible (après lot 8), B3 mode inventaire, B4 Annuler, B6 rééditions, B7 jeton d'API personnel ; option Statistiques à 6 sections (décision D6).
