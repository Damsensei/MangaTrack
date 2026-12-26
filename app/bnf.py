"""Prix éditeur officiels : notices de dépôt légal du catalogue général de la BnF (connecteur « bnf »).

En France le prix d'un livre est fixé par l'éditeur (loi du 10 août 1981 sur le prix unique) ;
la notice BnF le donne en zone UNIMARC 010 $d (« 7,10 EUR »), avec l'ISBN en 010 $a. C'est la base
fiable des prix par défaut : prix neuf du catalogue (app/catalog.py) et valeur estimée
(app/valuation.py), avant toute estimation.

API publique officielle (SRU), données ouvertes ; lecture via pricing.polite_get (robots.txt,
2 s entre deux requêtes vers le même hôte, User-Agent de l'application). Résultats gardés dans
`official_prices` (migration v15) : 6 mois si trouvé, 30 jours si absent, 1 jour en cas d'erreur.
"""
import html as html_lib
import logging
import re
import threading
import urllib.parse
from datetime import timedelta

from . import catalog as catalog_module, connectors, db, pricing, timeutil

log = logging.getLogger("mangatrack.bnf")

CONNECTOR = "bnf"
SRU = "https://catalogue.bnf.fr/api/SRU"
TTL_DAYS = {"ok": 180, "introuvable": 30}
ERROR_TTL_DAYS = 1
BATCH_MAX = 500
_PRICE = re.compile(r"(\d{1,4}(?:[.,]\d{1,2})?)\s*(?:EUR\b|euros?\b|€)", re.I)
_FIELD = re.compile(r'<mxc:datafield[^>]*tag="(\d{3})"[^>]*>(.*?)</mxc:datafield>', re.S)
_SUB = re.compile(r'<mxc:subfield[^>]*code="(\w)"[^>]*>(.*?)</mxc:subfield>', re.S)


def _digits(isbn):
    return re.sub(r"[^0-9Xx]", "", str(isbn or "")).upper()


def query_url(isbn):
    params = {"version": "1.2", "operation": "searchRetrieve", "query": f'bib.isbn all "{_digits(isbn)}"',
              "recordSchema": "unimarcxchange", "maximumRecords": "5"}
    return SRU + "?" + urllib.parse.urlencode(params)


def parse_price(text):
    """« 7,10 EUR », « Prix : 6.95 € » → 7.1 / 6.95 ; None sans montant en euros."""
    match = _PRICE.search(html_lib.unescape(text or ""))
    if not match:
        return None
    value = round(float(match.group(1).replace(",", ".")), 2)
    return value if 0 < value <= 1000 else None


def parse_records(xml, isbn):
    """(statut, fiche) : notice dont l'ISBN (010 $a) correspond, avec son prix (010 $d)."""
    wanted = {_digits(isbn), _digits(pricing.shops.isbn10_of(_digits(isbn)) or "")} - {""}
    found_without_price = None
    for record in xml.split("<srw:record>")[1:]:
        fields = {}
        for tag, body in _FIELD.findall(record):
            fields.setdefault(tag, []).append({code: html_lib.unescape(value).strip() for code, value in _SUB.findall(body)})
        for f010 in fields.get("010", []):
            if _digits(f010.get("a")) not in wanted:
                continue
            title_field = (fields.get("200") or [{}])[0]
            title = " — ".join(p for p in (title_field.get("a"), title_field.get("h")) if p) or None
            price = parse_price(f010.get("d"))
            card = {"price": price, "currency": "EUR" if price else None, "title": title,
                    "url": f"https://catalogue.bnf.fr/rechercher.do?motRecherche={_digits(isbn)}"}
            if price:
                return "ok", card
            found_without_price = found_without_price or card
    return "introuvable", found_without_price


def fetch(isbn, opener=None, polite=None):
    """{status, card, detail} ; une requête (robots.txt et délai de politesse compris)."""
    got = pricing.polite_get(query_url(isbn), opener=opener, polite=polite, timeout=pricing.TIMEOUT)
    if got["status"] != "ok":
        return {"status": got["status"], "card": None, "detail": got["detail"]}
    if "searchRetrieveResponse" not in got["page"]:
        return {"status": "erreur", "card": None, "detail": "Réponse BnF inattendue."}
    status, card = parse_records(got["page"], isbn)
    return {"status": status, "card": card, "detail": None}


def _fresh(row, now):
    days = TTL_DAYS.get(row["status"], ERROR_TTL_DAYS)
    return row["fetched_at"] >= (now - timedelta(days=days)).isoformat()


