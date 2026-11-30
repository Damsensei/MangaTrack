"""Connecteur MangaUpdates : note de référence, statut de parution, genres (dont démographie).

API publique officielle `https://api.mangaupdates.com/v1`, lecture sans compte ni clé
(format vérifié par appels réels le 30/11/2026 : `POST /series/search`, `GET /series/{id}`).
Conditions de MangaUpdates respectées :
- crédit « Données : MangaUpdates » renvoyé avec chaque note (à afficher par le front) ;
- requêtes espacées (`DELAY` entre deux appels, une à la fois) et mises en cache (`CACHE_DAYS`) ;
- User-Agent de l'application, aucune donnée personnelle envoyée (seulement le titre cherché).

Connecteur `mangaupdates` désactivé par défaut (app/connectors.py) : rien n'est appelé tant que
l'utilisateur ne l'a pas activé. Cache : table `book_info` (v10), clé `mangaupdates:<série>`,
`currency` NULL (jamais lue comme prix par app/valuation.py, qui exige `currency='EUR'`).
"""
import difflib
import json
import re
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta

from . import catalog as catalog_module, config, connectors, db, demographics, timeutil

API = "https://api.mangaupdates.com/v1"
SOURCE = "mangaupdates"
CREDIT = "Données : MangaUpdates"
CACHE_DAYS = 30          # note trouvée (les conditions demandent un cache ; ≥ 7 jours)
MISS_DAYS = 7            # aucune correspondance : nouvel essai après 7 jours
DELAY = 1.0              # secondes entre deux requêtes
MIN_SCORE = 0.72         # similarité minimale pour retenir un résultat
SKIPPED_TYPES = ("doujinshi",)
_lock = threading.Lock()
_last = [0.0]

# Statut de parution MangaUpdates (« 15 Volumes (Hiatus) ») -> code commun aux sources.
STATUS_CODES = {"ongoing": "en_cours", "complete": "termine", "completed": "termine", "hiatus": "pause",
                "cancelled": "arrete", "canceled": "arrete", "discontinued": "arrete", "axed": "arrete"}
STATUS_LABELS = {"en_cours": "En cours", "termine": "Terminé", "pause": "En pause", "arrete": "Arrêté",
                 "a_paraitre": "À paraître"}


class MangaUpdatesError(Exception):
    pass


# ---- cache (book_info) -------------------------------------------------------------------------
def cache_get(key):
    with db.session() as connection:
        row = connection.execute("SELECT status, payload, fetched_at FROM book_info WHERE isbn=?", (key,)).fetchone()
    if not row:
        return None
    try:
        payload = json.loads(row["payload"]) if row["payload"] else None
    except ValueError:
        payload = None
    return {"status": row["status"], "payload": payload, "fetched_at": row["fetched_at"]}


def cache_put(key, source, status, payload):
    with db.session() as connection:
        connection.execute(
            "INSERT OR REPLACE INTO book_info(isbn, source, status, price, currency, payload, fetched_at) "
            "VALUES(?,?,?,NULL,NULL,?,?)",
            (key, source, status, json.dumps(payload, ensure_ascii=False) if payload is not None else None,
             timeutil.now_iso()))


def fresh(entry, days):
    if not entry or not entry.get("fetched_at"):
        return False
    try:
        return datetime.fromisoformat(entry["fetched_at"]) > timeutil.now() - timedelta(days=days)
    except ValueError:
        return False


# ---- réseau ----------------------------------------------------------------------------------------
def _throttle():
    with _lock:
        wait = DELAY - (time.monotonic() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.monotonic()


def _call(path, body=None, opener=None):
    """Appel JSON gardé par le connecteur ; lève ConnectorDisabled ou MangaUpdatesError."""
    connectors.guard(SOURCE)
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        API + path, data=data, method="POST" if data is not None else "GET",
        headers={"User-Agent": config.USER_AGENT, "Accept": "application/json", "Content-Type": "application/json"})
    _throttle()
    try:
        with (opener or urllib.request.urlopen)(request, timeout=15) as response:
            result = json.loads(response.read(3_000_000))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            connectors.report(SOURCE, True)
            return None
        connectors.report(SOURCE, False, f"HTTP {error.code}")
        raise MangaUpdatesError(f"HTTP {error.code}") from error
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
        connectors.report(SOURCE, False, "service injoignable")
        raise MangaUpdatesError("service injoignable") from error
    connectors.report(SOURCE, True)
    return result


def search(title, opener=None):
    found = _call("/series/search", {"search": title[:200], "perpage": 10}, opener)
    return (found or {}).get("results") or []


