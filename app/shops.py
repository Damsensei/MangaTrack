"""Boutiques : liens de recherche, aperçu des résultats et relevé de prix à la demande.

Rien n'est contourné : une page bloquée (403/429/503, captcha) est signalée et le lien
direct reste proposé. Formats lus :
- « jsonld » : données produit standard schema.org (Product/Offer, ItemList), microdonnées ;
- « vinted » : cartes d'annonces rendues côté serveur (image, titre, état, prix).

Par défaut l'application s'annonce avec son propre User-Agent. Certaines boutiques
(ex. BDfugue) le refusent : l'option « browser_ua » d'une boutique, désactivée par
défaut, utilise alors un User-Agent de navigateur. C'est un choix de l'utilisateur.
"""
import html as html_lib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from . import config, timeutil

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


def links(volume, shops):
    isbn = volume.get("isbn") or ""
    query = volume.get("query") or query_for(volume)
    result = []
    for shop in shops:
        template = shop["url"]
        if "{isbn}" in template and not isbn:
            template = template.replace("{isbn}", "{query}")
        url = template.replace("{isbn}", urllib.parse.quote(isbn)).replace("{query}", urllib.parse.quote_plus(query))
        result.append({"id": shop["id"], "name": shop["name"], "condition": shop["condition"], "url": url,
                       "auto": bool(shop.get("auto")), "preview": shop.get("preview") or "",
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
            results.append({"title": html_lib.unescape(str(node["name"])), "price": price, "total": None,
                            "condition": "neuf", "image": _image(node.get("image")), "url": url,
                            "in_stock": None if stock is None else int(stock)})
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


def _fetch(url, browser_ua=False, opener=None):
    """(statut, page, url finale) ; statut ∈ ok, bloque, http_XXX, injoignable."""
    request = urllib.request.Request(url, headers={
        "User-Agent": BROWSER_UA if browser_ua else config.USER_AGENT,
        "Accept": "text/html,application/xhtml+xml", "Accept-Language": "fr-FR,fr;q=0.9"})
    try:
        with (opener or urllib.request.urlopen)(request, timeout=20) as response:
            page = response.read(6_000_000).decode("utf-8", errors="replace")
            final = response.geturl() if hasattr(response, "geturl") else url
            status = getattr(response, "status", 200)
    except urllib.error.HTTPError as error:
        return ("bloque" if error.code in (401, 403, 429, 503) else f"http_{error.code}"), "", url
    except (urllib.error.URLError, TimeoutError, OSError):
        return "injoignable", "", url
    if status == 202 or (len(page) < 20000 and _BLOCKED.search(page)):
        return "bloque", "", final  # Amazon répond 202 + page de vérification
    return "ok", page, final


def check(link, opener=None):
    """Relève un prix sur une page de résultats ; ne lève jamais d'exception."""
    base = {"shop": link["id"], "condition": link["condition"], "url": link["url"],
            "fetched_at": timeutil.now_iso(), "price": None, "in_stock": None}
    status, page, final = _fetch(link["url"], link.get("browser_ua"), opener)
    if status != "ok":
        return {**base, "status": status}
    offers = parse_offers(page)
    if not offers:
        return {**base, "status": "bloque" if _BLOCKED.search(page[:20000]) else "introuvable"}
    in_stock = [o for o in offers if o[1] is not False]
    price, stock = min(in_stock or offers, key=lambda o: o[0])
    return {**base, "url": final, "status": "ok", "price": price, "in_stock": None if stock is None else int(stock)}


def preview(link, opener=None):
    """Aperçu des résultats d'une boutique ; « lien » si la boutique n'a pas d'aperçu."""
    base = {"shop": link["id"], "name": link["name"], "condition": link["condition"], "url": link["url"],
            "results": [], "fetched_at": timeutil.now_iso()}
    if link["preview"] not in ("jsonld", "vinted"):
        return {**base, "status": "lien"}
    status, page, final = _fetch(link["url"], link["browser_ua"], opener)
    if status != "ok":
        return {**base, "status": status}
    results = parse_vinted(page) if link["preview"] == "vinted" else parse_products(page, final)
    return {**base, "url": final if link["preview"] == "jsonld" else link["url"],
            "status": "ok" if results else "aucun", "results": results}


def preview_all(link_list, opener=None):
    with ThreadPoolExecutor(max_workers=6) as pool:
        return list(pool.map(lambda link: preview(link, opener), link_list))