def official_price(isbn, refresh=False, opener=None, polite=None):
    """Prix éditeur d'un ISBN : cache, sinon BnF si le connecteur est actif.
    `refresh` : None = jamais de réseau ; False = si absent ou périmé ; True = toujours."""
    isbn = _digits(isbn)
    if len(isbn) not in (10, 13):
        return {"status": "introuvable", "detail": "ISBN absent ou invalide.", "cached": False}
    with db.session() as connection:
        row = connection.execute("SELECT * FROM official_prices WHERE isbn=?", (isbn,)).fetchone()
    enabled = connectors.is_enabled(CONNECTOR)
    if refresh is None or not enabled or (refresh is False and row and _fresh(row, timeutil.now())):
        if row:
            return {**dict(row), "cached": True}
        return {"status": "desactive" if not enabled else "non_releve", "cached": False}
    found = fetch(isbn, opener, polite)
    connectors.report(CONNECTOR, found["status"] in ("ok", "introuvable"), found["detail"])
    card = found["card"] or {}
    now = timeutil.now_iso()
    with db.session() as connection:
        # Une erreur passagère ne remplace jamais un prix déjà trouvé.
        if found["status"] in ("ok", "introuvable") or row is None or row["status"] != "ok":
            connection.execute(
                "INSERT OR REPLACE INTO official_prices(isbn, source, status, price, currency, title, url, fetched_at) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (isbn, "bnf", found["status"], card.get("price"), card.get("currency"), card.get("title"), card.get("url"), now))
    return {"isbn": isbn, "source": "bnf", "status": found["status"], "price": card.get("price"),
            "currency": card.get("currency"), "title": card.get("title"), "url": card.get("url"),
            "detail": found["detail"], "fetched_at": now, "cached": False}


# ---- relevé groupé (tâche de fond) ---------------------------------------------------------
_lock = threading.Lock()
_job = {"running": False, "started_at": None, "finished_at": None, "total": 0, "done": 0, "ok": 0,
        "missing": 0, "errors": 0, "error": None}


def pending_isbns(connection, limit=BATCH_MAX, force=False):
    """ISBN des tomes des éditions de la collection (possédés, manquants, à paraître) sans prix
    officiel à jour ; possédés d'abord."""
    cat = catalog_module.Catalog(connection)
    now = timeutil.now()
    known = {r["isbn"]: r for r in connection.execute("SELECT * FROM official_prices")}
    owned, others = [], []
    for edition_id in cat.collection_editions:
        for volume in cat.volumes_by_edition.get(edition_id, []):
            isbn = _digits(volume.get("isbn"))
            if len(isbn) not in (10, 13):
                continue
            row = known.get(isbn)
            if not force and row and _fresh(row, now):
                continue
            (owned if volume["id"] in cat.possessions else others).append(isbn)
    return list(dict.fromkeys(owned + others))[:limit]


def refresh_all(force=False, limit=BATCH_MAX, opener=None, polite=None, progress=None):
    with db.session() as connection:
        isbns = pending_isbns(connection, limit, force)
    summary = {"total": len(isbns), "ok": 0, "missing": 0, "errors": 0}
    for isbn in isbns:
        found = official_price(isbn, refresh=True, opener=opener, polite=polite)
        key = "ok" if found["status"] == "ok" else "missing" if found["status"] == "introuvable" else "errors"
        summary[key] += 1
        if progress:
            progress(summary)
    return summary


def start(force=False):
    """Lance le relevé en tâche de fond ; RuntimeError si déjà en cours, ConnectorDisabled si inactif."""
    connectors.guard(CONNECTOR)
    with _lock:
        if _job["running"]:
            raise RuntimeError("Un relevé des prix éditeur est déjà en cours.")
        _job.update(running=True, started_at=timeutil.now_iso(), finished_at=None, total=0, done=0, ok=0,
                    missing=0, errors=0, error=None)

    def progress(summary):
        with _lock:
            _job.update(total=summary["total"], done=summary["ok"] + summary["missing"] + summary["errors"],
                        ok=summary["ok"], missing=summary["missing"], errors=summary["errors"])

    def run():
        try:
            summary = refresh_all(force, progress=progress)
            with _lock:
                _job["total"] = summary["total"]
        except Exception as error:  # noqa: BLE001 - la tâche ne doit jamais tuer le serveur
            log.exception("Relevé des prix éditeur interrompu")
            with _lock:
                _job["error"] = str(error)[:200]
        finally:
            with _lock:
                _job.update(running=False, finished_at=timeutil.now_iso())

    threading.Thread(target=run, name="bnf-prices", daemon=True).start()
    return status()


def status():
    with _lock:
        job = dict(_job)
    with db.session() as connection:
        counts = {r["status"]: r["n"] for r in connection.execute("SELECT status, COUNT(*) AS n FROM official_prices GROUP BY status")}
    return {**job, "enabled": connectors.is_enabled(CONNECTOR), "known": counts.get("ok", 0),
            "not_found": counts.get("introuvable", 0)}
