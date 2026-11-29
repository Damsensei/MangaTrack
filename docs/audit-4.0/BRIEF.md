# Brief commun — audit 4.0 (avant refonte)

Projet : `c:\Users\Dams\Github\DMS-PROD\DOCKER\projects\mangacollec-addon` (MangaTrack : FastAPI + SQLite,
front vanilla JS sans build, CSP stricte `script-src 'self'`, pas de style inline). Lis d'abord
`docs/MISSION-REFONTE.md` (la demande), puis survole `README.md` et `docs/BRAINSTORM-3.2.md`.

## Règles
- **Lecture seule sur le code** : ne modifie aucun fichier de `app/`, `tests/`, `tools/`, config.
  Tu écris uniquement ton rapport `docs/audit-4.0/<ton-role>.md` et tes captures dans
  `tests/e2e/screenshots/avant/<ton-role>/` (dossier ignoré par Git).
- Python du projet : `.venv/Scripts/python` (Windows, Git Bash). Playwright Python + Chromium sont installés.
- **Teste dans un navigateur**, pas seulement en lisant le code. Une API qui répond ≠ une fonction validée.
- Aucun accès réseau externe nécessaire ; ne touche jamais à la production (192.168.1.162).

## Lancer ton serveur isolé (données fictives)
```bash
cd c:/Users/Dams/Github/DMS-PROD/DOCKER/projects/mangacollec-addon
PYTHONIOENCODING=utf-8 .venv/Scripts/python tools/devserver.py --profile <vide|petit|moyen|grand|complexe> --port <TON_PORT>
```
(à lancer en arrière-plan ; attendre `curl -s localhost:<PORT>/health`). Connexion : `admin` / `motdepasse-dev`.
Profils : vide (0), petit (53 tomes), moyen (~800), complexe (~700 : collector, coffret, doublon,
commandes, précommandes, prêt, budget annuel), grand (~4 500 tomes, 260 séries).

## Playwright (exemple minimal)
```python
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); page = b.new_page(viewport={"width": 390, "height": 844})
    errors = []; page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("http://127.0.0.1:PORT/login"); page.fill("input[name=password]", "motdepasse-dev"); page.click("button[type=submit]")
    page.wait_for_selector("#view .tiles"); page.goto("http://127.0.0.1:PORT/#collection"); page.wait_for_timeout(800)
    page.screenshot(path="tests/e2e/screenshots/avant/ROLE/collection-390.png", full_page=True)
```
Vues (hash) : accueil, collection, lecture, stats, manquants, sorties, todo (liste & budget), boutiques (prix),
magasin, suggestions (découvrir), reglages. Fiches : `openSeries(id)`, `openEdition(id)`, `openVolume(id)` (modales).
Note : `page.wait_for_function("chaîne")` est bloqué par la CSP — utilise `wait_for_selector`.

## Format du rapport (≤ 1 200 mots, français)
1. Ce que tu as réellement testé (profils, largeurs, parcours).
2. Problèmes : tableau `Prio (P0/P1/P2) | Écran | Problème | Preuve (capture ou fichier:ligne) | Proposition`.
3. Ce qu'il faut **supprimer, fusionner ou déplacer** (ne te contente pas d'ajouter).
4. Tes 5 recommandations majeures pour la refonte, argumentées.
Sois exigeant : cherche les défauts, ne confirme pas l'existant par politesse.
