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

from . import catalog as catalog_module, config, db, timeutil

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
    return db.get_meta(connection, "mangacollec_disabled") != "1"


def set_mangacollec_enabled(enabled):
    with db.session() as connection:
        db.set_meta(connection, "mangacollec_disabled", "0" if enabled else "1")


def adopt_mangacollec():
    """Copie suivis et possessions MangaCollec dans la collection locale (sans écraser une
    saisie locale existante). Ensuite, MangaCollec peut être désactivé sans rien perdre."""
    now = timeutil.now_iso()
    with db.session() as connection:
        follows = connection.execute(
            "INSERT OR IGNORE INTO local_follows SELECT edition_id, following, ? FROM follows", (now,)).rowcount
        owned = connection.execute(
            "INSERT OR IGNORE INTO local_possessions SELECT volume_id, 1, COALESCE(created_at, ?) FROM possessions", (now,)).rowcount
        summary = f"{follows} éditions suivies et {owned} tomes copiés en local"
        log_import(connection, "adoption", "MangaCollec", summary)
    return {"follows": follows, "owned": owned, "summary": summary}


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
                  edition_title=None, cover=None, isbns=None, total=None):
    """Crée une série locale (série + édition + tomes 1..N parus) et marque les tomes possédés."""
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
                "INSERT INTO volumes(id, edition_id, number, title, release_date, isbn, asin, image_url, nb_pages, not_sold, popularity, first_seen) "
                "VALUES(?,?,?,NULL,?,?,NULL,?,NULL,0,0,?)",
                (volume_id, edition_id, number, today if number <= released else None, isbns.get(number),
                 cover if number == 1 else None, now))
            if number in owned_numbers:
                connection.execute("INSERT OR REPLACE INTO local_possessions VALUES(?,1,?)", (volume_id, now))
        connection.execute("INSERT OR REPLACE INTO local_follows VALUES(?,1,?)", (edition_id, now))
    record("creation", series_id, f"{total} tome(s)" + (f", possédés t. {_ranges(owned_numbers)}" if owned_numbers else ""))
    return {"series_id": series_id, "edition_id": edition_id, "volumes": total, "owned": len(owned_numbers)}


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
            "INSERT INTO volumes(id, edition_id, number, title, release_date, isbn, asin, image_url, nb_pages, not_sold, popularity, first_seen) "
            "VALUES(?,?,?,NULL,?,?,NULL,NULL,NULL,0,0,?)",
            (volume_id, edition_id, number, release_date or timeutil.today(), isbn or None, timeutil.now_iso()))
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
        connection.execute("UPDATE volumes SET release_date=COALESCE(?, release_date), isbn=COALESCE(?, isbn) WHERE id=?",
                           (release_date or None, isbn or None, volume_id))


def delete_local_series(series_id):
    if not is_local(series_id):
        raise ValueError("Seules les séries créées dans l'addon se suppriment ; utiliser « Retirer de ma collection ».")
    with db.session() as connection:
        editions = [r[0] for r in connection.execute("SELECT id FROM editions WHERE series_id=?", (series_id,))]
        for edition_id in editions:
            volumes = [r[0] for r in connection.execute("SELECT id FROM volumes WHERE edition_id=?", (edition_id,))]
            for table in ("local_possessions", "volume_notes", "prices", "price_history", "loans"):
                connection.executemany(f"DELETE FROM {table} WHERE volume_id=?", [(v,) for v in volumes])  # noqa: S608
            connection.execute("DELETE FROM volumes WHERE edition_id=?", (edition_id,))
            connection.execute("DELETE FROM local_follows WHERE edition_id=?", (edition_id,))
        connection.execute("DELETE FROM editions WHERE series_id=?", (series_id,))
        for table in ("series", "series_info", "series_personal"):
            connection.execute(f"DELETE FROM {table} WHERE {'id' if table == 'series' else 'series_id'}=?", (series_id,))  # noqa: S608


