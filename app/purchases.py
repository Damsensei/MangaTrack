"""Collection physique et achats : exemplaires, coffrets, commandes, réception, budget, plan.

Montants en euros décimaux arrondis au centime (compatibilité des données existantes).
Vocabulaire budget :
- payé       : article reçu/acheté (todos.status = 'achete'), date = purchased_at ;
- engagé     : commandé non reçu (status = 'commande') ;
- estimé     : sorties suivies non achetées ni commandées (prix relevé ou moyen) ;
- remboursé  : todos.refund ; revente : copies vendues (sold_price).
"""
import json
import re
from collections import defaultdict

from . import catalog as catalog_module, db, library, timeutil

COPY_FIELDS = ("condition", "location", "paid_price", "purchase_date", "shop", "special", "note",
               "status", "sold_price", "sold_at")


def _money(value):
    return round(float(value or 0), 2)


# ---- exemplaires physiques ---------------------------------------------------------------
def _owned(connection, volume_id):
    cat = catalog_module.Catalog(connection)
    return volume_id in cat.possessions


def copies(volume_id):
    with db.session() as connection:
        first = connection.execute("SELECT * FROM volume_notes WHERE volume_id=?", (volume_id,)).fetchone()
        extra = [dict(r) for r in connection.execute("SELECT * FROM copies WHERE volume_id=? ORDER BY id", (volume_id,))]
        owned = _owned(connection, volume_id)
    return {"volume_id": volume_id, "owned": owned, "first": dict(first) if first else None, "extra": extra,
            "count": (1 if owned else 0) + sum(1 for c in extra if c["status"] != "vendu")}


def add_copy(volume_id, **values):
    """Ajoute un exemplaire. Tome non possédé : il devient possédé et ces informations
    décrivent son premier exemplaire. Sinon : exemplaire supplémentaire (doublon voulu)."""
    now = timeutil.now_iso()
    with db.session() as connection:
        row = connection.execute("SELECT e.series_id, v.number FROM volumes v JOIN editions e ON e.id=v.edition_id WHERE v.id=?",
                                 (volume_id,)).fetchone()
        if not row:
            raise ValueError("Tome inconnu.")
        if not _owned(connection, volume_id):
            connection.execute("INSERT OR REPLACE INTO local_possessions VALUES(?,1,?)", (volume_id, now))
            fields = ("paid_price", "purchase_date", "shop", "condition", "special", "location", "note")
            connection.execute(
                f"""INSERT INTO volume_notes(volume_id, {", ".join(fields)}, updated_at) VALUES(?,{",".join("?" * len(fields))},?)
                    ON CONFLICT(volume_id) DO UPDATE SET {", ".join(f"{f}=COALESCE(excluded.{f}, volume_notes.{f})" for f in fields)},
                    updated_at=excluded.updated_at""",  # noqa: S608 - colonnes fixes
                (volume_id, *[values.get(f) for f in fields], now))
            mode, copy_id = "premier", None
        else:
            cursor = connection.execute(
                f"INSERT INTO copies(volume_id, {', '.join(COPY_FIELDS)}, created_at) VALUES(?,{','.join('?' * len(COPY_FIELDS))},?)",  # noqa: S608
                (volume_id, *[values.get(f) if f != "status" else values.get(f) or "possede" for f in COPY_FIELDS], now))
            mode, copy_id = "supplementaire", cursor.lastrowid
    library.record("possede", row["series_id"], f"t.{row['number']}" + (" (exemplaire supplémentaire)" if mode != "premier" else ""))
    return {"mode": mode, "copy_id": copy_id}


def update_copy(copy_id, changes):
    changes = {k: v for k, v in changes.items() if k in COPY_FIELDS}
    if not changes:
        return {"status": "inchangé"}
    if changes.get("status") == "vendu" and "sold_at" not in changes:
        changes["sold_at"] = timeutil.today()
    with db.session() as connection:
        cursor = connection.execute(f"UPDATE copies SET {', '.join(f'{k}=?' for k in changes)} WHERE id=?",  # noqa: S608 - liste blanche
                                    [*changes.values(), copy_id])
        if not cursor.rowcount:
            raise ValueError("Exemplaire inconnu.")
    return {"status": "ok"}


