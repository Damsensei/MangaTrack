"""Collection locale, indépendante des sites : la base de l'addon fait foi.

- Séries « locales » (identifiants `local-…`) créées à la main, depuis AniList ou un ISBN.
- Retirer / remettre une série dans la collection, quelle que soit sa source.
- Connecteur MangaCollec activable, et « adoption » (copie locale) pour s'en passer.
- Import CSV / Excel / liste d'ISBN, export CSV réimportable.
"""
import csv
import io
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile

from . import catalog as catalog_module, config, connectors, db, timeutil

LOCAL = "local-"
STATUSES = ("en_cours", "terminee", "arret")


def is_local(identifier):
    return str(identifier or "").startswith(LOCAL)


def new_id():
    return LOCAL + uuid.uuid4().hex[:16]


def _ranges(numbers):
    """{1,2,3,5} -> « 1-3, 5 »."""
    numbers, parts = sorted(numbers), []
    for n in numbers:
        if parts and n == parts[-1][1] + 1:
            parts[-1][1] = n
        else:
            parts.append([n, n])
    return ", ".join(f"{a}-{b}" if a != b else f"{a}" for a, b in parts)


def parse_numbers(text, limit=2000):
    """« 1-5, 7, 9-10 » -> {1,2,3,4,5,7,9,10}."""
    numbers = set()
    for part in re.split(r"[,;\s]+", str(text or "").strip()):
        if not part:
            continue
        found = re.fullmatch(r"(\d+)\s*[-–à]\s*(\d+)", part) or re.fullmatch(r"(\d+)", part)
        if not found:
            raise ValueError(f"Numéros de tomes illisibles : « {part} » (ex. 1-5, 7).")
        start = int(found.group(1))
        end = int(found.group(2)) if found.lastindex == 2 else start
        if end < start or end - start > limit:
            raise ValueError(f"Plage invalide : « {part} ».")
        numbers.update(range(start, end + 1))
    return numbers


# ---- connecteur MangaCollec ------------------------------------------------------------
def mangacollec_enabled(connection):
    return db.get_meta(connection, "mangacollec_disabled") != "1" and connectors.is_enabled("mangacollec", connection)


def set_mangacollec_enabled(enabled):
    connectors.set_enabled("mangacollec", enabled)


def adopt_mangacollec():
    """Copie suivis et possessions MangaCollec dans la collection locale (sans écraser une
    saisie locale existante). Ensuite, MangaCollec peut être désactivé sans rien perdre."""
    now = timeutil.now_iso()
    with db.session() as connection:
        follows = connection.execute(
            "INSERT OR IGNORE INTO local_follows SELECT edition_id, following, ? FROM follows", (now,)).rowcount
        owned = connection.execute(
            "INSERT OR IGNORE INTO local_possessions SELECT volume_id, 1, COALESCE(created_at, ?) FROM possessions", (now,)).rowcount
        boxes = connection.execute(
            "INSERT OR IGNORE INTO local_box_possessions(box_id, owned, updated_at) SELECT box_id, 1, COALESCE(created_at, ?) FROM box_possessions",
            (now,)).rowcount
        summary = f"{follows} éditions suivies, {owned} tomes et {boxes} coffrets copiés en local"
        log_import(connection, "adoption", "MangaCollec", summary)
    return {"follows": follows, "owned": owned, "boxes": boxes, "summary": summary}


def log_import(connection, kind, label, summary):
    connection.execute("INSERT INTO imports(kind, label, at, summary) VALUES(?,?,?,?)", (kind, label, timeutil.now_iso(), summary))


# ---- séries locales ----------------------------------------------------------------------
def _publisher_id(connection, name):
    name = (name or "").strip()
    if not name:
        return None
    row = connection.execute("SELECT id FROM publishers WHERE lower(title)=lower(?)", (name,)).fetchone()
    if row:
        return row["id"]
    pid = LOCAL + "pub-" + re.sub(r"[^a-z0-9]+", "-", catalog_module.normalize(name)).strip("-")
    connection.execute("INSERT OR IGNORE INTO publishers VALUES(?,?,0)", (pid, name))
    return pid


def _type_id(connection, name):
    row = connection.execute("SELECT id FROM types WHERE title=?", (name or "Manga",)).fetchone()
    if row:
        return row["id"]
    tid = LOCAL + "type-" + re.sub(r"[^a-z0-9]+", "-", catalog_module.normalize(name or "Manga")).strip("-")
    connection.execute("INSERT OR IGNORE INTO types VALUES(?,?)", (tid, name or "Manga"))
    return tid


def create_series(title, publisher="", type_name="Manga", released=1, owned="", status="en_cours",
                  edition_title=None, cover=None, isbns=None, total=None, authors="", follow=True):
    """Crée une série locale (série + édition + tomes 1..N parus) et marque les tomes possédés.

    follow=False : série seulement connue (ni suivie ni possédée), par ex. pour viser ses tomes
    dans la liste d'achats sans l'ajouter au suivi."""
    title = (title or "").strip()
    if not title:
        raise ValueError("Titre obligatoire.")
    if status not in STATUSES:
        raise ValueError("Statut inconnu.")
    released = max(0, int(released or 0))
    total = max(released, int(total or released))
    owned_numbers = parse_numbers(owned)
    if owned_numbers and max(owned_numbers) > total:
        total = released = max(released, max(owned_numbers))
    today, now = timeutil.today(), timeutil.now_iso()
    series_id, edition_id = new_id(), new_id()
    isbns = isbns or {}
    with db.session() as connection:
        connection.execute("INSERT INTO series(id, title, type_id, adult, kinds_ids, editions_count, fetched_at) VALUES(?,?,?,0,NULL,1,?)",
                           (series_id, title, _type_id(connection, type_name), now))
        connection.execute(
            "INSERT INTO editions VALUES(?,?,?,?,NULL,?,?,?,0,0)",
            (edition_id, series_id, edition_title or None, _publisher_id(connection, publisher), total,
             total if status == "terminee" else None, 1 if status == "arret" else 0))
        for number in range(1, total + 1):
            volume_id = new_id()
            # Les tomes « parus » sont datés du jour de la saisie (date réelle inconnue) ;
            # les annoncés n'ont pas de date tant qu'elle n'est pas renseignée.
            connection.execute(
                "INSERT INTO volumes(id, edition_id, number, title, release_date, isbn, asin, image_url, nb_pages, not_sold, popularity, first_seen, date_precision) "
                "VALUES(?,?,?,NULL,?,?,NULL,?,NULL,0,0,?,?)",
                (volume_id, edition_id, number, today if number <= released else None, isbns.get(number),
                 cover if number == 1 else None, now, "paru" if number <= released else None))
            if number in owned_numbers:
                connection.execute("INSERT OR REPLACE INTO local_possessions VALUES(?,1,?)", (volume_id, now))
        if follow or owned_numbers:
            connection.execute("INSERT OR REPLACE INTO local_follows VALUES(?,1,?)", (edition_id, now))
        set_authors(connection, series_id, authors)
    record("creation", series_id, f"{total} tome(s)" + (f", possédés t. {_ranges(owned_numbers)}" if owned_numbers else ""))
    return {"series_id": series_id, "edition_id": edition_id, "volumes": total, "owned": len(owned_numbers)}