def remove_from_collection(series_id):
    """Retire une série (toutes éditions) de la collection, quelle que soit la source :
    suivis marqués « retiré » (-1) et possessions marquées « non possédé »."""
    now = timeutil.now_iso()
    with db.session() as connection:
        editions = [r[0] for r in connection.execute("SELECT id FROM editions WHERE series_id=?", (series_id,))]
        for edition_id in editions:
            connection.execute("INSERT OR REPLACE INTO local_follows VALUES(?,-1,?)", (edition_id, now))
            connection.execute(
                """INSERT OR REPLACE INTO local_possessions SELECT v.id, 0, ? FROM volumes v
                   WHERE v.edition_id=? AND (v.id IN (SELECT volume_id FROM possessions)
                                             OR v.id IN (SELECT volume_id FROM local_possessions WHERE owned=1))""",
                (now, edition_id))
    record("retrait", series_id)
    return {"editions": len(editions)}


def restore_to_collection(series_id):
    """Annule le retrait : supprime les saisies locales de la série (retour à la source)."""
    with db.session() as connection:
        for (edition_id,) in connection.execute("SELECT id FROM editions WHERE series_id=?", (series_id,)).fetchall():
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
        known = connection.execute("SELECT COUNT(*) FROM volumes WHERE edition_id=?", (row["id"],)).fetchone()[0]
    record("ajout", series_id)
    return {"edition_id": row["id"], "known_volumes": known}


# ---- identification par ISBN (Open Library, puis Google Books) --------------------------
def isbn_lookup(isbn, opener=None):
    """Titre, éditeur, couverture d'un ISBN inconnu du catalogue ; None si introuvable."""
    digits = re.sub(r"[^0-9Xx]", "", isbn)
    headers = {"User-Agent": config.USER_AGENT, "Accept": "application/json"}
    open_url = opener or urllib.request.urlopen
    try:
        with open_url(urllib.request.Request(f"https://openlibrary.org/isbn/{digits}.json", headers=headers), timeout=15) as r:
            data = json.loads(r.read(1_000_000))
        title = data.get("title") or ""
        number = re.search(r"(?:tome|t\.?|vol\.?|volume)\s*0*(\d+)", title, re.I)
        return {"source": "Open Library", "isbn": digits, "title": title, "publisher": (data.get("publishers") or [""])[-1],
                "number": int(number.group(1)) if number else None, "series_guess": guess_series(title),
                "cover": f"https://covers.openlibrary.org/b/isbn/{digits}-M.jpg"}
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        pass
    try:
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
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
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
}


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
    return list(csv.reader(io.StringIO(text.lstrip("﻿")), delimiter=delimiter))


def rows_from_xlsx(content):
    from openpyxl import load_workbook
    sheet = load_workbook(io.BytesIO(content), read_only=True, data_only=True).active
    return [["" if c is None else str(c) for c in row] for row in sheet.iter_rows(values_only=True)]


def import_rows(rows, create_missing=True, label="import"):
    """Lignes (1re = en-têtes) : série, tome, ISBN, possédé, éditeur. Rapproche par ISBN puis
    par série + tome ; sinon crée des séries locales (si create_missing)."""
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    if not rows:
        raise ValueError("Fichier vide.")
    columns = [_column(h) for h in rows[0]]
    if "series" not in columns and "isbn" not in columns:
        raise ValueError("Colonnes attendues : « Série » et « Tome », ou « ISBN » (en-tête en première ligne).")
    records = []
    for row in rows[1:]:
        rec = {name: str(row[i]).strip() for i, name in enumerate(columns) if name and i < len(row)}
        owned = catalog_module.normalize(rec.get("owned", "oui"))
        rec["owned"] = owned not in ("non", "no", "0", "false", "manquant", "a acheter", "souhait", "envie")
        records.append(rec)
    return _apply_records(records, create_missing, label)


def import_isbns(text, label="liste d'ISBN"):
    isbns = re.findall(r"97[89][\d-]{10,14}|\b\d{9}[\dXx]\b", text)
    return _apply_records([{"isbn": i, "owned": True} for i in isbns], False, label)


