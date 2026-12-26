"""MangaTrack : API et interface web."""
import hashlib
import hmac
import ipaddress
import json
import logging
import re
import secrets
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from typing import Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, Field, field_validator

from fastapi.exceptions import RequestValidationError

from . import (api_sources, api_v4, auth, catalog, config, connectors, db, exports, features, ics_feed, ledger, notify, reading, reports,
               runtime, scheduler, shops, standalone, sync, timeutil)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
STATIC = Path(__file__).parent / "static"
PUBLIC_ASSETS = {"style.css", "login.js", "setup.js", "theme.js", "icon.svg", "manifest.webmanifest",
                 "icon-192.png", "icon-512.png", "icon-maskable-512.png"}
PRIVATE_ASSETS = {"app.js", "charts.js", "features.js", "library.js", "v3.js", "offline.js", "reading.js", "store.js", "series.js", "settings.js", "discover.js", "stats.js"}
# Front 4.0 (modules ES natifs, sans build) : liste blanche par motif, jamais de chemin libre.
# Feuilles de style publiques (utilisables avant connexion) ; scripts réservés à une session.
V4_STATIC = STATIC / "v4"
V4_PUBLIC = re.compile(r"css/(pages/)?[a-z0-9-]{1,40}\.css")
V4_PRIVATE = re.compile(r"(main|charts|(core|pages)/[a-z0-9-]{1,40})\.js")
TODO_STATUSES = ("a_acheter", "commande", "precommande", "achete", "abandonne")
TODO_BULK_MAX = 5000  # sélection « tout » d'une grande collection (audit 4.0 : 521 tomes refusés à 500)


def _asset_version():
    """Empreinte des fichiers statiques : ajoutée aux adresses (?v=…) pour qu'un navigateur
    ne réutilise jamais une ancienne feuille de style ou un ancien script après déploiement."""
    digest = hashlib.sha256()
    for path in sorted(STATIC.iterdir()):
        if path.is_file():
            digest.update(path.name.encode() + path.read_bytes())
    if V4_STATIC.is_dir():  # modules importés par main.js : une modification change aussi la version
        for path in sorted(V4_STATIC.rglob("*")):
            if path.is_file():
                digest.update(path.relative_to(V4_STATIC).as_posix().encode() + path.read_bytes())
    return digest.hexdigest()[:10]


ASSET_VERSION = _asset_version()
APP_VERSION = config.APP_VERSION  # affichée (connexion, Réglages) : permet de vérifier ce qui tourne réellement
_ASSET_URL = re.compile(r"(/assets/[\w./-]+)(?=[\"'])")


def page(name):
    """Page HTML avec adresses d'assets versionnées ; jamais mise en cache sans revalidation."""
    html = _ASSET_URL.sub(lambda m: f"{m.group(1)}?v={ASSET_VERSION}", (STATIC / name).read_text(encoding="utf-8"))
    html = html.replace("__APP_VERSION__", f"{APP_VERSION} · {ASSET_VERSION}")
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@asynccontextmanager
async def lifespan(_app):
    # Sans aucun secret, l'application démarre en mode « première installation ».
    if not config.ADMIN_HASH and config.ADMIN_PASSWORD:
        config.ADMIN_HASH = auth.hash_password(config.ADMIN_PASSWORD)
    with db.session():
        pass
    auth.ensure_session_secret()
    scheduler.start()
    yield
    scheduler.stop()


app = FastAPI(title="MangaTrack", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.include_router(features.router)  # fonctions collectionneur v2 (app/features.py)
app.include_router(standalone.router)  # v3 : corrections, connecteurs, exemplaires, commandes, budget
app.include_router(api_v4.router)  # 4.0 : registre, achat direct, fiche série, listes, préférences
app.include_router(api_sources.router)  # 4.1 : notes, casting, liens, capture
app.include_router(reports.router)  # rapports de bug et idées (Paramètres › Signaler un problème)


@app.exception_handler(RequestValidationError)
async def readable_validation(_request: Request, error: RequestValidationError):
    """Erreurs de saisie lisibles (jamais le message brut de Pydantic à l'écran) ; le détail
    structuré reste disponible dans `errors` pour les scripts."""
    return JSONResponse({"detail": api_v4.readable_errors(error.errors()), "errors": api_v4.jsonable_errors(error.errors())},
                        status_code=422)


@app.middleware("http")
async def security(request: Request, call_next):
    # Les cookies sont SameSite=Strict ; l'en-tête exigé bloque en plus les formulaires cross-site.
    if (request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD")
            and request.headers.get("x-requested-with") != "fetch"):
        return JSONResponse({"detail": "En-tête X-Requested-With manquant."}, status_code=403)
    # Relevés de prix lancés par l'utilisateur : MangaTrack agit comme son navigateur (User-Agent et
    # langue seulement, jamais les cookies) — voir app/shops.py.
    token = shops.VISITOR.set(shops.visitor_headers(request.headers.get("user-agent"), request.headers.get("accept-language"))
                              if request.url.path.startswith("/api/") else None)
    try:
        response = await call_next(request)
    finally:
        shops.VISITOR.reset(token)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' https: data:; style-src 'self'; script-src 'self'; "
        "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api/") and "cache-control" not in response.headers:
        response.headers["Cache-Control"] = "no-store"  # sauf réponse revalidable explicite (ETag de /api/data)
    return response