def set_authors(connection, series_id, authors):
    """« Prénom Nom, Autre Auteur » : auteurs d'une série locale (rapprochés par nom exact
    des auteurs déjà connus, sinon créés en local). Remplace les auteurs locaux existants."""
    names = [n.strip() for n in re.split(r"[,;/&]", authors or "") if n.strip()][:10]
    connection.execute("DELETE FROM tasks WHERE series_id=? AND id LIKE 'local-%'", (series_id,))
    if not names:
        return
    job = connection.execute("SELECT id FROM jobs WHERE title='Auteur'").fetchone()
    job_id = job["id"] if job else LOCAL + "job-auteur"
    connection.execute("INSERT OR IGNORE INTO jobs VALUES(?, 'Auteur')", (job_id,))
    known = {catalog_module.normalize(catalog_module.author_label(r)): r["id"] for r in connection.execute("SELECT * FROM authors")}
    for name in names:
        author_id = known.get(catalog_module.normalize(name))
        if not author_id:
            author_id = new_id()
            first, _, last = name.rpartition(" ")
            connection.execute("INSERT INTO authors(id, name, first_name, fetched_at) VALUES(?,?,?,NULL)", (author_id, last or name, first or None))
            known[catalog_module.normalize(name)] = author_id
        connection.execute("INSERT INTO tasks VALUES(?,?,?,?)", (new_id(), series_id, author_id, job_id))


def add_edition(series_id, title, publisher="", released=1, total=None, owned="", status="en_cours", isbns=None):
    """Nouvelle édition locale (perfect, collector, réédition…) d'une série existante,
    qu'elle vienne d'une source externe ou de l'application."""
    if status not in STATUSES:
        raise ValueError("Statut inconnu.")
    released = max(0, int(released or 0))
    total = max(released, int(total or released))
    owned_numbers = parse_numbers(owned)
    if owned_numbers and max(owned_numbers) > total:
        total = released = max(released, max(owned_numbers))
    now, today = timeutil.now_iso(), timeutil.today()
    edition_id = new_id()
    with db.session() as connection:
        if not connection.execute("SELECT 1 FROM series WHERE id=?", (series_id,)).fetchone():
            raise ValueError("Série inconnue.")
        connection.execute("INSERT INTO editions VALUES(?,?,?,?,NULL,?,?,?,0,0)",
                           (edition_id, series_id, (title or "").strip() or None, _publisher_id(connection, publisher), total,
                            total if status == "terminee" else None, 1 if status == "arret" else 0))
        for number in range(1, total + 1):
            volume_id = new_id()
            connection.execute(
                "INSERT INTO volumes(id, edition_id, number, title, release_date, isbn, asin, image_url, nb_pages, not_sold, popularity, first_seen, date_precision) "
                "VALUES(?,?,?,NULL,?,?,NULL,NULL,NULL,0,0,?,?)",
                (volume_id, edition_id, number, today if number <= released else None, (isbns or {}).get(number), now,
                 "paru" if number <= released else None))
            if number in owned_numbers:
                connection.execute("INSERT OR REPLACE INTO local_possessions VALUES(?,1,?)", (volume_id, now))
        connection.execute("INSERT OR REPLACE INTO local_follows VALUES(?,1,?)", (edition_id, now))
    record("ajout", series_id, f"nouvelle édition « {title} »")
    return {"edition_id": edition_id, "volumes": total, "owned": len(owned_numbers)}


def set_owned_range(edition_id, numbers, owned=True):
    """« 3-12, 15 » : marque une plage de tomes d'une édition (une seule entrée à reporter)."""
    wanted = parse_numbers(numbers)
    if not wanted:
        raise ValueError("Indiquer des numéros de tomes (ex. 3-12).")
    now = timeutil.now_iso()
    with db.session() as connection:
        edition = connection.execute("SELECT series_id FROM editions WHERE id=?", (edition_id,)).fetchone()
        if not edition:
            raise ValueError("Édition inconnue.")
        rows = connection.execute("SELECT id, number FROM volumes WHERE edition_id=?", (edition_id,)).fetchall()
        found = [r for r in rows if r["number"] in wanted]
        for row in found:
            connection.execute("INSERT OR REPLACE INTO local_possessions VALUES(?,?,?)", (row["id"], int(owned), now))
        if owned and found:
            connection.execute("INSERT OR IGNORE INTO local_follows VALUES(?,1,?)", (edition_id, now))
    numbers_found = sorted(r["number"] for r in found)
    if found:
        record("possede" if owned else "plus_possede", edition["series_id"], f"t.{_ranges(numbers_found)}")
    return {"changed": len(found), "missing_numbers": sorted(wanted - set(numbers_found))[:50]}


