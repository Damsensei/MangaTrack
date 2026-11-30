"""Fiche série enrichie : note de référence, casting, liens externes et concordance MangaCollec.

- Note de référence (« IMDb du manga ») : MangaUpdates (`bayesian_rating`, /10) en priorité,
  AniList (`averageScore` /100 ramené sur 10) en repli ; toujours avec sa source et son crédit,
  jamais mélangée à la note personnelle. Les deux connecteurs sont désactivés par défaut.
- Casting : auteurs locaux (tables `tasks`/`authors`) + staff et personnages AniList si actif.
- Liens externes : liens de recherche construits depuis le titre ou l'ISBN ; aucune page tierce
  n'est lue (Manga-Sanctuary : lien seulement, ses CGU interdisent la reprise du contenu).
- Concordance : valeurs locales (corrections comprises) comparées aux données MangaCollec déjà
  synchronisées en base (aucun appel réseau).

Étude et décisions : docs/RECHERCHE-SOURCES-4.1.md, docs/DECISIONS.md (30/11/2026).
"""
import json
import urllib.parse
import urllib.request

from . import catalog as catalog_module, config, connectors, db, enrich, mangaupdates, overrides

ANILIST_SOURCE = "anilist"
ANILIST_CREDIT = "Données : AniList"
CAST_LIMIT = 25
ANILIST_STATUS = {"RELEASING": "en_cours", "FINISHED": "termine", "HIATUS": "pause", "CANCELLED": "arrete",
                  "NOT_YET_RELEASED": "a_paraitre"}
STATUS_LABELS = mangaupdates.STATUS_LABELS

# Requête AniList complémentaire (note, tags « Demographic » sans filtre de rang, casting).
# Format vérifié par un appel réel le 30/11/2026.
ANILIST_EXTRA_QUERY = """
query ($id: Int) {
  Media(id: $id, type: MANGA) {
    id siteUrl status averageScore meanScore
    stats { scoreDistribution { score amount } }
    genres tags { name category rank isMediaSpoiler }
    staff(perPage: 25, sort: [RELEVANCE, ID]) { edges { role node { id siteUrl name { full native } image { medium } } } }
    characters(perPage: 25, sort: [ROLE, RELEVANCE, ID]) { edges { role node { id siteUrl name { full native } image { medium } } } }
  }
}"""


class SeriesNotFound(LookupError):
    pass


# ---- série locale ---------------------------------------------------------------------------------
def series_row(series_id):
    """{id, title (corrigé), year (première parution FR connue)} ; lève SeriesNotFound."""
    with db.session() as connection:
        row = connection.execute("SELECT * FROM series WHERE id=?", (series_id,)).fetchone()
        if not row:
            raise SeriesNotFound("Série inconnue.")
        fixes = overrides.load(connection)
        row = overrides.apply(dict(row), "series", fixes)
        first = connection.execute(
            """SELECT MIN(v.release_date) FROM volumes v JOIN editions e ON e.id = v.edition_id
               WHERE e.series_id=? AND v.release_date > '1900'""", (series_id,)).fetchone()[0]
    return {"id": row["id"], "title": row.get("title") or "", "year": int(first[:4]) if first else None}


# ---- AniList (repli et casting) ------------------------------------------------------------------
def _anilist_id(series_id, offline, opener):
    with db.session() as connection:
        row = connection.execute("SELECT anilist_id FROM series_info WHERE series_id=?", (series_id,)).fetchone()
    if row and row["anilist_id"]:
        return row["anilist_id"]
    if offline:
        return None
    # Pas encore de correspondance : même recherche que l'enrichissement (cache 30 j, correction manuelle respectée).
    info = enrich.series_info(series_id, opener=opener, with_wiki=False)
    if info.get("errors") and not info.get("anilist"):
        raise enrich.EnrichError("; ".join(info["errors"]))
    return (info.get("anilist") or {}).get("anilist_id")


def _person(edge, role_key="role"):
    node = edge.get("node") or {}
    name = node.get("name") or {}
    return {"name": name.get("full") or name.get("native"), "native": name.get("native"), "role": edge.get(role_key),
            "image": (node.get("image") or {}).get("medium"), "url": node.get("siteUrl")}


