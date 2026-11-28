---
name: connecteurs
description: Ajouter ou modifier un connecteur de source externe (registre app/connectors.py) en respectant activation, capacités, santé et absence de réseau dans les tests.
---
1. Déclarer le connecteur dans `CONNECTORS` (id, nom, capacités, `default_enabled=False`, conditions d'usage).
2. Tout appel réseau passe par `connectors.guard(id)` qui lève `ConnectorDisabled` si inactif, puis `connectors.report(id, ok, error)` pour l'état de santé.
3. Aucune action réseau au démarrage ni dans les parcours locaux.
4. Tests : mocks/fixtures uniquement ; vérifier qu'un connecteur désactivé ne fait aucun appel.
5. Mettre à jour docs/CONNECTORS.md.