def add_volume(edition_id, number=None, release_date=None, isbn=None, owned=False):
    """Ajoute un tome à une édition locale (nouvelle sortie)."""
    if not is_local(edition_id):
        raise ValueError("Seules les éditions créées dans l'addon se complètent à la main (les autres suivent leur source).")
    with db.session() as connection:
        if not connection.execute("SELECT 1 FROM editions WHERE id=?", (edition_id,)).fetchone():
            raise ValueError("Édition inconnue.")
        last = connection.execute("SELECT MAX(number) FROM volumes WHERE edition_id=?", (edition_id,)).fetchone()[0] or 0
        number = int(number or last + 1)
        volume_id = new_id()
        connection.execute(
            "INSERT INTO volumes(id, edition_id, number, title, release_date, isbn, asin, image_url, nb_pages, not_sold, popularity, first_seen, date_precision) "
            "VALUES(?,?,?,NULL,?,?,NULL,NULL,NULL,0,0,?,?)",
            (volume_id, edition_id, number, release_date or timeutil.today(), isbn or None, timeutil.now_iso(),
             None if release_date else "paru"))
        connection.execute("UPDATE editions SET volumes_count=MAX(COALESCE(volumes_count,0), ?) WHERE id=?", (number, edition_id))
        if owned:
            connection.execute("INSERT OR REPLACE INTO local_possessions VALUES(?,1,?)", (volume_id, timeutil.now_iso()))
        series_id = connection.execute("SELECT series_id FROM editions WHERE id=?", (edition_id,)).fetchone()["series_id"]
    record("possede" if owned else "ajout", series_id, f"t.{number}")
    return {"volume_id": volume_id, "number": number}


def update_volume(volume_id, release_date=None, isbn=None):
    if not is_local(volume_id):
        raise ValueError("Seuls les tomes créés dans l'addon se modifient à la main.")
    with db.session() as connection:
        connection.execute("UPDATE volumes SET release_date=COALESCE(?, release_date), isbn=COALESCE(?, isbn), "
                           "date_precision=CASE WHEN ? IS NOT NULL THEN NULL ELSE date_precision END WHERE id=?",
                           (release_date or None, isbn or None, release_date or None, volume_id))


def delete_local_series(series_id):
    if not is_local(series_id):
        raise ValueError("Seules les séries créées dans l'addon se suppriment ; utiliser « Retirer de ma collection ».")
    with db.session() as connection:
        editions = [r[0] for r in connection.execute("SELECT id FROM editions WHERE series_id=?", (series_id,))]
        for edition_id in editions:
            volumes = [r[0] for r in connection.execute("SELECT id FROM volumes WHERE edition_id=?", (edition_id,))]
            for table in ("local_possessions", "volume_notes", "prices", "price_history", "loans"):
                connection.executemany(f"DELETE FROM {table} WHERE volume_id=?", [(v,) for v in volumes])  # noqa: S608
            # Prix saisis sur ces tomes : retirés du registre avec eux (les achats de la liste restent).
            connection.executemany("DELETE FROM ledger WHERE source='exemplaire' AND volume_id=?", [(v,) for v in volumes])
            connection.execute("DELETE FROM volumes WHERE edition_id=?", (edition_id,))
            connection.execute("DELETE FROM local_follows WHERE edition_id=?", (edition_id,))
        connection.execute("DELETE FROM editions WHERE series_id=?", (series_id,))
        for table in ("series", "series_info", "series_personal"):
            connection.execute(f"DELETE FROM {table} WHERE {'id' if table == 'series' else 'series_id'}=?", (series_id,))  # noqa: S608


def remove_from_collection(series_id):
    """Masque toutes les éditions d'une série sans modifier ses données personnelles."""
    with db.session() as connection:
        if not connection.execute("SELECT 1 FROM series WHERE id=?", (series_id,)).fetchone():
            raise ValueError("Série inconnue.")
        editions = connection.execute("SELECT COUNT(*) FROM editions WHERE series_id=?", (series_id,)).fetchone()[0]
        change = connection.execute("INSERT OR IGNORE INTO dismissed VALUES(?,?)",
                                    (catalog_module.COLLECTION_REMOVED, series_id))
    if change.rowcount:
        record("retrait", series_id)
    return {"editions": editions}


def restore_to_collection(series_id):
    """Lève le masquage et conserve la compatibilité avec les retraits antérieurs."""
    with db.session() as connection:
        if not connection.execute("SELECT 1 FROM series WHERE id=?", (series_id,)).fetchone():
            raise ValueError("Série inconnue.")
        connection.execute("DELETE FROM dismissed WHERE kind=? AND ref_id=?",
                           (catalog_module.COLLECTION_REMOVED, series_id))
        editions = connection.execute(
            """SELECT e.id FROM editions e JOIN local_follows f ON f.edition_id=e.id
               WHERE e.series_id=? AND f.following=-1""", (series_id,)).fetchall()
        for (edition_id,) in editions:
            connection.execute("DELETE FROM local_follows WHERE edition_id=? AND following=-1", (edition_id,))
            connection.execute("DELETE FROM local_possessions WHERE owned=0 AND volume_id IN (SELECT id FROM volumes WHERE edition_id=?)",
                               (edition_id,))


# ---- recherche dans le catalogue connu ---------------------------------------------------
def search_catalog(query, limit=30):
    """Séries connues localement (MangaCollec lu, créations locales), avec leur état."""
    words = catalog_module.normalize(query).split()
    if not words:
        return []
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
    results = []
    for series_id, series in cat.series.items():
        title = catalog_module.normalize(series["title"])
        if all(w in title for w in words):
            editions = cat.editions_by_series.get(series_id, [])
            main = max(editions, key=lambda e: e["follow_count"] or 0) if editions else None
            results.append({
                "series_id": series_id, "title": series["title"], "local": is_local(series_id),
                "in_collection": series_id in cat.collection_series, "editions": len(editions),
                # Collection = possession : « owned » distingue une série possédée d'une série seulement suivie.
                "owned": cat.owned_by_series.get(series_id, 0) if series_id not in cat.removed_series else 0,
                "following": series_id not in cat.removed_series and any(cat.follows.get(e["id"]) for e in editions),
                "removed": series_id in cat.removed_series,
                "volumes": (main or {}).get("volumes_count"), "publisher": cat.publishers.get((main or {}).get("publisher_id"), ""),
                "known_volumes": sum(len(cat.volumes_by_edition.get(e["id"], [])) for e in editions),
                "score": (title.startswith(words[0]), -len(title)),
            })
    results.sort(key=lambda r: (not r["in_collection"], not r["score"][0], r["score"][1]))
    for r in results:
        r.pop("score")
    return results[:limit]


