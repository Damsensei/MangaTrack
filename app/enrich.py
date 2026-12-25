"""Enrichissement des séries : AniList (note, popularité, tags, recommandations de la
communauté) et Wikipédia FR (résumé). API publiques officielles, sans clé, mises en cache.

AniList : https://graphql.anilist.co (limite ≈ 90 requêtes/min ; on reste à 1/s).
Wikipédia : API MediaWiki (recherche) et REST (résumé), User-Agent identifiable.
"""
import difflib
import json
import logging
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from . import catalog as catalog_module, config, connectors, db, timeutil

log = logging.getLogger("mangatrack.enrich")
ANILIST_URL = "https://graphql.anilist.co"
WIKI_API = "https://fr.wikipedia.org/w/api.php"
WIKI_SUMMARY = "https://fr.wikipedia.org/api/rest_v1/page/summary/"
CACHE_DAYS = 30
_lock = threading.Lock()
_last_call = [0.0]
state = {"running": False, "done": 0, "total": 0, "errors": 0}

ANILIST_QUERY = """
query ($search: String, $id: Int) {
  Media(search: $search, id: $id, type: MANGA) {
    id siteUrl format status countryOfOrigin volumes chapters averageScore meanScore popularity favourites
    title { romaji english native } synonyms
    startDate { year } endDate { year }
    genres tags { name rank isMediaSpoiler }
    description(asHtml: false)
    coverImage { large }
    recommendations(perPage: 15, sort: RATING_DESC) {
      nodes { rating mediaRecommendation {
        id siteUrl format countryOfOrigin averageScore popularity genres
        title { romaji english } synonyms coverImage { large } } }
    }
  }
}"""


class EnrichError(Exception):
    pass


def _throttle():
    with _lock:
        wait = 1.2 - (time.monotonic() - _last_call[0])
        if wait > 0:
            time.sleep(wait)
        _last_call[0] = time.monotonic()


def _connector(request):
    return "wikipedia" if "wikipedia.org" in request.full_url else "anilist"


def _http_json(request, opener=None):
    connector = _connector(request)
    try:
        connectors.guard(connector)
    except connectors.ConnectorDisabled as error:
        raise EnrichError(str(error)) from error
    _throttle()
    try:
        with (opener or urllib.request.urlopen)(request, timeout=20) as response:
            data = json.loads(response.read(5_000_000))
    except urllib.error.HTTPError as error:
        connectors.report(connector, False, f"HTTP {error.code}")
        raise EnrichError(f"HTTP {error.code}") from error
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
        connectors.report(connector, False, "service injoignable")
        raise EnrichError("service injoignable") from error
    connectors.report(connector, True)
    return data


