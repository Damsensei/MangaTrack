# Lot 4.2 — brief commun aux agents (30/11/2026)

Demande de l'utilisateur : « lance toutes les modifs » = tout ce qui restait ouvert dans `docs/BACKLOG.md`
et `docs/BESOINS-4.1.md` (D8). Quatre agents travaillent **en parallèle** sur le même arbre.

## Règles communes
- Lis `CLAUDE.md`, `docs/API-V4.md`, `docs/DATA-MODEL.md`, `docs/DECISIONS.md`, `app/static/v4/README.md`,
  `docs/DESIGN-SYSTEM.md`, et les skills `.claude/skills/{migration,connecteurs,tests-e2e,revue-securite}/SKILL.md`.
- Python 3.13 (CI) / venv local `.venv/Scripts/python`. Front ES modules sans build, CSP stricte (pas de style
  inline ni `style=`). Toute classe utilisée a une règle CSS (`tools/check_css_classes.py` = 0).
- **Migrations** : chaque agent a SON numéro (ci-dessous). Ajoute ta fonction `_vNN` et ton entrée dans
  `MIGRATIONS` de `app/migrations.py` par une modification ciblée, **en relisant le fichier juste avant** (un autre
  agent peut avoir ajouté la sienne). Les numéros peuvent être appliqués dans l'ordre même si un autre agent n'a
  pas fini : une migration ne dépend que de v12. Sauvegarde automatique, idempotence, test sur copie.
- **Fichiers partagés** (`app/main.py`, `app/api_v4.py`, `app/migrations.py`, `pages/parametres.js`,
  `pages/serie-tome.js`, `pages/serie.js`, `core/router.js`, `pages/accueil-widgets.js`, `docs/*.md`) :
  modifications **ciblées**, relire juste avant d'éditer, ne jamais réécrire un bloc d'un autre agent.
  Préfère tes **propres modules** (`app/<module>.py` + routeur `APIRouter` branché par une ligne dans `main.py` ;
  `pages/<module>.js` exportant une carte/section insérée par une ligne).
- Tests sans réseau réel. Serveur de dev : `PYTHONIOENCODING=utf-8 .venv/Scripts/python tools/devserver.py
  --profile complexe --port <ton port>` (admin / motdepasse-dev). E2E : classe autonome (ne pas hériter de
  `BrowserTests`), `page.wait_for_function("…")` interdit par la CSP. Playwright 390 et 1440 px, 0 erreur JS,
  0 débordement. Captures dans `tests/e2e/screenshots/apres/lot42-<agent>/`.
- Aucun secret dans Git, aucun commit ni push (le coordinateur commite), aucun accès production.
- À la fin : `.venv/Scripts/python -m unittest discover -s tests -t .` et ton E2E ; vrais résultats. Mets à jour
  `docs/API-V4.md`, `docs/DATA-MODEL.md`, `docs/BACKLOG.md` (barrer l'élément livré), `docs/utilisation.md` si
  l'usage change. Rapport concis.

## Répartition
| Agent | Éléments | Migration | Port |
|---|---|---|---|
| Lecture | B-17 date de lecture au choix lors d'un rattrapage ; B-03 objectifs (série / édition / univers / nombre de séries complétées / budget annuel) avec progression à l'accueil ; B-18 fiche Auteur `#/auteur/<id>` | v13 | 8911 |
| Prix & alertes | B-05 alertes « prix cible atteint » (interne + Discord existant, dédoublonnées) ; B-04 coffrets MangaCollec (contenu, prix) si la donnée synchronisée le permet ; B-11 Web Push ; valeur par série légère (`/api/valuation/series/{id}`) ; bouton « Actualiser » de la note de référence | v14 | 8912 |
| Exemplaires | B-06 exemplaires « à vendre » + export prêt à publier + prix conseillé ; B-09 photos d'exemplaire (stockage local borné, servi authentifié, incluses dans la sauvegarde) ; B-08 inventaire assurance PDF hors ligne ; B-07 cache local facultatif des couvertures | v15 | 8913 |
| Import & sauvegarde | D8 import de collection BDGest'Online et autres gestionnaires (CSV/Excel, aperçu, correspondance par ISBN puis titre+numéro) ; B-12 sauvegarde WebDAV/Nextcloud (secret hors Git) ; B-13 étagère virtuelle par emplacement ; B-15 modifications hors ligne supplémentaires ; B-16 recommandations locales sans AniList | v16 | 8914 |