def follow_known_series(series_id):
    """Suit l'édition la plus suivie d'une série déjà connue localement."""
    with db.session() as connection:
        row = connection.execute("SELECT id FROM editions WHERE series_id=? ORDER BY follow_count DESC LIMIT 1", (series_id,)).fetchone()
        if not row:
            raise ValueError("Aucune édition connue pour cette série.")
        connection.execute("INSERT OR REPLACE INTO local_follows VALUES(?,1,?)", (row["id"], timeutil.now_iso()))
        connection.execute("DELETE FROM dismissed WHERE kind=? AND ref_id=?",
                           (catalog_module.COLLECTION_REMOVED, series_id))
        known = connection.execute("SELECT COUNT(*) FROM volumes WHERE edition_id=?", (row["id"],)).fetchone()[0]
    record("ajout", series_id)
    return {"edition_id": row["id"], "known_volumes": known}


def _main_edition(connection, series_id):
    """Édition de référence d'une série : suivie localement, puis la plus suivie."""
    row = connection.execute(
        """SELECT e.id FROM editions e LEFT JOIN local_follows f ON f.edition_id=e.id AND f.following=1
           WHERE e.series_id=? ORDER BY f.edition_id IS NULL, e.follow_count DESC, e.id LIMIT 1""", (series_id,)).fetchone()
    return row["id"] if row else None


def adopt_online_series(title, authors="", publisher="", type_name="Manga", released=1, total=None, cover=None,
                        anilist_id=None, follow=True, owned=""):
    """Série trouvée en ligne (AniList…) : réutilise la série locale correspondante (même identifiant
    AniList ou même titre normalisé) ou la crée, préremplie. Ne marque jamais de tome possédé,
    sauf numéros explicitement donnés dans `owned` (action « Je possède déjà des tomes »).
    follow=True : la série est suivie (alertes de sortie, calendrier) ; False : seulement connue."""
    title = (title or "").strip()
    if not title:
        raise ValueError("Titre obligatoire.")
    owned_numbers = parse_numbers(owned)
    with db.session() as connection:
        existing = None
        if anilist_id:
            row = connection.execute("SELECT i.series_id FROM series_info i JOIN series s ON s.id=i.series_id WHERE i.anilist_id=?",
                                     (anilist_id,)).fetchone()
            existing = row["series_id"] if row else None
        if not existing:
            wanted = catalog_module.normalize(title)
            existing = next((r["id"] for r in connection.execute("SELECT id, title FROM series")
                             if catalog_module.normalize(r["title"]) == wanted), None)
    created = existing is None
    if created:
        result = create_series(title, publisher, type_name or "Manga", released, owned, "en_cours", None, cover or None,
                               None, total, authors, follow=follow)
        series_id = result["series_id"]
    else:
        series_id = existing
        with db.session() as connection:
            edition_id = _main_edition(connection, series_id)
        if not edition_id:
            raise ValueError("Aucune édition connue pour cette série.")
        if follow:
            follow_known_series(series_id)
        if owned_numbers:
            set_owned_range(edition_id, owned, True)
    with db.session() as connection:
        if anilist_id:
            # Correspondance choisie par l'utilisateur : le descriptif sera relu depuis AniList (cache 30 j).
            connection.execute(
                """INSERT INTO series_info(series_id, anilist_id, anilist_manual, anilist_at) VALUES(?,?,1,NULL)
                   ON CONFLICT(series_id) DO NOTHING""", (series_id, anilist_id))
        edition_id = _main_edition(connection, series_id)
        volumes = [dict(r) for r in connection.execute("SELECT id, number FROM volumes WHERE edition_id=? ORDER BY number",
                                                       (edition_id,))]
    return {"series_id": series_id, "edition_id": edition_id, "created": created, "followed": bool(follow),
            "volumes": volumes}


def add_series_todos(series_id, numbers, edition_id=None):
    """« Ajouter à mes achats » : tomes `numbers` (« 1-3 ») de l'édition choisie → liste d'achats
    (statut « à acheter »). Ne touche ni au suivi ni à la possession ; tomes déjà possédés ou
    déjà dans la liste ignorés."""
    wanted = parse_numbers(numbers, limit=500)
    if not wanted:
        raise ValueError("Indiquer des numéros de tomes (ex. 1-3).")
    now = timeutil.now_iso()
    with db.session() as connection:
        if not connection.execute("SELECT 1 FROM series WHERE id=?", (series_id,)).fetchone():
            raise LookupError("Série inconnue.")
        if edition_id:
            if not connection.execute("SELECT 1 FROM editions WHERE id=? AND series_id=?", (edition_id, series_id)).fetchone():
                raise ValueError("Édition inconnue pour cette série.")
        else:
            edition_id = _main_edition(connection, series_id)
        cat = catalog_module.Catalog(connection)
        edition = cat.editions.get(edition_id)
        if not edition:
            raise ValueError("Aucune édition connue pour cette série.")
        view = cat.edition_view(edition_id)
        added, skipped, found = [], [], set()
        for volume in cat.volumes_by_edition.get(edition_id, []):
            if volume["number"] not in wanted:
                continue
            found.add(volume["number"])
            if volume["id"] in cat.possessions:
                skipped.append(volume["number"])
                continue
            label = f'{view["series"]} t.{volume["number"]}' + ("" if view["edition"] == "Édition simple" else f' ({view["edition"]})')
            cursor = connection.execute(
                """INSERT OR IGNORE INTO todos(kind, ref_id, label, status, priority, price, shop, note, created_at, updated_at)
                   VALUES('volume',?,?,'a_acheter',2,?,NULL,NULL,?,?)""",
                (volume["id"], label, cat.volume_price(volume, edition)[0] or None, now, now))
            (added if cursor.rowcount else skipped).append(volume["number"])
    return {"series_id": series_id, "edition_id": edition_id, "added": len(added), "added_numbers": sorted(added),
            "skipped_numbers": sorted(skipped), "missing_numbers": sorted(wanted - found)[:50]}


