---
name: reprise
description: Reprendre la mission autonome du gestionnaire manga après interruption.
---
1. Lire CLAUDE.md, docs/MISSION-AUTONOME.md, docs/PROGRESS.md, docs/BACKLOG.md.
2. `git status` et `git branch --show-current` (branche feature/standalone-v3).
3. Lancer `.venv/Scripts/python -m unittest discover -s tests -t .` ; comparer au dernier résultat consigné.
4. Reprendre le premier lot « en cours » ou « à faire » de PROGRESS.md ; mettre à jour PROGRESS à la fin de chaque lot (preuves, commandes, limites, prochaine action).
