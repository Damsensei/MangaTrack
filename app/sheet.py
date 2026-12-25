"""Fiche série agrégée (`GET /api/series/{id}/sheet`) : tout ce qu'affiche la page dédiée,
en une requête et sans réseau (l'enrichissement AniList/Wikipédia n'est lu que depuis le cache).

Séries liées et univers sont calculés ici, à la demande, et non plus dans /api/data."""
import json

from . import catalog as catalog_module, db, demographics, enrich, ledger


def _todo_view(todo):
    keys = ("id", "kind", "ref_id", "label", "status", "priority", "price", "shipping", "refund", "shop", "ordered_at",
            "expected_at", "received_at", "purchased_at", "order_ref", "condition", "target_price", "created_at")
    return {k: todo.get(k) for k in keys}


def build(series_id):
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
        if series_id not in cat.series:
            raise LookupError("Série inconnue.")
        info = connection.execute("SELECT anilist_json, wiki_json, anilist_at FROM series_info WHERE series_id=?",
                                  (series_id,)).fetchone()
        edition_ids = [e["id"] for e in cat.editions_by_series.get(series_id, [])]
        volume_ids = {v["id"] for e in edition_ids for v in cat.volumes_by_edition.get(e, [])}
        box_ids = {b for b, box in cat.boxes.items() if box["edition_id"] in edition_ids}
        todos = [dict(r) for r in connection.execute("SELECT * FROM todos WHERE kind='volume' ORDER BY created_at DESC")
                 if r["ref_id"] in volume_ids]
        lines = [line for line in ledger.rows(connection)
                 if line["volume_id"] in volume_ids or (line["box_id"] and line["box_id"] in box_ids)]
        language = enrich.content_language(connection)
        lists = [dict(r) for r in connection.execute(
            """SELECT l.id, l.kind, l.name FROM list_items i JOIN lists l ON l.id = i.list_id
               WHERE i.ref_kind='series' AND i.ref_id=? ORDER BY l.position, l.id""", (series_id,))]
    meta = cat.series_meta(series_id)
    anilist = json.loads(info["anilist_json"]) if info and info["anilist_json"] else None
    wiki = json.loads(info["wiki_json"]) if info and info["wiki_json"] else None
    chosen = enrich.synopsis(wiki, anilist, language)
    authors = []
    for author_id, job in cat.series_authors.get(series_id, []):
        name = cat.authors.get(author_id)
        if name and not any(a["name"] == name and a["role"] == (job or None) for a in authors):
            authors.append({"id": author_id, "name": name, "role": job or None})
    labels = {}
    editions = []
    for edition_id in sorted(edition_ids, key=lambda e: (e not in cat.collection_editions, -(cat.editions[e]["follow_count"] or 0))):
        view = cat.edition_view(edition_id)
        volumes = [cat.volume_view(v, view) for v in cat.volumes_by_edition.get(edition_id, [])]
        for v in volumes:
            labels[v["id"]] = f'{view["edition"]} t.{v["number"]}' if view["edition"] != "Édition simple" else f't.{v["number"]}'
        boxes = [{**box, "numbers": json.loads(box["numbers"]) if box["numbers"] else [], "owned": box["id"] in cat.box_possessions}
                 for box in cat.boxes.values() if box["edition_id"] == edition_id]
        editions.append({**view, "in_collection": edition_id in cat.collection_editions, "volumes": volumes, "boxes": boxes})
    collected = [e for e in editions if e["in_collection"]]
    upcoming = sorted((v for e in collected for v in e["volumes"] if v["state"] in ("a_paraitre", "date_inconnue")),
                      key=lambda v: v["release_date"] or "9999")
    paid_lines = [line for line in lines if line["kind"] in ledger.PAID_KINDS]
    history = [{**line, "label": line["label"] or labels.get(line["volume_id"])
                or (cat.boxes.get(line["box_id"]) or {}).get("title")} for line in lines]
    personal = cat.personal.get(series_id) or {}
    owned = sum(e["owned"] for e in collected)
    released = sum(e["released"] for e in collected)
    read = sum(e["read_count"] for e in collected)
    return {
        "series": {
            "id": series_id, "title": meta["series"], "type": meta["type"], "adult": meta["adult"],
            # Démographie : code (null = inconnue), libellé, origine (correction|genre|anilist|type).
            "demographic": meta["demographic"], "demographic_label": demographics.LABELS.get(meta["demographic"], "Inconnu"),
            "demographic_source": meta["demographic_source"],
            "genres": meta["kinds"] or (anilist or {}).get("genres") or [],
            "authors": authors,
            "alt_titles": [t for t in dict.fromkeys(filter(None, [(anilist or {}).get("title"), (anilist or {}).get("title_en"),
                                                                   (anilist or {}).get("native")])) if t != meta["series"]],
            # Résumé dans la langue choisie (Paramètres › Apparence), jamais dans une autre.
            "synopsis": chosen["text"], "synopsis_source": chosen["source"], "synopsis_url": chosen["url"],
            "synopsis_lang": chosen["lang"], "synopsis_other": chosen["other"],
            "status": editions[0]["status"] if editions else None,
            "status_label": editions[0]["status_label"] if editions else None,
            "cover": next((e["cover"] for e in editions if e["cover"]), None) or (anilist or {}).get("cover"),
            "score": (anilist or {}).get("score"), "years": (anilist or {}).get("years"),
            "enriched_at": info["anilist_at"] if info else None,
        },
        "in_collection": bool(collected),
        "removed": cat.is_removed_from_collection(series_id),
        "progress": {"owned": owned, "released": released, "read": read,
                     "missing": sum(e["missing"] for e in collected), "upcoming": sum(e["upcoming"] for e in collected),
                     "completion": round(100 * owned / released) if released else 0,
                     "read_rate": round(100 * read / owned) if owned else 0},
        "editions": editions,
        "upcoming": upcoming[:20],
        "related": cat.related(series_id),
        "universe": cat.universe(series_id),
        "purchases": {
            "orders": [_todo_view(t) for t in todos if t["status"] in ("a_acheter", "commande", "precommande")],
            "history": history,
            "received": [_todo_view(t) for t in todos if t["status"] == "achete"],
        },
        "spending": {**ledger.summarize(lines), "paid_lines": len(paid_lines)},
        "completion_cost": round(sum(e["missing_cost"] for e in collected), 2),
        "personal": {"rating": personal.get("rating"), "note": personal.get("note"), "priority": personal.get("priority"),
                     "favorite": bool(personal.get("favorite")), "wish": bool(personal.get("wish"))},
        "lists": lists,
    }
