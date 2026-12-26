"""Relevés de prix « polis » : valeur estimée de la collection et mode magasin.

Sources lues (jamais MangaCollec, jamais la page de résultats Google) :
- boutiques configurées (Réglages → boutiques), page de recherche par ISBN (sinon titre + tome),
  données produit schema.org lues par app/shops.py ;
- API publique officielle Google Books (`volumes?q=isbn:`) : résumé et prix catalogue en euros.

Règles réseau (docs/DECISIONS.md) :
- User-Agent de l'application ; l'option « UA navigateur » d'une boutique reste un choix
  explicite de l'utilisateur (désactivée par défaut), sans autre en-tête de déguisement ;
- robots.txt lu (cache 24 h, RFC 9309 : jokers `*`/`$`, règle la plus longue) et respecté avant
  toute page ; illisible = pas de requête ; chaque redirection est revérifiée (hôte, robots.txt) ;
- adresses non publiques refusées (garde SSRF : boutiques et redirections) ;
- délai minimal entre deux requêtes vers un même domaine, délai d'attente court ;
- refus (401/403/429/503, défi anti-robot, robots.txt) = statut `refuse` + lien direct,
  jamais de contournement ;
- connecteurs `shops` et `googlebooks` vérifiés avant tout appel (aucun réseau sinon).

Statuts d'un relevé : ok | introuvable | refuse | erreur (+ desactive si le connecteur est coupé).
Les relevés sont mis en cache en base : `prices` (boutiques, `source='releve'` depuis la v12) et
`book_info` (Google Books, v10).
"""
import html as html_lib
import ipaddress
import json
import logging
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import timedelta

from . import catalog as catalog_module, config, connectors, db, runtime, shops, timeutil

log = logging.getLogger("mangatrack.pricing")

TIMEOUT = 8               # secondes par requête (relevés en tâche de fond)
SEARCH_TIMEOUT = 4        # secondes par requête en mode magasin
SEARCH_BUDGET = 8         # secondes au total pour une recherche magasin
DOMAIN_DELAY = 2.0        # secondes entre deux requêtes vers un même domaine
ROBOTS_TTL = 24 * 3600
ROBOTS_ERROR_TTL = 600
MAX_REDIRECTS = 3         # redirections suivies pour une page (chacune revérifiée)
PRICE_TTL_DAYS = 7        # relevé boutique (ok, introuvable, refus) réutilisé tel quel
ERROR_TTL_DAYS = 1        # erreur réseau : nouvel essai le lendemain
BOOK_TTL_DAYS = 30
SEARCH_CACHE_HOURS = 6
SEARCH_RESULTS = 5
MAX_REFRESH = 50
GOOGLEBOOKS_URL = "https://www.googleapis.com/books/v1/volumes"
EXCLUDED_HOSTS = ("mangacollec.com",)     # jamais une source de prix
LINK_ONLY_HOSTS = ("google.",)            # pages Google : lien pour l'utilisateur, jamais lues
STATUSES = ("ok", "introuvable", "refuse", "erreur")


# ---- politesse : délai par domaine et robots.txt -------------------------------------------
class Polite:
    """Délai minimal entre deux requêtes vers un même hôte (sûr entre fils) et cache robots.txt."""

    def __init__(self, delay=DOMAIN_DELAY, clock=time.monotonic, sleep=time.sleep):
        self.delay, self.clock, self.sleep = delay, clock, sleep
        self._next = {}
        self._robots = {}
        self._lock = threading.Lock()

    def wait(self, host):
        with self._lock:
            now = self.clock()
            slot = max(now, self._next.get(host, 0.0))
            self._next[host] = slot + self.delay
        if slot > now:
            self.sleep(slot - now)


POLITE = Polite()


def _host(url):
    return urllib.parse.urlparse(url).netloc.lower()