def client_ip(request: Request):
    return request.client.host if request.client else "?"


def current_user(request: Request):
    user = auth.read(request.cookies.get(auth.COOKIE))
    if not user:
        raise HTTPException(status_code=401, detail="Connexion requise.")
    return user


Auth = Depends(current_user)


# ---- pages ------------------------------------------------------------------
@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/login")
def login_page():
    if auth.setup_needed():
        return RedirectResponse("/setup", status_code=303)
    return page("login.html")


# ---- première installation ----------------------------------------------------------
def local_client(request: Request):
    """L'assistant n'est ouvert qu'au réseau local, et seulement tant qu'aucun compte n'existe."""
    try:
        address = ipaddress.ip_address(client_ip(request))
    except ValueError:
        return False
    return address.is_private or address.is_loopback


@app.get("/setup")
def setup_page():
    if not auth.setup_needed():
        return RedirectResponse("/login", status_code=303)
    return page("setup.html")


@app.get("/api/setup")
def setup_state():
    return {"needed": auth.setup_needed(), "mangacollec_user": runtime.mangacollec_user(),
            "user_locked": bool(config.MANGACOLLEC_USER), "discord_locked": bool(config.DISCORD_WEBHOOK_URL)}


class SetupInput(BaseModel):
    username: str = Field(min_length=1, max_length=60, pattern=r"^[\w.@-]+$")
    password: str = Field(min_length=10, max_length=200)
    mangacollec_user: str = Field(default="", max_length=60, pattern=r"^[\w.-]*$")
    discord_webhook: str = Field(default="", max_length=300, pattern=r"^(https://(discord|discordapp)\.com/api/webhooks/\S+)?$")


@app.post("/api/setup", status_code=201)
def setup(values: SetupInput, request: Request):
    if not auth.setup_needed():
        raise HTTPException(status_code=409, detail="Installation déjà effectuée.")
    if not local_client(request):
        raise HTTPException(status_code=403, detail="Première installation possible uniquement depuis le réseau local.")
    if not (values.mangacollec_user or config.MANGACOLLEC_USER):
        raise HTTPException(status_code=422, detail="Pseudo MangaCollec requis.")
    if not auth.create_account(values.username, values.password):
        raise HTTPException(status_code=409, detail="Installation déjà effectuée.")
    with db.session() as connection:
        if values.mangacollec_user:
            db.set_meta(connection, "mangacollec_user", values.mangacollec_user)
        if values.discord_webhook:
            db.set_meta(connection, "discord_webhook", values.discord_webhook)
    sync.run_async("complet", notifier=notify.notify_new_volumes)
    response = JSONResponse({"status": "ok"}, status_code=201)
    response.set_cookie(auth.COOKIE, auth.issue(values.username), max_age=config.SESSION_HOURS * 3600,
                        httponly=True, secure=config.COOKIE_SECURE, samesite="strict")
    return response


class LoginInput(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=200)


@app.post("/api/login")
def login(values: LoginInput, request: Request):
    ip = client_ip(request)
    if auth.throttled(ip):
        raise HTTPException(status_code=429, detail="Trop d'essais : réessayer dans 15 minutes.")
    if not auth.verify_password(values.username, values.password):
        auth.record_failure(ip)
        raise HTTPException(status_code=401, detail="Identifiants incorrects.")
    auth.clear_failures(ip)
    response = JSONResponse({"status": "ok"})
    response.set_cookie(auth.COOKIE, auth.issue(values.username), max_age=config.SESSION_HOURS * 3600,
                        httponly=True, secure=config.COOKIE_SECURE, samesite="strict")
    return response


@app.post("/api/logout")
def logout(request: Request):
    """Déconnexion révocante : la version de session est incrémentée, donc tout cookie émis
    auparavant (cet appareil et les autres) est refusé (401). Sans session valide, le cookie
    est seulement effacé (personne ne peut déconnecter le compte sans y être connecté)."""
    if auth.read(request.cookies.get(auth.COOKIE)):
        auth.revoke_sessions()
    response = JSONResponse({"status": "ok"})
    response.delete_cookie(auth.COOKIE)
    return response


@app.get("/")
def index(request: Request):
    if auth.setup_needed():
        return RedirectResponse("/setup", status_code=303)
    if not auth.read(request.cookies.get(auth.COOKIE)):
        return RedirectResponse("/login", status_code=303)
    return page("index.html")


@app.get("/sw.js")
def service_worker():
    """Service worker à la racine (portée « / ») ; ne contient aucune donnée.

    On y injecte la version des fichiers (nom du cache) et la liste à pré-cacher : la page,
    ses ressources, et tous les modules et feuilles v4 servis par /assets/v4 (mêmes motifs) ;
    sans cela, une page jamais ouverte en ligne échouait hors ligne (validation 4.0)."""
    urls = ["/"] + [m.group(1) for m in _ASSET_URL.finditer((STATIC / "index.html").read_text(encoding="utf-8"))]
    for path in sorted(V4_STATIC.rglob("*")) if V4_STATIC.is_dir() else []:
        relative = path.relative_to(V4_STATIC).as_posix()
        if path.is_file() and (V4_PUBLIC.fullmatch(relative) or V4_PRIVATE.fullmatch(relative)):
            urls.append(f"/assets/v4/{relative}")
    body = ((STATIC / "sw.js").read_text(encoding="utf-8").replace("__ASSET_VERSION__", ASSET_VERSION)
            .replace("/*__PRECACHE__*/[]", json.dumps(list(dict.fromkeys(urls)))))
    return Response(body, media_type="text/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/assets/{filename}")
