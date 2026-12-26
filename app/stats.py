"""Statistiques filtrables (`GET /api/stats`) : une seule implémentation, calculée depuis la
base locale sans réseau.

Filtres : période `from`/`to` (AAAA-MM ou AAAA-MM-JJ, bornes incluses), `publisher` (nom),
`kind` (genre), `series` (identifiant). Le périmètre (éditeur, genre, série) restreint les
tomes ; la période restreint ce qui est daté : acquisitions, lectures, dépenses, sorties.

Finances : **uniquement le registre des dépenses** (app/ledger.py). L'ancienne règle « prix
saisis seulement si la liste d'achats est vide » est supprimée : elle produisait deux vérités.

Sections : overview, collection, finance, reading, by_author, by_publisher, by_kind,
by_edition, timeline (par mois), progression — plus les clés historiques by_series, by_type,
by_year (compatibilité)."""
from collections import defaultdict

from . import catalog as catalog_module, db, demographics, ledger, purchases, timeutil, valuation


def _row():
    return {"owned": 0, "read": 0, "to_read": 0, "missing": 0, "upcoming": 0, "value": 0.0, "paid": 0.0,
            "pages_read": 0, "series": set()}


def _finish(rows, key_name, extra=None):
    result = []
    for key, r in rows.items():
        series = r.pop("series")
        r.update({key_name: key, "series_count": len(series), "value": round(r["value"], 2), "paid": round(r["paid"], 2),
                  "read_rate": round(100 * r["read"] / r["owned"]) if r["owned"] else 0, **((extra or {}).get(key) or {})})
        result.append(r)
    return sorted(result, key=lambda r: (-r["owned"], str(r[key_name])))


def _bounds(start, end):
    low = (start or "")[:10]
    high = end or ""
    if len(high) == 7:
        high += "-31"
    if low and high and low > high:
        raise ValueError("Période invalide : « du » après « au ».")
    return low, high


def _in(day, low, high):
    """Date dans la période ; sans filtre, toute date (même inconnue) est retenue."""
    if not low and not high:
        return True
    if not day:
        return False
    day = day[:10]
    return (not low or day >= low) and (not high or day <= high)


def _month(day):
    return day[:7] if day else None


def _demographic_of(edition):
    return edition.get("demographic") or "inconnu"


