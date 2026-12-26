"""Outils communs du POC « sources directes » : HTTP poli, robots.txt, journal, extraction.

Règles (README du POC) : UA honnête, robots.txt lu avant toute page, >= 3 s entre deux requêtes
vers un même hôte, aucun nouvel essai sur blocage, aucun prix inventé.
"""
import datetime as dt
import gzip
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import zlib
from pathlib import Path

ICI = Path(__file__).resolve().parent
import sys as _sys
_sys.path.insert(0, str(ICI.parents[2]))   # racine MangaTrack : import en lecture seule de app/
POC = ICI.parent
UA = "MangaTrack-POC/0.1 (comparaison de prix personnelle, à la demande)"
DELAI = 3.2
TIMEOUT = 15
OFFERS = ICI / "offers.jsonl"
REQUESTS = ICI / "requests.jsonl"

_prochain = {}
_robots = {}
BLOQUES = set()          # sources bloquées : plus aucune requête


def isbns():
    return json.loads((POC / "isbns.json").read_text(encoding="utf-8"))


def maintenant():
    return dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds")


def journal(source, url, status, duree_ms, resultat, note=""):
    with REQUESTS.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"source": source, "url": url, "status_http": status, "duree_ms": duree_ms,
                            "resultat": resultat, "note": note, "date": maintenant()}, ensure_ascii=False) + "\n")


def offre(**champs):
    base = {"isbn13": None, "titre": None, "tome": None, "edition": None, "vendeur": None, "prix": None,
            "devise": None, "frais_livraison": None, "prix_total": None, "etat": "inconnu",
            "disponibilite": "inconnu", "url": None, "source": None, "methode": "page_marchande",
            "type_prix": "prix_marchand_verifie", "date_collecte": maintenant(), "date_source": None,
            "confiance": "faible", "preuve": None}
    base.update(champs)
    if base["prix"] is not None and base["prix_total"] is None and base["frais_livraison"] is not None:
        base["prix_total"] = round(base["prix"] + base["frais_livraison"], 2)
    with OFFERS.open("a", encoding="utf-8") as f:
        f.write(json.dumps(base, ensure_ascii=False) + "\n")
    return base


def _attendre(hote):
    now = time.monotonic()
    slot = max(now, _prochain.get(hote, 0.0))
    _prochain[hote] = slot + DELAI
    if slot > now:
        time.sleep(slot - now)


_SIGNES = re.compile(r"captcha|datadome|cf-chl|challenge-platform|access denied|robot check|"
                     r"px-captcha|perimeterx|incapsula|_Incapsula_Resource|are you a human", re.I)


def signature_blocage(headers, page):
    h = {k.lower(): v for k, v in (headers or {}).items()}
    sig = []
    if h.get("cf-mitigated"):
        sig.append(f"cf-mitigated={h['cf-mitigated']}")
    if "x-datadome" in h or "x-dd-b" in h or "datadome" in (h.get("set-cookie") or "").lower():
        sig.append("DataDome")
    if "akamai" in (h.get("server") or "").lower():
        sig.append("Akamai")
    if "cloudflare" in (h.get("server") or "").lower():
        sig.append("Cloudflare")
    if "x-amzn-waf-action" in h:
        sig.append("AWS WAF")
    m = _SIGNES.search(page[:60000] if page else "")
    if m:
        sig.append(f"page:{m.group(0)}")
    return ", ".join(sig)


def _decode(raw, headers):
    enc = (headers.get("Content-Encoding") or "").lower()
    if enc == "gzip":
        raw = gzip.decompress(raw)
    elif enc == "deflate":
        raw = zlib.decompress(raw)
    charset = "utf-8"
    m = re.search(r"charset=([\w-]+)", headers.get("Content-Type") or "", re.I)
    if m:
        charset = m.group(1)
    return raw.decode(charset, errors="replace")


class _SansRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_OUVREUR = urllib.request.build_opener(_SansRedirection)


def get(source, url, accept="text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8", journaliser=True):
    """(status, page, headers, url_finale, duree_ms). Aucun nouvel essai."""
    hote = urllib.parse.urlparse(url).netloc.lower()
    _attendre(hote)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept,
                                               "Accept-Language": "fr-FR,fr;q=0.9", "Accept-Encoding": "gzip"})
    t0 = time.monotonic()
    status, page, headers, final = None, "", {}, url
    try:
        with _OUVREUR.open(req, timeout=TIMEOUT) as r:
            status, headers, final = r.status, {k.lower(): v for k, v in r.headers.items()}, r.geturl()
            page = _decode(r.read(8_000_000), r.headers)
    except urllib.error.HTTPError as e:
        status, headers = e.code, {k.lower(): v for k, v in (e.headers or {}).items()}
        try:
            page = _decode(e.read(200_000), e.headers)
        except Exception:
            page = ""
    except Exception as e:  # réseau, TLS, délai
        duree = int((time.monotonic() - t0) * 1000)
        if journaliser:
            journal(source, url, None, duree, "erreur", f"{type(e).__name__}: {str(e)[:150]}")
        return None, "", {}, url, duree
    duree = int((time.monotonic() - t0) * 1000)
    return status, page, headers, final, duree


