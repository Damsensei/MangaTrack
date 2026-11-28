"""Statistiques détaillées : par auteur, série, éditeur, genre et année (achats, dépenses,
lectures, parutions). Tout est calculé depuis la base locale, sans réseau."""
from collections import defaultdict

from . import catalog as catalog_module, db


def _row():
    return {"owned": 0, "read": 0, "to_read": 0, "missing": 0, "upcoming": 0, "value": 0.0, "paid": 0.0,
            "pages_read": 0, "series": set()}


def _finish(rows, key_name):
    result = []
    for key, r in rows.items():
        series = r.pop("series")
        r.update({key_name: key, "series_count": len(series), "value": round(r["value"], 2), "paid": round(r["paid"], 2),
                  "read_rate": round(100 * r["read"] / r["owned"]) if r["owned"] else 0})
        result.append(r)
    return sorted(result, key=lambda r: (-r["owned"], str(r[key_name])))


def overview():
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
        editions, volumes = cat.collection()
        paid_dates = {r["volume_id"]: (r["paid_price"], r["purchase_date"]) for r in connection.execute(
            "SELECT volume_id, paid_price, purchase_date FROM volume_notes")}
        todo_spend = [dict(r) for r in connection.execute(
            "SELECT price, shipping, refund, purchased_at FROM todos WHERE status='achete' AND purchased_at IS NOT NULL")]
    groups = {name: defaultdict(_row) for name in ("author", "series", "publisher", "kind", "type")}
    years = defaultdict(lambda: {"acquired": 0, "read": 0, "pages_read": 0, "spent": 0.0, "released_owned": 0})
    series_ids = {}
    for v in volumes:
        edition = editions.get(v["edition_id"]) or {}
        keys = {"series": [v["series"]], "publisher": [v["publisher"]], "type": [v["type"]],
                "author": edition.get("authors") or ["Auteur inconnu"], "kind": edition.get("kinds") or ["Genre non renseigné"]}
        series_ids[v["series"]] = edition.get("series_id")
        owned = v["state"] == "possede"
        price = v["price_new"] or 0
        for group, names in keys.items():
            for name in names:
                r = groups[group][name]
                r["series"].add(edition.get("series_id"))
                if owned:
                    r["owned"] += 1
                    r["value"] += price
                    r["to_read"] += not v["read"]
                    if v.get("paid"):
                        r["paid"] += v["paid"]
                if v["read"]:
                    r["read"] += 1
                    r["pages_read"] += v["pages"] or 0
                r["missing"] += v["state"] == "manquant"
                r["upcoming"] += v["state"] == "a_paraitre"
        if owned and v.get("acquired_at"):
            years[v["acquired_at"][:4]]["acquired"] += 1
        if owned and v.get("release_date"):
            years[v["release_date"][:4]]["released_owned"] += 1
        if v["read"] and v.get("read_at"):
            years[v["read_at"][:4]]["read"] += 1
            years[v["read_at"][:4]]["pages_read"] += v["pages"] or 0
    # Dépenses réelles : liste d'achats (reçus) ; sinon prix payé saisi sur l'exemplaire.
    for t in todo_spend:
        years[t["purchased_at"][:4]]["spent"] += (t["price"] or 0) + (t["shipping"] or 0) - (t["refund"] or 0)
    if not todo_spend:
        for price, day in paid_dates.values():
            if price and day:
                years[day[:4]]["spent"] += price
    by_series = _finish(groups["series"], "name")
    for r in by_series:
        r["series_id"] = series_ids.get(r["name"])
    return {
        "by_author": _finish(groups["author"], "name"),
        "by_series": by_series,
        "by_publisher": _finish(groups["publisher"], "name"),
        "by_kind": _finish(groups["kind"], "name"),
        "by_type": _finish(groups["type"], "name"),
        "by_year": [{"year": y, **{k: round(val, 2) if isinstance(val, float) else val for k, val in d.items()}}
                    for y, d in sorted(years.items(), reverse=True) if y and y != "0001"],
    }
