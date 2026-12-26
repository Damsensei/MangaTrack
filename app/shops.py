"""Boutiques : liens de recherche et lecture des pages produit (schema.org, cartes Vinted).

Le réseau passe uniquement par app/pricing.py (robots.txt RFC 9309, délai par domaine,
redirections revérifiées, garde SSRF). Rien n'est contourné : une page bloquée (403/429/503, captcha) est signalée et le lien
direct reste proposé. Formats lus :
- « jsonld » : données produit standard schema.org (Product/Offer, ItemList), microdonnées ;
- « vinted » : cartes d'annonces rendues côté serveur (image, titre, état, prix).

En-têtes envoyés : quand l'utilisateur lance lui-même un relevé ou un aperçu, MangaTrack agit
comme son navigateur et transmet le User-Agent et la langue de ce navigateur (`VISITOR`, posé
par le middleware de main.py) — jamais ses cookies ni aucune donnée de session. Sans visiteur
(tâches planifiées), l'application s'annonce avec son propre User-Agent, ou un User-Agent de
navigateur générique si l'option « browser_ua » de la boutique est cochée. Dans tous les cas
robots.txt est lu avec l'identité de l'application, et un refus (403, défi anti-robot) n'est
jamais réessayé autrement.
"""
import contextvars
import html as html_lib
import json
import re
import urllib.error
import urllib.parse
import urllib.request

from . import config

VISITOR = contextvars.ContextVar("mangatrack_visitor_headers", default=None)
_HEADER_OK = re.compile(r"^[\x20-\x7e]{1,400}$")


def visitor_headers(user_agent, accept_language=None):
    """En-têtes transmissibles du navigateur de l'utilisateur ; None si le User-Agent est absent ou invalide."""
    if not user_agent or not _HEADER_OK.match(user_agent):
        return None
    headers = {"User-Agent": user_agent}
    if accept_language and _HEADER_OK.match(accept_language):
        headers["Accept-Language"] = accept_language[:200]
    return headers


def bound(fn):
    """Emporte les en-têtes du visiteur courant dans un autre fil (pool, tâche de fond)."""
    value = VISITOR.get()

    def run(*args, **kwargs):
        token = VISITOR.set(value)
        try:
            return fn(*args, **kwargs)
        finally:
            VISITOR.reset(token)
    return run


def request_headers(browser_ua=False):
    visitor = VISITOR.get()
    headers = {"User-Agent": BROWSER_UA if browser_ua else config.USER_AGENT,
               "Accept": "text/html,application/xhtml+xml", "Accept-Language": "fr-FR,fr;q=0.9"}
    if visitor:
        headers.update(visitor)
    return headers


BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
MAX_RESULTS = 12
_JSONLD = re.compile(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', re.S | re.I)
_ITEMPROP_PRICE = re.compile(r'itemprop=["\']price["\'][^>]*content=["\']([0-9.,]+)', re.I)
_BLOCKED = re.compile(r"captcha|datadome|cf-chl|access denied|robot check", re.I)
_VINTED_CARD = re.compile(
    r'<img[^>]*?src="([^"]+)"[^>]*?alt="([^"]*)"[^>]*?data-testid="product-item-id-(\d+)--image--img"', re.S)
_EUROS = re.compile(r"(\d+(?:[.,]\d+)?)\s*€")


def query_for(volume):
    parts = [volume.get("series") or ""]
    if volume.get("number") is not None:
        parts.append(f"tome {volume['number']}")
    return " ".join(parts).strip()


_ASIN = re.compile(r"^[A-Z0-9]{10}$")


def _buy_url(template, isbn, isbn10, asin):
    """Fiche produit directe, ou None si un identifiant du gabarit manque (la recherche reste proposée).

    {asin} = ASIN connu (MangaCollec le fournit, y compris « B0… » pour les ISBN 979), sinon
    ISBN-10 (ISBN 978 seulement : un ISBN 979 n'a pas d'ISBN-10). Gabarit Amazon enregistré
    avant l'ajout de {asin} (« /dp/{isbn10} ») : l'ASIN y est aussi prioritaire."""
    if not template or not (isbn or asin):
        return None
    if "amazon." in urllib.parse.urlparse(template).netloc:
        template = template.replace("{isbn10}", "{asin}")
    values = {"{asin}": asin or isbn10, "{isbn10}": isbn10, "{isbn}": isbn or None}
    for placeholder, value in values.items():
        if placeholder in template:
            if not value:
                return None
            template = template.replace(placeholder, urllib.parse.quote(value))
    return template


def links(volume, shops):
    isbn = volume.get("isbn") or ""
    query = volume.get("query") or query_for(volume)
    asin = str(volume.get("asin") or "").strip().upper()
    asin = asin if _ASIN.match(asin) else None
    result = []
    isbn10 = isbn10_of(isbn) if len(isbn) == 13 else (isbn if len(isbn) == 10 else None)
    for shop in shops:
        template = shop["url"]
        if ("{isbn}" in template or "{isbn10}" in template) and not isbn:
            template = template.replace("{isbn10}", "{query}").replace("{isbn}", "{query}")
        url = (template.replace("{isbn10}", urllib.parse.quote(isbn10 or isbn)).replace("{isbn}", urllib.parse.quote(isbn))
               .replace("{query}", urllib.parse.quote_plus(query)))
        # Achat direct : fiche produit (ASIN > ISBN-10 > ISBN) quand la boutique a une adresse stable ;
        # sinon None et le lien de recherche par ISBN (`url`) reste proposé.
        buy_url = _buy_url(shop.get("buy_url") or "", isbn, isbn10, asin)
        result.append({"id": shop["id"], "name": shop["name"], "condition": shop["condition"], "url": url,
                       "buy_url": buy_url, "auto": bool(shop.get("auto")), "preview": shop.get("preview") or "",
                       "browser_ua": bool(shop.get("browser_ua"))})
    return result


def _price(value):
    try:
        return round(float(str(value).replace(",", ".").replace(" ", "").strip()), 2)
    except ValueError:
        return None


def _walk(node):
    if isinstance(node, list):
        for item in node:
            yield from _walk(item)
    elif isinstance(node, dict):
        yield node
        for key in ("@graph", "itemListElement", "item", "offers", "mainEntity"):
            if key in node:
                yield from _walk(node[key])


def _type(node):
    kind = node.get("@type")
    return " ".join(kind) if isinstance(kind, list) else str(kind or "")


def _jsonld_blocks(page):
    for block in _JSONLD.findall(page):
        try:
            yield json.loads(block.strip())
        except json.JSONDecodeError:
            continue


def _stock(availability):
    availability = str(availability or "")
    return None if not availability else ("InStock" in availability or "PreOrder" in availability)


def parse_offers(page):
    """Retourne [(prix, en_stock)] trouvés dans la page."""
    offers = []
    for data in _jsonld_blocks(page):
        for node in _walk(data):
            if "Offer" not in _type(node):
                continue
            price = _price(node.get("price") or node.get("lowPrice") or "")
            if price is None or price <= 0:
                continue
            offers.append((price, _stock(node.get("availability"))))
    if not offers:
        offers = [(p, None) for p in (_price(v) for v in _ITEMPROP_PRICE.findall(page)) if p]
    return offers


def _image(value):
    if isinstance(value, list):
        value = value[0] if value else None
    if isinstance(value, dict):
        value = value.get("url") or value.get("contentUrl")
    return value if isinstance(value, str) and value.startswith("http") else None


def parse_products(page, page_url):
    """Aperçu générique : produits schema.org (fiche produit ou liste de résultats)."""
    results, seen = [], set()
    for data in _jsonld_blocks(page):
        for node in _walk(data):
            if "Product" not in _type(node) or not node.get("name"):
                continue
            offers = node.get("offers") or {}
            offer = offers[0] if isinstance(offers, list) and offers else offers if isinstance(offers, dict) else {}
            price = _price(offer.get("price") or offer.get("lowPrice") or "")
            url = node.get("url") or offer.get("url") or page_url
            key = (node["name"], url)
            if key in seen:
                continue
            seen.add(key)
            stock = _stock(offer.get("availability"))
            isbn = re.sub(r"[^0-9Xx]", "", str(node.get("isbn") or node.get("gtin13") or node.get("gtin") or "")) or None
            results.append({"title": html_lib.unescape(str(node["name"])), "price": price, "total": None,
                            "condition": "neuf", "image": _image(node.get("image")), "url": url,
                            "in_stock": None if stock is None else int(stock), "isbn": isbn})
    return results[:MAX_RESULTS]


def parse_vinted(page):
    """Cartes d'annonces Vinted : alt = « titre, état: X, prix €, prix avec frais € »."""
    results = []
    for image, alt, item_id in _VINTED_CARD.findall(page):
        alt = html_lib.unescape(alt)
        prices = [_price(p) for p in _EUROS.findall(alt)]
        state = re.search(r"état\s*:\s*([^,]+)", alt, re.I)
        title = re.split(r",\s*(?:état|marque|taille)\s*:", alt, maxsplit=1, flags=re.I)[0].strip()
        results.append({"title": title, "price": prices[0] if prices else None,
                        "total": prices[1] if len(prices) > 1 else None,
                        "condition": state.group(1).strip() if state else "occasion",
                        "image": html_lib.unescape(image), "url": f"https://www.vinted.fr/items/{item_id}",
                        "in_stock": 1})
        if len(results) >= MAX_RESULTS:
            break
    return results


def _fetch(url, browser_ua=False, opener=None, timeout=20):
    """(statut, page, url finale) ; statut ∈ ok, bloque, redirect, http_XXX, injoignable.
    « redirect » : `page` porte l'adresse cible (opener sans redirection automatique) ;
    app/pricing.py la revérifie (hôte, robots.txt) avant de la suivre. Seul app/pricing.py
    appelle cette fonction : connecteur « shops », robots.txt, délai par domaine et délai court."""
    request = urllib.request.Request(url, headers=request_headers(browser_ua))
    try:
        with (opener or urllib.request.urlopen)(request, timeout=timeout) as response:
            page = response.read(6_000_000).decode("utf-8", errors="replace")
            final = response.geturl() if hasattr(response, "geturl") else url
            status = getattr(response, "status", 200)
    except urllib.error.HTTPError as error:
        location = (error.headers or {}).get("Location") if 300 <= error.code < 400 else None
        if location:
            return "redirect", location, url
        return ("bloque" if error.code in (401, 403, 429, 503) else f"http_{error.code}"), "", url
    except (urllib.error.URLError, TimeoutError, OSError):
        return "injoignable", "", url
    if status == 202 or (len(page) < 20000 and _BLOCKED.search(page)):
        return "bloque", "", final  # Amazon répond 202 + page de vérification
    return "ok", page, final


# ---- domaine d'une boutique (rattachement d'une page capturée) -------------------
def shop_domain(shop):
    """Domaine d'une boutique : champ « domain », sinon hôte de l'URL (site: d'une URL Google)."""
    if shop.get("domain"):
        return shop["domain"]
    parsed = urllib.parse.urlparse(shop["url"])
    if "google." in parsed.netloc:
        found = re.search(r"site:([\w.-]+)", urllib.parse.unquote_plus(parsed.query))
        if found:
            return found.group(1)
    return parsed.netloc.removeprefix("www.")


def _tome_pattern(number):
    # « tome 5 », « T05 », « t.5 », « vol. 5 », « Tome 05 » — sans prendre « 15 » pour « 5 ».
    return re.compile(rf"(?:\b(?:tome|t|vol(?:ume)?)\.?\s*0*{number}\b)", re.I)


def isbn10_of(isbn13):
    if len(isbn13) != 13 or not isbn13.startswith("978"):
        return None
    core = isbn13[3:12]
    check = (11 - sum((10 - i) * int(d) for i, d in enumerate(core)) % 11) % 11
    return core + ("X" if check == 10 else str(check))


# Numéro entier de 10 à 17 caractères, tirets acceptés (978-2-7234-8852-5), jamais les espaces :
# ils colleraient l'ISBN au chiffre voisin (« …525 6,99 € »).
_ISBN_LIKE = re.compile(r"(?<![\dXx-])\d[\d-]{8,15}[\dXx](?![\dXx-])")


def relevant(result, isbn=None, number=None):
    """Filtre regex : l'ISBN-13 ou ISBN-10 complet, ou le numéro de tome, doit apparaître."""
    text = " ".join(str(result.get(k) or "") for k in ("title", "url", "snippet"))
    if isbn:
        found = {m.replace("-", "").upper() for m in _ISBN_LIKE.findall(text)}
        wanted = {isbn.upper(), (isbn10_of(isbn) or "").upper()} - {""}
        return bool(found & wanted)
    if number is not None:
        return bool(_tome_pattern(number).search(text))
    return True
