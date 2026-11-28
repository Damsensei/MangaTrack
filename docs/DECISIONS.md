# Décisions (réversibles sauf mention)

| Date | Décision | Raison | Alternative écartée |
| --- | --- | --- | --- |
| 2026-11-28 | Garder Python/FastAPI/SQLite, front sans build ; nouveaux écrans dans `static/v3.js`. | Mission ; CSP stricte ; pas de chaîne de build. | Framework front. |
| 2026-11-28 | Identifiants internes = identifiants existants (MangaCollec ou `local-…`) + table `external_ids`. | Aucune réécriture d'identifiant = compatibilité totale des données et sauvegardes. | Ré-identifier tout le catalogue (migration lourde, risquée). |
| 2026-11-28 | Corrections manuelles en surcouche (`overrides`), écriture directe pour les entités locales. | La synchro peut continuer à réécrire ses tables ; la correction est verrouillée et annulable. | Colonnes `locked_*` dans chaque table. |
| 2026-11-28 | Montants en euros décimaux arrondis au centime. | Données existantes en REAL ; mission autorise le décimal. | Centimes entiers (migration de toutes les colonnes). |
| 2026-11-28 | Connecteur actif si choix explicite, sinon seulement si configuré (pseudo, webhook, SMTP, clé). Installation existante : état antérieur conservé (migration v3). | Installation neuve sans réseau ; pas de régression pour l'utilisateur actuel. | Tout désactiver aussi sur l'existant (casserait la synchro nocturne). |
| 2026-11-28 | Garde « boutiques » au niveau des routes (`main.py`), pas dans `shops._fetch`. | `shops` reste pur et testable sans base. | — |
| 2026-11-28 | « Acheté » (ancien flux) = reçu : rend le tome possédé, idempotent. | Un seul geste pour le collectionneur, pas de double possession. | Statut séparé obligatoire. |
| 2026-11-28 | Premier exemplaire décrit par `volume_notes`, exemplaires supplémentaires dans `copies`. | Compatibilité « Mon exemplaire » v2. | Tout migrer dans `copies`. |
| 2026-11-28 | Tests navigateur en Playwright **Python** (venv). | Node absent du poste ; même langage que le projet. | MCP Playwright (nécessite Node). |
| 2026-11-28 | Renommage **affiché** en MangaTrack ; identifiants techniques conservés (`mangacollec-addon`). | Le volume Docker `mangacollec-addon_manga_data` dépend du nom de projet compose : le renommer créerait un volume vide au déploiement. | Renommage complet (nécessite une migration de volume, décision à prendre avec l'utilisateur). |
| 2026-11-28 | Pas d'usurpation d'en-têtes navigateur pour contourner les anti-robots ; à la place : liens d'achat directs par ISBN, saisie et apprentissage des prix. | Conditions d'utilisation des boutiques, contrainte de la mission ; inefficace face aux défis JavaScript constatés (202/403). | Option « UA navigateur » par boutique conservée telle quelle (opt-in, désactivée par défaut). |
| 2026-11-28 | MangaCollec visible seulement si son connecteur est actif ; outil de report inactif par défaut. | Demande utilisateur : MangaCollec = simple addon. | — |
| 2026-11-28 | Lecture tome par tome (`reads`) ; `reading.read_upto` tenu à jour pour compatibilité. | Statistiques datées sans casser l'existant. | Garder seulement « lu jusqu'au tome N » (pas de rythme possible). |
| 2026-11-28 | Mode magasin = onglet d'Achats, pas un 5ᵉ onglet. | Règle des 4 onglets. | — |
| 2026-11-28 | Python 3.14 en local, 3.13 en CI/Docker. | Seul interpréteur installé ; code compatible 3.13. | Installer 3.13 (non nécessaire pour avancer). |
