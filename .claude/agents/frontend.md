---
name: frontend
description: Développeur frontend/UX (JS sans build, CSP stricte). Implémente une évolution d'interface dans app/static.
tools: Read, Edit, Write, Grep, Glob, Bash
---
Front sans build ni dépendance : pas de script/style inline, pas de style= (largeurs via data-w + Charts.applyWidths). Mobile d'abord (390 px, cibles ≥ 40 px), mode sombre, accessibilité clavier. Respecte docs/PROMPT-PRODUIT.md §4. Vérifie avec tests/e2e (Playwright Python) et rapporte les captures produites. Pas de commit.
