"""Prix éditeur officiels : notices de dépôt légal du catalogue général de la BnF (connecteur « bnf »).

En France le prix d'un livre est fixé par l'éditeur (loi du 10 août 1981 sur le prix unique) ;
la notice BnF le donne en zone UNIMARC 010 $d (« 7,10 EUR »), avec l'ISBN en 010 $a. C'est la base
fiable des prix par défaut : prix neuf du catalogue (app/catalog.py) et valeur estimée
(app/valuation.py), avant le barème.

Relevé **par catégorie, une seule fois** : les tomes sont rangés par catégorie de prix (celles du
barème, valuation.category) et par éditeur ; pour chacune, quelques tomes témoins (SAMPLE, les plus
récents, d'éditions différentes d'abord) sont lus à la BnF. Leur médiane est le tarif de la catégorie,
sur lequel s'appuie chaque tome (catalog.bnf_tariff). Un témoin lu n'est jamais relu ; une nouvelle
catégorie (nouvel éditeur, nouveau type) est relevée au passage quotidien suivant du planificateur.
Ce relevé ne fait pas partie du relevé des prix en boutique lancé par l'utilisateur.

API publique officielle (SRU), données ouvertes ; lecture via pricing.polite_get (robots.txt,
2 s entre deux requêtes vers le même hôte, User-Agent de l'application). Résultats gardés dans
`official_prices` (migration v15) : définitif si trouvé ou absent, nouvel essai après un jour en cas d'erreur.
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
ERROR_TTL_DAYS = 1
SAMPLE = 3  # tomes témoins par (catégorie, éditeur)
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
    """Trouvé ou absent : définitif (relevé une seule fois). Erreur : nouvel essai après un jour."""
    if row["status"] in ("ok", "introuvable"):
        return True
    return row["fetched_at"] >= (now - timedelta(days=ERROR_TTL_DAYS)).isoformat()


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


def _candidates(cat):
    """{(catégorie, éditeur): [tomes]} des éditions de la collection, tomes parus avec ISBN,
    les plus récents d'abord (prix actuel)."""
    today = timeutil.today()
    groups = {}
    for edition_id in sorted(cat.collection_editions):
        edition = cat.editions[edition_id]
        group = cat.price_group(edition)
        if not group:
            continue
        for volume in cat.volumes_by_edition.get(edition_id, []):
            isbn = _digits(volume.get("isbn"))
            released = volume.get("release_date") or ""
            if len(isbn) in (10, 13) and released <= today:
                groups.setdefault(group, []).append((released, isbn, edition_id))
    for found in groups.values():
        found.sort(key=lambda c: c[0], reverse=True)
    return groups


def pending_isbns(connection, limit=BATCH_MAX, force=False):
    """ISBN témoins à lire : pour chaque (catégorie, éditeur) qui n'a pas encore SAMPLE prix
    trouvés, des tomes jamais lus (une édition différente d'abord). `force` relit les témoins."""
    cat = catalog_module.Catalog(connection)
    now = timeutil.now()
    known = {r["isbn"]: dict(r) for r in connection.execute("SELECT * FROM official_prices")}
    picked = []
    for candidates in _candidates(cat).values():
        found = [c for c in candidates if (known.get(c[1]) or {}).get("status") == "ok"]
        if force:
            picked.extend(c[1] for c in found)
        need = SAMPLE - len(found)
        if need <= 0:
            continue
        fresh = [c for c in candidates if not (known.get(c[1]) and _fresh(known[c[1]], now))]
        editions_done = {c[2] for c in found}
        first = []
        for c in fresh:  # d'abord une édition pas encore représentée
            if c[2] not in editions_done:
                first.append(c)
                editions_done.add(c[2])
        order = first + [c for c in fresh if c not in first]
        picked.extend(c[1] for c in order[:need])
    return list(dict.fromkeys(picked))[:limit]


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
    from .valuation import CATEGORIES  # import local : valuation dépend du catalogue
    with db.session() as connection:
        counts = {r["status"]: r["n"] for r in connection.execute("SELECT status, COUNT(*) AS n FROM official_prices GROUP BY status")}
        cat = catalog_module.Catalog(connection)
        tariffs = cat.bnf_tariffs()
        groups = _candidates(cat)
    rows = [{"category": key, "label": CATEGORIES[key].split(" (")[0], "publisher": publisher or None,
             "price": tariffs["pair"][(key, publisher)][0], "samples": tariffs["pair"][(key, publisher)][1]}
            for key, publisher in sorted(tariffs["pair"], key=lambda g: (list(CATEGORIES).index(g[0]), g[1]))]
    return {**job, "enabled": connectors.is_enabled(CONNECTOR), "known": counts.get("ok", 0),
            "not_found": counts.get("introuvable", 0), "tariffs": rows,
            "categories": len(groups), "categories_priced": sum(1 for g in groups if g in tariffs["pair"])}