def asset(filename: str, request: Request):
    if filename not in PUBLIC_ASSETS | PRIVATE_ASSETS:
        raise HTTPException(status_code=404)
    if filename in PRIVATE_ASSETS:
        current_user(request)
    # « no-cache » = revalidation à chaque chargement (ETag / Last-Modified) : une nouvelle
    # version (couleurs, scripts) s'affiche dès le déploiement, sans vider le cache.
    return FileResponse(STATIC / filename, headers={"Cache-Control": "no-cache"})


@app.get("/assets/v4/{path:path}")
def asset_v4(path: str, request: Request):
    """Front 4.0. Le motif exclut « .. », les barres obliques inverses et tout fichier hors liste."""
    public = V4_PUBLIC.fullmatch(path)
    if not public and not V4_PRIVATE.fullmatch(path):
        raise HTTPException(status_code=404)
    if not public:
        current_user(request)
    target = V4_STATIC / path
    if not target.is_file():
        raise HTTPException(status_code=404)
    # Type MIME imposé : un module ES servi en text/plain est refusé par le navigateur.
    media_type = "text/css" if public else "text/javascript"
    return FileResponse(target, media_type=media_type, headers={"Cache-Control": "no-cache"})


# ---- données ------------------------------------------------------------------
@app.get("/api/data", dependencies=[Auth])
def data(request: Request):
    """Store principal. ETag faible = version des données (compteur d'écritures de la
    connexion + jour, car les états « paru / à paraître » dépendent de la date) : une
    revalidation sans changement répond 304 sans recalculer ni renvoyer le corps."""
    with db.session() as connection:
        tag = f'W/"{db.data_version(connection)}-{timeutil.today()}"'
        headers = {"ETag": tag, "Cache-Control": "private, no-cache"}
        if tag in [t.strip() for t in request.headers.get("if-none-match", "").split(",")]:
            return Response(status_code=304, headers=headers)
        body = catalog.payload(connection)
    return JSONResponse(body, headers=headers)


@app.get("/api/status", dependencies=[Auth])
def status():
    with db.session() as connection:
        log = [dict(r) for r in connection.execute("SELECT * FROM sync_log ORDER BY id DESC LIMIT 10")]
    found = auth.credentials()
    return {"sync": sync.state, "log": log, "user": runtime.mangacollec_user(),
            "discord": notify.enabled(), "mail": exports.mail_enabled(), "mail_default_to": config.MAIL_DEFAULT_TO,
            "account": {"username": found[0] if found else None, "source": found[2] if found else None,
                        "user_locked": bool(config.MANGACOLLEC_USER), "discord_locked": bool(config.DISCORD_WEBHOOK_URL),
                        "brave": bool(runtime.brave_key()), "brave_locked": bool(config.BRAVE_API_KEY)}}


class PasswordInput(BaseModel):
    current: str = Field(max_length=200)
    new: str = Field(min_length=10, max_length=200)


@app.post("/api/account/password", dependencies=[Auth])
def account_password(values: PasswordInput):
    found = auth.credentials()
    if found[2] != "assistant":
        raise HTTPException(status_code=400, detail="Mot de passe géré par un secret de déploiement (MANGATRACK_ADMIN_PASSWORD).")
    if not auth.verify_password(found[0], values.current):
        raise HTTPException(status_code=403, detail="Mot de passe actuel incorrect.")
    auth.change_password(values.new)  # révoque toutes les sessions existantes
    # Cet appareil reste connecté avec un cookie de la nouvelle version ; les autres sont déconnectés.
    response = JSONResponse({"status": "ok"})
    response.set_cookie(auth.COOKIE, auth.issue(found[0]), max_age=config.SESSION_HOURS * 3600,
                        httponly=True, secure=config.COOKIE_SECURE, samesite="strict")
    return response


class IntegrationsInput(BaseModel):
    brave_api_key: Optional[str] = Field(default=None, max_length=200, pattern=r"^[\w-]*$")
    mangacollec_user: Optional[str] = Field(default=None, min_length=1, max_length=60, pattern=r"^[\w.-]+$")
    discord_webhook: Optional[str] = Field(default=None, max_length=300,
                                           pattern=r"^(https://(discord|discordapp)\.com/api/webhooks/\S+)?$")


@app.put("/api/account/integrations", dependencies=[Auth])
def account_integrations(values: IntegrationsInput):
    with db.session() as connection:
        if values.mangacollec_user is not None and not config.MANGACOLLEC_USER:
            db.set_meta(connection, "mangacollec_user", values.mangacollec_user)
        if values.discord_webhook is not None and not config.DISCORD_WEBHOOK_URL:
            db.set_meta(connection, "discord_webhook", values.discord_webhook)
        if values.brave_api_key is not None and not config.BRAVE_API_KEY:
            db.set_meta(connection, "brave_api_key", values.brave_api_key)
    return {"status": "ok"}


