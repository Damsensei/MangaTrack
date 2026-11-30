"""Envies (want list) et liste d'achats par priorité — besoin B5, lecture seule hors marquage.

Réutilise l'existant au lieu de le dupliquer :
- séries **suivies sans aucun tome possédé** (`follows` / `local_follows`) ;
- séries marquées « envie » (`series_personal.wish`, v11) — ni suivi, ni possession ;
- idées mises en liste d'achats (`todos` kind=`suggestion`, statut `a_acheter`) ;
- tomes non possédés de la liste d'achats « à acheter » (`todos` kind=`volume`).
Priorité 1 (haute) … 3 (basse) : `series_personal.priority` (v8) pour une série, sinon celle de
l'idée en liste, sinon 2 ; `todos.priority` pour un tome.

Coût estimé : prix connu (prix saisi sur l'article de la liste, relevé boutique, Google Books),
sinon barème de catégorie (app/valuation.py) ; `cost_estimated` signale l'usage du barème. Le coût
d'une série couvre ses tomes parus non possédés de l'édition suivie (sinon l'édition principale),
hors tomes déjà présents comme articles de la liste (pas de double comptage). Rien n'est payé ici :
le registre des dépenses n'est ni lu pour ces montants ni modifié."""
from . import catalog as catalog_module, db, timeutil, valuation

SORTS = ("priority", "release", "cost")
DEFAULT_PRIORITY = 2


def _editions_for(cat, series_id):
    editions = cat.editions_by_series.get(series_id, [])
    followed = [e for e in editions if cat.follows.get(e["id"])]
    if followed:
        return followed
    return [max(editions, key=lambda e: e["follow_count"] or 0)] if editions else []


def _sort_key(sort):
    if sort == "release":
        return lambda item: (item["next_release"] or "9999-99-99", item["priority"], item["title"].lower())
    if sort == "cost":
        return lambda item: (-item["cost"], item["priority"], item["title"].lower())
    return lambda item: (item["priority"], item["next_release"] or "9999-99-99", item["title"].lower())