class Robots:
    """Analyse RFC 9309 : groupes par User-agent, jokers * et $, règle la plus longue gagne (Allow si égalité).
    (urllib.robotparser ignore les jokers : insuffisant pour Amazon, Leslibraires, etc.)"""

    def __init__(self, texte="", tout=None):
        self.tout = tout          # True = tout autorisé, False = tout refusé, None = règles
        self.groupes = []         # [(agents, [(allow, motif)])]
        agents, regles, en_regles = [], [], False
        for ligne in texte.splitlines():
            ligne = ligne.split("#", 1)[0].strip()
            if ":" not in ligne:
                continue
            cle, val = (x.strip() for x in ligne.split(":", 1))
            cle = cle.lower()
            if cle == "user-agent":
                if en_regles:
                    self.groupes.append((agents, regles))
                    agents, regles, en_regles = [], [], False
                agents.append(val.lower())
            elif cle in ("allow", "disallow"):
                en_regles = True
                if val:
                    regles.append((cle == "allow", val))
            else:
                en_regles = en_regles or bool(agents)
        if agents:
            self.groupes.append((agents, regles))

    def _regles(self, ua):
        produit = ua.split("/")[0].lower()
        trouve = [r for a, r in self.groupes if produit in a]
        if not trouve:
            trouve = [r for a, r in self.groupes if "*" in a]
        return [x for r in trouve for x in r]

    @staticmethod
    def _match(motif, chemin):
        rx = "^" + "".join(".*" if ch == "*" else ("$" if ch == "$" and i == len(motif) - 1 else re.escape(ch))
                           for i, ch in enumerate(motif))
        return re.match(rx, chemin) is not None

    def autorise(self, ua, url):
        if self.tout is not None:
            return self.tout
        p = urllib.parse.urlparse(url)
        chemin = (p.path or "/") + (("?" + p.query) if p.query else "")
        meilleur = None
        for allow, motif in self._regles(ua):
            if self._match(motif, chemin):
                cle = (len(motif), allow)
                if meilleur is None or cle > meilleur[0]:
                    meilleur = (cle, allow)
        return True if meilleur is None else meilleur[1]


def robots(source, url):
    """True/False/None (illisible) ; une lecture par hôte, journalisée."""
    p = urllib.parse.urlparse(url)
    racine = f"{p.scheme}://{p.netloc.lower()}"
    if racine not in _robots:
        cible = racine + "/robots.txt"
        for _ in range(5):
            status, page, headers, _, duree = get(source, cible, accept="text/plain", journaliser=False)
            if status in (301, 302, 303, 307, 308) and headers.get("location"):
                cible = urllib.parse.urljoin(cible, headers["location"])
                continue
            break
        sig = signature_blocage(headers, page if status and status >= 400 else "")
        dur = "cf-mitigated" in sig or "page:" in sig
        if status == 200 and not dur and "<html" not in page[:2000].lower():
            rp = Robots(page)
            res, note = "ok", f"{len(page.splitlines())} lignes {sig}".strip()
        elif status == 200 and "<html" in page[:2000].lower():
            rp = Robots(tout=True)
            res, note = "vide", "robots.txt renvoie une page HTML (pas de règles)"
        elif status in (401, 403):
            rp = Robots(tout=False)
            res, note = "bloque", f"robots.txt {status} {sig}"
        elif status and 400 <= status < 500:
            rp = Robots(tout=True)
            res, note = "vide", f"pas de robots.txt ({status})"
        else:
            rp = None
            res, note = ("bloque" if sig else "erreur"), f"robots.txt {status} {sig}"
        journal(source, racine + "/robots.txt", status, duree, res, note)
        _robots[racine] = rp
        (ICI / "robots").mkdir(exist_ok=True)
        (ICI / "robots" / f"{p.netloc.lower()}.txt").write_text(page[:200000] if status == 200 else f"HTTP {status}\n", encoding="utf-8")
    rp = _robots[racine]
    if rp is None:
        return None
    return rp.autorise(UA, url)