def _apply_records(records, create_missing, label):
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
    by_isbn = {v["isbn"]: v for v in cat.volumes.values() if v["isbn"]}
    by_key = {}
    for v in cat.volumes.values():
        edition = cat.editions.get(v["edition_id"])
        if edition and v["number"] is not None:
            title = catalog_module.normalize(cat.series.get(edition["series_id"], {}).get("title"))
            # Priorité aux éditions de la collection pour « série + tome ».
            if (title, v["number"]) not in by_key or v["edition_id"] in cat.collection_editions:
                by_key[(title, v["number"])] = v
    matched, unmatched, to_create = 0, [], {}
    now = timeutil.now_iso()
    with db.session() as connection:
        for rec in records:
            isbn = re.sub(r"[^0-9Xx]", "", rec.get("isbn", ""))
            number = int(re.sub(r"\D", "", rec["number"])) if re.search(r"\d", rec.get("number", "")) else None
            volume = by_isbn.get(isbn) if isbn else None
            if not volume and rec.get("series") and number is not None:
                volume = by_key.get((catalog_module.normalize(rec["series"]), number))
            if volume:
                matched += 1
                connection.execute("INSERT OR REPLACE INTO local_possessions VALUES(?,?,?)", (volume["id"], int(rec["owned"]), now))
                if rec["owned"]:
                    connection.execute("INSERT OR IGNORE INTO local_follows VALUES(?,1,?)", (volume["edition_id"], now))
            elif rec.get("series") and number is not None and create_missing:
                group = to_create.setdefault(catalog_module.normalize(rec["series"]),
                                             {"title": rec["series"], "publisher": rec.get("publisher", ""), "owned": set(), "max": 0, "isbns": {}})
                group["max"] = max(group["max"], number)
                if rec["owned"]:
                    group["owned"].add(number)
                if isbn:
                    group["isbns"][number] = isbn
            else:
                unmatched.append(rec.get("isbn") or f'{rec.get("series", "?")} t.{rec.get("number", "?")}')
    created = []
    for group in to_create.values():
        result = create_series(group["title"], group["publisher"], released=group["max"],
                               owned=",".join(map(str, sorted(group["owned"]))), isbns=group["isbns"])
        created.append(group["title"])
        matched += len(group["owned"])
    summary = f"{matched} tomes rapprochés, {len(created)} séries créées, {len(unmatched)} non reconnus"
    with db.session() as connection:
        log_import(connection, "import", label, summary)
    if matched or created:
        record("import", None, f"{label} : {summary}")
    return {"matched": matched, "created": created, "unmatched": unmatched[:50], "unmatched_count": len(unmatched), "summary": summary}


def export_rows():
    """Collection complète au format réimportable (CSV) : une ligne par tome connu des séries suivies."""
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
        notes = {r["volume_id"]: dict(r) for r in connection.execute("SELECT * FROM volume_notes")}
    header = ["Série", "Édition", "Éditeur", "Tome", "ISBN", "Possédé", "Date de sortie", "Ajouté le",
              "Prix payé", "État", "Particularités", "Emplacement", "Note"]
    rows = [header]
    for edition_id in sorted(cat.collection_editions, key=lambda e: catalog_module.normalize(
            cat.series.get(cat.editions.get(e, {}).get("series_id"), {}).get("title"))):
        edition = cat.editions.get(edition_id)
        if not edition:
            continue
        title = cat.series.get(edition["series_id"], {}).get("title", "?")
        for v in cat.volumes_by_edition.get(edition_id, []):
            n = notes.get(v["id"], {})
            rows.append([title, edition.get("title") or "", cat.publishers.get(edition["publisher_id"], ""), v["number"],
                         v["isbn"] or "", "oui" if v["id"] in cat.possessions else "non", v["release_date"] or "",
                         (cat.possessions.get(v["id"]) or "")[:10], n.get("paid_price") or "", n.get("condition") or "",
                         n.get("special") or "", n.get("location") or "", n.get("note") or ""])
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