def anilist_fetch(search=None, anilist_id=None, opener=None):
    variables = {"id": anilist_id} if anilist_id else {"search": search}
    request = urllib.request.Request(
        ANILIST_URL, data=json.dumps({"query": ANILIST_QUERY, "variables": variables}).encode(), method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": config.USER_AGENT})
    try:
        data = _http_json(request, opener)
    except EnrichError as error:
        if "HTTP 404" in str(error):
            return None  # AniList répond 404 quand rien ne correspond
        raise
    return (data.get("data") or {}).get("Media")


def _titles(media):
    title = media.get("title") or {}
    return [t for t in [title.get("romaji"), title.get("english"), *(media.get("synonyms") or [])] if t]


def match_score(our_title, media):
    """Similarité 0..1 entre notre titre (FR) et les titres AniList (romaji, anglais, synonymes).

    Garde-fou : si le nom de franchise (« bleach ») n'apparaît dans aucun titre AniList,
    le score est divisé par deux (évite « Bleach - Official Bootleg » ↔ un autre manga)."""
    ours = catalog_module.normalize(our_title)
    key = catalog_module.franchise_key(our_title)
    titles = [catalog_module.normalize(t) for t in _titles(media)]
    best = 0.0
    for title, other in zip(_titles(media), titles):
        if not other:
            continue
        ratio = difflib.SequenceMatcher(None, ours, other).ratio()
        if ours == other or (key and key == catalog_module.franchise_key(title)):
            ratio = max(ratio, 0.9)
        best = max(best, ratio)
    if len(key) >= 4 and not any(f" {key} " in f" {t} " for t in titles):
        best /= 2
    return round(best, 2)


def anilist_search(title, opener=None):
    """Titre complet, puis sans accents, puis nom de franchise : garde la meilleure correspondance."""
    candidates = [title, catalog_module.normalize(title), catalog_module.franchise_key(title)]
    best, best_score = None, 0.0
    for query in dict.fromkeys(c for c in candidates if c and len(c) >= 3):
        found = anilist_fetch(search=query, opener=opener)
        score = match_score(title, found) if found else 0.0
        if score > best_score:
            best, best_score = found, score
        if best_score >= 0.85:
            break
    return best


def compact(media, our_title):
    """Garde l'utile pour l'interface (le JSON brut est volumineux)."""
    if not media:
        return None
    tags = [t["name"] for t in sorted(media.get("tags") or [], key=lambda t: -t.get("rank", 0))
            if not t.get("isMediaSpoiler") and t.get("rank", 0) >= 60][:12]
    recos = []
    for node in ((media.get("recommendations") or {}).get("nodes") or []):
        rec = node.get("mediaRecommendation")
        if not rec or (node.get("rating") or 0) <= 0:
            continue
        recos.append({"anilist_id": rec["id"], "url": rec.get("siteUrl"), "rating": node["rating"],
                      "title": (rec.get("title") or {}).get("english") or (rec.get("title") or {}).get("romaji"),
                      "titles": _titles(rec), "score": rec.get("averageScore"), "popularity": rec.get("popularity"),
                      "genres": rec.get("genres") or [], "cover": (rec.get("coverImage") or {}).get("large"),
                      "format": rec.get("format"), "country": rec.get("countryOfOrigin")})
    description = re.sub(r"<[^>]+>", "", media.get("description") or "").strip()
    return {
        "anilist_id": media["id"], "url": media.get("siteUrl"), "match": match_score(our_title, media),
        "title": (media.get("title") or {}).get("romaji"), "title_en": (media.get("title") or {}).get("english"),
        "native": (media.get("title") or {}).get("native"),
        "score": media.get("averageScore"), "popularity": media.get("popularity"), "favourites": media.get("favourites"),
        "status": media.get("status"), "volumes": media.get("volumes"), "chapters": media.get("chapters"),
        "years": [(media.get("startDate") or {}).get("year"), (media.get("endDate") or {}).get("year")],
        "country": media.get("countryOfOrigin"), "format": media.get("format"),
        "genres": media.get("genres") or [], "tags": tags, "description_en": description[:1500],
        "cover": (media.get("coverImage") or {}).get("large"), "recommendations": recos,
    }


def wiki_fetch(title, opener=None):
    """Résumé Wikipédia FR : recherche « titre manga », puis résumé de la première page."""
    query = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": f"{title} manga",
                                    "srlimit": 3, "format": "json"})
    headers = {"User-Agent": config.USER_AGENT, "Accept": "application/json"}
    found = _http_json(urllib.request.Request(f"{WIKI_API}?{query}", headers=headers), opener)
    hits = ((found.get("query") or {}).get("search") or [])
    if not hits:
        return None
    key = catalog_module.normalize(catalog_module.franchise_key(title))
    page = next((h["title"] for h in hits if key and key in catalog_module.normalize(h["title"])), None)
    if not page:
        return None  # aucun résultat ne ressemble au titre : mieux vaut rien qu'une mauvaise page
    summary = _http_json(urllib.request.Request(
        WIKI_SUMMARY + urllib.parse.quote(page.replace(" ", "_")), headers=headers), opener)
    if summary.get("type") == "disambiguation":
        return None
    return {"title": summary.get("title"), "extract": summary.get("extract"),
            "url": ((summary.get("content_urls") or {}).get("desktop") or {}).get("page"),
            "thumbnail": (summary.get("thumbnail") or {}).get("source")}


def _fresh(stamp):
    return stamp and datetime.fromisoformat(stamp) > timeutil.now() - timedelta(days=CACHE_DAYS)


# ---- langue des résumés ----------------------------------------------------------------------------
LANGUAGES = ("fr", "en")


