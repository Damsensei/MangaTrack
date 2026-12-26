"""Capture de prix par le navigateur de l'utilisateur (favori « Envoyer à MangaTrack », partage PWA).

Ce n'est pas du scraping : aucune requête n'est faite par MangaTrack vers la boutique. C'est la
page que l'utilisateur consulte lui-même, dans son navigateur, qui transmet ses données produit
publiques (JSON-LD schema.org Product/Offer, balises `og:`/`product:price:amount`) en ouvrant
`/capture?…`. Cette route n'écrit rien : elle prépare un formulaire que l'utilisateur confirme ;
seule la confirmation (`POST /api/prices/capture`) enregistre un relevé (`prices.source='capture'`, v12).

Paramètres non fiables (ils viennent d'une page tierce) : longueurs bornées, https seulement,
boutique reconnue par son domaine parmi les boutiques configurées, prix 0 < p < 1000.
"""
import json
import re
import urllib.parse

from . import catalog as catalog_module, db, pricing, shops, timeutil

MAX_PRICE = 1000
_ISBN13 = re.compile(r"(?<!\d)97[89][\d-]{10,14}(?!\d)")
_ASIN = re.compile(r"/(?:dp|gp/product)/([A-Z0-9]{10})(?:[/?]|$)")
_URL = re.compile(r"https://[^\s<>\"']{4,2000}")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def clean_text(value, limit):
    return _CONTROL.sub(" ", str(value or "")).strip()[:limit]


def https_url(value):
    value = clean_text(value, 2000)
    try:
        parts = urllib.parse.urlsplit(value)
    except ValueError:
        return None
    if parts.scheme != "https" or not parts.hostname or any(c.isspace() for c in value):
        return None
    return value


def parse_price(value):
    """« 6,99 », « 6.99 € », « 1 234,50 » -> 6.99 ; None si hors 0 < p < 1000."""
    text = re.sub(r"[^\d,.]", "", str(value or ""))
    if not text:
        return None
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".") if text.rfind(",") > text.rfind(".") else text.replace(",", "")
    else:
        text = text.replace(",", ".")
    try:
        price = round(float(text), 2)
    except ValueError:
        return None
    return price if 0 < price < MAX_PRICE else None


def isbn_of(*texts):
    for text in texts:
        for found in _ISBN13.findall(str(text or "")):
            digits = found.replace("-", "")
            if len(digits) == 13:
                return digits
    return None


def asin_of(url):
    host = urllib.parse.urlsplit(url or "").hostname or ""
    if "amazon." not in host:
        return None
    found = _ASIN.search(urllib.parse.urlsplit(url).path + "/")
    return found.group(1) if found else None


def host_matches(host, domain):
    host, domain = (host or "").lower(), (domain or "").lower()
    return bool(domain) and (host == domain or host.endswith("." + domain))


def shop_for_url(url, shop_list):
    """Boutique configurée dont le domaine correspond à l'adresse (jamais MangaCollec)."""
    host = urllib.parse.urlsplit(url or "").hostname or ""
    for shop in shop_list:
        if pricing.excluded(shop):
            continue
        if host_matches(host, shops.shop_domain(shop)):
            return shop
    return None


def prepare(params, shop_list):
    """Paramètres nettoyés pour le formulaire front `#/capture` (aucune écriture)."""
    text = clean_text(params.get("text"), 500)
    url = https_url(params.get("url"))
    if not url and text:
        found = _URL.search(text)
        url = https_url(found.group(0)) if found else None
    title = clean_text(params.get("title"), 200)
    isbn = re.sub(r"[^0-9Xx]", "", str(params.get("isbn") or ""))[:13]
    if len(isbn) not in (10, 13):
        isbn = isbn_of(url, title, text) or ""
    price = parse_price(params.get("price"))
    currency = clean_text(params.get("currency"), 3).upper()
    shop = next((s for s in shop_list if s["id"] == params.get("shop")), None) or shop_for_url(url, shop_list)
    result = {"url": url, "title": title, "text": text if text and text != url else None, "isbn": isbn or None,
              "asin": asin_of(url), "price": f"{price:.2f}" if price else None,
              "currency": currency if re.fullmatch(r"[A-Z]{3}", currency) else None,
              "shop": shop["id"] if shop else None}
    return {k: v for k, v in result.items() if v}


def front_location(params, shop_list):
    return "/#/capture?" + urllib.parse.urlencode(prepare(params, shop_list))


def _find_volume(data, volume_id=None, isbn=None):
    if volume_id:
        return data.volumes.get(volume_id)
    wanted = {isbn.upper(), (shops.isbn10_of(isbn) or "").upper()} - {""}
    for volume in data.volumes.values():
        own = (volume.get("isbn") or "").upper()
        if own and (own in wanted or (shops.isbn10_of(own) or "").upper() in wanted):
            return volume
    return None