def delete_copy(copy_id):
    with db.session() as connection:
        if not connection.execute("DELETE FROM copies WHERE id=?", (copy_id,)).rowcount:
            raise ValueError("Exemplaire inconnu.")
    return {"status": "ok"}


# ---- coffrets -----------------------------------------------------------------------------
def boxes():
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
        rows = [dict(r) for r in connection.execute("SELECT * FROM boxes ORDER BY title")]
    result = []
    for box in rows:
        edition = cat.editions.get(box["edition_id"]) or {}
        numbers = json.loads(box["numbers"]) if box["numbers"] else []
        result.append({**box, "numbers": numbers, "owned": box["id"] in cat.box_possessions,
                       "series": cat.series.get(edition.get("series_id"), {}).get("title"),
                       "edition": edition.get("title") or "Édition simple"})
    # Coffrets possédés connus seulement par leur identifiant (source MangaCollec non détaillée).
    known = {b["id"] for b in rows}
    for box_id in sorted(set(cat.box_possessions) - known):
        result.append({"id": box_id, "title": "Coffret (détail non fourni par la source)", "numbers": [], "owned": True,
                       "source": "mangacollec", "edition_id": None, "series": None, "edition": None})
    return result


def create_box(edition_id, title, numbers="", isbn=None, price=None, release_date=None, owned=False):
    parsed = sorted(library.parse_numbers(numbers)) if numbers else []
    box_id = library.new_id()
    with db.session() as connection:
        if not connection.execute("SELECT 1 FROM editions WHERE id=?", (edition_id,)).fetchone():
            raise ValueError("Édition inconnue.")
        connection.execute("INSERT INTO boxes(id, edition_id, title, numbers, isbn, release_date, price, source) VALUES(?,?,?,?,?,?,?,'local')",
                           (box_id, edition_id, title.strip(), json.dumps(parsed), isbn, release_date, price))
    if owned:
        set_box_owned(box_id, True)
    return {"id": box_id, "numbers": parsed}


def set_box_owned(box_id, owned):
    """Posséder un coffret rend possédés les tomes qu'il contient (jamais l'inverse :
    retirer le coffret ne retire pas des tomes peut-être achetés séparément)."""
    now = timeutil.now_iso()
    marked = 0
    with db.session() as connection:
        box = connection.execute("SELECT * FROM boxes WHERE id=?", (box_id,)).fetchone()
        known_source = connection.execute("SELECT 1 FROM box_possessions WHERE box_id=?", (box_id,)).fetchone()
        if not box and not known_source:
            raise ValueError("Coffret inconnu.")
        connection.execute("INSERT OR REPLACE INTO local_box_possessions VALUES(?,?,?)", (box_id, int(owned), now))
        if owned and box and box["numbers"]:
            for number in json.loads(box["numbers"]):
                volume = connection.execute("SELECT id FROM volumes WHERE edition_id=? AND number=?", (box["edition_id"], number)).fetchone()
                if volume:
                    marked += connection.execute(
                        "INSERT INTO local_possessions VALUES(?,1,?) ON CONFLICT(volume_id) DO UPDATE SET owned=1 WHERE owned=0",
                        (volume["id"], now)).rowcount
            connection.execute("INSERT OR IGNORE INTO local_follows VALUES(?,1,?)", (box["edition_id"], now))
    return {"owned": owned, "volumes_marked": marked}


# ---- commandes ------------------------------------------------------------------------------
def _todo(connection, todo_id):
    row = connection.execute("SELECT * FROM todos WHERE id=?", (todo_id,)).fetchone()
    if not row:
        raise ValueError("Article inconnu.")
    return dict(row)