def page_autorisee(source, url, accept=None, sauts=3):
    """robots.txt puis page ; redirections suivies à la main (robots revérifié). Dict {resultat, status, page, url, duree, note}."""
    if source in BLOQUES:
        return {"resultat": "ignore", "status": None, "page": "", "url": url, "duree": 0, "note": "source bloquée"}
    ok = robots(source, url)
    if ok is None:
        journal(source, url, None, 0, "erreur", "robots.txt illisible : page non lue")
        BLOQUES.add(source)
        return {"resultat": "erreur", "status": None, "page": "", "url": url, "duree": 0, "note": "robots illisible"}
    if not ok:
        journal(source, url, None, 0, "refus_robots", "Disallow pour cet UA")
        return {"resultat": "refus_robots", "status": None, "page": "", "url": url, "duree": 0, "note": "robots"}
    status, page, headers, final, duree = get(source, url, **({"accept": accept} if accept else {}))
    if status is None:
        BLOQUES.add(source)
        return {"resultat": "erreur", "status": None, "page": "", "url": url, "duree": duree, "note": "réseau"}
    sig = signature_blocage(headers, page if (status >= 400 or status == 202 or len(page) < 30000) else "")
    if status in (401, 403, 429, 503) or status == 202 or (sig and ("page:" in sig or status >= 400)):
        res = "captcha" if "captcha" in sig.lower() else "bloque"
        journal(source, url, status, duree, res, sig or f"HTTP {status}")
        BLOQUES.add(source)
        return {"resultat": res, "status": status, "page": "", "url": final, "duree": duree, "note": sig}
    if status in (301, 302, 303, 307, 308) and headers.get("location") and sauts > 0:
        cible = urllib.parse.urljoin(url, headers["location"])
        journal(source, url, status, duree, "ok", f"redirection -> {cible[:150]}")
        r = page_autorisee(source, cible, accept, sauts - 1)
        r["duree"] += duree
        return r
    if status >= 400:
        journal(source, url, status, duree, "erreur" if status != 404 else "vide", f"HTTP {status}")
        return {"resultat": "erreur" if status != 404 else "vide", "status": status, "page": page, "url": final,
                "duree": duree, "note": f"HTTP {status}"}
    return {"resultat": "ok", "status": status, "page": page, "url": final, "duree": duree, "note": sig}


# ---- extraction données structurées (extruct : JSON-LD, microdata, RDFa, OpenGraph) -------------
def structure(page, url):
    import extruct
    try:
        return extruct.extract(page, base_url=url, syntaxes=["json-ld", "microdata", "opengraph", "rdfa"],
                               uniform=True, errors="ignore")
    except Exception as e:
        return {"erreur": str(e)}


def _walk(node):
    if isinstance(node, list):
        for x in node:
            yield from _walk(x)
    elif isinstance(node, dict):
        yield node
        for v in node.values():
            if isinstance(v, (list, dict)):
                yield from _walk(v)


def _type(n):
    t = n.get("@type")
    return " ".join(map(str, t)) if isinstance(t, list) else str(t or "")


def chiffres(s):
    return re.sub(r"[^0-9Xx]", "", str(s or "")).upper()


def nombre(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    from price_parser import Price
    p = Price.fromstring(str(v))
    return round(float(p.amount), 2) if p.amount is not None else None


def dispo(a):
    a = str(a or "")
    if not a:
        return "inconnu"
    if re.search(r"InStock|PreOrder|LimitedAvailability|OnlineOnly", a):
        return "en_stock"
    if re.search(r"OutOfStock|SoldOut|Discontinued", a):
        return "epuise"
    return "inconnu"


def etat(c):
    c = str(c or "")
    if "Used" in c or "Refurbished" in c or "Damaged" in c:
        return "occasion"
    if "New" in c:
        return "neuf"
    return "inconnu"


def produits(donnees):
    """Produits/livres schema.org (JSON-LD + microdata + RDFa) avec leurs offres."""
    res = []
    for syntaxe in ("json-ld", "microdata", "rdfa"):
        for n in _walk(donnees.get(syntaxe) or []):
            t = _type(n)
            if not re.search(r"Product|Book|IndividualProduct", t):
                continue
            offers = n.get("offers") or []
            if isinstance(offers, dict):
                offers = [offers]
            # AggregateOffer avec sous-offres
            flat = []
            for o in offers:
                if isinstance(o, dict) and isinstance(o.get("offers"), list):
                    flat.extend(x for x in o["offers"] if isinstance(x, dict))
                if isinstance(o, dict):
                    flat.append(o)
            ids = {chiffres(n.get(k)) for k in ("isbn", "gtin13", "gtin", "productID", "sku", "gtin12")} - {""}
            for ed in (n.get("workExample") or []) if isinstance(n.get("workExample"), list) else [n.get("workExample")] if isinstance(n.get("workExample"), dict) else []:
                ids |= {chiffres(ed.get(k)) for k in ("isbn", "gtin13")} - {""}
                o2 = ed.get("potentialAction", {}).get("expectsAcceptanceOf") if isinstance(ed.get("potentialAction"), dict) else None
                if isinstance(o2, dict):
                    flat.append(o2)
            res.append({"syntaxe": syntaxe, "nom": n.get("name"), "ids": ids, "url": n.get("url"), "offres": flat,
                        "brut": n})
    return res


def og(donnees):
    o = {}
    for bloc in donnees.get("opengraph") or []:
        for k, v in bloc.items():
            if isinstance(v, str):
                o[k] = v
    return o
