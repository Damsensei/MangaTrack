"""Boutiques : liens de recherche et relevé de prix à la demande.

Le relevé ne contourne aucune protection : il lit la page de résultats comme un navigateur
et n'exploite que les données produit standard (JSON-LD schema.org Product/Offer, puis
microdonnées itemprop). Une page bloquée (403/429/503, captcha) est simplement signalée.
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request

from . import config, timeutil

_JSONLD = re.compile(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', re.S | re.I)
_ITEMPROP_PRICE = re.compile(r'itemprop=["\']price["\'][^>]*content=["\']([0-9.,]+)', re.I)
_BLOCKED = re.compile(r"captcha|datadome|cf-chl|access denied|robot check", re.I)


def query_for(volume):
    parts = [volume.get("series") or ""]
    if volume.get("number") is not None:
        parts.append(f"tome {volume['number']}")
    return " ".join(parts).strip()


def links(volume, shops):
    isbn = volume.get("isbn") or ""
    query = query_for(volume)
    result = []
    for shop in shops:
        template = shop["url"]
        if "{isbn}" in template and not isbn:
            template = template.replace("{isbn}", "{query}")
        url = template.replace("{isbn}", urllib.parse.quote(isbn)).replace("{query}", urllib.parse.quote_plus(query))
        result.append({"id": shop["id"], "name": shop["name"], "condition": shop["condition"],
                       "url": url, "auto": bool(shop.get("auto"))})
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


def parse_offers(html):
    """Retourne [(prix, en_stock)] trouvés dans la page."""
    offers = []
    for block in _JSONLD.findall(html):
        try:
            data = json.loads(block.strip())
        except json.JSONDecodeError:
            continue
        for node in _walk(data):
            kind = node.get("@type")
            kind = " ".join(kind) if isinstance(kind, list) else str(kind or "")
            if "Offer" not in kind:
                continue
            price = _price(node.get("price") or node.get("lowPrice") or "")
            if price is None or price <= 0:
                continue
            availability = str(node.get("availability") or "")
            stock = None if not availability else ("InStock" in availability or "PreOrder" in availability)
            offers.append((price, stock))
    if not offers:
        offers = [(p, None) for p in (_price(v) for v in _ITEMPROP_PRICE.findall(html)) if p]
    return offers


def check(link, opener=None):
    """Relève un prix sur une page de résultats ; ne lève jamais d'exception."""
    opener = opener or urllib.request.urlopen
    request = urllib.request.Request(link["url"], headers={
        "User-Agent": config.USER_AGENT, "Accept": "text/html", "Accept-Language": "fr-FR"})
    base = {"shop": link["id"], "condition": link["condition"], "url": link["url"],
            "fetched_at": timeutil.now_iso(), "price": None, "in_stock": None}
    try:
        with opener(request, timeout=20) as response:
            html = response.read(3_000_000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as error:
        status = "bloque" if error.code in (401, 403, 429, 503) else f"http_{error.code}"
        return {**base, "status": status}
    except (urllib.error.URLError, TimeoutError, OSError):
        return {**base, "status": "injoignable"}
    offers = parse_offers(html)
    if not offers:
        return {**base, "status": "bloque" if _BLOCKED.search(html[:20000]) else "introuvable"}
    in_stock = [o for o in offers if o[1] is not False]
    price, stock = min(in_stock or offers, key=lambda o: o[0])
    return {**base, "status": "ok", "price": price, "in_stock": None if stock is None else int(stock)}
