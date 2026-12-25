"""Synchronisation MangaCollec -> SQLite.

Modes :
- rapide  : page collection seulement (possessions, suivis) ;
- complet : + pages série et auteur dont le cache est périmé ;
- force   : + toutes les pages série et auteur, quel que soit l'âge du cache.
"""
import json
import logging
import threading
from datetime import datetime, timedelta

from . import config, connectors, db, mangacollec, runtime, sources_diff, timeutil

log = logging.getLogger("mangatrack.sync")

state = {"running": False, "mode": None, "step": "", "done": 0, "total": 0,
         "started_at": None, "finished_at": None, "error": None, "new_volumes": 0}
_run_lock = threading.Lock()


def _b(value):
    return None if value is None else int(bool(value))


def store_catalog(connection, store, fetched_series=None, fetched_author=None):
    """Insère ou met à jour toutes les entités du store ; retourne les ids des tomes nouveaux."""
    now = timeutil.now_iso()
    for item in mangacollec.records(store, "types"):
        connection.execute("INSERT OR REPLACE INTO types VALUES(?,?)", (item["id"], item.get("title")))
    for item in mangacollec.records(store, "kinds"):
        connection.execute("INSERT OR REPLACE INTO kinds VALUES(?,?)", (item["id"], item.get("title")))
    for item in mangacollec.records(store, "jobs"):
        connection.execute("INSERT OR REPLACE INTO jobs VALUES(?,?)", (item["id"], item.get("title")))
    for item in mangacollec.records(store, "publishers"):
        connection.execute("INSERT OR REPLACE INTO publishers VALUES(?,?,?)",
                           (item["id"], item.get("title"), _b(item.get("closed"))))
    for item in mangacollec.records(store, "authors"):
        connection.execute(
            """INSERT INTO authors(id, name, first_name, fetched_at) VALUES(?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET name=excluded.name, first_name=excluded.first_name,
               fetched_at=COALESCE(excluded.fetched_at, authors.fetched_at)""",
            (item["id"], item.get("name"), item.get("first_name"),
             now if item["id"] == fetched_author else None))
    for item in mangacollec.records(store, "series"):
        kinds = item.get("kinds_ids")
        connection.execute(
            """INSERT INTO series(id, title, type_id, adult, kinds_ids, editions_count, fetched_at)
               VALUES(?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET title=excluded.title, type_id=excluded.type_id,
               adult=excluded.adult, kinds_ids=COALESCE(excluded.kinds_ids, series.kinds_ids),
               editions_count=excluded.editions_count,
               fetched_at=COALESCE(excluded.fetched_at, series.fetched_at)""",
            (item["id"], item.get("title"), item.get("type_id"), _b(item.get("adult_content")),
             json.dumps(kinds) if kinds else None, item.get("editions_count"),
             now if item["id"] == fetched_series else None))
    for item in mangacollec.records(store, "tasks"):
        connection.execute("INSERT OR REPLACE INTO tasks VALUES(?,?,?,?)",
                           (item["id"], item.get("series_id"), item.get("author_id"), item.get("job_id")))
    for item in mangacollec.records(store, "editions"):
        connection.execute(
            "INSERT OR REPLACE INTO editions VALUES(?,?,?,?,?,?,?,?,?,?)",
            (item["id"], item.get("series_id"), item.get("title"), item.get("publisher_id"),
             item.get("parent_edition_id"), item.get("volumes_count"), item.get("last_volume_number"),
             _b(item.get("commercial_stop")), _b(item.get("not_finished")), item.get("follow_editions_count")))
    known = {row[0] for row in connection.execute("SELECT id FROM volumes")}
    new = []
    for item in mangacollec.records(store, "volumes"):
        if item["id"] not in known:
            new.append(item["id"])
        connection.execute(
            """INSERT INTO volumes(id, edition_id, number, title, release_date, isbn, asin, image_url,
                   nb_pages, not_sold, popularity, first_seen)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET edition_id=excluded.edition_id, number=excluded.number,
               title=excluded.title, release_date=excluded.release_date, isbn=excluded.isbn,
               asin=excluded.asin, image_url=excluded.image_url,
               nb_pages=COALESCE(excluded.nb_pages, volumes.nb_pages), not_sold=excluded.not_sold,
               popularity=excluded.popularity""",
            (item["id"], item.get("edition_id"), item.get("number"), item.get("title"),
             item.get("release_date"), item.get("isbn"), item.get("asin"), item.get("image_url"),
             item.get("nb_pages"), _b(item.get("not_sold")), item.get("possessions_count"), now))
    return new


