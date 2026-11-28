---
name: tests-e2e
description: Lancer ou écrire les tests navigateur (Playwright Python) du gestionnaire manga, avec captures desktop 1280 px et mobile 390 px.
---
- Prérequis : `.venv/Scripts/python -m pip install -r requirements-dev.txt` puis `.venv/Scripts/python -m playwright install chromium`.
- Lancer : `.venv/Scripts/python -m unittest tests.e2e.test_e2e -v` (ignoré proprement si Playwright absent).
- Le test démarre uvicorn sur un port libre avec DATA_DIR temporaire, SCHEDULER_ENABLED=false, COOKIE_SECURE=false, et bloque toute requête navigateur hors 127.0.0.1 (route Playwright) : la preuve « aucun réseau externe ».
- Captures dans `tests/e2e/screenshots/` (données fictives uniquement, non suivies par Git).
- Vérifier : pas de débordement horizontal (`scrollWidth <= innerWidth`), aucune erreur console.