def content_language(connection=None):
    """Langue choisie pour les résumés (Paramètres › Apparence) : « fr » par défaut."""
    if connection is None:
        with db.session() as own:
            return content_language(own)
    value = db.get_setting(connection, "content_language")
    return value if value in LANGUAGES else "fr"


def synopsis(wiki, anilist, language="fr"):
    """Résumé dans la langue choisie, sans jamais basculer sur une autre langue.

    Français : Wikipédia FR. Anglais : AniList. Sans texte dans la langue choisie, `text` est None
    et `other` nomme la langue où un résumé existe (pour l'indiquer, pas pour l'afficher)."""
    candidates = {
        "fr": ((wiki or {}).get("extract"), "Wikipédia", (wiki or {}).get("url")),
        "en": ((anilist or {}).get("description_en"), "AniList", (anilist or {}).get("url")),
    }
    language = language if language in candidates else "fr"
    text, source, url = candidates[language]
    if text:
        return {"text": text, "source": source, "url": url, "lang": language, "other": None}
    other = next((code for code, (value, _, _) in candidates.items() if code != language and value), None)
    return {"text": None, "source": None, "url": None, "lang": language, "other": other}


def series_info(series_id, refresh=False, opener=None, with_wiki=True):
    """Infos enrichies d'une série (cache 30 j). Ne lève pas : les erreurs sont rapportées.

    with_wiki=False pour les traitements par lot : Wikipédia limite vite le débit (429)."""
    with db.session() as connection:
        row = connection.execute("SELECT * FROM series_info WHERE series_id=?", (series_id,)).fetchone()
        series = connection.execute("SELECT title FROM series WHERE id=?", (series_id,)).fetchone()
    if not series:
        raise EnrichError("Série inconnue.")
    title = series["title"]
    row = dict(row) if row else {"series_id": series_id, "anilist_manual": 0}
    errors = []
    if refresh or not _fresh(row.get("anilist_at")):
        try:
            if row.get("anilist_manual") and row.get("anilist_id"):
                media = anilist_fetch(anilist_id=row["anilist_id"], opener=opener)
            else:
                media = anilist_search(title, opener=opener)
            info = compact(media, title)
            if info and row.get("anilist_manual"):
                info["match"] = 1.0  # correspondance choisie par l'utilisateur
            row.update(anilist_id=info["anilist_id"] if info else None,
                       anilist_json=json.dumps(info, ensure_ascii=False) if info else None, anilist_at=timeutil.now_iso())
        except EnrichError as error:
            errors.append(f"AniList : {error}")
    if with_wiki and (refresh or not _fresh(row.get("wiki_at"))):
        try:
            wiki = wiki_fetch(title, opener)
            row.update(wiki_json=json.dumps(wiki, ensure_ascii=False) if wiki else None, wiki_at=timeutil.now_iso())
        except EnrichError as error:
            # 429 = Wikipédia demande de ralentir : on réessaiera à la prochaine ouverture.
            errors.append("Wikipédia : trop de requêtes, réessai plus tard" if "429" in str(error) else f"Wikipédia : {error}")
    with db.session() as connection:
        connection.execute(
            """INSERT OR REPLACE INTO series_info(series_id, anilist_id, anilist_json, anilist_at, anilist_manual, wiki_json, wiki_at)
               VALUES(?,?,?,?,?,?,?)""",
            (series_id, row.get("anilist_id"), row.get("anilist_json"), row.get("anilist_at"),
             row.get("anilist_manual") or 0, row.get("wiki_json"), row.get("wiki_at")))
    anilist = json.loads(row["anilist_json"]) if row.get("anilist_json") else None
    wiki = json.loads(row["wiki_json"]) if row.get("wiki_json") else None
    return {"anilist": anilist, "wiki": wiki, "synopsis": synopsis(wiki, anilist, content_language()),
            "manual": bool(row.get("anilist_manual")), "errors": errors}


