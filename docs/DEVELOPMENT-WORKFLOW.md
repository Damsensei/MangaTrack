# Flux de développement

1. Reprise : skill `reprise` (`.claude/skills/reprise/SKILL.md`) — lire `CLAUDE.md`, `docs/MISSION-AUTONOME.md`, `docs/PROGRESS.md`.
2. Branche `main`. Obtenir l’accord de l’utilisateur pour un commit ou un push. Le déploiement Semaphore fait l’objet d’une décision distincte.
3. Environnement : `python -m venv .venv` puis `pip install -r requirements-dev.txt` et
   `python -m playwright install chromium` (Chromium headless dans le profil utilisateur, sans droits admin).
4. Modifier le schéma : skill `migration` (nouvelle `_vN`, jamais renuméroter, test sur base historique).
5. Nouveau connecteur : skill `connecteurs` ; aucun réseau dans les tests.
6. Interface : nouveaux écrans dans `app/static/v3.js` (chargé après `app.js`, étend les vues) ;
   hors ligne dans `offline.js` ; aucun script/style inline (CSP).
7. Vérifier : `python -m unittest discover -s tests -t .`, puis `E2E=1 python -m unittest tests.e2e.test_e2e`,
   `ruff check app tests`, `pip-audit -r requirements.txt`. Regarder les captures `tests/e2e/screenshots/`.
8. Clore un lot : skill `revue-securite`, mise à jour `PROGRESS.md`, `CHANGELOG.md`, docs concernées.

Sous-agents disponibles (`.claude/agents/`) : collectionneur, architecte, securite (lecture seule),
backend, frontend, connecteurs, qa. Ne pas faire modifier les mêmes fichiers en parallèle.

## Outils non disponibles sur le poste (2026-11-28)
Node/npm (donc MCP Playwright, Context7, Chrome DevTools), Docker, CLI `claude` dans le PATH.
Installer Node LTS (`winget install OpenJS.NodeJS.LTS`, peut demander une élévation) permettrait
`claude mcp add --scope project playwright -- npx -y @playwright/mcp@<version vérifiée>`.