def store_collection(connection, collection):
    connection.execute("DELETE FROM follows")
    connection.executemany("INSERT OR REPLACE INTO follows VALUES(?,?)",
                           [(f["edition_id"], _b(f.get("following", True))) for f in collection["follows"]])
    connection.execute("DELETE FROM possessions")
    connection.executemany("INSERT OR REPLACE INTO possessions VALUES(?,?)",
                           [(p["volume_id"], p.get("created_at")) for p in collection["possessions"]])
    connection.execute("DELETE FROM box_possessions")
    connection.executemany("INSERT OR REPLACE INTO box_possessions VALUES(?,?)",
                           [(p["box_id"], p.get("created_at")) for p in collection["box_possessions"]])


def collection_series(connection):
    return [row[0] for row in connection.execute(
        """SELECT DISTINCT e.series_id FROM editions e
           WHERE e.id NOT LIKE 'local-%'
             AND e.id NOT IN (SELECT edition_id FROM local_follows WHERE following=-1)
             AND (e.id IN (SELECT edition_id FROM follows)
              OR e.id IN (SELECT edition_id FROM local_follows WHERE following=1)
              OR e.id IN (SELECT v.edition_id FROM volumes v JOIN possessions p ON p.volume_id=v.id)
              OR e.id IN (SELECT v.edition_id FROM volumes v JOIN local_possessions l ON l.volume_id=v.id WHERE l.owned=1))""")]


def has_local_collection(connection):
    return bool(connection.execute(
        "SELECT 1 FROM local_follows WHERE following=1 UNION SELECT 1 FROM local_possessions WHERE owned=1 LIMIT 1").fetchone())


def due_series(connection, force=False):
    """Séries à relire : jamais lues, ou cache périmé (plus souvent si une édition suivie est en cours)."""
    now = timeutil.now()
    due = []
    for series_id in collection_series(connection):
        row = connection.execute("SELECT fetched_at FROM series WHERE id=?", (series_id,)).fetchone()
        fetched = row["fetched_at"] if row else None
        if force or not fetched:
            due.append(series_id)
            continue
        ongoing = connection.execute(
            """SELECT 1 FROM editions e JOIN follows f ON f.edition_id=e.id
               WHERE e.series_id=? AND f.following=1 AND e.last_volume_number IS NULL
                 AND COALESCE(e.commercial_stop,0)=0 LIMIT 1""", (series_id,)).fetchone()
        age = timedelta(hours=config.SERIES_REFRESH_HOURS) if ongoing else timedelta(days=config.FINISHED_REFRESH_DAYS)
        if now - datetime.fromisoformat(fetched) > age:
            due.append(series_id)
    return due


def due_authors(connection, force=False):
    limit = (timeutil.now() - timedelta(days=config.AUTHOR_REFRESH_DAYS)).isoformat()
    series_ids = collection_series(connection)
    if not series_ids:
        return []
    marks = ",".join("?" * len(series_ids))
    rows = connection.execute(
        f"""SELECT DISTINCT a.id, a.fetched_at FROM tasks t JOIN authors a ON a.id=t.author_id
            WHERE t.series_id IN ({marks})""", series_ids).fetchall()
    return [row["id"] for row in rows if force or not row["fetched_at"] or row["fetched_at"] < limit]


