# MangaTrack

- Répondre en français. Lire CLAUDE.md, docs/MISSION-AUTONOME.md, docs/PROGRESS.md et, pour la v4, docs/REFONTE-PLAN.md et docs/HANDOVER-CODEX.md. Conserver la configuration Claude Code.
- L’application utilise FastAPI, SQLite et des modules ES natifs, avec Python 3.13 en CI et dans Docker. Le point d’entrée serveur est app.main:app. L’interface active part de app/static/index.html et app/static/v4/main.js.
- Lancer les tests depuis ce dossier avec `python -m unittest discover -s tests -t .`. Les tests Playwright utilisent `E2E=1` et un Chromium installé. Consulter le handover pour les scénarios v4 et le statut des scénarios v3.
- Utiliser un DATA_DIR temporaire, des données fictives, un port local et des connecteurs désactivés. Pour un essai manuel, utiliser tools/devserver.py avec un profil fictif.
- Préserver la distinction entre possession, lecture, commande et précommande. Employer le registre backend comme source du montant payé. Tester la reprise des migrations sur SQLite avant toute livraison.
- Préserver le périmètre du projet, la CSP, les volumes Compose et le pipeline Semaphore. Consigner les tests et les limites de chaque lot dans docs/PROGRESS.md.
