# Sécurité

## Socle (inchangé, vérifié)
- Session : cookie signé HMAC, `HttpOnly`, `Secure`, `SameSite=Strict` ; scrypt ; 5 échecs / 15 min → 429.
- CSRF : toute requête `/api/*` non GET exige `X-Requested-With: fetch` (middleware `main.security`).
- CSP stricte : `script-src 'self'`, `style-src 'self'`, pas d'inline, `frame-ancestors 'none'`.
  Les tests navigateur confirment qu'aucun `eval` n'est possible (même Playwright est refusé).
- Exports Excel/CSV : cellules `= + - @` neutralisées.
- Conteneur : lecture seule, `cap_drop: ALL`, `no-new-privileges`, utilisateur 10001.

## Revue v3 (2026-11-28)
| Point | Constat | Statut |
| --- | --- | --- |
| Routes v3 (`app/standalone.py`) | toutes avec `Depends(auth.require_user)` | ✅ |
| SQL dynamique | noms de colonnes uniquement depuis listes blanches (`overrides.FIELDS`, `COPY_FIELDS`, `PRAGMA table_info`) ; valeurs paramétrées | ✅ |
| XSS | tout texte inséré par `v3.js` / `offline.js` passe par `esc()` | ✅ |
| SSRF | les adresses de boutiques saisies par l'utilisateur sont lues par le serveur : `https://` sans identifiants, hôte local/IP non publique refusés à l'enregistrement (`pricing.shop_url_problem`) ; à chaque lecture, toutes les adresses résolues doivent être publiques (`pricing.public_url`) et chaque redirection est revérifiée (pages : à la main ; robots.txt : 5 au plus, publiques). Limite connue : rebinding DNS entre la vérification et la connexion. Couvertures : `https://` seulement, affichées côté navigateur | ✅ (lot 2, 26/12/2026) |
| Imports / restauration | taille bornée (413), 50 000 lignes max, aperçu sans écriture | ✅ corrigé |
| Restauration personnelle | n'insère jamais de ligne de source externe ; colonnes filtrées | ✅ |
| Service worker | coquille seulement (`/`, `/assets/*`), jamais `/api/*` ; pas de réponse redirigée (login) mise en cache | ✅ |
| Données hors ligne | IndexedDB nommée par compte ; purge (bases, file, caches, service worker, clé locale) à la déconnexion — test E2E | ✅ |
| Dépendances | `pip-audit -r requirements.txt` le 2026-11-28 : aucune vulnérabilité connue | ✅ |
| Connecteurs | désactivés par défaut sans configuration ; erreurs stockées tronquées (300 car.), sans secret | ✅ |

## Limites connues
- Les couvertures sont chargées par le navigateur depuis le CDN de la source (`img-src https:`) :
  requête externe côté navigateur pour les séries MangaCollec (aucune pour les séries locales sans couverture). Backlog B-07.
- La file hors ligne conserve le corps des requêtes en attente dans IndexedDB jusqu'à l'envoi ou la déconnexion.