def series_detail(mu_id, opener=None):
    return _call(f"/series/{int(mu_id)}", None, opener)


# ---- correspondance --------------------------------------------------------------------------------
def similarity(ours, other):
    ours, other = catalog_module.normalize(ours), catalog_module.normalize(other)
    if not ours or not other:
        return 0.0
    if ours == other:
        return 1.0
    ratio = difflib.SequenceMatcher(None, ours, other).ratio()
    # Titre français court contenu dans le titre d'origine (« Frieren » / « Sousou no Frieren ») :
    # correspondance plausible, départagée par l'ordre de pertinence de MangaUpdates et l'année.
    if len(ours) >= 4 and f" {ours} " in f" {other} ":
        ratio = max(ratio, 0.8)
    return ratio


def _year(value):
    try:
        return int(str(value)[:4])
    except (TypeError, ValueError):
        return None


def best_match(title, results, year=None):
    """Meilleur résultat : similarité du titre (titre principal ou titre alternatif trouvé,
    `hit_title`), malus si l'œuvre est postérieure à notre première parution, doujinshi exclus."""
    best, best_score = None, 0.0
    for item in results:
        record = item.get("record") or {}
        if str(record.get("type") or "").lower() in SKIPPED_TYPES or not record.get("series_id"):
            continue
        score = max(similarity(title, item.get("hit_title") or ""), similarity(title, record.get("title") or ""))
        found_year = _year(record.get("year"))
        if year and found_year and found_year > year:
            score -= 0.15  # une traduction française ne paraît pas avant l'original
        if score > best_score:
            best, best_score = item, score
    return (best, round(best_score, 2)) if best_score >= MIN_SCORE else (None, round(best_score, 2))


def status_code(text, completed=None):
    found = re.search(r"\(([^)]+)\)", text or "")
    code = STATUS_CODES.get((found.group(1) if found else "").strip().lower())
    if code is None and completed:
        code = "termine"
    return code


def demographic_hint(labels):
    """Code de démographie si un seul libellé en est une (« Shounen » -> shonen), sinon None."""
    found = {demographics.normalize_value(label) for label in labels or ()} - {None, "autre"}
    return found.pop() if len(found) == 1 else None


def compact(record, detail, match):
    detail = detail or {}
    genres = [g.get("genre") for g in (detail.get("genres") or record.get("genres") or []) if g.get("genre")]
    rating = detail.get("bayesian_rating", record.get("bayesian_rating"))
    status_text = detail.get("status")
    status = status_code(status_text, detail.get("completed"))
    return {
        "source": SOURCE, "credit": CREDIT, "id": record.get("series_id"),
        "title": detail.get("title") or record.get("title"), "year": _year(detail.get("year") or record.get("year")),
        "url": detail.get("url") or record.get("url"),
        "rating": round(float(rating), 2) if rating not in (None, "") else None, "scale": 10,
        "votes": detail.get("rating_votes", record.get("rating_votes")),
        "status": status, "status_label": STATUS_LABELS.get(status), "status_detail": status_text,
        "genres": genres, "demographic_hint": demographic_hint(genres),
        "authors": [{"name": a.get("name"), "role": a.get("type")} for a in detail.get("authors") or [] if a.get("name")][:10],
        "match": match,
    }


def lookup(series_id, title, year=None, refresh=False, offline=False, opener=None):
    """Fiche MangaUpdates d'une série : cache, sinon recherche (titre complet puis franchise) + détail.

    Retour : dict compact, ou None (introuvable). `offline=True` : cache seulement, jamais de réseau.
    Lève ConnectorDisabled (inactif) ou MangaUpdatesError (réseau) si un appel était nécessaire."""
    key = f"{SOURCE}:{series_id}"
    cached = cache_get(key)
    if cached and not refresh and fresh(cached, CACHE_DAYS if cached["status"] == "ok" else MISS_DAYS):
        return cached["payload"] if cached["status"] == "ok" else None
    if offline:
        return cached["payload"] if cached and cached["status"] == "ok" else None
    best, score = None, 0.0
    for query in dict.fromkeys(q for q in (title, catalog_module.franchise_key(title)) if q and len(q) >= 2):
        candidate, candidate_score = best_match(title, search(query, opener), year)
        if candidate and candidate_score > score:
            best, score = candidate, candidate_score
        if score >= 0.9:
            break
    if not best:
        cache_put(key, SOURCE, "introuvable", None)
        return None
    record = best["record"]
    detail = series_detail(record["series_id"], opener)
    info = compact(record, detail, score)
    cache_put(key, SOURCE, "ok", info)
    return info