def set_anilist(series_id, anilist_id):
    """Correction manuelle de la correspondance AniList (id ou null pour revenir à la recherche)."""
    with db.session() as connection:
        connection.execute(
            """INSERT INTO series_info(series_id, anilist_id, anilist_manual, anilist_at) VALUES(?,?,?,NULL)
               ON CONFLICT(series_id) DO UPDATE SET anilist_id=excluded.anilist_id,
               anilist_manual=excluded.anilist_manual, anilist_at=NULL""",
            (series_id, anilist_id, 1 if anilist_id else 0))
    return series_info(series_id, refresh=True)


def enrich_collection(limit=None):
    """Enrichit les séries de la collection jamais (ou plus) enrichies ; utilisé en tâche de fond."""
    if state["running"] or not connectors.is_enabled("anilist"):
        return False
    with db.session() as connection:
        known = {r["series_id"]: r["anilist_at"] for r in connection.execute("SELECT series_id, anilist_at FROM series_info")}
        cat = catalog_module.Catalog(connection)
        todo = [s for s in sorted(cat.collection_series) if not _fresh(known.get(s))]
    if limit:
        todo = todo[:limit]
    state.update(running=True, done=0, total=len(todo), errors=0)
    try:
        for series_id in todo:
            result = series_info(series_id, with_wiki=False)
            state["errors"] += bool(result["errors"])
            state["done"] += 1
    finally:
        state["running"] = False
    return True


def run_async(limit=None):
    if state["running"]:
        return False
    threading.Thread(target=enrich_collection, kwargs={"limit": limit}, daemon=True).start()
    return True


# ---- recommandations de la communauté --------------------------------------------------
def community_recommendations(connection):
    """« Les fans de X et Y aiment aussi Z » : agrège les recommandations AniList des séries
    de la collection, pondérées par les votes AniList et par votre note personnelle."""
    cat = catalog_module.Catalog(connection)
    ratings = {r["series_id"]: r["rating"] for r in connection.execute("SELECT series_id, rating FROM series_personal")}
    owned_titles = {catalog_module.normalize(cat.series[s]["title"]) for s in cat.collection_series if s in cat.series}
    owned_anilist = set()
    infos = {}
    rows = connection.execute("SELECT series_id, anilist_json FROM series_info WHERE anilist_json IS NOT NULL").fetchall()
    # Titre le plus court d'abord : « Bleach » avant « Bleach - Official Bootleg » ; une même
    # œuvre AniList (série + ses extras) ne compte qu'une fois.
    for row in sorted(rows, key=lambda r: len(cat.series.get(r["series_id"], {}).get("title") or "")):
        info = json.loads(row["anilist_json"])
        if (row["series_id"] in cat.collection_series and info.get("match", 0) >= 0.6
                and info["anilist_id"] not in owned_anilist):
            infos[row["series_id"]] = info
            owned_anilist.add(info["anilist_id"])
    # Rapprochement avec le catalogue MangaCollec : titre exact, sinon nom de franchise
    # (« Boruto » AniList ↔ « Boruto - Naruto Next Generations » MangaCollec).
    title_index = {catalog_module.franchise_key(s["title"]): sid for sid, s in cat.series.items()
                   if len(catalog_module.franchise_key(s["title"])) >= 4}
    title_index.update({catalog_module.normalize(s["title"]): sid for sid, s in cat.series.items()})
    found = {}
    for series_id, info in infos.items():
        rating = ratings.get(series_id)
        # Votre note (0-10) module le poids : 5 = neutre, 10 = double ; 0 = série qui ne doit
        # plus orienter les suggestions (ni poids, ni mention « recommandé par les fans de »).
        taste = 1.0 if rating is None else rating / 5
        if taste == 0:
            continue
        for rec in info.get("recommendations", []):
            if rec["anilist_id"] in owned_anilist:
                continue
            names = {catalog_module.normalize(t) for t in rec["titles"]}
            if names & owned_titles:
                continue
            entry = found.setdefault(rec["anilist_id"], {**rec, "weight": 0.0, "because": [], "series_id": None})
            entry["weight"] += min(rec["rating"], 50) * taste
            label = cat.series[series_id]["title"]
            if label not in entry["because"]:
                entry["because"].append(label)
            keys = names | {catalog_module.franchise_key(t) for t in rec["titles"]}
            entry["series_id"] = entry["series_id"] or next((title_index[n] for n in keys if n in title_index), None)
    result = sorted(found.values(), key=lambda e: (-len(e["because"]), -e["weight"]))
    for entry in result:
        entry["weight"] = round(entry["weight"], 1)
        entry["in_mangacollec"] = bool(entry["series_id"])
    return result[:120]