def run(mode="complet", client=None, notifier=None):
    """Exécute une synchronisation ; refuse un second lancement concurrent."""
    if not _run_lock.acquire(blocking=False):
        return False
    client = client or mangacollec.Client()
    started = timeutil.now_iso()
    state.update(running=True, mode=mode, step="Collection", done=0, total=1, started_at=started,
                 finished_at=None, error=None, new_volumes=0)
    new_volumes = []
    errors = []
    reported = 0
    try:
        with db.session() as connection:
            initial = db.get_meta(connection, "initial_sync_done") != "1"
        username = runtime.mangacollec_user()
        with db.session() as connection:
            if db.get_meta(connection, "mangacollec_disabled") == "1" or not connectors.is_enabled("mangacollec", connection):
                username = ""  # connecteur désactivé : la collection est 100 % locale
        if username:
            store = client.collection(username)
            collection = mangacollec.parse_collection(store, username)
            with db.session() as connection:
                new_volumes += store_catalog(connection, store)
                store_collection(connection, collection)
                db.set_meta(connection, "user", json.dumps(collection["user"], ensure_ascii=False))
                db.set_meta(connection, "last_collection_sync", timeutil.now_iso())
            try:
                with db.session() as connection:
                    # Écarts « à reporter » désormais présents sur MangaCollec : fermés d'eux-mêmes.
                    reported = sources_diff.reconcile(connection)
            except Exception:  # noqa: BLE001 - la vérification ne doit jamais faire échouer la synchro
                log.exception("Vérification des écarts entre sources en échec")
        else:
            # Mode 100 % local : pas de profil MangaCollec, seules les pages série publiques
            # des éditions suivies localement sont relues (tomes, dates, ISBN).
            with db.session() as connection:
                if not has_local_collection(connection):
                    raise mangacollec.SourceError("Ni pseudo MangaCollec ni collection locale : rien à synchroniser.")
                db.set_meta(connection, "last_collection_sync", timeutil.now_iso())
        state["done"] = 1

        if mode in ("complet", "force"):
            with db.session() as connection:
                series_ids = due_series(connection, force=mode == "force")
            state.update(step="Séries", done=0, total=len(series_ids))
            for series_id in series_ids:
                try:
                    page = client.series(series_id)
                    with db.session() as connection:
                        new_volumes += store_catalog(connection, page, fetched_series=series_id)
                except mangacollec.SourceError as error:
                    errors.append(str(error))
                state["done"] += 1

            with db.session() as connection:
                author_ids = due_authors(connection, force=mode == "force")
            state.update(step="Auteurs", done=0, total=len(author_ids))
            for author_id in author_ids:
                try:
                    page = client.author(author_id)
                    with db.session() as connection:
                        store_catalog(connection, page, fetched_author=author_id)
                except mangacollec.SourceError as error:
                    errors.append(str(error))
                state["done"] += 1
            with db.session() as connection:
                db.set_meta(connection, "last_full_sync", timeutil.now_iso())

        with db.session() as connection:
            if initial:
                db.set_meta(connection, "initial_sync_done", "1")
                followed_new = []
            else:
                followed_new = _followed(connection, set(new_volumes))
        state["new_volumes"] = len(followed_new)
        if followed_new and notifier:
            notifier(followed_new)
        status = "ok" if not errors else "partiel"
        detail = f"{client.requests} pages lues, {len(followed_new)} nouveaux tomes suivis"
        if reported:
            detail += f", {reported} report(s) vérifié(s) sur MangaCollec"
        if errors:
            detail += f", {len(errors)} erreurs : " + " ; ".join(errors[:5])
    except Exception as error:  # noqa: BLE001 - le journal de synchro doit tout capturer
        log.exception("Synchronisation en échec")
        status, detail = "erreur", str(error)
        state["error"] = detail
    finally:
        finished = timeutil.now_iso()
        with db.session() as connection:
            connection.execute("INSERT INTO sync_log(started_at, finished_at, mode, status, detail) VALUES(?,?,?,?,?)",
                               (started, finished, mode, status, detail))
            connection.execute("DELETE FROM sync_log WHERE id NOT IN (SELECT id FROM sync_log ORDER BY id DESC LIMIT 50)")
        state.update(running=False, step="", finished_at=finished)
        _run_lock.release()
    return True


def _followed(connection, volume_ids):
    if not volume_ids:
        return []
    # Seuls les tomes à paraître comptent : l'ajout d'une série déjà parue ne doit pas
    # déclencher une alerte par ancien tome.
    marks = ",".join("?" * len(volume_ids))
    return [row[0] for row in connection.execute(
        f"""SELECT v.id FROM volumes v JOIN follows f ON f.edition_id=v.edition_id
            WHERE f.following=1 AND (v.release_date IS NULL OR v.release_date >= ?)
              AND v.id IN ({marks})""", [timeutil.today()] + list(volume_ids))]


def run_async(mode, notifier=None):
    if state["running"]:
        return False
    threading.Thread(target=run, kwargs={"mode": mode, "notifier": notifier}, daemon=True).start()
    return True