class SyncInput(BaseModel):
    mode: Literal["rapide", "complet", "force"] = "complet"


@app.post("/api/sync", dependencies=[Auth])
def start_sync(values: SyncInput):
    if not sync.run_async(values.mode, notifier=notify.notify_new_volumes):
        raise HTTPException(status_code=409, detail="Une synchronisation est déjà en cours.")
    return {"status": "started"}


# ---- prix et boutiques ----------------------------------------------------------
def _volume_view(connection, volume_id):
    data = catalog.Catalog(connection)
    volume = data.volumes.get(volume_id)
    if not volume:
        raise HTTPException(status_code=404, detail="Tome inconnu.")
    return data.volume_view(volume, data.edition_view(volume["edition_id"])), data.settings["shops"]


def _prices(connection, volume_id):
    return [dict(r) for r in connection.execute("SELECT * FROM prices WHERE volume_id=? ORDER BY price", (volume_id,))]


@app.get("/api/volumes/{volume_id}/shops", dependencies=[Auth])
def volume_shops(volume_id: str):
    with db.session() as connection:
        volume, shop_list = _volume_view(connection, volume_id)
        return {"volume": volume, "links": shops.links(volume, shop_list), "prices": _prices(connection, volume_id)}


class PriceCheckInput(BaseModel):
    volume_ids: list[str] = Field(min_length=1, max_length=15)


@app.post("/api/prices/check", dependencies=[Auth])
def check_prices(values: PriceCheckInput):
    """Relevé à la demande, limité à 15 tomes par appel pour rester poli avec les boutiques."""
    if not connectors.is_enabled("shops"):
        raise HTTPException(status_code=409, detail="Connecteur « Boutiques » désactivé (Réglages → Sources et connecteurs).")
    results = {}
    for volume_id in dict.fromkeys(values.volume_ids):
        with db.session() as connection:
            volume, shop_list = _volume_view(connection, volume_id)
        found = [shops.check(link) for link in shops.links(volume, shop_list) if link["auto"]]
        with db.session() as connection:
            for item in found:
                connection.execute(
                    "INSERT OR REPLACE INTO prices(volume_id, shop, condition, price, in_stock, url, status, fetched_at, source) "
                    "VALUES(?,?,?,?,?,?,?,?,'releve')",
                    (volume_id, item["shop"], item["condition"], item["price"], item["in_stock"],
                     item["url"], item["status"], item["fetched_at"]))
                record_price(connection, volume_id, item["shop"], item["condition"], item["price"],
                             item["in_stock"], item["fetched_at"])
            results[volume_id] = _prices(connection, volume_id)
    return results


def record_price(connection, volume_id, shop, condition, price, in_stock, fetched_at):
    """Historique des prix relevés (évolution, meilleur prix vu) ; ignore les relevés sans prix."""
    if price:
        connection.execute("INSERT INTO price_history VALUES(?,?,?,?,?,?)",
                           (volume_id, shop, condition, price, in_stock, fetched_at))


class ShopSearchInput(BaseModel):
    query: str = Field(default="", max_length=200)
    isbn: Optional[str] = Field(default=None, pattern=r"^[0-9Xx-]{10,17}$")
    volume_id: Optional[str] = Field(default=None, max_length=64)
    refresh: bool = False


SHOP_CACHE_HOURS = 6