def order(todo_id, ordered_at=None, price=None, shipping=None, shop=None, order_ref=None, condition=None):
    with db.session() as connection:
        todo = _todo(connection, todo_id)
        if todo["status"] == "achete":
            raise ValueError("Article déjà reçu : pas de nouvelle commande.")
        connection.execute(
            """UPDATE todos SET status='commande', ordered_at=?, price=COALESCE(?, price), shipping=COALESCE(?, shipping),
               shop=COALESCE(?, shop), order_ref=COALESCE(?, order_ref), condition=COALESCE(?, condition), updated_at=? WHERE id=?""",
            (ordered_at or todo["ordered_at"] or timeutil.today(), price, shipping, shop, order_ref, condition,
             timeutil.now_iso(), todo_id))
    return {"status": "commande"}


def mark_received(connection, todo, received_at, price=None):
    """Réception idempotente : passe l'article en « acheté » et rend le tome possédé une seule fois."""
    if todo["status"] == "achete" and todo["received_at"]:
        return False
    paid_on = todo["purchased_at"] or todo["ordered_at"] or received_at
    connection.execute("UPDATE todos SET status='achete', received_at=?, purchased_at=?, price=COALESCE(?, price), updated_at=? WHERE id=?",
                       (received_at, paid_on, price, timeutil.now_iso(), todo["id"]))
    if todo["kind"] == "volume" and todo["ref_id"]:
        now = timeutil.now_iso()
        connection.execute(
            "INSERT INTO local_possessions VALUES(?,1,?) ON CONFLICT(volume_id) DO UPDATE SET owned=1, updated_at=excluded.updated_at WHERE owned=0",
            (todo["ref_id"], now))
        # Le premier exemplaire hérite du prix et de la boutique s'ils ne sont pas déjà saisis.
        connection.execute(
            """INSERT INTO volume_notes(volume_id, paid_price, purchase_date, shop, condition, updated_at) VALUES(?,?,?,?,?,?)
               ON CONFLICT(volume_id) DO UPDATE SET paid_price=COALESCE(volume_notes.paid_price, excluded.paid_price),
               purchase_date=COALESCE(volume_notes.purchase_date, excluded.purchase_date),
               shop=COALESCE(volume_notes.shop, excluded.shop), condition=COALESCE(volume_notes.condition, excluded.condition),
               updated_at=excluded.updated_at""",
            (todo["ref_id"], price if price is not None else todo["price"], paid_on, todo["shop"], todo["condition"], now))
    return True


def receive(todo_id, received_at=None, price=None):
    with db.session() as connection:
        todo = _todo(connection, todo_id)
        if todo["status"] == "abandonne":
            raise ValueError("Commande annulée : la remettre en commande avant de la recevoir.")
        changed = mark_received(connection, todo, received_at or timeutil.today(), price)
    return {"status": "achete", "already": not changed}


def cancel(todo_id):
    with db.session() as connection:
        todo = _todo(connection, todo_id)
        if todo["status"] == "achete":
            raise ValueError("Article déjà reçu : utiliser « Remboursement » ou la revente.")
        connection.execute("UPDATE todos SET status='a_acheter', ordered_at=NULL, updated_at=? WHERE id=?",
                           (timeutil.now_iso(), todo_id))
    return {"status": "a_acheter"}


def refund(todo_id, amount):
    with db.session() as connection:
        todo = _todo(connection, todo_id)
        if todo["status"] != "achete":
            raise ValueError("Seul un article payé peut être remboursé (annuler une commande sinon).")
        ceiling = _money(todo["price"]) + _money(todo["shipping"])
        if amount > ceiling + 0.001:
            raise ValueError(f"Remboursement supérieur au montant payé ({ceiling:.2f} €).")
        connection.execute("UPDATE todos SET refund=?, updated_at=? WHERE id=?", (_money(amount), timeutil.now_iso(), todo_id))
    return {"refund": _money(amount)}


