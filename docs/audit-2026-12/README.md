# Audit de MangaTrack — décembre 2026 : synthèse

Audit réalisé le 26/12/2026 sur `main` propre (commit `c23beb2`) par deux agents (fonctionnel/UX et
technique/prix), consolidé et vérifié par l'orchestrateur. **Aucun code de production n'a été modifié.**
Tests de référence : 325 OK, 63 ignorés ; contrôle CSS : 0.

| Document | Contenu |
|---|---|
| [AUDIT-01](AUDIT-01-cartographie.md) | menus, rubriques, inventaire des fonctionnalités, indicateurs |
| [AUDIT-02](AUDIT-02-redondances.md) | 23 redondances fonctionnelles (R), 22 techniques (T), arbitrage commun |
| [AUDIT-03](AUDIT-03-navigation-ux.md) | problèmes, arborescence cible, correspondance des pages, clics mesurés, cohérence |
| [AUDIT-04](AUDIT-04-architecture-dette.md) | architecture, API, base, caches, sécurité, indicateurs, pré-étude clés/diagnostic/tickets |
| [AUDIT-05](AUDIT-05-nouveautes.md) | nouveautés décidées et proposées, idées écartées |
| [AUDIT-06](AUDIT-06-osint-prix.md) | consolidation du POC prix (`poc/prix/`), matrice par source, architecture « Comparer les prix » |
| [AUDIT-07](AUDIT-07-non-regression.md) | matrice de conservation, compatibilité, retour arrière |
| [AUDIT-08](AUDIT-08-roadmap.md) | lots priorisés, critères d'acceptation |

## 1. État général
Application riche et saine sur l'essentiel : authentification solide, CSRF et CSP stricts, SQL paramétré,
migrations versionnées avec sauvegarde automatique, 325 tests. Elle a grandi par couches successives
(v2, v3, 4.0, 4.1) : doublons d'écrans, deux moteurs de relevé de prix, deux calculs de prix, une API rangée
par version (154 routes dans 6 fichiers), 3 817 lignes d'ancienne interface encore servies. **Aucun P0.**

## 2. Points forts
Collection autonome (fonctionne sans source externe), hors ligne et PWA, mode magasin, budget et registre
des dépenses, plan d'achat, statistiques riches, connecteurs désactivables, sauvegardes personnelles,
prix éditeur BnF par catégorie, documentation abondante.

## 3. Problèmes majeurs
| Prio | Problème | Où |
|---|---|---|
| P1 | Deux valeurs de collection sur le même écran (403 € / 420 €) : deux chaînes de prix, deux barèmes | R11, T3 |
| P1 | Ancien relevé de prix encore utilisé par la fiche tome et la recherche : ni robots.txt ni délai | T1, T2 |
| P1 | robots.txt mal lu (jokers) et redirections non revérifiées | AUDIT-04 §7 |
| P1 | Erreurs affichées : « null » à l'accueil, « budget épuisé » sans budget, lien cassé | E1, E2, N1 |
| P1 | Formulaire de budget en double, clés API dispersées (Google Books non saisissable) | R1, R4 |
| P2 | SSRF possible via une URL de boutique ; Brave mis en cache contre ses conditions | AUDIT-04 §7 |
| P2 | Pseudo MangaCollec dans les erreurs et les rapports ; secrets dans les sauvegardes automatiques | AUDIT-04 §7 |
| P2 | Jeu de test cassé : aucune mesure possible sur une grosse collection | `tools/devdata.py:124` |

## 4–5. Redondances et fusions
45 redondances relevées (AUDIT-02). Fusions proposées, **sans perte de capacité** : Séries suivies dans Envies ;
détail des connecteurs dans Connecteurs ; liste des boutiques unique dans le panneau tome ; composants uniques
Liste cadeaux et Agenda ; une seule fonction de prix ; un seul moteur de relevé ; un client HTTP et une tâche
de fond communs. Accès multiples gardés quand ils servent l'usage (import, « engagé », exports).

## 6. Fonctionnalités à améliorer
Signaler un problème (issue directe + ZIP), clés API, comparaison des prix, messages quand aucun budget
n'est défini, accès mobile aux écarts.

