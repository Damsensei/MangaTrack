---
name: revue-securite
description: Checklist de revue sécurité avant de clore un lot (gestionnaire manga).
---
Vérifier sur le diff : routes nouvelles protégées par `Auth` ; POST/PUT/DELETE sous /api (CSRF par X-Requested-With) ; entrées validées par Pydantic (longueurs, motifs) ; SQL paramétré (pas de f-string sur une valeur utilisateur) ; HTML côté JS via `esc()` ; aucune URL fournie par l'utilisateur appelée côté serveur sans liste blanche (SSRF) ; taille maximale des imports ; aucun secret journalisé. Consigner le résultat dans docs/SECURITY.md.