def record(volume_id=None, isbn=None, shop_id=None, price=None, url=None, condition=None):
    """Enregistre un relevé confirmé par l'utilisateur dans `prices` (+ `price_history`).

    Lève LookupError (tome introuvable) ou ValueError (boutique, adresse ou prix refusés)."""
    url = https_url(url)
    if not url:
        raise ValueError("Adresse https:// de la page produit attendue.")
    if price is None or not 0 < float(price) < MAX_PRICE:
        raise ValueError(f"Prix entre 0 et {MAX_PRICE} € attendu.")
    price = round(float(price), 2)
    with db.session() as connection:
        data = catalog_module.Catalog(connection)
        shop_list = data.settings["shops"]
        shop = shop_for_url(url, shop_list)
        if shop is None:
            raise ValueError("Adresse hors des boutiques configurées (Réglages → Boutiques).")
        if shop_id and shop_id != shop["id"]:
            raise ValueError("L'adresse n'appartient pas à la boutique indiquée.")
        volume = _find_volume(data, volume_id, re.sub(r"[^0-9Xx]", "", isbn or "") or None)
        if volume is None:
            raise LookupError("Aucun tome du catalogue avec cet identifiant ou cet ISBN.")
        condition = condition or shop.get("condition") or "neuf"
        now = timeutil.now_iso()
        connection.execute("INSERT OR REPLACE INTO prices(volume_id, shop, condition, price, in_stock, url, status, "
                           "fetched_at, source) VALUES(?,?,?,?,?,?,?,?,'capture')",
                           (volume["id"], shop["id"], condition, price, None, url, "ok", now))
        connection.execute("INSERT INTO price_history VALUES(?,?,?,?,?,?)",
                           (volume["id"], shop["id"], condition, price, None, now))
    return {"volume_id": volume["id"], "shop": shop["id"], "shop_name": shop["name"], "condition": condition,
            "price": price, "url": url, "status": "ok", "source": "capture", "fetched_at": now}


# ---- favori « Envoyer à MangaTrack » -------------------------------------------------------------
# Lecture de la page ouverte par l'utilisateur, puis ouverture de MangaTrack (navigation, pas de
# fetch : la CSP `connect-src` des boutiques ne s'applique pas). Aucun « % » dans le code (un
# favori `javascript:` est décodé comme une URL).
# Ordre de lecture du prix : données produit schema.org, balises meta, attribut itemprop="price",
# puis prix affiché des pages sans données structurées (Amazon, FNAC). ISBN : données, meta, sinon
# premier ISBN-13 du texte de la page ; ASIN tiré de l'adresse Amazon (/dp/…).
BOOKMARKLET = r"""(function(){var d=document,P=null,O=null,I='';
function T(n){var t=n&&n['@type'];return t?[].concat(t).join(' '):''}
function W(n,f){if(!n||typeof n!='object')return;if(Array.isArray(n)){n.forEach(function(i){W(i,f)});return}f(n);
['@graph','mainEntity','offers','itemOffered','workExample','hasVariant'].forEach(function(k){if(n[k])W(n[k],f)})}
d.querySelectorAll('script[type="application/ld+json"]').forEach(function(s){try{W(JSON.parse(s.textContent),function(n){var y=T(n);
if(!P&&/Product|Book/.test(y))P=n;if(!O&&/Offer/.test(y)&&(n.price!=null||n.lowPrice!=null))O=n;if(!I&&(n.gtin13||n.isbn))I=String(n.gtin13||n.isbn)})}catch(e){}});
function M(k){var e=d.querySelector('meta[property="'+k+'"],meta[name="'+k+'"]');return e?e.getAttribute('content')||'':''}
var p=O?(O.price!=null?O.price:O.lowPrice):(M('product:price:amount')||M('og:price:amount'));
var c=(O&&O.priceCurrency)||M('product:price:currency')||M('og:price:currency');
var e=d.querySelector('[itemprop="price"]');if(p==null||p===''){if(e)p=e.getAttribute('content')||e.textContent}
if(p==null||p===''){e=d.querySelector('#corePrice_feature_div .a-offscreen,#corePriceDisplay_desktop_feature_div .a-offscreen,.priceToPay .a-offscreen,#price,.f-faPriceBox__price,.userPrice');if(e){p=e.textContent;c=c||'EUR'}}
p=String(p==null?'':p).replace(/[^0-9,.]/g,'').replace(',','.');
if(!I&&!M('books:isbn')&&!M('book:isbn')){var x=(d.body.innerText||'').match(/97[89][- ]?\d[- ]?\d{2,5}[- ]?\d{2,7}[- ]?\d{1,7}[- ]?\d/);if(x)I=x[0]}
var A=(location.pathname.match(/\/(?:dp|gp\/product)\/([A-Z0-9]{10})/)||[])[1]||'';
var q=new URLSearchParams({url:location.href,title:String((P&&P.name)||M('og:title')||d.title).slice(0,200),
price:p,currency:String(c||''),asin:A,isbn:String(I||M('books:isbn')||M('book:isbn')).replace(/[^0-9Xx]/g,'')});
window.open(__ORIGIN__+'/capture?'+q.toString(),'_blank');})();"""


def bookmarklet(origin):
    code = BOOKMARKLET.replace("__ORIGIN__", json.dumps(origin)).replace("\n", "")
    return "javascript:" + code
