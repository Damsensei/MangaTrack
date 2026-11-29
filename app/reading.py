"""Lecture : ce qu'il me reste à lire, ma liste de lecture, et l'état de ce que j'ai lu.

- `reads` : un tome lu (date de lecture, inconnue pour les lectures reprises de l'ancien
  « lu jusqu'au tome N »).
- `reading.read_upto` (historique) reste tenu à jour : plus haut tome lu de l'édition.
- `reading_queue` : éditions que je veux lire en priorité, dans mon ordre.
"""
from collections import Counter, defaultdict
from datetime import date, timedelta

from . import catalog as catalog_module, db, timeutil


def _sync_upto(connection, edition_id):
    row = connection.execute(
        "SELECT MAX(v.number) FROM reads r JOIN volumes v ON v.id = r.volume_id WHERE v.edition_id=?", (edition_id,)).fetchone()
    if row[0] is None:
        connection.execute("DELETE FROM reading WHERE edition_id=?", (edition_id,))
    else:
        connection.execute("INSERT OR REPLACE INTO reading VALUES(?,?,?)", (edition_id, row[0], timeutil.now_iso()))


def set_read(volume_id, read=True, read_at=None):
    """Marque un tome lu (date du jour par défaut) ou non lu."""
    with db.session() as connection:
        volume = connection.execute("SELECT edition_id FROM volumes WHERE id=?", (volume_id,)).fetchone()
        if not volume:
            raise ValueError("Tome inconnu.")
        if read:
            connection.execute(
                "INSERT INTO reads(volume_id, read_at, created_at) VALUES(?,?,?) "
                "ON CONFLICT(volume_id) DO UPDATE SET read_at=COALESCE(excluded.read_at, reads.read_at)",
                (volume_id, read_at or timeutil.today(), timeutil.now_iso()))
        else:
            connection.execute("DELETE FROM reads WHERE volume_id=?", (volume_id,))
        _sync_upto(connection, volume["edition_id"])
        # Édition terminée de lire : elle sort de la liste de lecture.
        if read:
            left = connection.execute(
                """SELECT COUNT(*) FROM volumes v WHERE v.edition_id=? AND v.id NOT IN (SELECT volume_id FROM reads)
                   AND (v.id IN (SELECT volume_id FROM local_possessions WHERE owned=1) OR v.id IN (SELECT volume_id FROM possessions))""",
                (volume["edition_id"],)).fetchone()[0]
            if not left:
                connection.execute("DELETE FROM reading_queue WHERE edition_id=?", (volume["edition_id"],))
    return {"volume_id": volume_id, "read": read}


def set_read_until(volume_id, read=True):
    """Façon « vu jusqu'ici » : lu = ce tome et tous les précédents de l'édition ;
    non lu = ce tome et tous les suivants. La lecture ne dépend pas de la possession
    (un tome emprunté se lit aussi). Les dates de lecture existantes sont conservées."""
    now, today = timeutil.now_iso(), timeutil.today()
    with db.session() as connection:
        volume = connection.execute("SELECT edition_id, number FROM volumes WHERE id=?", (volume_id,)).fetchone()
        if not volume or volume["number"] is None:
            raise ValueError("Tome inconnu.")
        if read:
            rows = connection.execute("SELECT id FROM volumes WHERE edition_id=? AND number<=?", (volume["edition_id"], volume["number"])).fetchall()
            changed = sum(connection.execute("INSERT OR IGNORE INTO reads(volume_id, read_at, created_at) VALUES(?,?,?)",
                                             (r["id"], today, now)).rowcount for r in rows)
        else:
            rows = connection.execute("SELECT id FROM volumes WHERE edition_id=? AND number>=?", (volume["edition_id"], volume["number"])).fetchall()
            changed = sum(connection.execute("DELETE FROM reads WHERE volume_id=?", (r["id"],)).rowcount for r in rows)
        _sync_upto(connection, volume["edition_id"])
    return {"changed": changed, "read": read}


def set_upto(edition_id, upto):
    """Compatibilité « Lu jusqu'au tome N » : tomes 1..N lus (date du jour si nouveaux),
    tomes au-delà non lus ; None = ne plus suivre la lecture de cette édition."""
    now, today = timeutil.now_iso(), timeutil.today()
    with db.session() as connection:
        volumes = connection.execute("SELECT id, number FROM volumes WHERE edition_id=?", (edition_id,)).fetchall()
        if upto is None:
            connection.executemany("DELETE FROM reads WHERE volume_id=?", [(v["id"],) for v in volumes])
            connection.execute("DELETE FROM reading WHERE edition_id=?", (edition_id,))
            return {"status": "ok"}
        for v in volumes:
            if v["number"] is not None and v["number"] <= upto:
                connection.execute("INSERT OR IGNORE INTO reads(volume_id, read_at, created_at) VALUES(?,?,?)", (v["id"], today, now))
            else:
                connection.execute("DELETE FROM reads WHERE volume_id=?", (v["id"],))
        connection.execute("INSERT OR REPLACE INTO reading VALUES(?,?,?)", (edition_id, upto, now))
    return {"status": "ok"}


def queue_add(edition_id):
    with db.session() as connection:
        if not connection.execute("SELECT 1 FROM editions WHERE id=?", (edition_id,)).fetchone():
            raise ValueError("Édition inconnue.")
        last = connection.execute("SELECT COALESCE(MAX(position), 0) FROM reading_queue").fetchone()[0]
        connection.execute("INSERT OR IGNORE INTO reading_queue VALUES(?,?,?)", (edition_id, last + 1, timeutil.now_iso()))
    return {"status": "ok"}


