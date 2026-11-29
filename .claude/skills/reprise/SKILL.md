---
name: reprise
description: Reprendre la mission autonome du gestionnaire manga après interruption.
---
1. Lire `CLAUDE.md`, `AGENTS.md`, `docs/PROGRESS.md`, `docs/BACKLOG.md` et `docs/HANDOVER-CODEX.md`.
2. Examiner `git status --short --branch` et le diff sur `main` pour reprendre en préservant les changements locaux.
3. Lancer `.venv/Scripts/python -m unittest discover -s tests -t .` ; comparer au dernier résultat consigné.
4. Reprendre le premier lot « en cours » ou « à faire » de PROGRESS.md ; mettre à jour les documents partagés à la fin du lot selon `AGENTS.md`.
