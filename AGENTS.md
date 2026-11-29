# MangaTrack

- Répondre en français. Lire CLAUDE.md, docs/MISSION-AUTONOME.md, docs/PROGRESS.md et les demandes récentes dans docs/BACKLOG.md et docs/HANDOVER-CODEX.md. Pour la v4, lire aussi docs/REFONTE-PLAN.md. Conserver la configuration Claude Code.
- L’application utilise FastAPI, SQLite et des modules ES natifs, avec Python 3.13 en CI et dans Docker. Le point d’entrée serveur est app.main:app. L’interface active part de app/static/index.html et app/static/v4/main.js.
- Lancer les tests depuis ce dossier avec `python -m unittest discover -s tests -t .`. Les tests Playwright utilisent `E2E=1` et un Chromium installé. Consulter le handover pour les scénarios v4 et le statut des scénarios v3.
- Utiliser un DATA_DIR temporaire, des données fictives, un port local et des connecteurs désactivés. Pour un essai manuel, utiliser tools/devserver.py avec un profil fictif.
- Préserver la distinction entre possession, lecture, commande et précommande. Employer le registre backend comme source du montant payé. Tester la reprise des migrations sur SQLite avant toute livraison.
- Préserver le périmètre du projet, la CSP, les volumes Compose et le pipeline Semaphore. Consigner les tests et les limites de chaque lot dans docs/PROGRESS.md.

- Travailler sur `main`, branche unique du projet. Examiner `git status --short --branch` et le diff avant de reprendre pour conserver les changements locaux de l’autre agent. Tout commit ou push suit l’accord de l’utilisateur. Le lancement de Semaphore est une opération distincte.
- Pour transmettre à Claude ou Codex, mettre à jour le backlog avec les demandes et critères, le handover avec les fichiers, contrats et limites, puis PROGRESS avec la validation réellement exécutée et la prochaine action.