def set_target(todo_id, target_price):
    with db.session() as connection:
        _todo(connection, todo_id)
        connection.execute("UPDATE todos SET target_price=?, updated_at=? WHERE id=?", (target_price, timeutil.now_iso(), todo_id))
    return {"target_price": target_price}


# ---- budgets -------------------------------------------------------------------------------
def budgets():
    with db.session() as connection:
        return [dict(r) for r in connection.execute("SELECT * FROM budgets ORDER BY period, scope, id")]


def add_budget(period, amount, scope="global", scope_id=None, label=None, carry_over=False, strict=False):
    if scope == "series" and not scope_id:
        raise ValueError("Série à préciser pour un budget par série.")
    if period == "mensuel" and scope == "global":
        raise ValueError("Le budget mensuel global se règle dans la tuile « Budget du mois ».")
    if period == "exceptionnel" and not re.match(r"^\d{4}-\d{2}", label or ""):
        raise ValueError("Budget exceptionnel : libellé commençant par le mois concerné (AAAA-MM).")
    with db.session() as connection:
        cursor = connection.execute(
            "INSERT INTO budgets(period, amount, scope, scope_id, label, carry_over, strict, created_at) VALUES(?,?,?,?,?,?,?,?)",
            (period, _money(amount), scope, scope_id, label, int(carry_over), int(strict), timeutil.now_iso()))
    return {"id": cursor.lastrowid}


def delete_budget(budget_id):
    with db.session() as connection:
        if not connection.execute("DELETE FROM budgets WHERE id=?", (budget_id,)).rowcount:
            raise ValueError("Budget inconnu.")
    return {"status": "ok"}


def _shift(month, delta):
    year, mon = map(int, month.split("-"))
    index = year * 12 + mon - 1 + delta
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def _context(connection):
    cat = catalog_module.Catalog(connection)
    editions, volumes = cat.collection()
    todos = [dict(r) for r in connection.execute("SELECT * FROM todos")]
    sold = [dict(r) for r in connection.execute("SELECT sold_price, sold_at FROM copies WHERE status='vendu'")]
    plans = [dict(r) for r in connection.execute("SELECT * FROM budgets")]
    return cat, editions, volumes, todos, sold, plans


def _cost(todo):
    return _money(todo["price"]) + _money(todo["shipping"])


def _monthly_budget(cat, plans, month, paid_by_month):
    """Budget global du mois = réglage monthly_budget (une seule source de vérité, aussi
    lue par l'accueil et les alertes) + report facultatif du mois précédent + budgets
    exceptionnels dont le libellé commence par le mois (AAAA-MM)."""
    base = float(cat.settings.get("monthly_budget") or 0)
    carry = 0.0
    if cat.settings.get("budget_carry_over"):
        carry = max(0.0, base - paid_by_month.get(_shift(month, -1), 0.0))
    exceptional = sum(p["amount"] for p in plans if p["period"] == "exceptionnel" and (p["label"] or "").startswith(month))
    return _money(base), _money(carry), _money(exceptional), bool(cat.settings.get("budget_strict"))