## 7–8. Menus et arborescence cible
Barre basse, menu ＋, Accueil, Collection et Statistiques inchangés. Achats : 6 → 5 onglets. Écarts : une seule
entrée, conditionnelle. Paramètres : 10 → 8 rubriques — Collection et données · Prix et boutiques ·
Connecteurs et clés API · Notifications · Apparence · Compte · Aide et diagnostic · Avancé. Cartes en lecture
seule dépliées : 7 → 0. Écrans adressables : 41 → 38. Détail et correspondance : AUDIT-03 §3.

## 9. Simplifications techniques
Un moteur de relevé (`pricing`), une fonction de prix, un barème, une liste déclarative des secrets, un client
HTTP avec protection SSRF, une classe de tâche de fond, retrait du front v3, `main.py` découpé par domaine,
utilitaires front mutualisés (AUDIT-04, AUDIT-02 §4).

## 10. Améliorations ergonomiques
Paramètres allégés, clés en 3 clics, issue GitHub en 3 clics, comparaison des prix sans défilement, messages
justes sans budget, pastille mobile pour les écarts, Annuler après une action de possession (AUDIT-03 §4–6).

## 11. Nouvelles fonctionnalités recommandées
Décidées : issue GitHub directe, ZIP de diagnostic, rubrique des clés, retrait du favori. Proposées :
« Comparer les prix » (P2), alerte prix cible (P3), mode inventaire (P3), Annuler (P3), pastille (P3),
rééditions (P4), jeton d'API personnel (P4). Écartées car existantes : liste cadeaux, agenda, objectif de
lecture, budgets, idées, doublons, prêts (AUDIT-05).

## 12. POC prix (AUDIT-06)
Tests réels sur 20 ISBN : FNAC 17/20, AbeBooks 16/20 (93 offres), Vinted 12/20 (confiance moyenne),
BnF 19/20 (biaisé : les ISBN venaient de la BnF). Amazon : lien seulement (conditions). Cultura, BDfugue,
Leboncoin, Momox, Recyclivre, Gibert : bloqués par un anti-robot → lien. SearXNG : trouve les pages, pas de
prix fiable, non retenu. 11 incohérences corrigées dans la consolidation ; la proposition d'intégration a été
refaite pour réutiliser `pricing`, `shops`, `connectors` et la table `prices` (pas de second système).

## 13. Risques et limites
Jeu de test cassé (listes, envies, plan vus vides ; performance non mesurée) ; scan caméra, PWA, Discord,
e-mail, synchronisation MangaCollec, tablette et 1920 px non testés ; vulnérabilités des dépendances non
vérifiées (`pip-audit` absent) ; image Docker non construite ; base de production jamais lue ; ISBN du POC
non issus de votre base ; documentation GitHub sur le jeton à confirmer.

## 14. Feuille de route
0 Outillage → 1 Corrections visibles (quick win) → 2 Relevés conformes → 3 Un seul prix → 4 Paramètres, clés,
diagnostic → 5 Navigation → 6 Sauvegardes → puis 8 Comparer les prix, 7 Dette, 9 Petites évolutions.
Environ 13 jours pour les lots 0 à 8 (AUDIT-08).

## 15. Décisions à valider
| # | Décision | Recommandation |
|---|---|---|
| D1 | Feuille de route et ordre des lots | 0 → 6 dans l'ordre, puis 8 |
| D2 | Partage mobile (`share_target`) : le supprimer avec le favori ? | le supprimer aussi (il n'alimente que la capture de prix) |
| D3 | Sauvegardes automatiques : garder les secrets (restauration complète) ou les retirer | les retirer ; secret de session régénéré à la restauration |
| D4 | Brave Search, devenu payant : le garder (sans cache) ou le retirer | le retirer ; le lien « Chercher via Google » reste |
| D5 | Tarif BnF et barème dans les Paramètres : retirer ou replier | retirer ; la source de chaque prix reste affichée sur le tome |
| D6 | Statistiques en 6 sections | non pour l'instant |
| D7 | Webhook Discord : Notifications ou rubrique des clés | Notifications (c'est là qu'il sert) |
| D8 | Système et Journal : visibles (repliés) ou seulement dans le ZIP | repliés dans Aide et diagnostic |
| D9 | Comparer les prix : CGU FNAC / AbeBooks / Vinted à lire, essai depuis le serveur | à faire par vous avant le lot 8 |
| D10 | User-Agent des relevés : celui du navigateur (décision du 26/12) ou celui de l'application ; délai 2 s ou 3 s | à trancher avant le lot 8 |
| D11 | Comparaison : meilleure offre par boutique (table `prices` étendue) ou toutes les offres | meilleure offre par boutique |