@app.post("/api/search", dependencies=[Auth])
def shop_search(values: ShopSearchInput):
    """Recherche multi-boutiques avec aperçu ; résultats mis en cache 6 h par URL."""
    query, isbn = values.query.strip(), (values.isbn or "").replace("-", "") or None
    number = None
    with db.session() as connection:
        shop_list = db.get_setting(connection, "shops")
        if values.volume_id:
            volume, _ = _volume_view(connection, values.volume_id)
            query = query or shops.query_for(volume)
            isbn = isbn or volume.get("isbn")
            number = volume.get("number")
    if number is None:
        found = re.search(r"\b(?:tome|t|vol(?:ume)?)\.?\s*0*(\d+)\b", query, re.I)
        number = int(found.group(1)) if found else None
    if not query and not isbn:
        raise HTTPException(status_code=422, detail="Saisir un titre, un tome ou un ISBN.")
    link_list = shops.links({"isbn": isbn, "query": query or isbn}, shop_list)
    if not connectors.is_enabled("shops"):
        link_list = [{**link, "preview": "", "auto": False} for link in link_list]  # liens seuls, aucun appel
    limit = (timeutil.now() - timedelta(hours=SHOP_CACHE_HOURS)).isoformat()
    cached, todo = {}, []
    with db.session() as connection:
        for link in link_list:
            row = connection.execute("SELECT payload, fetched_at FROM shop_cache WHERE url=?", (link["url"],)).fetchone()
            if row and row["fetched_at"] >= limit and not values.refresh:
                cached[link["url"]] = {**json.loads(row["payload"]), "cached": True}
            elif link["preview"]:
                todo.append(link)
    fresh = {link["url"]: item for link, item in zip(todo, shops.preview_all(todo))}
    results = []
    with db.session() as connection:
        for link in link_list:
            item = cached.get(link["url"]) or fresh.get(link["url"]) or shops.preview(link)
            results.append(item)
            if link["url"] in fresh:
                connection.execute("INSERT OR REPLACE INTO shop_cache VALUES(?,?,?)",
                                   (link["url"], json.dumps(item, ensure_ascii=False), item["fetched_at"]))
            # Fiche produit trouvée par ISBN pour un tome connu : le prix neuf devient un relevé.
            if (values.volume_id and isbn and link["preview"] == "jsonld" and item["status"] == "ok"
                    and len(item["results"]) == 1 and item["results"][0]["price"]):
                found = item["results"][0]
                connection.execute("INSERT OR REPLACE INTO prices(volume_id, shop, condition, price, in_stock, url, "
                                   "status, fetched_at, source) VALUES(?,?,?,?,?,?,?,?,'releve')",
                                   (values.volume_id, link["id"], link["condition"], found["price"],
                                    found["in_stock"], found["url"], "ok", item["fetched_at"]))
                if link["url"] in fresh:  # un résultat en cache n'est pas un nouveau relevé
                    record_price(connection, values.volume_id, link["id"], link["condition"], found["price"],
                                 found["in_stock"], item["fetched_at"])
        connection.execute("DELETE FROM shop_cache WHERE fetched_at < ?", (limit,))
    # Filtre regex sur les aperçus directs : une fiche trouvée par ISBN est exacte ; une
    # annonce d'occasion doit citer le bon tome. Les autres restent visibles, marquées.
    previews = {link["id"]: link["preview"] for link in link_list}
    for item in results:
        by_isbn = bool(isbn) and item["condition"] == "neuf" and previews.get(item["shop"]) == "jsonld"
        for found in item["results"]:
            found["match"] = by_isbn or number is None or shops.relevant(found, number=number)
    engine = _engine_fallback(results, shop_list, isbn, query, number, limit, values.refresh)
    return {"query": query, "isbn": isbn, "number": number, "results": results, "engine": engine}


def _engine_fallback(results, shop_list, isbn, query, number, limit, refresh):
    """Sites bloqués ou sans aperçu : « termes (site:a OR site:b) » via l'API Brave.

    Neuf : par ISBN (filtre regex sur l'ISBN). Occasion : les annonces citent rarement
    l'ISBN, donc « série tome N » (filtre regex sur le numéro de tome). Deux requêtes au plus.
    """
    by_id = {s["id"]: s for s in shop_list}
    groups = {}
    for item in results:
        domain = shops.shop_domain(by_id.get(item["shop"], {"url": item["url"]}))
        used_isbn = isbn if item["condition"] == "neuf" else None
        terms = shops.search_terms(used_isbn, query)
        item["google_url"] = shops.google_url(terms, domain)
        if item["status"] in ("lien", "bloque", "injoignable"):
            groups.setdefault((terms, used_isbn), []).append(
                {"shop": item["shop"], "domain": domain, "condition": item["condition"]})
    if not groups:
        return {"status": "inutile"}
    key = runtime.brave_key()
    if not key:
        return {"status": "desactive"}
    queries, matches, all_cached = [], 0, True
    for (terms, used_isbn), entries in groups.items():
        q = shops.engine_query(terms, [e["domain"] for e in entries])
        queries.append(q)
        cache_key = "brave:" + q
        with db.session() as connection:
            row = connection.execute("SELECT payload, fetched_at FROM shop_cache WHERE url=?", (cache_key,)).fetchone()
        if row and row["fetched_at"] >= limit and not refresh:
            found = json.loads(row["payload"])
        else:
            all_cached = False
            if not connectors.is_enabled("brave"):
                return {"status": "desactive", "detail": "Connecteur Brave Search désactivé.", "query": " | ".join(queries)}
            try:
                found = shops.brave_search(q, key)
            except RuntimeError as error:
                return {"status": "erreur", "detail": str(error), "query": " | ".join(queries)}
            with db.session() as connection:
                connection.execute("INSERT OR REPLACE INTO shop_cache VALUES(?,?,?)",
                                   (cache_key, json.dumps(found, ensure_ascii=False), timeutil.now_iso()))
        per_shop = shops.engine_results(found, entries, used_isbn, None if used_isbn else number)
        for item in results:
            if per_shop.get(item["shop"]):
                item.update(results=per_shop[item["shop"]], status="moteur")
        matches += sum(len(v) for v in per_shop.values())
    return {"status": "ok", "query": " | ".join(queries), "cached": all_cached, "matches": matches}


class ReadingInput(BaseModel):
    read_upto: Optional[int] = Field(default=None, ge=0, le=10000)


@app.put("/api/editions/{edition_id}/reading", dependencies=[Auth])
def edition_reading(edition_id: str, values: ReadingInput):
    """« Lu jusqu'au tome N » (0 = rien lu) ; null = lecture non suivie pour cette édition."""
    # Tome par tome (dates de lecture) : app/reading.py tient aussi « reading » à jour.
    return reading.set_upto(edition_id, values.read_upto)