# ---- identification par ISBN (Open Library, puis Google Books) --------------------------
def isbn_lookup(isbn, opener=None):
    """Titre, éditeur, couverture d'un ISBN inconnu du catalogue ; None si introuvable."""
    digits = re.sub(r"[^0-9Xx]", "", isbn)
    headers = {"User-Agent": config.USER_AGENT, "Accept": "application/json"}
    open_url = opener or urllib.request.urlopen
    try:
        connectors.guard("openlibrary")
        with open_url(urllib.request.Request(f"https://openlibrary.org/isbn/{digits}.json", headers=headers), timeout=15) as r:
            data = json.loads(r.read(1_000_000))
        title = data.get("title") or ""
        number = re.search(r"(?:tome|t\.?|vol\.?|volume)\s*0*(\d+)", title, re.I)
        return {"source": "Open Library", "isbn": digits, "title": title, "publisher": (data.get("publishers") or [""])[-1],
                "number": int(number.group(1)) if number else None, "series_guess": guess_series(title),
                "cover": f"https://covers.openlibrary.org/b/isbn/{digits}-M.jpg"}
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, connectors.ConnectorDisabled):
        pass
    try:
        connectors.guard("googlebooks")
        url = "https://www.googleapis.com/books/v1/volumes?" + urllib.parse.urlencode({"q": f"isbn:{digits}"})
        with open_url(urllib.request.Request(url, headers=headers), timeout=15) as r:
            data = json.loads(r.read(1_000_000))
        info = ((data.get("items") or [{}])[0]).get("volumeInfo") or {}
        if info.get("title"):
            title = " ".join(p for p in (info.get("title"), info.get("subtitle")) if p)
            number = re.search(r"(?:tome|t\.?|vol\.?|volume)\s*0*(\d+)", title, re.I)
            return {"source": "Google Books", "isbn": digits, "title": title, "publisher": info.get("publisher") or "",
                    "number": int(number.group(1)) if number else None, "series_guess": guess_series(title),
                    "cover": (info.get("imageLinks") or {}).get("thumbnail")}
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, connectors.ConnectorDisabled):
        pass
    return None


def guess_series(title):
    """« One Piece - Édition originale Tome 01 » -> « One Piece »."""
    head = re.split(r"\s+(?:-|–|:)\s+|\s+(?:tome|t\.|vol\.?|volume)\s*\d", title or "", maxsplit=1, flags=re.I)[0]
    return head.strip(" -–:") or title


# ---- import / export ------------------------------------------------------------------------
HEADERS = {
    "series": ("serie", "série", "series", "titre", "title", "manga", "nom"),
    "number": ("tome", "numero", "numéro", "volume", "vol", "n°", "number", "num"),
    "isbn": ("isbn", "ean", "isbn13", "code barre", "code-barre"),
    "owned": ("possede", "possédé", "owned", "statut", "status", "etat collection"),
    "publisher": ("editeur", "éditeur", "publisher"),
    "edition": ("edition", "édition"),
    # Colonnes personnelles (export CSV réimportable) : appliquées aux tomes rapprochés ou créés.
    "read": ("lu", "read"),
    "read_at": ("date de lecture", "lu le", "read at"),
    "paid": ("prix payé", "prix paye", "paid", "prix d'achat", "paid price"),
    "purchase_date": ("date d'achat", "acheté le", "achete le", "purchase date"),
    "added_at": ("ajouté le", "ajoute le", "added"),
    "location": ("emplacement", "rangement", "location"),
    "note": ("note", "notes", "commentaire", "remarque"),
}
EXTRA_FIELDS = ("read", "paid", "location", "note")
YES = ("oui", "yes", "1", "true", "x", "lu", "vrai")
# Bornes d'import (déni de service : bombe de décompression, fichiers géants).
XLSX_MAX_UNCOMPRESSED = 60_000_000  # octets décompressés, toutes parties de l'archive
MAX_CELLS_PER_ROW = 60
MAX_CELL_CHARS = 2000


def _column(header):
    key = catalog_module.normalize(header)
    for name, aliases in HEADERS.items():
        if key in {catalog_module.normalize(a) for a in aliases}:
            return name
    return None


def rows_from_csv(text):
    """Séparateur déduit de la ligne d'en-tête (le détecteur de csv se trompe sur les
    champs vides) : « ; » (Excel FR, notre export), « , » ou tabulation."""
    header = text.lstrip("﻿").splitlines()[0] if text.strip() else ""
    delimiter = max(";,\t", key=header.count) if header else ";"
    rows = []
    for row in csv.reader(io.StringIO(text.lstrip("﻿")), delimiter=delimiter):
        if len(rows) > MAX_IMPORT_ROWS:
            raise ValueError(f"Fichier trop long : {MAX_IMPORT_ROWS} lignes au maximum.")
        rows.append([c[:MAX_CELL_CHARS] for c in row[:MAX_CELLS_PER_ROW]])
    return rows


def rows_from_xlsx(content):
    """Lecture bornée : taille décompressée vérifiée avant ouverture, lecture en flux arrêtée
    au-delà de MAX_IMPORT_ROWS, colonnes et cellules tronquées. Le classeur exporté par
    l'application est relu depuis sa feuille « Tomes possédés »."""
    from openpyxl import load_workbook
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        if sum(info.file_size for info in archive.infolist()) > XLSX_MAX_UNCOMPRESSED:
            raise ValueError(f"Classeur trop volumineux une fois décompressé ({XLSX_MAX_UNCOMPRESSED // 1_000_000} Mo au maximum).")
    book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        sheet = book["Tomes possédés"] if "Tomes possédés" in book.sheetnames else book.active
        rows = []
        for row in sheet.iter_rows(values_only=True, max_col=MAX_CELLS_PER_ROW):
            if len(rows) > MAX_IMPORT_ROWS:
                raise ValueError(f"Fichier trop long : {MAX_IMPORT_ROWS} lignes au maximum.")
            rows.append(["" if c is None else str(c)[:MAX_CELL_CHARS] for c in row])
        return rows
    finally:
        book.close()


