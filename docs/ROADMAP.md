# Feuille de route

| Phase | Contenu | Statut |
| --- | --- | --- |
| 0 | Bootstrap : outils, agents, skills, environnement de test isolé | ✅ 2026-11-28 |
| 1 | Audit v3 (`AUDIT-V3.md`) | ✅ |
| 2 — P0 Socle | migrations versionnées + sauvegarde/rollback, corrections verrouillées, correspondances externes, sauvegarde v2 avec catalogue local, création manuelle série/édition/tomes/coffret | ✅ |
| 3 — P0 Connecteurs | registre, capacités, activation individuelle, santé, aucun réseau par défaut, imports prévisualisés et sans écrasement | ✅ |
| 4 — P1 Collection & achats | exemplaires multiples, revente, coffrets, commande → réception idempotente → remboursement, prix cible, état « date inconnue » | ✅ |
| 5 — P1 Budget & plan | budget mensuel strict/report, annuel, exceptionnel, par série ; payé/engagé/estimé ; prévisionnel 12 mois ; plan à 4 stratégies justifié ; simulation de panier | ✅ |
| 6 — P1/P2 UX & mobile | interface v3, E2E 1280/390 px, PWA hors serveur + file + purge | ✅ (mode magasin dédié : B-01) |
| 7 | Sécurité, qualité, livraison : revue, pip-audit, docs | ✅ (image Docker : CI) |
| Suite | Backlog `BACKLOG.md` : mode magasin, plages de tomes, objectifs, alertes prix cible | ⬜ |

Déploiement réel : **non fait** (accord requis) — Semaphore « Docker | Installer un projet »
puis vérification `/health`, connexion, migration v4 automatique avec sauvegarde `pre-migration`.