def taste_profile(connection):
    """Genres et thèmes dominants de la collection (pondérés par les tomes possédés)."""
    cat = catalog_module.Catalog(connection)
    genres, tags = {}, {}
    for row in connection.execute("SELECT series_id, anilist_json FROM series_info WHERE anilist_json IS NOT NULL"):
        if row["series_id"] not in cat.collection_series:
            continue
        info = json.loads(row["anilist_json"])
        if info.get("match", 0) < 0.6:
            continue
        weight = max(1, cat.owned_by_series.get(row["series_id"], 0))
        for g in info.get("genres", []):
            genres[g] = genres.get(g, 0) + weight
        for t in info.get("tags", [])[:6]:
            tags[t] = tags.get(t, 0) + weight
    top = lambda d: [{"label": k, "count": v} for k, v in sorted(d.items(), key=lambda kv: -kv[1])[:12]]  # noqa: E731
    enriched = connection.execute("SELECT COUNT(*) FROM series_info WHERE anilist_json IS NOT NULL").fetchone()[0]
    return {"genres": top(genres), "tags": top(tags), "enriched": enriched, "collection": len(cat.collection_series)}



# ---- fiche découverte (œuvre hors collection) ------------------------------------------------
_discover_cache = {}


def discover(anilist_id):
    """Descriptif d'une œuvre recommandée : résumé (Wikipédia FR si actif, sinon AniList en
    anglais), infos, où l'acheter (boutiques des Réglages), liens. Sans réseau si les
    connecteurs sont coupés : renvoie seulement ce qui est connu."""
    if anilist_id in _discover_cache:
        return _with_summary(_discover_cache[anilist_id])
    from . import shops
    info = {"anilist_id": anilist_id, "errors": []}
    try:
        media = compact(anilist_fetch(anilist_id=anilist_id), "")
    except EnrichError as error:
        media, info["errors"] = None, [str(error)]
    if not media:
        raise ValueError(info["errors"][0] if info["errors"] else "Œuvre introuvable sur AniList.")
    title = media.get("title_en") or media.get("title") or ""
    wiki = None
    if connectors.is_enabled("wikipedia"):
        try:
            wiki = wiki_fetch(title)
        except EnrichError as error:
            info["errors"].append(str(error))
    with db.session() as connection:
        shop_list = db.get_setting(connection, "shops")
        cat = catalog_module.Catalog(connection)
    known = next((s for s, row in cat.series.items()
                  if catalog_module.normalize(row["title"]) in {catalog_module.normalize(t) for t in (media.get("title"), media.get("title_en"), media.get("native")) if t}), None)
    info.update({
        "title": title, "native": media.get("native"), "cover": media.get("cover"), "score": media.get("score"),
        "status": media.get("status"), "volumes_jp": media.get("volumes"), "genres": media.get("genres") or [],
        "tags": media.get("tags") or [], "years": [y for y in media.get("years") or [] if y],
        "_texts": {"wiki": wiki, "anilist": media},
        "links": [link for link in ({"name": "Wikipédia", "url": (wiki or {}).get("url")}, {"name": "AniList", "url": media.get("url")}) if link["url"]],
        "shops": shops.links({"isbn": None, "query": f"{title} tome 1"}, shop_list),
        "series_id": known, "in_collection": known in cat.collection_series if known else False,
    })
    _discover_cache[anilist_id] = info
    return _with_summary(info)


def _with_summary(info):
    """Fiche découverte avec le résumé dans la langue choisie (calculé à chaque appel)."""
    texts = info["_texts"]
    chosen = synopsis(texts["wiki"], texts["anilist"], content_language())
    result = {k: v for k, v in info.items() if k != "_texts"}
    result.update(summary=chosen["text"] or "", summary_source=chosen["source"], summary_lang=chosen["lang"],
                  summary_other=chosen["other"])
    return result