def import_rows(rows, create_missing=True, label="import", preview=False, allow_unown=False):
    """Lignes (1re = en-têtes) : série, tome, ISBN, possédé, éditeur. Rapproche par ISBN puis
    par série + tome ; sinon crée des séries locales (si create_missing)."""
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    if not rows:
        raise ValueError("Fichier vide.")
    columns = [_column(h) for h in rows[0]]
    if "series" not in columns and "isbn" not in columns:
        raise ValueError("Colonnes attendues : « Série » et « Tome », ou « ISBN » (en-tête en première ligne).")
    # Colonnes non reconnues : annoncées dans l'aperçu et le résultat, jamais ignorées en silence.
    ignored = [str(h).strip() for h, name in zip(rows[0], columns) if not name and str(h).strip()]
    records = []
    for row in rows[1:]:
        rec = {name: str(row[i]).strip() for i, name in enumerate(columns) if name and i < len(row)}
        owned = catalog_module.normalize(rec.get("owned", "oui"))
        rec["owned"] = owned not in ("non", "no", "0", "false", "manquant", "a acheter", "souhait", "envie")
        records.append(rec)
    if len(records) > MAX_IMPORT_ROWS:
        raise ValueError(f"Fichier trop long : {MAX_IMPORT_ROWS} lignes au maximum.")
    result = _apply_records(records, create_missing, label, preview, allow_unown)
    result["ignored_columns"] = ignored
    return result


MAX_IMPORT_ROWS = 50000


def edition_key(title):
    """Clé d'édition : vide pour l'édition simple (cellule vide ou « Édition simple »)."""
    key = catalog_module.normalize(title)
    return "" if key in ("", "edition simple", "simple", "standard") else key


def import_isbns(text, label="liste d'ISBN", preview=False):
    isbns = re.findall(r"97[89][\d-]{10,14}|\b\d{9}[\dXx]\b", text)
    return _apply_records([{"isbn": i, "owned": True} for i in isbns], False, label, preview)


def _date(text):
    """AAAA-MM-JJ ou JJ/MM/AAAA -> AAAA-MM-JJ ; None sinon."""
    text = (text or "").strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", text):
        return text[:10]
    match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
    return f"{match[3]}-{int(match[2]):02d}-{int(match[1]):02d}" if match else None


def _extras(rec):
    """Données personnelles d'une ligne : lu (+ date), prix payé (+ date), emplacement, note.
    Cellule vide = aucune information (jamais d'effacement par l'import)."""
    extras = {}
    if catalog_module.normalize(rec.get("read", "")) in YES:
        extras["read"] = _date(rec.get("read_at"))
    paid = re.sub(r"[^\d,.]", "", rec.get("paid", "")).replace(",", ".")
    try:
        if paid and 0 < float(paid) <= 10000:
            extras["paid"] = (round(float(paid), 2), _date(rec.get("purchase_date")) or _date(rec.get("added_at")))
    except ValueError:
        pass
    for field in ("location", "note"):
        if rec.get(field):
            extras[field] = rec[field][:500]
    return extras


def _apply_extras(connection, volume_id, extras, label, counts, conflicts, preview):
    """Applique (ou compte, en aperçu) les données personnelles d'une ligne à un tome.

    Lu : ajouté (jamais retiré par l'import). Prix payé : écrit comme prix du premier exemplaire,
    donc au registre des dépenses (date d'achat, sinon « Ajouté le », sinon date de saisie),
    seulement si le tome n'a encore rien de payé ; même montant = déjà présent ; montant
    différent = conflit non appliqué (pas de double comptage : réimporter son propre export ne
    change rien). Emplacement et note : la valeur du fichier remplace l'ancienne."""
    from . import ledger, reading
    now = timeutil.now_iso()
    note = connection.execute("SELECT location, note FROM volume_notes WHERE volume_id=?", (volume_id,)).fetchone()
    if "read" in extras and not connection.execute("SELECT 1 FROM reads WHERE volume_id=?", (volume_id,)).fetchone():
        counts["read"] += 1
        if not preview:
            connection.execute("INSERT INTO reads(volume_id, read_at, created_at) VALUES(?,?,?)", (volume_id, extras["read"], now))
            edition = connection.execute("SELECT edition_id FROM volumes WHERE id=?", (volume_id,)).fetchone()
            if edition:
                reading._sync_upto(connection, edition[0])
    if "paid" in extras:
        price, bought_on = extras["paid"]
        existing = ledger.paid_by_volume_one(connection, volume_id)["total"]
        if not existing:
            counts["paid"] += 1
            if not preview:
                connection.execute(
                    """INSERT INTO volume_notes(volume_id, paid_price, purchase_date, updated_at) VALUES(?,?,?,?)
                       ON CONFLICT(volume_id) DO UPDATE SET paid_price=excluded.paid_price,
                       purchase_date=COALESCE(volume_notes.purchase_date, excluded.purchase_date), updated_at=excluded.updated_at""",
                    (volume_id, price, bought_on, now))
                ledger.sync_volume_note(connection, volume_id)
        elif abs(existing - price) >= 0.005:
            conflicts.append(f"{label} : payé {existing:.2f} € ici, {price:.2f} € dans le fichier (prix non importé)")
    for field in ("location", "note"):
        if field in extras and (note[field] if note else None) != extras[field]:
            counts[field] += 1
            if not preview:
                connection.execute(
                    f"""INSERT INTO volume_notes(volume_id, {field}, updated_at) VALUES(?,?,?)
                        ON CONFLICT(volume_id) DO UPDATE SET {field}=excluded.{field}, updated_at=excluded.updated_at""",  # noqa: S608
                    (volume_id, extras[field], now))


def _volume_index(cat):
    """Index de rapprochement : (titre, tome) et (titre, édition, tome)."""
    by_key, by_edition_key = {}, {}
    for v in cat.volumes.values():
        edition = cat.editions.get(v["edition_id"])
        if edition and v["number"] is not None:
            title = catalog_module.normalize(cat.series.get(edition["series_id"], {}).get("title"))
            # Priorité aux éditions de la collection pour « série + tome ».
            if (title, v["number"]) not in by_key or v["edition_id"] in cat.collection_editions:
                by_key[(title, v["number"])] = v
            # Colonne Édition présente : « série + édition + tome » (un Collector n'est jamais
            # rapproché de l'édition simple).
            ed_key = (title, edition_key(edition.get("title")), v["number"])
            if ed_key not in by_edition_key or v["edition_id"] in cat.collection_editions:
                by_edition_key[ed_key] = v
    return by_key, by_edition_key