def overview(month=None):
    month = month or timeutil.today()[:7]
    if len(month) != 7 or month[4] != "-":
        raise ValueError("Mois au format AAAA-MM.")
    with db.session() as connection:
        cat, editions, volumes, todos, sold, plans = _context(connection)
    paid_by_month = defaultdict(float)
    unknown_paid = 0
    for t in todos:
        if t["status"] == "achete" and t["purchased_at"]:
            paid_by_month[t["purchased_at"][:7]] += _cost(t) - _money(t["refund"])
            unknown_paid += t["price"] is None and t["purchased_at"][:7] == month
    committed_items = [t for t in todos if t["status"] == "commande"]
    handled = {t["ref_id"] for t in todos if t["kind"] == "volume" and t["status"] in ("commande", "achete")}
    followed = {e for e, f in cat.follows.items() if f}
    releases = defaultdict(list)
    undated = 0
    for v in volumes:
        if v["edition_id"] not in followed or v["id"] in handled:
            continue
        if v["state"] in ("a_paraitre", "manquant") and v["release_date"]:
            releases[v["release_date"][:7]].append(v)
        elif v["state"] == "date_inconnue":
            undated += 1
    base, carry, exceptional, strict = _monthly_budget(cat, plans, month, paid_by_month)
    budget = base + carry + exceptional
    paid = _money(paid_by_month.get(month, 0))
    committed = _money(sum(_cost(t) for t in committed_items))
    estimated = _money(sum(v["price_new"] for v in releases.get(month, [])))
    refunds = _money(sum(_money(t["refund"]) for t in todos if (t["purchased_at"] or "")[:7] == month))
    resale = _money(sum(_money(s["sold_price"]) for s in sold if (s["sold_at"] or "")[:7] == month))
    year = month[:4]
    annual = [p for p in plans if p["period"] == "annuel" and p["scope"] == "global"]
    annual_budget = _money(sum(p["amount"] for p in annual)) if annual else None
    paid_year = _money(sum(v for m, v in paid_by_month.items() if m.startswith(year)))
    series_budgets = []
    for p in (p for p in plans if p["scope"] == "series"):
        spent = 0.0
        for t in todos:
            if t["kind"] == "volume" and t["status"] == "achete" and t["ref_id"] in cat.volumes:
                edition = cat.editions.get(cat.volumes[t["ref_id"]]["edition_id"]) or {}
                if edition.get("series_id") == p["scope_id"] and (t["purchased_at"] or "")[: 4 if p["period"] == "annuel" else 7] == (year if p["period"] == "annuel" else month):
                    spent += _cost(t) - _money(t["refund"])
        series_budgets.append({**p, "series": cat.series.get(p["scope_id"], {}).get("title"), "spent": _money(spent),
                               "remaining": _money(p["amount"] - spent)})
    forecast = []
    for i in range(12):
        m = _shift(month, i)
        items = releases.get(m, [])
        estimated_items = sum(1 for v in items if v["price_source"].startswith("prix moyen") or v["price_source"] == "édition spéciale")
        forecast.append({"month": m, "count": len(items), "cost": _money(sum(v["price_new"] for v in items)),
                         "estimated_prices": estimated_items})
    value_new = _money(sum(e["value_new"] for e in editions.values()))
    paid_total = _money(sum(_money(n) for n in cat.paid.values()))
    missing = [v for v in volumes if v["state"] == "manquant"]
    return {
        "month": month, "budget": _money(budget), "budget_base": base, "carry_over": carry, "exceptional": exceptional,
        "strict": strict, "paid": paid, "committed": committed, "estimated": estimated, "refunds": refunds, "resale": resale,
        "remaining": _money(budget - paid - committed - estimated), "available": _money(budget - paid - committed),
        "unknown_prices": {"paid_without_price": unknown_paid,
                           "committed_without_price": sum(1 for t in committed_items if t["price"] is None),
                           "undated_releases": undated},
        "annual": {"budget": annual_budget, "paid": paid_year,
                   "remaining": _money(annual_budget - paid_year) if annual_budget is not None else None},
        "series_budgets": series_budgets, "forecast": forecast,
        "history": [{"month": _shift(month, -i), "paid": _money(paid_by_month.get(_shift(month, -i), 0))} for i in range(11, -1, -1)],
        "collection": {"value_new": value_new, "paid_recorded": paid_total},
        "completion_cost": _money(sum(v["price_new"] for v in missing)), "missing_count": len(missing),
    }


# ---- plan d'achat ----------------------------------------------------------------------------
STRATEGIES = {
    "equilibre": "Équilibré : sorties du mois, risque d'épuisement, séries presque complètes, puis rattrapage",
    "sorties": "Ne rien rater : sorties du mois et à venir d'abord",
    "completer": "Compléter : séries les plus proches d'être complètes d'abord",
    "economies": "Économies : prix les plus bas et prix cibles atteints d'abord",
}