def queue_remove(edition_id):
    with db.session() as connection:
        connection.execute("DELETE FROM reading_queue WHERE edition_id=?", (edition_id,))
    return {"status": "ok"}


def queue_order(edition_ids):
    with db.session() as connection:
        for position, edition_id in enumerate(dict.fromkeys(edition_ids), start=1):
            connection.execute("UPDATE reading_queue SET position=? WHERE edition_id=?", (position, edition_id))
    return {"status": "ok"}


def _month(day, delta):
    index = day.year * 12 + day.month - 1 + delta
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def overview():
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
        reads = {r["volume_id"]: r["read_at"] for r in connection.execute("SELECT volume_id, read_at FROM reads")}
        queue = [r["edition_id"] for r in connection.execute("SELECT edition_id FROM reading_queue ORDER BY position")]
    today = date.fromisoformat(timeutil.today())
    owned = [v for vid, v in cat.volumes.items() if vid in cat.possessions and v["edition_id"] in cat.collection_editions]
    owned_ids = {v["id"] for v in owned}
    by_edition = defaultdict(list)
    for v in owned:
        by_edition[v["edition_id"]].append(v)

    def entry(edition_id):
        edition = cat.editions[edition_id]
        mine = sorted(by_edition.get(edition_id, []), key=lambda v: v["number"] or 0)
        unread = [v for v in mine if v["id"] not in reads]
        read_count = len(mine) - len(unread)
        nxt = unread[0] if unread else None
        meta = cat.series_meta(edition["series_id"])
        return {
            "edition_id": edition_id, "series_id": edition["series_id"], "series": meta["series"],
            "edition": edition.get("title") or "Édition simple", "kinds": meta["kinds"], "authors": meta["authors"],
            "owned": len(mine), "read": read_count, "unread": len(unread),
            "unread_numbers": [v["number"] for v in unread][:200],
            "next": {"id": nxt["id"], "number": nxt["number"], "image": nxt["image_url"]} if nxt else None,
            "cover": next((v["image_url"] for v in mine if v["image_url"]), None),
            "pages_left": sum(v["nb_pages"] or 0 for v in unread),
            "in_queue": edition_id in queue,
            "last_read": max((reads[v["id"]] for v in mine if reads.get(v["id"])), default=None),
        }

    entries = {e: entry(e) for e in by_edition}
    in_progress = sorted((x for x in entries.values() if x["read"] and x["unread"] and not x["in_queue"]),
                         key=lambda x: (x["last_read"] or "", x["read"]), reverse=True)
    queued = [entries[e] for e in queue if e in entries and entries[e]["unread"]]
    not_started = sorted((x for x in entries.values() if not x["read"] and not x["in_queue"]),
                         key=lambda x: (-x["owned"], catalog_module.normalize(x["series"])))
    finished = sorted((x for x in entries.values() if x["read"] and not x["unread"]), key=lambda x: x["last_read"] or "", reverse=True)

    # ---- statistiques
    read_owned = [cat.volumes[v] for v in reads if v in cat.volumes]
    dated = [d for d in reads.values() if d]
    months = [_month(today, -i) for i in range(11, -1, -1)]
    per_month = Counter(d[:7] for d in dated)
    last_30 = sum(1 for d in dated if date.fromisoformat(d[:10]) >= today - timedelta(days=30))
    last_365 = sum(1 for d in dated if date.fromisoformat(d[:10]) >= today - timedelta(days=365))
    pile = sum(x["unread"] for x in entries.values())
    # Rythme mesuré sur la période réellement couverte (au plus 12 mois, au moins 1) ; pas
    # d'estimation de durée avant 5 lectures datées : trop peu de recul pour être utile.
    recent = sorted(d[:10] for d in dated if date.fromisoformat(d[:10]) >= today - timedelta(days=365))
    span = max(1.0, min(12.0, (today - date.fromisoformat(recent[0])).days / 30.4)) if recent else 1.0
    pace = len(recent) / span if recent else 0.0
    kinds, authors = Counter(), Counter()
    for v in read_owned:
        edition = cat.editions.get(v["edition_id"])
        if edition:
            meta = cat.series_meta(edition["series_id"])
            kinds.update(meta["kinds"])
            authors.update(meta["authors"])
    pile_value = 0.0
    for x in entries.values():
        edition = cat.editions[x["edition_id"]]
        for v in by_edition[x["edition_id"]]:
            if v["id"] not in reads:
                pile_value += cat.volume_price(v, edition)[0]
    stats = {
        "read_volumes": len(read_owned), "read_owned": sum(1 for v in reads if v in owned_ids),
        "owned_volumes": len(owned), "pile": pile, "pile_value": round(pile_value, 2),
        "percent_read": round(100 * sum(1 for v in reads if v in owned_ids) / len(owned)) if owned else 0,
        "pages_read": sum(v["nb_pages"] or 0 for v in read_owned),
        "pages_unknown": sum(1 for v in read_owned if not v["nb_pages"]),
        "series_finished": len(finished), "series_in_progress": len(in_progress) + sum(1 for x in queued if x["read"]),
        "series_not_started": len(not_started),
        "undated_reads": len(reads) - len(dated),
        "this_month": per_month.get(_month(today, 0), 0), "last_30_days": last_30, "last_12_months": last_365,
        "pace_per_month": round(pace, 1),
        "months_to_clear": round(pile / pace, 1) if pace and len(recent) >= 5 else None,
        "history": [{"month": m, "count": per_month.get(m, 0)} for m in months],
        "top_kinds": kinds.most_common(6), "top_authors": authors.most_common(6),
    }
    return {"in_progress": in_progress, "queue": queued, "not_started": not_started[:200],
            "finished": finished[:100], "stats": stats}