def anilist_compact(media):
    if not media:
        return None
    score = media.get("averageScore") or media.get("meanScore")
    votes = sum(int(s.get("amount") or 0) for s in ((media.get("stats") or {}).get("scoreDistribution") or []))
    demographic_tags = [t["name"] for t in media.get("tags") or [] if t.get("category") == "Demographic" and t.get("name")]
    status = ANILIST_STATUS.get(media.get("status"))
    return {
        "source": ANILIST_SOURCE, "credit": ANILIST_CREDIT, "id": media.get("id"), "url": media.get("siteUrl"),
        "rating": round(score / 10, 1) if score else None, "scale": 10, "votes": votes or None,
        "status": status, "status_label": STATUS_LABELS.get(status), "genres": media.get("genres") or [],
        "demographic_tags": demographic_tags, "demographic_hint": mangaupdates.demographic_hint(demographic_tags),
        "staff": [_person(e) for e in ((media.get("staff") or {}).get("edges") or [])][:CAST_LIMIT],
        "characters": [_person(e) for e in ((media.get("characters") or {}).get("edges") or [])][:CAST_LIMIT],
    }


def anilist_details(series_id, refresh=False, offline=False, opener=None):
    """Note, tags « Demographic » et casting AniList (cache `book_info`, clé `anilist:<série>`).

    None si rien n'est trouvé. Lève EnrichError (inactif ou réseau) si un appel était nécessaire."""
    key = f"{ANILIST_SOURCE}:{series_id}"
    cached = mangaupdates.cache_get(key)
    anilist_id = _anilist_id(series_id, True, opener)
    usable = cached and cached["status"] == "ok" and cached["payload"] and (
        anilist_id is None or cached["payload"].get("id") == anilist_id)  # correspondance AniList corrigée : cache périmé
    if usable and (offline or (not refresh and mangaupdates.fresh(cached, enrich.CACHE_DAYS))):
        return cached["payload"]
    if offline:
        return None
    anilist_id = anilist_id or _anilist_id(series_id, False, opener)
    if not anilist_id:
        return None
    request = urllib.request.Request(
        enrich.ANILIST_URL, method="POST",
        data=json.dumps({"query": ANILIST_EXTRA_QUERY, "variables": {"id": int(anilist_id)}}).encode(),
        headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": config.USER_AGENT})
    data = enrich._http_json(request, opener)  # garde du connecteur, débit limité, état de santé
    info = anilist_compact((data.get("data") or {}).get("Media"))
    if info:
        mangaupdates.cache_put(key, ANILIST_SOURCE, "ok", info)
    return info


# ---- note de référence ----------------------------------------------------------------------------
EMPTY = {"rating": None, "votes": None, "scale": 10, "source": None, "credit": None, "url": None, "status": None,
         "status_label": None, "status_detail": None, "genres": [], "demographic_hint": None}


def _reference_view(info):
    view = {k: info.get(k, EMPTY[k]) for k in EMPTY}
    view["status_label"] = view["status_label"] or STATUS_LABELS.get(view["status"])
    view["title"] = info.get("title")
    return view


def series_reference(series_row, refresh=False, offline=False, opener=None):
    """Note de référence d'une série : MangaUpdates, puis AniList en repli.

    `series_row` : dict avec au moins `id` et `title` (facultatif : `year`).
    `offline=True` : cache seulement, aucun appel réseau (ex. détection démographique à l'affichage).
    Retour : {rating, votes, scale, source, credit, url, status, status_label, genres,
    demographic_hint, title, available, errors} ; ne lève pas (erreurs dans `errors`).
    Un connecteur désactivé n'est pas consulté, même si un ancien résultat est en cache."""
    errors, fallback = [], None
    if connectors.is_enabled(mangaupdates.SOURCE):
        try:
            info = mangaupdates.lookup(series_row["id"], series_row.get("title") or "", series_row.get("year"),
                                       refresh=refresh, offline=offline, opener=opener)
        except (connectors.ConnectorDisabled, mangaupdates.MangaUpdatesError) as error:
            errors.append(f"MangaUpdates : {error}")
            info = mangaupdates.lookup(series_row["id"], series_row.get("title") or "", offline=True)
        if info and info.get("rating") is not None:
            return {**_reference_view(info), "available": True, "errors": errors}
        fallback = info
    if connectors.is_enabled(ANILIST_SOURCE):
        try:
            info = anilist_details(series_row["id"], refresh=refresh, offline=offline, opener=opener)
        except enrich.EnrichError as error:
            errors.append(f"AniList : {error}")
            info = anilist_details(series_row["id"], offline=True)
        if info and info.get("rating") is not None:
            view = _reference_view(info)
            if fallback and fallback.get("demographic_hint"):
                view["demographic_hint"] = fallback["demographic_hint"]  # MangaUpdates reste prioritaire
            return {**view, "available": True, "errors": errors}
    if fallback:
        return {**_reference_view(fallback), "available": True, "errors": errors}
    reason = None if errors else (
        "Aucune source de note active (Réglages → Sources : MangaUpdates ou AniList)."
        if not (connectors.is_enabled(mangaupdates.SOURCE) or connectors.is_enabled(ANILIST_SOURCE))
        else "Série non trouvée dans les sources actives.")
    return {**EMPTY, "title": None, "available": False, "reason": reason, "errors": errors}


# ---- casting --------------------------------------------------------------------------------------
def casting(series_id, refresh=False, offline=False, opener=None):
    with db.session() as connection:
        data = catalog_module.Catalog(connection)
        if series_id not in data.series:
            raise SeriesNotFound("Série inconnue.")
        authors, seen = [], set()
        for author_id, job in data.series_authors.get(series_id, []):
            name = data.authors.get(author_id)
            if name and (name, job) not in seen:
                seen.add((name, job))
                authors.append({"name": name, "role": job or None})
    result = {"authors": authors, "staff": [], "characters": [], "source": None, "credit": None, "url": None,
              "errors": []}
    if connectors.is_enabled(ANILIST_SOURCE):
        try:
            info = anilist_details(series_id, refresh=refresh, offline=offline, opener=opener)
        except enrich.EnrichError as error:
            result["errors"].append(f"AniList : {error}")
            info = anilist_details(series_id, offline=True)
        if info:
            result.update(staff=info["staff"], characters=info["characters"], source=ANILIST_SOURCE,
                          credit=ANILIST_CREDIT, url=info.get("url"))
    return result


# ---- liens externes -------------------------------------------------------------------------------
def _q(text):
    return urllib.parse.quote_plus(text or "")


def external_links(series_id):
    """Fiches et recherches sur les bases externes ; aucune requête n'est faite vers ces sites."""
    row = series_row(series_id)
    title = row["title"]
    with db.session() as connection:
        isbn_row = connection.execute(
            """SELECT v.isbn FROM volumes v JOIN editions e ON e.id = v.edition_id
               WHERE e.series_id=? AND v.isbn IS NOT NULL AND v.isbn <> '' ORDER BY v.number LIMIT 1""",
            (series_id,)).fetchone()
        external = connection.execute(
            "SELECT external_id FROM external_ids WHERE entity='series' AND entity_id=? AND source='mangacollec'",
            (series_id,)).fetchone()
        info = connection.execute("SELECT anilist_id FROM series_info WHERE series_id=?", (series_id,)).fetchone()
    isbn = isbn_row["isbn"] if isbn_row else None
    links = []
    mangacollec_id = external["external_id"] if external else (None if series_id.startswith("local-") else series_id)
    if mangacollec_id and connectors.is_enabled("mangacollec"):
        links.append({"id": "mangacollec", "name": "MangaCollec", "kind": "fiche",
                      "url": f"{config.MANGACOLLEC_BASE}/series/{urllib.parse.quote(mangacollec_id)}"})
    mu = mangaupdates.cache_get(f"{mangaupdates.SOURCE}:{series_id}") if connectors.is_enabled(mangaupdates.SOURCE) else None
    mu_url = ((mu or {}).get("payload") or {}).get("url") if mu and mu["status"] == "ok" else None
    links.append({"id": "mangaupdates", "name": "MangaUpdates", "kind": "fiche" if mu_url else "recherche",
                  "url": mu_url or f"https://www.mangaupdates.com/site/search/result?search={_q(title)}"})
    anilist_id = info["anilist_id"] if info and connectors.is_enabled(ANILIST_SOURCE) else None
    links.append({"id": "anilist", "name": "AniList", "kind": "fiche" if anilist_id else "recherche",
                  "url": f"https://anilist.co/manga/{int(anilist_id)}" if anilist_id
                  else f"https://anilist.co/search/manga?search={urllib.parse.quote(title)}"})
    links.append({"id": "manga-sanctuary", "name": "Manga-Sanctuary", "kind": "recherche",
                  "url": f"https://www.manga-sanctuary.com/recherche.php?type=tout&keywords={_q(title)}",
                  "note": "Lien seulement : les conditions du site interdisent la reprise de son contenu."})
    links.append({"id": "bedetheque", "name": "Bédéthèque", "kind": "recherche",
                  "url": f"https://www.bedetheque.com/search/tout?RechTexte={_q(isbn or title)}&RechWhere=7"})
    links.append({"id": "manga-news", "name": "Manga-News", "kind": "recherche",
                  "url": f"https://www.manga-news.com/index.php/recherche/?q={_q(title)}"})
    return {"series_id": series_id, "title": title, "isbn": isbn, "links": links}


# ---- concordance MangaCollec -----------------------------------------------------------------------
def _field(field, label, local, remote, **where):
    return {"field": field, "label": label, **where, "local": local, "remote": remote, "same": local == remote}


def concordance(series_id):
    """Compare les valeurs affichées (corrections comprises) aux données MangaCollec synchronisées."""
    with db.session() as connection:
        raw_series = connection.execute("SELECT * FROM series WHERE id=?", (series_id,)).fetchone()
        if not raw_series:
            raise SeriesNotFound("Série inconnue.")
        if not connectors.is_enabled("mangacollec", connection):
            return {"available": False, "source": "mangacollec", "reason": "Connecteur MangaCollec inactif."}
        if series_id.startswith(overrides.LOCAL):
            return {"available": False, "source": "mangacollec", "reason": "Série créée dans MangaTrack : aucune fiche MangaCollec."}
        fixes = overrides.load(connection)
        publishers = {r["id"]: r["title"] for r in connection.execute("SELECT id, title FROM publishers")}
        editions = [dict(r) for r in connection.execute("SELECT * FROM editions WHERE series_id=? ORDER BY id", (series_id,))]
        volumes = {}
        for edition in editions:
            volumes[edition["id"]] = [dict(r) for r in connection.execute(
                "SELECT * FROM volumes WHERE edition_id=? ORDER BY number, id", (edition["id"],))]
    fields = []
    local_series = overrides.apply(dict(raw_series), "series", fixes)
    fields.append(_field("title", "Titre", local_series.get("title"), raw_series["title"], entity="series", id=series_id))
    for raw in editions:
        if raw["id"].startswith(overrides.LOCAL):
            fields.append(_field("edition", "Édition ajoutée dans MangaTrack", raw.get("title") or "Édition simple", None,
                                 entity="edition", id=raw["id"]))
            continue
        local = overrides.apply(dict(raw), "edition", fixes)
        where = {"entity": "edition", "id": raw["id"], "edition": raw.get("title") or "Édition simple"}
        fields.append(_field("edition_title", "Titre de l'édition", local.get("title"), raw.get("title"), **where))
        fields.append(_field("publisher", "Éditeur", publishers.get(local.get("publisher_id"), local.get("publisher_id")),
                             publishers.get(raw.get("publisher_id"), raw.get("publisher_id")), **where))
        fields.append(_field("volumes_count", "Nombre de tomes", local.get("volumes_count"), raw.get("volumes_count"), **where))
        for raw_volume in volumes[raw["id"]]:
            vwhere = {"entity": "volume", "id": raw_volume["id"], "number": raw_volume.get("number")}
            if raw_volume["id"].startswith(overrides.LOCAL):
                fields.append(_field("volume", "Tome ajouté dans MangaTrack", raw_volume.get("number"), None, **vwhere))
                continue
            volume = overrides.apply(dict(raw_volume), "volume", fixes)
            fields.append(_field("release_date", "Date de sortie", volume.get("release_date"), raw_volume.get("release_date"), **vwhere))
            fields.append(_field("isbn", "ISBN", volume.get("isbn"), raw_volume.get("isbn"), **vwhere))
    differences = sum(1 for f in fields if not f["same"])
    return {"available": True, "source": "mangacollec", "identical": differences == 0, "differences": differences,
            "fields": fields}