def _candidates(cat, editions, volumes, todos, month, strategy):
    handled = {t["ref_id"] for t in todos if t["kind"] == "volume" and t["status"] in ("commande", "achete")}
    targets = {t["ref_id"]: t["target_price"] for t in todos if t["kind"] == "volume" and t["target_price"] is not None}
    followed = {e for e, f in cat.follows.items() if f}
    pool = [v for v in volumes if v["edition_id"] in followed and v["id"] not in handled
            and (v["state"] == "manquant" or (v["state"] == "a_paraitre" and (v["release_date"] or "")[:7] == month))]
    rows = []
    for v in pool:
        edition = editions.get(v["edition_id"]) or {}
        known_price = not (v["price_source"].startswith("prix moyen") or v["price_source"] == "édition spéciale")
        target = targets.get(v["id"])
        if v["state"] == "a_paraitre" or (v["release_date"] or "")[:7] == month:
            reason, rank = "Sortie du mois", 0
        elif edition.get("status") == "arret":
            reason, rank = "Risque d'épuisement (arrêt de commercialisation)", 1
        elif edition.get("missing", 99) <= 3:
            reason, rank = f"Presque complète ({edition.get('missing')} manquant(s))", 2
        else:
            reason, rank = "Rattrapage", 3
        if strategy == "sorties":
            key = (rank != 0, v["release_date"] or "9999", v["series"], v["number"] or 0)
        elif strategy == "completer":
            key = (edition.get("missing", 99), v["series"], v["number"] or 0)
        elif strategy == "economies":
            key = (not (target is not None and v["price_new"] <= target), v["price_new"], v["series"], v["number"] or 0)
        else:
            key = (rank, edition.get("missing", 99), v["series"], v["number"] or 0)
        rows.append({"volume": v, "reason": reason, "key": key, "known_price": known_price, "target": target})
    rows.sort(key=lambda r: r["key"])
    return rows


def _fill(rows, available, limit=60):
    """Remplit sans jamais dépasser le disponible ; dans une édition, un tome trop cher
    bloque les suivants (l'ordre de lecture est respecté)."""
    left, plan, skipped, blocked = available, [], [], set()
    for row in rows:
        v = row["volume"]
        if len(plan) >= limit:
            break
        if v["edition_id"] in blocked:
            continue
        if row["target"] is not None and v["price_new"] > row["target"]:
            skipped.append({"id": v["id"], "label": f"{v['series']} t.{v['number']}", "why": f"au-dessus du prix cible ({row['target']:.2f} €)"})
            continue
        if v["price_new"] > left + 1e-9:
            blocked.add(v["edition_id"])
            skipped.append({"id": v["id"], "label": f"{v['series']} t.{v['number']}", "why": "dépasse le budget disponible"})
            continue
        left -= v["price_new"]
        plan.append({"id": v["id"], "series": v["series"], "edition": v["edition"], "number": v["number"],
                     "image": v["image"], "release_date": v["release_date"], "price": v["price_new"],
                     "price_source": v["price_source"], "price_known": row["known_price"],
                     "why": row["reason"] + ("" if row["known_price"] else " · prix estimé (moyenne), à vérifier")})
    return plan, _money(available - left), _money(left), skipped[:30]