def overview(start=None, end=None, publisher=None, kind=None, series=None, demographic=None):
    low, high = _bounds(start, end)
    if demographic and demographic != "inconnu" and demographic not in demographics.CODES:
        raise ValueError(f"Démographie inconnue (attendu : {', '.join(demographics.CODES)}, inconnu).")
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
        editions, volumes = cat.collection()
        lines = ledger.rows(connection)
        todos = [dict(r) for r in connection.execute("SELECT * FROM todos WHERE status IN ('commande','precommande')")]
        # Valeur actuelle estimée des tomes possédés du périmètre (la période ne s'y applique pas).
        scope_ids = None
        if publisher or kind or series or demographic:
            scope_ids = {v["id"] for v in volumes if v["edition_id"] in editions and (
                (not publisher or editions[v["edition_id"]].get("publisher") == publisher)
                and (not kind or kind in (editions[v["edition_id"]].get("kinds") or []))
                and (not series or editions[v["edition_id"]].get("series_id") == series)
                and (not demographic or _demographic_of(editions[v["edition_id"]]) == demographic))}
        # Un seul calcul : les totaux (résumé) ne dépendent pas du regroupement.
        worth_full = valuation.compute(connection, cat, "demographie", volume_ids=scope_ids, lines=lines)
        worth = {"paid": worth_full["paid_total"], "estimated_value": worth_full["estimated_value"],
                 "difference": worth_full["difference"], "by_source": worth_full["by_source"],
                 "unknown": worth_full["unknown"], "coverage": worth_full["coverage"], "owned": worth_full["owned"]}
    today = timeutil.today()

    def keep_edition(edition):
        return ((not publisher or edition.get("publisher") == publisher)
                and (not kind or kind in (edition.get("kinds") or []))
                and (not series or edition.get("series_id") == series)
                and (not demographic or _demographic_of(edition) == demographic))

    kept_editions = {e: view for e, view in editions.items() if keep_edition(view)}
    kept = [v for v in volumes if v["edition_id"] in kept_editions]
    scoped = bool(publisher or kind or series or demographic)
    kept_ids = {v["id"] for v in kept}
    kept_boxes = {b for b, box in cat.boxes.items() if box["edition_id"] in kept_editions}

    # ---- registre : filtré par période et par périmètre ----------------------------------
    def keep_line(line):
        if not _in(line["booked_on"], low, high):
            return False
        if not scoped:
            return True
        return line["volume_id"] in kept_ids or (line["box_id"] in kept_boxes if line["box_id"] else False)

    period_lines = [line for line in lines if keep_line(line)]
    paid_by_volume = defaultdict(float)
    for line in period_lines:
        if line["volume_id"] and line["kind"] in ledger.PAID_KINDS:
            paid_by_volume[line["volume_id"]] += line["amount"]

    groups = {name: defaultdict(_row) for name in ("author", "series", "publisher", "kind", "type", "edition", "demographic")}
    edition_extra = {}
    years = defaultdict(lambda: {"acquired": 0, "read": 0, "pages_read": 0, "spent": 0.0, "released_owned": 0})
    months = defaultdict(lambda: {"acquired": 0, "read": 0, "pages_read": 0, "paid": 0.0, "resale": 0.0, "released": 0})
    series_ids = {}
    owned_count = read_count = to_read = missing = upcoming = pages_owned = 0
    value_new = value_used = to_read_value = missing_cost = upcoming_cost = 0.0
    acquired_in_period = read_in_period = pages_read_period = released_in_period = 0
    for v in kept:
        edition = editions.get(v["edition_id"]) or {}
        label = edition.get("series", "?") + ("" if edition.get("edition") == "Édition simple" else f' — {edition.get("edition")}')
        edition_extra[label] = {"edition_id": v["edition_id"], "series_id": edition.get("series_id")}
        keys = {"series": [v["series"]], "publisher": [v["publisher"]], "type": [v["type"]], "edition": [label],
                "author": edition.get("authors") or ["Auteur inconnu"], "kind": edition.get("kinds") or ["Genre non renseigné"],
                "demographic": [_demographic_of(edition)]}
        series_ids[v["series"]] = edition.get("series_id")
        owned = v["state"] == "possede"
        price = v["price_new"] or 0
        quantity = 1 + (v.get("copies") or 0)   # exemplaires en plus : comptés dans la valeur
        acquired_ok = owned and _in(v.get("acquired_at"), low, high)
        read_ok = v["read"] and _in(v.get("read_at"), low, high)
        for group, names in keys.items():
            for name in names:
                r = groups[group][name]
                r["series"].add(edition.get("series_id"))
                if owned:
                    r["owned"] += 1
                    r["value"] += price * quantity
                    r["to_read"] += not v["read"]
                r["paid"] += paid_by_volume.get(v["id"], 0.0)
                if read_ok:
                    r["read"] += 1
                    r["pages_read"] += v["pages"] or 0
                r["missing"] += v["state"] == "manquant"
                r["upcoming"] += v["state"] == "a_paraitre"
        if owned:
            owned_count += 1
            value_new += price * quantity
            value_used += (v["price_used"] or 0) * quantity
            pages_owned += v["pages"] or 0
            if not v["read"]:
                to_read += 1
                to_read_value += price
        if v["read"]:
            read_count += 1
        if v["state"] == "manquant":
            missing += 1
            missing_cost += price
        if v["state"] == "a_paraitre" and cat.follows.get(v["edition_id"]):
            upcoming += 1
            upcoming_cost += price
        if acquired_ok:
            acquired_in_period += 1
            if v.get("acquired_at"):
                years[v["acquired_at"][:4]]["acquired"] += 1
                months[_month(v["acquired_at"])]["acquired"] += 1
        if owned and v.get("release_date") and _in(v["release_date"], low, high):
            years[v["release_date"][:4]]["released_owned"] += 1
        if v.get("release_date") and v["release_date"] <= today and _in(v["release_date"], low, high) and (low or high):
            released_in_period += 1
        if v.get("release_date") and cat.follows.get(v["edition_id"]) and _in(v["release_date"], low, high):
            months[_month(v["release_date"])]["released"] += 1
        if read_ok:
            read_in_period += 1
            pages_read_period += v["pages"] or 0
            if v.get("read_at"):
                years[v["read_at"][:4]]["read"] += 1
                years[v["read_at"][:4]]["pages_read"] += v["pages"] or 0
                months[_month(v["read_at"])]["read"] += 1
                months[_month(v["read_at"])]["pages_read"] += v["pages"] or 0
    for line in period_lines:
        if not line["booked_on"]:
            continue
        if line["kind"] in ledger.PAID_KINDS:
            years[line["booked_on"][:4]]["spent"] += line["amount"]
            months[_month(line["booked_on"])]["paid"] += line["amount"]
        else:
            months[_month(line["booked_on"])]["resale"] += line["amount"]

    totals = ledger.summarize(period_lines)
    priced = [line for line in period_lines if line["kind"] == "achat" and line["volume_id"]]
    committed = [t for t in todos if not scoped or t["ref_id"] in kept_ids]
    by_series = _finish(groups["series"], "name")
    for r in by_series:
        r["series_id"] = series_ids.get(r["name"])
    followed = [e for e in kept_editions.values() if e["following"] == "suivie"]
    complete = [e for e in followed if e["complete"]]
    series_spent = defaultdict(float)
    for line in period_lines:
        if line["kind"] in ledger.PAID_KINDS:
            series_id = purchases.line_series(cat, line)
            if series_id:
                series_spent[series_id] += line["amount"]
    by_status = defaultdict(int)
    for e in followed:
        by_status[e["status_label"]] += 1
    cumulative, running = [], 0
    timeline = []
    for month in sorted(m for m in months if m and m != "0001-01"):
        entry = months[month]
        running += entry["acquired"]
        cumulative.append({"month": month, "owned": running})
        timeline.append({"month": month, **{k: round(val, 2) if isinstance(val, float) else val for k, val in entry.items()}})
    completion = round(100 * owned_count / (owned_count + missing)) if owned_count else 0
    return {
        "filters": {"from": start, "to": end, "publisher": publisher, "kind": kind, "series": series,
                    "demographic": demographic},
        "overview": {
            "owned": owned_count, "read": read_count, "to_read": to_read, "missing": missing, "upcoming": upcoming,
            "series": len({e["series_id"] for e in kept_editions.values() if e["owned"]}),
            "editions": len(followed), "editions_owned": len([e for e in kept_editions.values() if e["owned"]]),
            "value_new": round(value_new, 2), "paid": totals["paid"], "completion": completion,
            "acquired": acquired_in_period, "read_in_period": read_in_period,
        },
        "collection": {
            "owned": owned_count, "editions": len(followed), "complete_editions": len(complete),
            "boxes": len([b for b in cat.collection_boxes if not scoped or b in kept_boxes]),
            "missing": missing, "missing_cost": round(missing_cost, 2), "upcoming": upcoming, "upcoming_cost": round(upcoming_cost, 2),
            "value_new": round(value_new, 2), "value_used": round(value_used, 2),
            "average_price": round(value_new / owned_count, 2) if owned_count else 0,
            "pages": pages_owned, "shelf_cm": round(owned_count * 1.6), "acquired_in_period": acquired_in_period,
            "released_in_period": released_in_period,
            "by_status": [{"label": k, "count": n} for k, n in sorted(by_status.items(), key=lambda kv: -kv[1])],
            "loans": sum(1 for v in kept if v["loaned_to"]),
        },
        "finance": {
            **totals,
            "average_paid": round(sum(line["amount"] for line in priced) / len(priced), 2) if priced else None,
            "paid_volumes": len({line["volume_id"] for line in priced}),
            "committed": round(sum((t["price"] or 0) + (t["shipping"] or 0) for t in committed), 2),
            "preorders": sum(1 for t in committed if t["status"] == "precommande"),
            "by_source": [{"source": s, **ledger.summarize([line for line in period_lines if line["source"] == s])}
                          for s in ledger.SOURCES if any(line["source"] == s for line in period_lines)],
            "by_month": [{"month": t["month"], "paid": t["paid"], "resale": t["resale"]} for t in timeline if t["paid"] or t["resale"]],
            "top_series": [{"series_id": s, "name": cat.series.get(s, {}).get("title"), "paid": round(amount, 2)}
                           for s, amount in sorted(series_spent.items(), key=lambda kv: -kv[1])[:15]],
            "source": "registre des dépenses (ledger)",
            # Valeur actuelle estimée (fictive), à côté du payé de la période — jamais additionnés.
            "estimated_value": worth["estimated_value"],
            "valuation": {**worth, "paid": totals["paid"]},
        },
        "reading": {
            "read": read_count, "read_in_period": read_in_period, "pages_read": pages_read_period, "to_read": to_read,
            "to_read_value": round(to_read_value, 2), "read_rate": round(100 * read_count / owned_count) if owned_count else 0,
            "by_month": [{"month": t["month"], "read": t["read"], "pages_read": t["pages_read"]} for t in timeline if t["read"]],
        },
        "by_author": _finish(groups["author"], "name"),
        "by_series": by_series,
        "by_publisher": _finish(groups["publisher"], "name"),
        "by_kind": _finish(groups["kind"], "name"),
        # Même forme que by_kind ; name = code (shonen…, « inconnu »), label lisible, valeur estimée
        # (fictive, périmètre et non période) à côté du payé de la période.
        "by_demographic": _finish(groups["demographic"], "name", {
            key: {"label": demographics.LABELS.get(None if key == "inconnu" else key, "Inconnu"),
                  "estimated_value": next((g["value"] for g in worth_full["groups"] if g["key"] == key), 0.0)}
            for key in groups["demographic"]}),
        "by_type": _finish(groups["type"], "name"),
        "by_edition": _finish(groups["edition"], "name", edition_extra),
        "by_year": [{"year": y, **{k: round(val, 2) if isinstance(val, float) else val for k, val in d.items()}}
                    for y, d in sorted(years.items(), reverse=True) if y and y != "0001"],
        "timeline": timeline,
        "progression": {
            "completion": completion,
            "cumulative": cumulative,
            "closest_to_complete": [{"edition_id": e["id"], "series_id": e["series_id"], "label": e["series"]
                                     + ("" if e["edition"] == "Édition simple" else f' — {e["edition"]}'),
                                     "missing": e["missing"], "missing_cost": e["missing_cost"], "completion": e["completion"]}
                                    for e in sorted((e for e in followed if e["missing"]), key=lambda e: (e["missing"], e["series"]))[:15]],
            "distribution": [{"label": label, "count": sum(1 for e in followed if lo <= e["completion"] < hi)}
                             for label, lo, hi in (("< 25 %", 0, 25), ("25-49 %", 25, 50), ("50-74 %", 50, 75),
                                                   ("75-99 %", 75, 100), ("100 %", 100, 101))],
        },
    }