# ---- calendrier des sorties (abonnement .ics) ------------------------------------------
# Les applications d'agenda ne savent pas se connecter : l'accès se fait par une adresse
# secrète (jeton aléatoire), révocable en la régénérant.
@app.get("/calendar/{token}.ics")
def calendar_feed(token: str):
    with db.session() as connection:
        expected = db.get_meta(connection, "calendar_token")
    if not expected or not hmac.compare_digest(token.encode(), expected.encode()):
        raise HTTPException(status_code=404)
    with db.session() as connection:
        data = catalog.Catalog(connection)
        _, volumes = data.collection()
        events = [v for v in volumes if v["state"] == "a_paraitre" and data.follows.get(v["edition_id"])]
    return Response(ics_feed.ics(events), media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": 'inline; filename="sorties-mangas.ics"'})


@app.get("/api/calendar", dependencies=[Auth])
def calendar_info():
    with db.session() as connection:
        return {"token": db.get_meta(connection, "calendar_token")}


@app.post("/api/calendar", dependencies=[Auth])
def calendar_token(values: dict):
    """Crée ou régénère l'adresse ({"action": "disable"} la supprime)."""
    with db.session() as connection:
        if values.get("action") == "disable":
            connection.execute("DELETE FROM meta WHERE key='calendar_token'")
            return {"token": None}
        token = secrets.token_urlsafe(24)
        db.set_meta(connection, "calendar_token", token)
    return {"token": token}


class EditionPriceInput(BaseModel):
    unit_price: Optional[float] = Field(default=None, ge=0, le=1000)


@app.put("/api/editions/{edition_id}/price", dependencies=[Auth])
def edition_price(edition_id: str, values: EditionPriceInput):
    with db.session() as connection:
        if values.unit_price is None:
            connection.execute("DELETE FROM edition_prices WHERE edition_id=?", (edition_id,))
        else:
            connection.execute("INSERT OR REPLACE INTO edition_prices VALUES(?,?)", (edition_id, values.unit_price))
    return {"status": "ok"}


# ---- à faire --------------------------------------------------------------------
class TodoInput(BaseModel):
    kind: Literal["volume", "suggestion", "libre"] = "libre"
    ref_id: Optional[str] = Field(default=None, max_length=64)
    label: str = Field(min_length=1, max_length=300)
    # Un article naît « à acheter » ; les autres statuts passent par /order, /receive, /cancel
    # ou POST /api/volumes/{id}/buy (registre des dépenses tenu à jour).
    status: Literal["a_acheter"] = "a_acheter"
    priority: int = Field(default=2, ge=1, le=3)
    price: Optional[float] = Field(default=None, ge=0, le=10000)
    shop: Optional[str] = Field(default=None, max_length=100)
    note: Optional[str] = Field(default=None, max_length=2000)


class TodoPatch(BaseModel):
    label: Optional[str] = Field(default=None, min_length=1, max_length=300)
    status: Optional[str] = Field(default=None, max_length=40)  # refusé (422) : voir update_todo
    priority: Optional[int] = Field(default=None, ge=1, le=3)
    price: Optional[float] = Field(default=None, ge=0, le=10000)
    shop: Optional[str] = Field(default=None, max_length=100)
    note: Optional[str] = Field(default=None, max_length=2000)
    purchased_at: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    gift: Optional[bool] = None  # visible dans la liste cadeaux partagée


class TodoBulk(BaseModel):
    items: list[TodoInput] = Field(min_length=1, max_length=TODO_BULK_MAX)


def _insert_todo(connection, item):
    now = timeutil.now_iso()
    cursor = connection.execute(
        """INSERT OR IGNORE INTO todos(kind, ref_id, label, status, priority, price, shop, note, created_at, updated_at)
           VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (item.kind, item.ref_id if item.kind != "libre" else None, item.label, item.status, item.priority,
         item.price, item.shop, item.note, now, now))
    return cursor.rowcount


@app.get("/api/todos", dependencies=[Auth])
def list_todos():
    with db.session() as connection:
        return [dict(r) for r in connection.execute("SELECT * FROM todos ORDER BY status='achete', priority, created_at")]


@app.post("/api/todos", dependencies=[Auth], status_code=201)
def add_todo(item: TodoInput):
    with db.session() as connection:
        return {"added": _insert_todo(connection, item)}


@app.post("/api/todos/bulk", dependencies=[Auth], status_code=201)
def add_todos(values: TodoBulk):
    with db.session() as connection:
        return {"added": sum(_insert_todo(connection, item) for item in values.items)}


@app.patch("/api/todos/{todo_id}", dependencies=[Auth])
def update_todo(todo_id: int, values: TodoPatch):
    """Champs descriptifs seulement. Le statut suit la machine à états (commande, précommande,
    réception, annulation, remboursement) via les routes dédiées : un seul chemin par transition."""
    changes = values.model_dump(exclude_unset=True)
    if "status" in changes:
        raise HTTPException(status_code=422, detail=(
            "Le statut ne se modifie plus ici : utiliser POST /api/todos/{id}/order (commande ou précommande), "
            "/receive (réception), /cancel (annulation) ou /refund (remboursement)."))
    if not changes:
        return {"status": "inchangé"}
    with db.session() as connection:
        columns = ", ".join(f"{key}=?" for key in changes)
        cursor = connection.execute(f"UPDATE todos SET {columns}, updated_at=? WHERE id=?",  # noqa: S608 - champs du modèle
                                    [*changes.values(), timeutil.now_iso(), todo_id])
        if not cursor.rowcount:
            raise HTTPException(status_code=404)
        # Prix, boutique ou date de débit d'un article reçu : le registre suit.
        ledger.sync_todo(connection, todo_id)
    return {"status": "ok"}


@app.delete("/api/todos/{todo_id}", dependencies=[Auth])
def delete_todo(todo_id: int):
    """Retire l'article de la liste. Article reçu : la dépense reste dans le registre."""
    with db.session() as connection:
        connection.execute("DELETE FROM todos WHERE id=?", (todo_id,))
    return {"status": "ok"}


# ---- suggestions ------------------------------------------------------------------
@app.post("/api/suggestions/{ref_id}/dismiss", dependencies=[Auth])
def dismiss(ref_id: str):
    with db.session() as connection:
        connection.execute("INSERT OR IGNORE INTO dismissed VALUES('suggestion', ?)", (ref_id,))
    return {"status": "ok"}


@app.post("/api/suggestions/restore", dependencies=[Auth])
def restore_suggestions():
    with db.session() as connection:
        count = connection.execute("DELETE FROM dismissed WHERE kind='suggestion'").rowcount
    return {"restored": count}


# ---- réglages ------------------------------------------------------------------------
class ShopInput(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9_-]{1,40}$")
    name: str = Field(min_length=1, max_length=60)
    condition: Literal["neuf", "occasion"]
    url: str = Field(pattern=r"^https://", max_length=500)
    auto: bool = False
    preview: Literal["", "jsonld", "vinted"] = ""
    browser_ua: bool = False
    buy_url: Optional[str] = Field(default=None, pattern=r"^(https://.*)?$", max_length=500)  # fiche produit ({isbn}, {isbn10})
    search_url: Optional[str] = Field(default=None, pattern=r"^(https://.*)?$", max_length=500)  # mode magasin ({query})


class ToolInput(BaseModel):
    """Autre outil de suivi où reporter les changements ({query} = titre, {mangacollec} = page de la série)."""
    id: str = Field(pattern=r"^[a-z0-9_-]{1,40}$")
    name: str = Field(min_length=1, max_length=60)
    url: str = Field(pattern=r"^(https://.+|\{mangacollec\})$", max_length=500)
    active: bool = True


class SettingsInput(BaseModel):
    # Prix par défaut (par type, éditeur, défaut, édition spéciale) et barème de la valeur : plus
    # modifiables (26/12/2026) — ils viennent des prix éditeur officiels (app/bnf.py), sinon d'un
    # barème fixe. Une ancienne interface qui les envoie encore est ignorée (champs inconnus).
    special_keywords: Optional[list[str]] = Field(default=None, max_length=50)
    used_ratio: Optional[float] = Field(default=None, ge=0, le=2)
    monthly_budget: Optional[float] = Field(default=None, ge=0, le=100000)
    shipping_per_order: Optional[float] = Field(default=None, ge=0, le=1000)
    budget_strict: Optional[bool] = None
    budget_carry_over: Optional[bool] = None
    notify_days_before: Optional[list[int]] = Field(default=None, max_length=10)
    content_language: Optional[Literal["fr", "en"]] = None
    notify_new_volumes: Optional[bool] = None
    notify_enabled: Optional[bool] = None
    upcoming_days: Optional[int] = Field(default=None, ge=1, le=730)
    shops: Optional[list[ShopInput]] = Field(default=None, max_length=30)
    tools: Optional[list[ToolInput]] = Field(default=None, max_length=20)
    @field_validator("notify_days_before")
    @classmethod
    def days(cls, values):
        if values is not None and any(v < 0 or v > 60 for v in values):
            raise ValueError("Jours entre 0 et 60.")
        return values


@app.get("/api/settings", dependencies=[Auth])
def get_settings():
    with db.session() as connection:
        return db.all_settings(connection)


@app.put("/api/settings", dependencies=[Auth])
def put_settings(values: SettingsInput):
    with db.session() as connection:
        for key, value in values.model_dump(exclude_none=True).items():
            db.set_setting(connection, key, value)
        return db.all_settings(connection)


# ---- exports -------------------------------------------------------------------------
class Column(BaseModel):
    key: str = Field(max_length=60)
    label: str = Field(max_length=100)
    type: Optional[Literal["text", "number", "money", "date"]] = "text"


class SheetInput(BaseModel):
    title: str = Field(min_length=1, max_length=60)
    columns: list[Column] = Field(min_length=1, max_length=40)
    rows: list[list] = Field(max_length=20000)


class MailInput(BaseModel):
    to: list[str] = Field(min_length=1, max_length=10)
    subject: str = Field(default="Liste mangas", max_length=200)
    message: str = Field(default="", max_length=5000)
    sheet: Optional[SheetInput] = None

    @field_validator("to")
    @classmethod
    def emails(cls, values):
        for value in values:
            if not re.fullmatch(r"[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+", value):
                raise ValueError(f"Adresse invalide : {value}")
        return values


def _filename(title):
    slug = re.sub(r"[^A-Za-z0-9]+", "-", catalog.normalize(title)).strip("-") or "export"
    return f"{slug}-{timeutil.today()}.xlsx"


def _xlsx(content, filename):
    return Response(content, media_type=exports.XLSX,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.post("/api/export", dependencies=[Auth])
def export_sheet(sheet: SheetInput):
    columns = [c.model_dump() for c in sheet.columns]
    return _xlsx(exports.workbook_bytes([(sheet.title, columns, sheet.rows)]), _filename(sheet.title))


def _money(key, label):
    return {"key": key, "label": label, "type": "money"}


def full_workbook():
    with db.session() as connection:
        data = catalog.payload(connection)
        todos = [dict(r) for r in connection.execute("SELECT * FROM todos ORDER BY status, priority")]
    vol_cols = [{"key": "series", "label": "Série"}, {"key": "edition", "label": "Édition"},
                {"key": "number", "label": "Tome"}, {"key": "publisher", "label": "Éditeur"},
                {"key": "release_date", "label": "Sortie"}, {"key": "isbn", "label": "ISBN"},
                _money("price_new", "Prix neuf"), _money("price_used", "Prix occasion")]
    volumes = data["volumes"]
    by_state = lambda state: sorted((v for v in volumes if v["state"] == state),  # noqa: E731
                                    key=lambda v: (catalog.normalize(v["series"]), v["number"] or 0))
    following = {e["id"] for e in data["editions"] if e["following"] == "suivie"}
    sheets = [
        ("Éditions", [{"key": "series", "label": "Série"}, {"key": "edition", "label": "Édition"},
                      {"key": "publisher", "label": "Éditeur"}, {"key": "type", "label": "Type"},
                      {"key": "status_label", "label": "Statut"}, {"key": "following", "label": "Suivi"},
                      {"key": "owned", "label": "Possédés"}, {"key": "released", "label": "Parus"},
                      {"key": "missing", "label": "Manquants"}, {"key": "completion", "label": "Complétion %"},
                      _money("value_new", "Valeur neuf"), _money("missing_cost", "Coût pour compléter")],
         data["editions"]),
        ("Tomes possédés", vol_cols + [{"key": "acquired_at", "label": "Ajouté le"}], by_state("possede")),
        ("Manquants", vol_cols, [v for v in by_state("manquant")]),
        ("À paraître", vol_cols, sorted((v for v in volumes if v["state"] == "a_paraitre" and v["edition_id"] in following),
                                        key=lambda v: v["release_date"] or "")),
        ("Suggestions", [{"key": "series", "label": "Série"}, {"key": "publisher", "label": "Éditeur"},
                         {"key": "category", "label": "Catégorie"}, {"key": "total", "label": "Tomes"},
                         {"key": "status_label", "label": "Statut"}, _money("cost", "Coût estimé"),
                         {"key": "why", "label": "Pourquoi"}],
         [{**s, "why": " ; ".join(s["reasons"])} for s in data["suggestions"]]),
        ("À faire", [{"key": "label", "label": "Libellé"}, {"key": "status", "label": "Statut"},
                     {"key": "priority", "label": "Priorité"}, _money("price", "Prix"),
                     {"key": "shop", "label": "Boutique"}, {"key": "purchased_at", "label": "Acheté le"},
                     {"key": "note", "label": "Note"}], todos),
    ]
    return exports.workbook_bytes(sheets)


@app.get("/api/export/workbook.xlsx", dependencies=[Auth])
def export_workbook():
    return _xlsx(full_workbook(), _filename("collection-mangas"))


@app.post("/api/mail", dependencies=[Auth])
def mail(values: MailInput):
    if not exports.mail_enabled():
        raise HTTPException(status_code=400, detail="SMTP non configuré.")
    if values.sheet:
        columns = [c.model_dump() for c in values.sheet.columns]
        content = exports.workbook_bytes([(values.sheet.title, columns, values.sheet.rows)])
        filename = _filename(values.sheet.title)
    else:
        content, filename = full_workbook(), _filename("collection-mangas")
    body = values.message or "Bonjour,\n\nVoici la liste extraite de ma collection de mangas.\n"
    try:
        exports.send_mail(values.to, values.subject, body, filename, content)
    except Exception as error:  # noqa: BLE001 - message lisible pour l'utilisateur
        raise HTTPException(status_code=502, detail=f"Envoi impossible : {error}") from error
    return {"status": "sent"}


# ---- notifications ---------------------------------------------------------------------
@app.post("/api/notify/{action}", dependencies=[Auth])
def notify_action(action: Literal["test", "releases", "digest", "budget"]):
    if not notify.enabled():
        raise HTTPException(status_code=400, detail="Webhook Discord non configuré (Réglages → Compte et intégrations).")
    try:
        if action == "test":
            notify.send_test()
            return {"sent": 1}
        if action == "releases":
            return {"sent": notify.notify_releases()}
        if action == "budget":
            notify.monthly_digest()
            return {"sent": 1}
        return {"sent": notify.upcoming_digest()}
    except notify.NotifyError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