def plan(budget=None, strategy="equilibre", include_shipping=True, cart=None):
    if strategy not in STRATEGIES:
        raise ValueError("Stratégie inconnue.")
    month = timeutil.today()[:7]
    summary = overview(month)
    available = summary["available"] if budget is None else _money(budget)
    with db.session() as connection:
        cat, editions, volumes, todos, _sold, _plans = _context(connection)
    shipping = _money(cat.settings.get("shipping_per_order") or 0) if include_shipping else 0.0
    usable = max(0.0, available - shipping)
    results = {}
    for name in STRATEGIES:
        rows = _candidates(cat, editions, volumes, todos, month, name)
        items, total, left, skipped = _fill(rows, usable)
        results[name] = {"label": STRATEGIES[name], "items": items, "total": total, "left": left, "count": len(items),
                         "estimated_prices": sum(1 for i in items if not i["price_known"]), "skipped": skipped}
    chosen = results[strategy]
    cart_report = None
    if cart:
        by_id = {v["id"]: v for v in volumes}
        handled = {t["ref_id"]: t["status"] for t in todos if t["kind"] == "volume"}
        lines = []
        for volume_id in dict.fromkeys(cart):
            v = by_id.get(volume_id)
            if not v:
                lines.append({"id": volume_id, "status": "inconnu"})
                continue
            status = "deja_possede" if v["state"] == "possede" else ("deja_commande" if handled.get(volume_id) in ("commande", "achete") else "ok")
            lines.append({"id": volume_id, "label": f"{v['series']} t.{v['number']}", "price": v["price_new"], "status": status})
        buyable = any(line["status"] == "ok" for line in lines)
        total = _money(sum(line.get("price") or 0 for line in lines if line["status"] == "ok") + (shipping if buyable else 0))
        cart_report = {"lines": lines, "total": total, "remaining_after": _money(available - total),
                       "over_budget": total > available + 1e-9}
    return {"month": month, "available": available, "shipping": shipping, "strict": summary["strict"],
            "strategy": strategy, "plan": chosen, "alternatives": {k: {kk: v[kk] for kk in ("label", "total", "count", "left")}
                                                                    for k, v in results.items() if k != strategy},
            "cart": cart_report}


# ---- base tarifaire apprise de vos données ----------------------------------------------------
def learn_prices(min_samples=3):
    """Propose des prix moyens par éditeur et par type : médiane de vos prix payés (hors
    occasion) et des prix neufs relevés. Rien n'est enregistré : l'utilisateur valide."""
    from statistics import median
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
        samples = []
        for r in connection.execute("SELECT volume_id, paid_price, condition FROM volume_notes WHERE paid_price > 0"):
            if "occasion" not in (r["condition"] or "").lower():
                samples.append((r["volume_id"], r["paid_price"]))
        for r in connection.execute("SELECT volume_id, paid_price, condition FROM copies WHERE paid_price > 0"):
            if "occasion" not in (r["condition"] or "").lower():
                samples.append((r["volume_id"], r["paid_price"]))
        for r in connection.execute("SELECT volume_id, price FROM prices WHERE condition='neuf' AND status='ok' AND price > 0"):
            samples.append((r["volume_id"], r["price"]))
    special = [catalog_module.normalize(k) for k in cat.settings["special_keywords"] if catalog_module.normalize(k)]
    by_publisher, by_type = defaultdict(list), defaultdict(list)
    for volume_id, price in samples:
        volume = cat.volumes.get(volume_id)
        edition = cat.editions.get((volume or {}).get("edition_id"))
        if not edition or any(k in catalog_module.normalize(edition.get("title")) for k in special):
            continue  # éditions spéciales : prix à part, ne faussent pas la moyenne
        publisher = cat.publishers.get(edition.get("publisher_id"))
        type_title = cat.types.get(cat.series.get(edition["series_id"], {}).get("type_id"))
        if publisher:
            by_publisher[publisher].append(price)
        if type_title:
            by_type[type_title].append(price)
    current_pub = cat.settings.get("price_by_publisher") or {}
    current_type = cat.settings.get("price_by_type") or {}

    def rows(groups, current):
        return sorted(({"name": name, "median": round(median(values), 2), "samples": len(values), "current": current.get(name)}
                       for name, values in groups.items() if len(values) >= min_samples), key=lambda r: -r["samples"])
    return {"publishers": rows(by_publisher, current_pub), "types": rows(by_type, current_type),
            "samples": len(samples), "min_samples": min_samples}