def _apply_records(records, create_missing, label, preview=False, allow_unown=False):
    """Rapproche puis applique (ou, en aperçu, décrit sans rien écrire).

    Idempotent : un tome déjà possédé n'est pas réécrit. Jamais d'écrasement silencieux :
    une ligne « non possédé » sur un tome possédé est un conflit, appliqué seulement si
    allow_unown est demandé explicitement."""
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
    by_isbn = {v["isbn"]: v for v in cat.volumes.values() if v["isbn"]}
    by_key, by_edition_key = _volume_index(cat)
    series_by_title = {}
    for series_id, row in cat.series.items():
        title = catalog_module.normalize(row["title"])
        if title not in series_by_title or series_id in cat.collection_series:
            series_by_title[title] = series_id
    matched, unmatched, to_create = 0, [], {}
    added, already, conflicts = 0, 0, []
    extra_counts = dict.fromkeys(EXTRA_FIELDS, 0)
    extra_conflicts, pending_extras = [], []
    now = timeutil.now_iso()
    with db.session() as connection:
        for rec in records:
            isbn = re.sub(r"[^0-9Xx]", "", rec.get("isbn", ""))
            number = int(re.sub(r"\D", "", rec["number"])) if re.search(r"\d", rec.get("number", "")) else None
            volume = by_isbn.get(isbn) if isbn else None
            with_edition = "edition" in rec
            if not volume and rec.get("series") and number is not None:
                if with_edition:
                    volume = by_edition_key.get((catalog_module.normalize(rec["series"]), edition_key(rec["edition"]), number))
                else:
                    volume = by_key.get((catalog_module.normalize(rec["series"]), number))
            extras = _extras(rec)
            if volume and extras:
                title = cat.series.get(cat.editions[volume["edition_id"]]["series_id"], {}).get("title", "?")
                _apply_extras(connection, volume["id"], extras, f"{title} t.{volume['number']}", extra_counts,
                              extra_conflicts, preview)
            elif extras and rec.get("series") and number is not None and create_missing:
                # Tome créé par cet import : données appliquées après la création.
                pending_extras.append((catalog_module.normalize(rec["series"]),
                                       edition_key(rec.get("edition")) if with_edition else None, number, extras))
                if preview:
                    for field in EXTRA_FIELDS:
                        extra_counts[field] += field in extras
            if volume:
                matched += 1
                owned_now = volume["id"] in cat.possessions
                if rec["owned"] == owned_now:
                    already += owned_now
                    continue
                if not rec["owned"] and not allow_unown:
                    title = cat.series.get(cat.editions[volume["edition_id"]]["series_id"], {}).get("title", "?")
                    conflicts.append(f"{title} t.{volume['number']} : possédé ici, « non possédé » dans le fichier")
                    continue
                added += bool(rec["owned"])
                if preview:
                    continue
                connection.execute("INSERT OR REPLACE INTO local_possessions VALUES(?,?,?)", (volume["id"], int(rec["owned"]), now))
                if rec["owned"]:
                    connection.execute("INSERT OR IGNORE INTO local_follows VALUES(?,1,?)", (volume["edition_id"], now))
            elif rec.get("series") and number is not None and create_missing:
                ed = edition_key(rec.get("edition")) if with_edition else None
                group = to_create.setdefault((catalog_module.normalize(rec["series"]), ed),
                                             {"title": rec["series"], "publisher": rec.get("publisher", ""), "owned": set(), "max": 0,
                                              "isbns": {}, "edition": (rec.get("edition") or "").strip() if ed else None,
                                              "with_edition": with_edition})
                group["max"] = max(group["max"], number)
                if rec["owned"]:
                    group["owned"].add(number)
                if isbn:
                    group["isbns"][number] = isbn
            else:
                unmatched.append(rec.get("isbn") or f'{rec.get("series", "?")} t.{rec.get("number", "?")}')
    if preview:
        return {"preview": True, "matched": matched, "added": added, "already": already,
                "personal": extra_counts, "personal_conflicts": extra_conflicts[:100],
                "conflicts": conflicts[:100], "conflicts_count": len(conflicts),
                "to_create": [{"title": g["title"], "edition": g["edition"], "volumes": g["max"], "owned": len(g["owned"])}
                              for g in to_create.values()],
                "unmatched": unmatched[:50], "unmatched_count": len(unmatched)}
    created = []
    # Édition simple d'abord : les autres éditions d'une même série s'y rattachent ensuite.
    for (title_key, ed), group in sorted(to_create.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")):
        owned = ",".join(map(str, sorted(group["owned"])))
        series_id = series_by_title.get(title_key) if group["with_edition"] else None
        if series_id and ed:
            add_edition(series_id, group["edition"], group["publisher"], released=group["max"], owned=owned, isbns=group["isbns"])
            created.append(f'{group["title"]} — {group["edition"]}')
        else:
            result = create_series(group["title"], group["publisher"], released=group["max"], owned=owned,
                                   edition_title=group["edition"] or None, isbns=group["isbns"])
            series_by_title.setdefault(title_key, result["series_id"])
            created.append(group["title"] + (f' — {group["edition"]}' if group["edition"] else ""))
        matched += len(group["owned"])
    if pending_extras:
        with db.session() as connection:
            cat = catalog_module.Catalog(connection)
            by_key, by_edition_key = _volume_index(cat)
            for title_key, ed, number, extras in pending_extras:
                volume = by_edition_key.get((title_key, ed, number)) if ed is not None else by_key.get((title_key, number))
                if volume:
                    _apply_extras(connection, volume["id"], extras, f"t.{number}", extra_counts, extra_conflicts, False)
    personal = ", ".join(f"{n} {word}" for n, word in zip(
        (extra_counts[f] for f in EXTRA_FIELDS), ("lus", "prix payés", "emplacements", "notes")) if n)
    summary = (f"{matched} tomes rapprochés ({added} ajoutés, {already} déjà possédés), {len(created)} séries créées, "
               f"{len(unmatched)} non reconnus" + (f", {len(conflicts)} conflits non appliqués" if conflicts else "")
               + (f" ; {personal}" if personal else "")
               + (f", {len(extra_conflicts)} prix non importés" if extra_conflicts else ""))
    with db.session() as connection:
        log_import(connection, "import", label, summary)
    if matched or created:
        record("import", None, f"{label} : {summary}")
    return {"matched": matched, "added": added, "already": already, "created": created, "conflicts": conflicts[:100],
            "personal": extra_counts, "personal_conflicts": extra_conflicts[:100],
            "conflicts_count": len(conflicts), "unmatched": unmatched[:50], "unmatched_count": len(unmatched), "summary": summary}


def export_rows():
    """Collection complète au format réimportable (CSV) : une ligne par tome connu des séries suivies."""
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
        notes = {r["volume_id"]: dict(r) for r in connection.execute("SELECT * FROM volume_notes")}
    # Prix payé = registre des dépenses (tous exemplaires) ; date de sortie jamais sentinelle.
    header = ["Série", "Édition", "Éditeur", "Tome", "ISBN", "Possédé", "Lu", "Date de lecture", "Date de sortie",
              "Ajouté le", "Prix payé", "État", "Particularités", "Emplacement", "Prêté à", "Commande", "Note"]
    rows = [header]
    for edition_id in sorted(cat.collection_editions, key=lambda e: catalog_module.normalize(
            cat.series.get(cat.editions.get(e, {}).get("series_id"), {}).get("title"))):
        edition = cat.editions.get(edition_id)
        if not edition:
            continue
        title = cat.series.get(edition["series_id"], {}).get("title", "?")
        for v in cat.volumes_by_edition.get(edition_id, []):
            n = notes.get(v["id"], {})
            release = v["release_date"] if v["release_date"] and v["release_date"] != catalog_module.PAST else ""
            rows.append([title, edition.get("title") or "", cat.publishers.get(edition["publisher_id"], ""), v["number"],
                         v["isbn"] or "", "oui" if v["id"] in cat.possessions else "non",
                         "oui" if v["id"] in cat.reads else "non", cat.reads.get(v["id"]) or "", release,
                         (cat.possessions.get(v["id"]) or "")[:10], cat.paid.get(v["id"], ""), n.get("condition") or "",
                         n.get("special") or "", n.get("location") or "", cat.loaned.get(v["id"]) or "",
                         cat.order_status.get(v["id"]) or "", n.get("note") or ""])
    return rows


def rows_to_csv(rows):
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    for row in rows:
        # Neutralise l'injection de formules ; attention : "" in "=+-@" est vrai en Python.
        writer.writerow(["'" + c if isinstance(c, str) and c and c[0] in "=+-@" else c for c in row])
    return "﻿" + buffer.getvalue()  # BOM : ouverture directe correcte dans Excel


# ---- propagation assistée vers les autres outils ---------------------------------------
ACTION_LABELS = {"ajout": "Ajout", "retrait": "Retrait", "possede": "Tome(s) possédé(s)", "plus_possede": "Tome(s) retiré(s)",
                 "suivi": "Suivi", "import": "Import", "creation": "Création"}


def record(action, series_id, detail=""):
    """Note un changement fait dans l'addon, à reporter sur les autres outils.
    Regroupe les changements successifs d'une même série et action non encore traités."""
    with db.session() as connection:
        if not any(t.get("active") for t in db.get_setting(connection, "tools") or []):
            return  # aucun autre outil à tenir à jour : rien à reporter
        title = (connection.execute("SELECT title FROM series WHERE id=?", (series_id,)).fetchone() or {"title": "?"})["title"] \
            if series_id else "Collection"
        row = connection.execute("SELECT id, detail FROM outbox WHERE closed=0 AND action=? AND COALESCE(series_id,'')=? AND done='[]'",
                                 (action, series_id or "")).fetchone()
        if row:
            merged = ", ".join(dict.fromkeys(filter(None, [row["detail"], detail])))
            connection.execute("UPDATE outbox SET detail=?, created_at=? WHERE id=?", (merged, timeutil.now_iso(), row["id"]))
        else:
            connection.execute("INSERT INTO outbox(action, series_id, label, detail, created_at) VALUES(?,?,?,?,?)",
                               (action, series_id, title, detail, timeutil.now_iso()))


def outbox_items():
    with db.session() as connection:
        tools = [t for t in db.get_setting(connection, "tools") if t.get("active")]
        rows = [dict(r) for r in connection.execute("SELECT * FROM outbox WHERE closed=0 ORDER BY created_at DESC LIMIT 200")]
    items = []
    for row in rows:
        done = json.loads(row["done"])
        query = urllib.parse.quote_plus(row["label"])
        links = []
        for tool in tools:
            if tool["id"] in done:
                continue
            if "{mangacollec}" in tool["url"]:
                if not row["series_id"] or is_local(row["series_id"]):
                    url = f"https://www.google.com/search?q=site%3Amangacollec.com+{query}"
                else:
                    url = f"{config.MANGACOLLEC_BASE}/series/{row['series_id']}"
            else:
                url = tool["url"].replace("{query}", query)
            links.append({"tool": tool["id"], "name": tool["name"], "url": url})
        items.append({**row, "done": done, "links": links, "action_label": ACTION_LABELS.get(row["action"], row["action"])})
    return items


def outbox_done(item_id, tool=None):
    """Marque un outil comme mis à jour (ou tout l'élément si tool est None)."""
    with db.session() as connection:
        row = connection.execute("SELECT done FROM outbox WHERE id=?", (item_id,)).fetchone()
        if not row:
            raise ValueError("Élément inconnu.")
        active = {t["id"] for t in db.get_setting(connection, "tools") if t.get("active")}
        done = set(json.loads(row["done"])) | ({tool} if tool else active)
        connection.execute("UPDATE outbox SET done=?, closed=? WHERE id=?",
                           (json.dumps(sorted(done)), int(active <= done), item_id))