def build(sort="priority"):
    if sort not in SORTS:
        raise ValueError(f"Tri inconnu (attendu : {', '.join(SORTS)}).")
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
        prices = valuation.Prices(connection, cat)
        todos = [dict(r) for r in connection.execute(
            "SELECT * FROM todos WHERE status='a_acheter' AND kind IN ('volume','suggestion') ORDER BY priority, created_at")]
    today = timeutil.today()
    items = []

    # ---- tomes de la liste d'achats « à acheter » -------------------------------------------
    listed_volumes = set()
    for todo in todos:
        if todo["kind"] != "volume" or todo["ref_id"] not in cat.volumes or todo["ref_id"] in cat.possessions:
            continue
        volume = cat.volumes[todo["ref_id"]]
        edition = cat.editions.get(volume["edition_id"])
        if not edition:
            continue
        listed_volumes.add(volume["id"])
        known_price = todo["price"] is not None
        value = None if known_price else prices.value(volume)
        release = None if volume["release_date"] == catalog_module.PAST else volume["release_date"]
        meta = cat.series_meta(edition["series_id"])
        items.append({
            "kind": "volume", "id": volume["id"], "todo_id": todo["id"], "series_id": edition["series_id"],
            "edition_id": edition["id"], "title": meta["series"], "edition": edition.get("title") or "Édition simple",
            "number": volume["number"], "label": todo["label"], "image": volume["image_url"],
            "priority": todo["priority"] or DEFAULT_PRIORITY,
            "release_date": release, "next_release": release if release and release > today else None,
            "released": bool(release) and release <= today or volume["release_date"] == catalog_module.PAST,
            "volumes": 1, "cost": round(todo["price"] if known_price else value["price"], 2),
            "cost_estimated": not known_price and value["estimated"],
            "price_source": "liste" if known_price else value["source"],
            "status": "a_acheter", "following": bool(cat.follows.get(edition["id"])),
            "wish": bool((cat.personal.get(edition["series_id"]) or {}).get("wish")),
        })

    # ---- séries non possédées : suivies, « envie », idées en liste ----------------------------
    candidates = {}
    for edition_id, following in cat.follows.items():
        edition = cat.editions.get(edition_id)
        if following and edition:
            candidates.setdefault(edition["series_id"], {"todo": None})
    for series_id, personal in cat.personal.items():
        if personal.get("wish") and series_id in cat.series:
            candidates.setdefault(series_id, {"todo": None})
    for todo in todos:
        if todo["kind"] != "suggestion" or not todo["ref_id"]:
            continue
        ref = todo["ref_id"]
        series_id = ref if ref in cat.series else (cat.editions.get(ref) or {}).get("series_id")
        if series_id:
            entry = candidates.setdefault(series_id, {"todo": None})
            entry["todo"] = entry["todo"] or todo
    for series_id, entry in candidates.items():
        if cat.owned_by_series.get(series_id) or series_id not in cat.series:
            continue
        personal = cat.personal.get(series_id) or {}
        wish = bool(personal.get("wish"))
        if not wish and not entry["todo"] and cat.is_removed_from_collection(series_id):
            continue
        editions = _editions_for(cat, series_id)
        if not editions:
            continue
        following = any(cat.follows.get(e["id"]) for e in editions)
        released, upcoming = [], []
        for edition in editions:
            for volume in cat.volumes_by_edition.get(edition["id"], []):
                if volume["not_sold"]:
                    continue
                if volume["release_date"] and volume["release_date"] <= today:
                    released.append(volume)
                elif volume["release_date"]:
                    upcoming.append(volume["release_date"])
        to_cost = [v for v in released if v["id"] not in listed_volumes]
        values = [prices.value(v) for v in to_cost]
        meta = cat.series_meta(series_id)
        main = editions[0]
        priority = personal.get("priority") or (entry["todo"] or {}).get("priority") or DEFAULT_PRIORITY
        items.append({
            "kind": "series", "id": series_id, "todo_id": (entry["todo"] or {}).get("id"), "series_id": series_id,
            "edition_id": main["id"], "title": meta["series"], "edition": main.get("title") or "Édition simple",
            "number": None, "label": meta["series"],
            "image": next((v["image_url"] for e in editions for v in cat.volumes_by_edition.get(e["id"], []) if v["image_url"]), None),
            "priority": priority, "release_date": None, "next_release": min(upcoming) if upcoming else None,
            "released": bool(released), "volumes": len(released),
            "total": sum(e["volumes_count"] or len(cat.volumes_by_edition.get(e["id"], [])) for e in editions),
            "volumes_in_list": len(released) - len(to_cost),
            "cost": round(sum(v["price"] for v in values), 2),
            "cost_estimated": any(v["estimated"] for v in values),
            "price_source": None,
            "status": "suivie" if following else ("envie" if wish else "a_acheter"),
            "following": following, "wish": wish, "demographic": meta["demographic"],
        })

    items.sort(key=_sort_key(sort))
    by_priority = []
    for level in (1, 2, 3):
        rows = [i for i in items if i["priority"] == level]
        by_priority.append({"priority": level, "count": len(rows),
                            "series": sum(1 for i in rows if i["kind"] == "series"),
                            "volumes": sum(i["volumes"] for i in rows),
                            "cost": round(sum(i["cost"] for i in rows), 2),
                            "estimated": sum(1 for i in rows if i["cost_estimated"])})
    return {
        "sort": sort, "items": items,
        "totals": {"count": len(items), "series": sum(1 for i in items if i["kind"] == "series"),
                   "volumes": sum(i["volumes"] for i in items), "cost": round(sum(i["cost"] for i in items), 2),
                   "estimated": sum(1 for i in items if i["cost_estimated"]), "by_priority": by_priority},
        "note": "Coût estimé : prix connu, sinon barème de catégorie. Rien n'est compté comme payé.",
    }


def set_series(series_id, wish, priority=None):
    """Ajoute/retire une série des envies (sans suivi ni possession) ; priorité facultative."""
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
        if series_id not in cat.series:
            raise LookupError("Série inconnue.")
        if wish and cat.owned_by_series.get(series_id):
            raise ValueError("Série déjà possédée (au moins un tome) : elle est dans la collection, pas dans les envies.")
        now = timeutil.now_iso()
        connection.execute("INSERT OR IGNORE INTO series_personal(series_id, updated_at) VALUES(?,?)", (series_id, now))
        if priority is not None:
            connection.execute("UPDATE series_personal SET wish=?, priority=?, updated_at=? WHERE series_id=?",
                               (int(wish), priority, now, series_id))
        else:
            connection.execute("UPDATE series_personal SET wish=?, updated_at=? WHERE series_id=?", (int(wish), now, series_id))
        row = connection.execute("SELECT wish, priority FROM series_personal WHERE series_id=?", (series_id,)).fetchone()
    return {"series_id": series_id, "wish": bool(row["wish"]), "priority": row["priority"]}
