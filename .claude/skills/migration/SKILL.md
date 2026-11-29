---
name: migration
description: Ajouter une migration de schéma SQLite versionnée et la tester sur copie (projet manga). À utiliser pour toute modification de app/db.py ou du modèle de données.
---
1. Ajouter une fonction `_vN(connection)` dans `app/migrations.py` et l'enregistrer dans `MIGRATIONS` (numéro suivant, jamais renuméroter).
2. La migration doit être idempotente (vérifier PRAGMA table_info avant ALTER) et ne jamais supprimer de données utilisateur.
3. `migrations.apply()` s'exécute dans une transaction ; une sauvegarde `pre-migration-vN-*.db` est écrite dans BACKUP_DIR (repli DATA_DIR/backups) si la base contient déjà des données.
4. Tester : `tests/test_migrations.py` — créer une base « v0 » (schéma historique), la remplir, migrer, comparer `migrations.inventory()` avant/après.
5. Documenter dans docs/DATA-MODEL.md et CHANGELOG.md.