def excluded(url_or_shop):
    url = url_or_shop.get("url", "") if isinstance(url_or_shop, dict) else url_or_shop
    host = _host(url)
    shop_id = url_or_shop.get("id") if isinstance(url_or_shop, dict) else None
    return shop_id == "mangacollec" or any(host == h or host.endswith("." + h) for h in EXCLUDED_HOSTS)


def link_only(url):
    host = _host(url)
    return any(h in host for h in LINK_ONLY_HOSTS)


def _user_agent(browser_ua):
    return shops.BROWSER_UA if browser_ua else config.USER_AGENT


class Robots:
    """robots.txt selon la RFC 9309 : groupes par User-agent (jeton produit, sans casse ; sinon « * »),
    jokers `*` et `$`, règle la plus longue gagnante, Allow en cas d'égalité.
    (urllib.robotparser ignore les jokers : « Disallow: /*?q= » y passerait pour autorisé.)
    `everything` : True = tout autorisé (pas de robots.txt), False = tout refusé (401/403)."""

    def __init__(self, text="", everything=None):
        self.everything = everything
        self.groups = []          # [(agents, [(allow, motif)])]
        agents, rules, in_rules = [], [], False
        for line in text.splitlines():
            line = line.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, value = (x.strip() for x in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                if in_rules:      # un User-agent après des règles ouvre un nouveau groupe
                    self.groups.append((agents, rules))
                    agents, rules, in_rules = [], [], False
                agents.append(value.lower())
            elif key in ("allow", "disallow"):
                in_rules = True
                if value:         # « Disallow: » vide = aucune restriction
                    rules.append((key == "allow", value))
            else:                 # Sitemap, Crawl-delay… : ferment la liste des agents
                in_rules = in_rules or bool(agents)
        if agents:
            self.groups.append((agents, rules))

    def _rules(self, user_agent):
        product = user_agent.split("/")[0].strip().lower()
        found = [r for agents, r in self.groups if product in agents]
        if not found:
            found = [r for agents, r in self.groups if "*" in agents]
        return [rule for group in found for rule in group]

    @staticmethod
    def _match(pattern, path):
        regex = "".join(".*" if ch == "*" else ("$" if ch == "$" and i == len(pattern) - 1 else re.escape(ch))
                        for i, ch in enumerate(pattern))
        return re.match(regex, path) is not None

    def can_fetch(self, user_agent, url):
        if self.everything is not None:
            return self.everything
        parsed = urllib.parse.urlparse(url)
        path = (parsed.path or "/") + (("?" + parsed.query) if parsed.query else "")
        best = None
        for allow, pattern in self._rules(user_agent):
            if self._match(pattern, path):
                key = (len(pattern), allow)
                if best is None or key > best:
                    best = key
        return True if best is None else best[1]


def public_url(url, resolver=socket.getaddrinfo):
    """Garde SSRF : http(s), sans identifiants, et toutes les adresses de l'hôte sont publiques.
    Un nom qui ne se résout pas passe (la requête échouera d'elle-même : « injoignable »)."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
        return False
    try:
        infos = resolver(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return True
    try:
        return all(ipaddress.ip_address(info[4][0].split("%", 1)[0]).is_global for info in infos)
    except ValueError:
        return False


_PRIVATE_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home.arpa")


def shop_url_problem(url):
    """Adresse de boutique saisie : message d'erreur, ou None si elle vise un hôte public."""
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme != "https" or not host:
        return "Adresse https:// attendue."
    if parsed.username or parsed.password:
        return "Identifiants interdits dans l'adresse."
    if host == "localhost" or host.endswith(_PRIVATE_SUFFIXES) or "." not in host:
        return "Hôte local ou interne refusé."
    try:
        if not ipaddress.ip_address(host).is_global:
            return "Adresse IP non publique refusée."
    except ValueError:
        pass                  # nom de domaine : résolu et revérifié à chaque lecture
    return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Pages : aucune redirection suivie automatiquement (polite_get revérifie hôte et robots.txt)."""
    def redirect_request(self, *args, **kwargs):
        return None


class _PublicRedirect(urllib.request.HTTPRedirectHandler):
    """robots.txt : redirections suivies (RFC 9309, 5 au plus) vers des adresses publiques seulement."""
    max_redirections = 5

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not public_url(newurl):
            raise urllib.error.HTTPError(newurl, 403, "Redirection vers une adresse non publique", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_PAGE_OPENER = urllib.request.build_opener(_NoRedirect).open
_ROBOTS_OPENER = urllib.request.build_opener(_PublicRedirect).open


def _network(request, timeout, redirects=False):
    """Seule sortie réseau des relevés boutiques (remplacée dans les tests) : sans redirection
    automatique pour une page, redirections publiques suivies pour robots.txt."""
    return (_ROBOTS_OPENER if redirects else _PAGE_OPENER)(request, timeout=timeout)


def _robots_open(request, timeout):
    return _network(request, timeout, True)


def _page_open(request, timeout):
    return _network(request, timeout, False)


def robots_allows(url, user_agent, opener=None, polite=None, timeout=TIMEOUT):
    """True/False selon robots.txt ; None si robots.txt est illisible (on ne lit pas la page)."""
    polite = polite or POLITE
    parsed = urllib.parse.urlparse(url)
    root = f"{parsed.scheme}://{parsed.netloc.lower()}"
    cached = polite._robots.get(root)
    if cached and cached[0] > polite.clock():
        parser = cached[1]
    else:
        polite.wait(parsed.netloc.lower())
        request = urllib.request.Request(root + "/robots.txt", headers={"User-Agent": user_agent, "Accept": "text/plain"})
        try:
            with (opener or _robots_open)(request, timeout=timeout) as response:
                parser = Robots(response.read(512_000).decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as error:
            if error.code in (401, 403):
                parser = Robots(everything=False)   # accès refusé au robots.txt : rien n'est autorisé
            elif 400 <= error.code < 500:
                parser = Robots(everything=True)    # pas de robots.txt : pas de restriction déclarée
            else:
                parser = None
        except (urllib.error.URLError, TimeoutError, OSError):
            parser = None
        polite._robots[root] = (polite.clock() + (ROBOTS_TTL if parser else ROBOTS_ERROR_TTL), parser)
    if parser is None:
        return None
    return parser.can_fetch(user_agent, url)


def _refusal(url, opener):
    if excluded(url):
        return "Source exclue des relevés de prix."
    if link_only(url):
        return "Page de résultats Google : lien seulement (conditions d'utilisation)."
    if opener is None and not public_url(url):   # opener fourni = tests, aucun réseau réel
        return "Adresse non publique : lecture refusée."
    return None


def polite_get(url, browser_ua=False, opener=None, polite=None, timeout=TIMEOUT):
    """{status: ok|refuse|erreur, page, url, detail} — robots.txt puis délai puis page.

    Redirections suivies à la main (MAX_REDIRECTS au plus) : chaque étape repasse par l'exclusion,
    la garde SSRF, robots.txt de son hôte et le délai par domaine."""
    polite = polite or POLITE
    agent = _user_agent(browser_ua)
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        refused = _refusal(current, opener)
        if refused:
            return {"status": "refuse", "page": "", "url": current, "detail": refused}
        allowed = robots_allows(current, agent, opener, polite, timeout)
        if allowed is None:
            return {"status": "erreur", "page": "", "url": current, "detail": "robots.txt illisible : page non lue."}
        if not allowed:
            return {"status": "refuse", "page": "", "url": current, "detail": "Refusé par robots.txt."}
        polite.wait(_host(current))
        status, page, final = shops._fetch(current, browser_ua, opener or _page_open, timeout=timeout)
        if status == "redirect":
            current = urllib.parse.urljoin(current, page)
            continue
        if status == "ok":
            return {"status": "ok", "page": page, "url": final, "detail": None}
        if status == "bloque":
            return {"status": "refuse", "page": "", "url": current, "detail": "Accès refusé par le site (anti-robot ou 401/403/429/503)."}
        return {"status": "erreur", "page": "", "url": current,
                "detail": "Site injoignable." if status == "injoignable" else f"Réponse {status[5:]}."}
    return {"status": "erreur", "page": "", "url": current, "detail": "Trop de redirections."}


def normalize_status(status):
    """Statuts historiques de `prices` (bloque, http_XXX, injoignable) vers le vocabulaire commun."""
    if status in STATUSES:
        return status
    if status in ("bloque", "robots"):
        return "refuse"
    if status in ("aucun",):
        return "introuvable"
    return "erreur"


# ---- relevé d'un tome dans les boutiques ----------------------------------------------------
def price_shops(shop_list):
    """Boutiques retenues pour la valeur : prix neuf, hors MangaCollec."""
    return [s for s in shop_list if s.get("condition") == "neuf" and not excluded(s)]


def _pick(products, page, isbn, number):
    """Produit retenu sur la page : exactement le bon livre, sinon rien (pas de prix approximatif)."""
    priced = [p for p in products if p.get("price")]
    if isbn:
        exact = [p for p in priced if (p.get("isbn") or "").upper() in (isbn.upper(), (shops.isbn10_of(isbn) or "").upper())
                 or shops.relevant(p, isbn=isbn)]
        if exact:
            return min(exact, key=lambda p: p["price"])
        if len(priced) == 1 and not priced[0].get("isbn"):
            return priced[0]   # recherche par ISBN redirigée vers la fiche du livre
        if not products:
            offers = {price for price, _ in shops.parse_offers(page)}
            if len(offers) == 1:
                return {"price": offers.pop(), "in_stock": None, "url": None}
        return None
    matching = [p for p in priced if number is not None and shops.relevant(p, number=number)]
    return matching[0] if len(matching) == 1 else None


def scan_shop(link, isbn=None, number=None, opener=None, polite=None, timeout=TIMEOUT):
    """Relevé d'une boutique pour un tome ; ne lève jamais d'exception."""
    base = {"shop": link["id"], "name": link["name"], "status": "erreur", "price": None, "url": link["url"],
            "in_stock": None, "checked_at": timeutil.now_iso(), "detail": None, "cached": False}
    try:
        got = polite_get(link["url"], link.get("browser_ua"), opener, polite, timeout)
        if got["status"] != "ok":
            return {**base, "status": got["status"], "detail": got["detail"]}
        products = shops.parse_products(got["page"], got["url"])
        found = _pick(products, got["page"], isbn, number)
        if not found:
            blocked = shops._BLOCKED.search(got["page"][:20000]) and not products
            return {**base, "url": got["url"], "status": "refuse" if blocked else "introuvable"}
        return {**base, "status": "ok", "price": found["price"], "url": found.get("url") or got["url"],
                "in_stock": found.get("in_stock")}
    except Exception as error:  # noqa: BLE001 - un relevé ne doit jamais casser la tâche
        log.warning("Relevé %s en échec : %s", link.get("id"), error)
        return {**base, "detail": "Erreur de lecture de la page."}


def _cached_shop_rows(connection, volume_id):
    return {r["shop"]: dict(r) for r in connection.execute(
        "SELECT * FROM prices WHERE volume_id=? AND condition='neuf'", (volume_id,))}


def _fresh(row, now):
    if not row or not row["fetched_at"]:
        return False
    days = ERROR_TTL_DAYS if normalize_status(row["status"]) == "erreur" else PRICE_TTL_DAYS
    return row["fetched_at"] >= (now - timedelta(days=days)).isoformat()


def _row_view(link, row):
    return {"shop": link["id"], "name": link["name"], "status": normalize_status(row["status"]), "price": row["price"],
            "url": row["url"] or link["url"], "in_stock": row["in_stock"], "checked_at": row["fetched_at"],
            "detail": None, "cached": True}


def _store_shop(connection, volume_id, item):
    """Écrit le relevé ; un nouvel échec n'efface jamais un prix relevé avec succès (il reste daté)."""
    previous = connection.execute("SELECT status FROM prices WHERE volume_id=? AND shop=? AND condition='neuf'",
                                  (volume_id, item["shop"])).fetchone()
    if item["status"] != "ok" and previous is not None and previous["status"] == "ok":
        return
    connection.execute("INSERT OR REPLACE INTO prices(volume_id, shop, condition, price, in_stock, url, status, "
                       "fetched_at, source) VALUES(?,?,?,?,?,?,?,?,'releve')",
                       (volume_id, item["shop"], "neuf", item["price"], item["in_stock"], item["url"], item["status"],
                        item["checked_at"]))
    if item["status"] == "ok" and item["price"]:
        connection.execute("INSERT INTO price_history VALUES(?,?,?,?,?,?)",
                           (volume_id, item["shop"], "neuf", item["price"], item["in_stock"], item["checked_at"]))


def shop_prices(volume, shop_list, refresh=False, opener=None, polite=None):
    """Relevés par boutique d'un tome : cache en base, réseau seulement si `refresh` et connecteur actif.

    `refresh` : None = jamais de réseau ; False = réseau pour les relevés absents ou périmés ;
    True = réseau pour toutes les boutiques."""
    links = shops.links(volume, price_shops(shop_list))
    now = timeutil.now()
    with db.session() as connection:
        cached = _cached_shop_rows(connection, volume["id"])
    enabled = connectors.is_enabled("shops")
    results, todo = [], []
    for link in links:
        row = cached.get(link["id"])
        if refresh is None or not enabled or (refresh is False and _fresh(row, now)):
            if row:
                results.append(_row_view(link, row))
            else:
                results.append({"shop": link["id"], "name": link["name"], "price": None, "url": link["url"], "in_stock": None,
                                "checked_at": None, "cached": False, "status": "desactive" if not enabled else "non_releve",
                                "detail": None})
        else:
            todo.append(link)
    if todo:
        with ThreadPoolExecutor(max_workers=min(6, len(todo))) as pool:
            fresh = list(pool.map(shops.bound(lambda link: scan_shop(link, volume.get("isbn"), volume.get("number"), opener, polite)), todo))
        ok = any(item["status"] in ("ok", "introuvable") for item in fresh)
        connectors.report("shops", ok or not fresh, None if ok else "Aucune boutique n'a répondu (refus ou erreur).")
        with db.session() as connection:
            for item in fresh:
                _store_shop(connection, volume["id"], item)
        results.extend(fresh)
    order = {link["id"]: i for i, link in enumerate(links)}
    return sorted(results, key=lambda r: order.get(r["shop"], 99))


# ---- Google Books (API publique officielle) --------------------------------------------------
_TAGS = re.compile(r"<[^>]+>")


def _summary(text, limit=320):
    text = re.sub(r"\s+", " ", html_lib.unescape(_TAGS.sub(" ", text or ""))).strip()
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def parse_googlebooks(data):
    """(statut, fiche) depuis la réponse de l'API ; prix retenu seulement en euros (listPrice d'abord)."""
    items = data.get("items") or []
    if not items:
        return "introuvable", None
    item = items[0]
    info, sale = item.get("volumeInfo") or {}, item.get("saleInfo") or {}
    price = currency = kind = None
    for key in ("listPrice", "retailPrice"):
        offer = sale.get(key) or {}
        if offer.get("currencyCode") == "EUR" and offer.get("amount"):
            price, currency, kind = round(float(offer["amount"]), 2), "EUR", key
            break
    card = {"title": " ".join(p for p in (info.get("title"), info.get("subtitle")) if p) or None,
            "publisher": info.get("publisher"), "published": info.get("publishedDate"),
            "description": _summary(info.get("description")) or None, "pages": info.get("pageCount"),
            "price": price, "currency": currency, "price_kind": kind,
            "url": info.get("canonicalVolumeLink") or info.get("infoLink"), "source": "googlebooks"}
    return "ok", card


def fetch_googlebooks(isbn, opener=None, timeout=TIMEOUT):
    """{status, card, detail} ; appelée seulement connecteur actif. La clé n'apparaît jamais dans le retour."""
    params = {"q": f"isbn:{isbn}", "country": "FR", "maxResults": 1}
    key = runtime.google_books_key()
    if key:
        params["key"] = key
    request = urllib.request.Request(GOOGLEBOOKS_URL + "?" + urllib.parse.urlencode(params),
                                     headers={"User-Agent": config.USER_AGENT, "Accept": "application/json"})
    try:
        with (opener or urllib.request.urlopen)(request, timeout=timeout) as response:
            data = json.loads(response.read(2_000_000))
    except urllib.error.HTTPError as error:
        status = "refuse" if error.code in (401, 403, 429) else "erreur"
        detail = "Quota Google Books atteint (429) : réessayer plus tard ou configurer GOOGLE_BOOKS_API_KEY." \
            if error.code == 429 else f"Google Books HTTP {error.code}."
        return {"status": status, "card": None, "detail": detail}
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return {"status": "erreur", "card": None, "detail": "Google Books injoignable."}
    status, card = parse_googlebooks(data)
    return {"status": status, "card": card, "detail": None}


def googlebooks(isbn, refresh=False, opener=None):
    """Fiche Google Books d'un ISBN depuis le cache (`book_info`), rafraîchie si demandé.

    `refresh` : None = jamais de réseau ; False = réseau si absente ou périmée ; True = toujours."""
    if not isbn:
        return {"status": "introuvable", "detail": "Tome sans ISBN.", "checked_at": None, "cached": False}
    with db.session() as connection:
        row = connection.execute("SELECT * FROM book_info WHERE isbn=?", (isbn,)).fetchone()
    limit = (timeutil.now() - timedelta(days=BOOK_TTL_DAYS if row and row["status"] in ("ok", "introuvable")
                                        else ERROR_TTL_DAYS)).isoformat()
    enabled = connectors.is_enabled("googlebooks")
    if refresh is None or not enabled or (refresh is False and row and row["fetched_at"] >= limit):
        if row:
            return {**(json.loads(row["payload"]) if row["payload"] else {}), "status": row["status"],
                    "checked_at": row["fetched_at"], "cached": True}
        return {"status": "desactive" if not enabled else "non_releve", "checked_at": None, "cached": False}
    found = fetch_googlebooks(isbn, opener)
    connectors.report("googlebooks", found["status"] in ("ok", "introuvable"), found["detail"])
    now = timeutil.now_iso()
    card = found["card"] or {}
    with db.session() as connection:
        if found["status"] in ("ok", "introuvable") or row is None or row["status"] != "ok":
            connection.execute("INSERT OR REPLACE INTO book_info(isbn, source, status, price, currency, payload, fetched_at) "
                               "VALUES(?,?,?,?,?,?,?)",
                               (isbn, "googlebooks", found["status"], card.get("price"), card.get("currency"),
                                json.dumps(card, ensure_ascii=False) if card else None, now))
    return {**card, "status": found["status"], "detail": found["detail"], "checked_at": now, "cached": False}


# ---- rafraîchissement borné (tâche de fond) ---------------------------------------------------
_job_lock = threading.Lock()
_job = {"running": False, "started_at": None, "finished_at": None, "total": 0, "done": 0, "ok": 0, "errors": 0,
        "error": None}


def _volume(cat, volume_id):
    volume = cat.volumes.get(volume_id)
    if not volume or volume["edition_id"] not in cat.editions:
        return None
    edition = cat.editions[volume["edition_id"]]
    series = cat.series.get(edition["series_id"], {})
    return {"id": volume_id, "isbn": volume.get("isbn"), "number": volume.get("number"), "series": series.get("title") or ""}


def refresh_volumes(volume_ids, force=False, opener=None, polite=None, progress=None):
    """Relève boutiques et Google Books pour ≤ 50 tomes (cache réutilisé sauf `force`).

    Le prix éditeur BnF n'en fait pas partie : source de base, il est relevé seul chaque jour
    par le planificateur (bnf.start)."""
    volume_ids = list(dict.fromkeys(volume_ids))[:MAX_REFRESH]
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
        shop_list = cat.settings["shops"]
        targets = [v for v in (_volume(cat, vid) for vid in volume_ids) if v]
    summary = {"total": len(targets), "ok": 0, "errors": 0}
    for volume in targets:
        rows = shop_prices(volume, shop_list, refresh=True if force else False, opener=opener, polite=polite)
        book = googlebooks(volume["isbn"], refresh=True if force else False, opener=opener)
        if any(r["status"] == "ok" for r in rows) or book.get("status") == "ok":
            summary["ok"] += 1
        if all(r["status"] in ("erreur", "refuse") for r in rows) and book.get("status") in ("erreur", "refuse"):
            summary["errors"] += 1
        if progress:
            progress(summary)
    return summary


def _spawn(target):
    threading.Thread(target=shops.bound(target), name="price-refresh", daemon=True).start()


def start_refresh(volume_ids, force=False):
    """Lance la tâche de fond ; RuntimeError si une tâche tourne déjà."""
    with _job_lock:
        if _job["running"]:
            raise RuntimeError("Un relevé de prix est déjà en cours.")
        _job.update(running=True, started_at=timeutil.now_iso(), finished_at=None, total=len(volume_ids), done=0, ok=0,
                    errors=0, error=None)

    def progress(summary):
        with _job_lock:
            _job.update(done=_job["done"] + 1, ok=summary["ok"], errors=summary["errors"])

    def run():
        try:
            refresh_volumes(volume_ids, force, progress=progress)
        except Exception as error:  # noqa: BLE001
            log.exception("Relevé de prix interrompu")
            with _job_lock:
                _job["error"] = str(error)[:200]
        finally:
            with _job_lock:
                _job.update(running=False, finished_at=timeutil.now_iso())

    _spawn(run)
    return job_status()


def job_status():
    with _job_lock:
        return dict(_job)


# ---- mode magasin : recherche directe dans les boutiques ---------------------------------------
def search_shops(shop_list, wanted=None):
    """Boutiques interrogeables en direct : `search_url` renseignée, hors MangaCollec et Google."""
    found = []
    for shop in shop_list:
        url = shop.get("search_url") or ""
        if not url or excluded(shop) or excluded(url) or link_only(url):
            continue
        if wanted and shop["id"] not in wanted:
            continue
        found.append(shop)
    return found


def _search_url(template, terms):
    return template.replace("{isbn}", urllib.parse.quote(terms)).replace("{query}", urllib.parse.quote_plus(terms))


def _search_one(shop, url, isbn, opener, polite):
    base = {"shop": shop["id"], "name": shop["name"], "condition": shop.get("condition"), "url_recherche": url,
            "results": [], "checked_at": timeutil.now_iso(), "detail": None, "cached": False}
    got = polite_get(url, shop.get("browser_ua"), opener, polite, SEARCH_TIMEOUT)
    if got["status"] != "ok":
        return {**base, "status": got["status"], "detail": got["detail"]}
    if shop.get("preview") == "vinted":
        products = shops.parse_vinted(got["page"])
    else:
        products = shops.parse_products(got["page"], got["url"])
    if isbn:  # recherche par ISBN : le bon livre d'abord
        products.sort(key=lambda p: not shops.relevant(p, isbn=isbn) and (p.get("isbn") or "") != isbn)
    results = [{"title": p["title"], "price": p["price"], "url": p["url"], "image": p.get("image"),
                "in_stock": p.get("in_stock"), "isbn": p.get("isbn"), "condition": p.get("condition"),
                # Recherche par ISBN : `match` dit si c'est exactement ce livre (filtre du comparateur).
                "match": (shops.relevant(p, isbn=isbn) or (p.get("isbn") or "").upper() == isbn.upper()) if isbn else None}
               for p in products[:SEARCH_RESULTS]]
    if not results and shops._BLOCKED.search(got["page"][:20000]):
        return {**base, "status": "refuse", "detail": "Défi anti-robot : ouvrir le lien."}
    return {**base, "status": "ok" if results else "introuvable", "results": results}


def search(q="", isbn=None, wanted=None, opener=None, polite=None, budget=SEARCH_BUDGET, refresh=False):
    """Recherche directe (mode magasin, comparateur), aussi pour un titre hors collection.

    Requêtes en parallèle bornée, ≤ `budget` secondes au total ; cache 6 h par URL (`shop_cache`),
    ignoré si `refresh` (le délai par domaine et robots.txt s'appliquent toujours)."""
    isbn = re.sub(r"[^0-9Xx]", "", isbn or "") or None
    terms = isbn or (q or "").strip()
    if not terms:
        raise ValueError("Saisir un titre ou un ISBN.")
    with db.session() as connection:
        shop_list = search_shops(db.get_setting(connection, "shops"), wanted)
    targets = [(shop, _search_url(shop["search_url"], terms)) for shop in shop_list]
    enabled = connectors.is_enabled("shops")
    limit = (timeutil.now() - timedelta(hours=SEARCH_CACHE_HOURS)).isoformat()
    results, todo = {}, []
    with db.session() as connection:
        for shop, url in targets:
            if not enabled:
                results[shop["id"]] = {"shop": shop["id"], "name": shop["name"], "condition": shop.get("condition"),
                                       "url_recherche": url, "results": [], "status": "desactive", "checked_at": None,
                                       "detail": "Connecteur « Boutiques » désactivé : lien seulement.", "cached": False}
                continue
            row = connection.execute("SELECT payload FROM shop_cache WHERE url=? AND fetched_at>=?",
                                     ("magasin:" + url, limit)).fetchone()
            if row and not refresh:
                results[shop["id"]] = {**json.loads(row["payload"]), "cached": True}
            else:
                todo.append((shop, url))
    if todo:
        pool = ThreadPoolExecutor(max_workers=min(6, len(todo)))
        futures = {pool.submit(shops.bound(_search_one), shop, url, isbn, opener, polite): (shop, url) for shop, url in todo}
        done, _ = wait(futures, timeout=budget)
        pool.shutdown(wait=False, cancel_futures=True)
        fresh = []
        for future, (shop, url) in futures.items():
            if future in done and future.exception() is None:
                item = future.result()
            else:
                item = {"shop": shop["id"], "name": shop["name"], "condition": shop.get("condition"), "url_recherche": url,
                        "results": [], "status": "erreur", "checked_at": timeutil.now_iso(), "cached": False,
                        "detail": "Délai dépassé." if future not in done else "Erreur de lecture de la page."}
            results[shop["id"]] = item
            fresh.append(item)
        with db.session() as connection:
            for item in fresh:
                if item["status"] in ("ok", "introuvable"):
                    connection.execute("INSERT OR REPLACE INTO shop_cache VALUES(?,?,?)",
                                       ("magasin:" + item["url_recherche"], json.dumps(item, ensure_ascii=False),
                                        item["checked_at"]))
        ok = any(item["status"] in ("ok", "introuvable") for item in fresh)
        connectors.report("shops", ok, None if ok else "Recherche magasin : aucune boutique n'a répondu.")
    return {"query": q, "isbn": isbn, "terms": terms, "results": [results[shop["id"]] for shop, _ in targets]}
