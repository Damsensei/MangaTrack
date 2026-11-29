"""Collection physique et achats : exemplaires, coffrets, commandes, réception, budget, plan.

Montants en euros décimaux arrondis au centime (compatibilité des données existantes).
Vocabulaire budget :
- payé       : lignes du registre `ledger` (achats, port, remboursements), datées du débit
               (app/ledger.py) : liste d'achats reçue, prix d'exemplaire, coffret, saisie manuelle ;
- engagé     : commandé non reçu (`commande`) et précommandé (`precommande`, tome non paru) ;
               une précommande compte dans le mois de sa sortie attendue, jamais avant ;
- estimé     : sorties suivies ni achetées, ni commandées, ni précommandées (prix relevé ou moyen) ;
- remboursé  : lignes négatives du registre ; revente : lignes `revente` (à part du payé).

Machine à états d'un article : a_acheter -> commande | precommande -> achete (reçu) ;
annulation (retour à a_acheter) avant réception ; remboursement après réception.
"""
import json
import re
from collections import defaultdict

from . import catalog as catalog_module, db, ledger, library, timeutil, valuation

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
        paid = ledger.paid_by_volume_one(connection, volume_id)
    return {"volume_id": volume_id, "owned": owned, "first": dict(first) if first else None, "extra": extra,
            "count": (1 if owned else 0) + sum(1 for c in extra if c["status"] != "vendu"), "paid": paid}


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
            ledger.sync_volume_note(connection, volume_id)
            mode, copy_id = "premier", None
        else:
            cursor = connection.execute(
                f"INSERT INTO copies(volume_id, {', '.join(COPY_FIELDS)}, created_at) VALUES(?,{','.join('?' * len(COPY_FIELDS))},?)",  # noqa: S608
                (volume_id, *[values.get(f) if f != "status" else values.get(f) or "possede" for f in COPY_FIELDS], now))
            mode, copy_id = "supplementaire", cursor.lastrowid
            ledger.sync_copy(connection, copy_id)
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
        ledger.sync_copy(connection, copy_id)
    return {"status": "ok"}


def delete_copy(copy_id):
    with db.session() as connection:
        if not connection.execute("DELETE FROM copies WHERE id=?", (copy_id,)).rowcount:
            raise ValueError("Exemplaire inconnu.")
        ledger.sync_copy(connection, copy_id)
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


def create_box(edition_id, title, numbers="", isbn=None, price=None, release_date=None, owned=False,
               paid_price=None, purchase_date=None, shop=None):
    """`price` = prix public du coffret ; `paid_price` = somme payée (registre), si acheté."""
    parsed = sorted(library.parse_numbers(numbers)) if numbers else []
    box_id = library.new_id()
    with db.session() as connection:
        if not connection.execute("SELECT 1 FROM editions WHERE id=?", (edition_id,)).fetchone():
            raise ValueError("Édition inconnue.")
        connection.execute("INSERT INTO boxes(id, edition_id, title, numbers, isbn, release_date, price, source) VALUES(?,?,?,?,?,?,?,'local')",
                           (box_id, edition_id, title.strip(), json.dumps(parsed), isbn, release_date, price))
    if owned:
        set_box_owned(box_id, True, paid_price, purchase_date, shop)
    return {"id": box_id, "numbers": parsed}


def set_box_owned(box_id, owned, paid_price=None, purchase_date=None, shop=None):
    """Posséder un coffret rend possédés les tomes qu'il contient (jamais l'inverse :
    retirer le coffret ne retire pas des tomes peut-être achetés séparément).
    Prix payé facultatif : une ligne d'achat « coffret » dans le registre (date = débit)."""
    now = timeutil.now_iso()
    marked = 0
    with db.session() as connection:
        box = connection.execute("SELECT * FROM boxes WHERE id=?", (box_id,)).fetchone()
        known_source = connection.execute("SELECT 1 FROM box_possessions WHERE box_id=?", (box_id,)).fetchone()
        if not box and not known_source:
            raise ValueError("Coffret inconnu.")
        connection.execute(
            """INSERT INTO local_box_possessions(box_id, owned, updated_at, paid_price, purchase_date, shop) VALUES(?,?,?,?,?,?)
               ON CONFLICT(box_id) DO UPDATE SET owned=excluded.owned, updated_at=excluded.updated_at,
               paid_price=COALESCE(excluded.paid_price, local_box_possessions.paid_price),
               purchase_date=COALESCE(excluded.purchase_date, local_box_possessions.purchase_date),
               shop=COALESCE(excluded.shop, local_box_possessions.shop)""",
            (box_id, int(owned), now, paid_price, (purchase_date or timeutil.today()) if paid_price is not None else None, shop))
        ledger.sync_box(connection, box_id)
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
OPEN_ORDERS = ("commande", "precommande")


def _todo(connection, todo_id):
    row = connection.execute("SELECT * FROM todos WHERE id=?", (todo_id,)).fetchone()
    if not row:
        raise ValueError("Article inconnu.")
    return dict(row)


def volume_release(connection, volume_id):
    """(paru, date) d'un tome, correction manuelle comprise. Paru = date passée ou
    « paru, date inconnue » ; sans date ni mention « paru » : non paru (annoncé)."""
    row = connection.execute("SELECT release_date, date_precision FROM volumes WHERE id=?", (volume_id,)).fetchone()
    if row is None:
        return True, None
    fixed = connection.execute("SELECT value FROM overrides WHERE entity='volume' AND entity_id=? AND field='release_date'",
                               (volume_id,)).fetchone()
    if fixed is not None:
        release = fixed[0]
    elif row["date_precision"] == "paru":
        return True, None
    else:
        release = row["release_date"]
    if not release:
        return False, None
    return release <= timeutil.today(), release


def order(todo_id, ordered_at=None, price=None, shipping=None, shop=None, order_ref=None, condition=None):
    """Commande ; précommande automatique si le tome n'est pas encore paru."""
    with db.session() as connection:
        todo = _todo(connection, todo_id)
        if todo["status"] == "achete":
            raise ValueError("Article déjà reçu : pas de nouvelle commande.")
        status, expected = "commande", None
        if todo["kind"] == "volume" and todo["ref_id"]:
            released, expected = volume_release(connection, todo["ref_id"])
            if not released:
                status = "precommande"
        connection.execute(
            """UPDATE todos SET status=?, ordered_at=?, expected_at=?, price=COALESCE(?, price), shipping=COALESCE(?, shipping),
               shop=COALESCE(?, shop), order_ref=COALESCE(?, order_ref), condition=COALESCE(?, condition), updated_at=? WHERE id=?""",
            (status, ordered_at or todo["ordered_at"] or timeutil.today(), expected, price, shipping, shop, order_ref, condition,
             timeutil.now_iso(), todo_id))
    return {"status": status, "expected_at": expected}


def mark_received(connection, todo, received_at, price=None, shop=None):
    """Réception idempotente : passe l'article en « acheté », rend le tome possédé une seule
    fois et écrit la dépense dans le registre.

    Date de débit : commande = date de commande ; précommande = date de réception (le mois
    de la commande, déjà passé, n'est jamais réécrit) ; achat direct = date d'achat."""
    if todo["status"] == "achete" and todo["received_at"]:
        return False
    if todo["status"] == "precommande":
        paid_on = received_at
    else:
        paid_on = todo["purchased_at"] or todo["ordered_at"] or received_at
    connection.execute(
        "UPDATE todos SET status='achete', received_at=?, purchased_at=?, price=COALESCE(?, price), shop=COALESCE(?, shop), updated_at=? WHERE id=?",
        (received_at, paid_on, price, shop, timeutil.now_iso(), todo["id"]))
    if todo["kind"] == "volume" and todo["ref_id"]:
        now = timeutil.now_iso()
        connection.execute(
            "INSERT INTO local_possessions VALUES(?,1,?) ON CONFLICT(volume_id) DO UPDATE SET owned=1, updated_at=excluded.updated_at WHERE owned=0",
            (todo["ref_id"], now))
        # Le premier exemplaire hérite de la date, de la boutique et de l'état s'ils ne sont pas
        # saisis ; le prix payé vit dans le registre seulement (plus de double écriture).
        connection.execute(
            """INSERT INTO volume_notes(volume_id, purchase_date, shop, condition, updated_at) VALUES(?,?,?,?,?)
               ON CONFLICT(volume_id) DO UPDATE SET purchase_date=COALESCE(volume_notes.purchase_date, excluded.purchase_date),
               shop=COALESCE(volume_notes.shop, excluded.shop), condition=COALESCE(volume_notes.condition, excluded.condition),
               updated_at=excluded.updated_at""",
            (todo["ref_id"], paid_on, shop or todo["shop"], todo["condition"], now))
    ledger.sync_todo(connection, todo["id"])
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
        connection.execute("UPDATE todos SET status='a_acheter', ordered_at=NULL, expected_at=NULL, updated_at=? WHERE id=?",
                           (timeutil.now_iso(), todo_id))
    return {"status": "a_acheter"}


def refund(todo_id, amount, refunded_at=None):
    with db.session() as connection:
        todo = _todo(connection, todo_id)
        if todo["status"] != "achete":
            raise ValueError("Seul un article payé peut être remboursé (annuler une commande sinon).")
        ceiling = _money(todo["price"]) + _money(todo["shipping"])
        if amount > ceiling + 0.001:
            raise ValueError(f"Remboursement supérieur au montant payé ({ceiling:.2f} €).")
        connection.execute("UPDATE todos SET refund=?, refunded_at=?, updated_at=? WHERE id=?",
                           (_money(amount), refunded_at or timeutil.today(), timeutil.now_iso(), todo_id))
        # Nouvelle date de remboursement : la ligne est réécrite à cette date.
        connection.execute("DELETE FROM ledger WHERE source='todo' AND source_id=? AND kind='remboursement'", (str(todo_id),))
        ledger.sync_todo(connection, todo_id)
    return {"refund": _money(amount)}


def set_target(todo_id, target_price):
    with db.session() as connection:
        _todo(connection, todo_id)
        connection.execute("UPDATE todos SET target_price=?, updated_at=? WHERE id=?", (target_price, timeutil.now_iso(), todo_id))
    return {"target_price": target_price}


def buy_volume(volume_id, price=None, purchased_at=None, shop=None, condition=None, extra_copy=False):
    """Achat direct (en boutique, hors liste) : possession + registre en une seule action.

    - article de la liste ouvert pour ce tome : il est reçu (aucun doublon dans la liste) ;
    - tome non possédé : il devient possédé, le prix décrit son premier exemplaire ;
    - tome déjà possédé : refusé, sauf exemplaire supplémentaire demandé explicitement."""
    day = purchased_at or timeutil.today()
    with db.session() as connection:
        row = connection.execute("SELECT e.series_id, v.number FROM volumes v JOIN editions e ON e.id=v.edition_id WHERE v.id=?",
                                 (volume_id,)).fetchone()
        if not row:
            raise ValueError("Tome inconnu.")
        owned = _owned(connection, volume_id)
        todo = connection.execute("SELECT * FROM todos WHERE kind='volume' AND ref_id=? AND status<>'achete'", (volume_id,)).fetchone()
        if todo and not owned:
            todo = dict(todo)
            if todo["status"] != "precommande":
                todo["purchased_at"] = day  # débit à la date d'achat déclarée
            mark_received(connection, todo, day, price, shop)
            if condition:
                connection.execute("UPDATE volume_notes SET condition=? WHERE volume_id=?", (condition, volume_id))
            mode, ref = "liste", todo["id"]
        elif owned and not extra_copy:
            raise ValueError("Tome déjà possédé : demander un exemplaire supplémentaire pour l'acheter à nouveau.")
        elif owned:
            cursor = connection.execute(
                "INSERT INTO copies(volume_id, condition, paid_price, purchase_date, shop, status, created_at) VALUES(?,?,?,?,?,'possede',?)",
                (volume_id, condition, price, day, shop, timeutil.now_iso()))
            ledger.sync_copy(connection, cursor.lastrowid)
            mode, ref = "exemplaire_supplementaire", cursor.lastrowid
        else:
            now = timeutil.now_iso()
            connection.execute("INSERT OR REPLACE INTO local_possessions VALUES(?,1,?)", (volume_id, now))
            connection.execute(
                """INSERT INTO volume_notes(volume_id, paid_price, purchase_date, shop, condition, updated_at) VALUES(?,?,?,?,?,?)
                   ON CONFLICT(volume_id) DO UPDATE SET paid_price=excluded.paid_price, purchase_date=excluded.purchase_date,
                   shop=COALESCE(excluded.shop, volume_notes.shop), condition=COALESCE(excluded.condition, volume_notes.condition),
                   updated_at=excluded.updated_at""",
                (volume_id, price, day, shop, condition, now))
            ledger.sync_volume_note(connection, volume_id)
            mode, ref = "achat", volume_id
        paid = ledger.paid_by_volume_one(connection, volume_id)
    library.record("possede", row["series_id"], f"t.{row['number']}")
    return {"mode": mode, "ref": ref, "owned": True, "paid": paid}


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


class Context:
    """Données d'une requête budget/plan : un seul Catalog, une seule lecture du registre."""

    def __init__(self, connection):
        self.cat = catalog_module.Catalog(connection)
        self.editions, self.volumes = self.cat.collection()
        self.todos = [dict(r) for r in connection.execute("SELECT * FROM todos")]
        self.plans = [dict(r) for r in connection.execute("SELECT * FROM budgets")]
        self.ledger = ledger.rows(connection)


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


def preorder_month(todo, current_month):
    """Mois d'imputation d'une précommande : sortie attendue, jamais avant le mois courant."""
    expected = (todo.get("expected_at") or "")[:7]
    return max(expected, current_month) if expected else current_month


def line_series(cat, line):
    """Série d'une ligne du registre (tome ou coffret), None sinon."""
    if line.get("volume_id") in cat.volumes:
        edition = cat.editions.get(cat.volumes[line["volume_id"]]["edition_id"]) or {}
        return edition.get("series_id")
    if line.get("box_id"):
        box = cat.boxes.get(line["box_id"])
        edition = cat.editions.get((box or {}).get("edition_id")) or {}
        return edition.get("series_id")
    return None


def overview(month=None, context=None):
    month = month or timeutil.today()[:7]
    if len(month) != 7 or month[4] != "-":
        raise ValueError("Mois au format AAAA-MM.")
    if context is None:
        with db.session() as connection:
            context = Context(connection)
    cat, editions, volumes, todos, plans = context.cat, context.editions, context.volumes, context.todos, context.plans
    current = timeutil.today()[:7]
    paid_lines = [line for line in context.ledger if line["kind"] in ledger.PAID_KINDS]
    paid_by_month = defaultdict(float)
    for line in paid_lines:
        if line["booked_on"]:
            paid_by_month[line["booked_on"][:7]] += line["amount"]
    unknown_paid = sum(1 for t in todos if t["status"] == "achete" and t["price"] is None and (t["purchased_at"] or "")[:7] == month)
    orders = [t for t in todos if t["status"] == "commande"]
    preorders = [t for t in todos if t["status"] == "precommande"]
    preorders_by_month = defaultdict(list)
    for t in preorders:
        preorders_by_month[preorder_month(t, current)].append(t)
    handled = {t["ref_id"] for t in todos if t["kind"] == "volume" and t["status"] in ("commande", "precommande", "achete")}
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
    # Engagé du mois : commandes en cours (mois courant) + précommandes imputées à ce mois.
    month_orders = orders if month == current else []
    month_preorders = preorders_by_month.get(month, [])
    committed = _money(sum(_cost(t) for t in month_orders) + sum(_cost(t) for t in month_preorders))
    estimated = _money(sum(v["price_new"] for v in releases.get(month, [])))
    month_lines = [line for line in context.ledger if (line["booked_on"] or "")[:7] == month]
    totals = ledger.summarize(month_lines)
    year = month[:4]
    annual = [p for p in plans if p["period"] == "annuel" and p["scope"] == "global"]
    annual_budget = _money(sum(p["amount"] for p in annual)) if annual else None
    paid_year = _money(sum(v for m, v in paid_by_month.items() if m.startswith(year)))
    series_budgets = []
    for p in (p for p in plans if p["scope"] == "series"):
        prefix = year if p["period"] == "annuel" else month
        spent = sum(line["amount"] for line in paid_lines
                    if (line["booked_on"] or "").startswith(prefix) and line_series(cat, line) == p["scope_id"])
        series_budgets.append({**p, "series": cat.series.get(p["scope_id"], {}).get("title"), "spent": _money(spent),
                               "remaining": _money(p["amount"] - spent)})
    forecast = []
    for i in range(12):
        m = _shift(month, i)
        items = releases.get(m, [])
        estimated_items = sum(1 for v in items if v["price_source"].startswith("prix moyen") or v["price_source"] == "édition spéciale")
        booked = preorders_by_month.get(m, [])
        forecast.append({"month": m, "count": len(items), "cost": _money(sum(v["price_new"] for v in items)),
                         "estimated_prices": estimated_items, "preorders": len(booked),
                         "committed": _money(sum(_cost(t) for t in booked))})
    value_new = _money(sum(e["value_new"] for e in editions.values()))
    paid_total = _money(sum(line["amount"] for line in paid_lines))
    with db.session() as connection:
        worth = valuation.summary(connection, cat, lines=context.ledger)
    missing = [v for v in volumes if v["state"] == "manquant"]
    return {
        "month": month, "budget": _money(budget), "budget_base": base, "carry_over": carry, "exceptional": exceptional,
        # False : aucun budget mensuel saisi (montants à 0, afficher « Définir mon budget »).
        "budget_configured": bool(cat.settings.get("budget_configured")),
        "strict": strict, "paid": paid, "committed": committed, "estimated": estimated,
        "refunds": totals["refunds"], "resale": totals["resale"], "shipping": totals["shipping"],
        "remaining": _money(budget - paid - committed - estimated), "available": _money(budget - paid - committed),
        "orders": {"count": len(orders), "amount": _money(sum(_cost(t) for t in orders))},
        "preorders": {"count": len(preorders), "amount": _money(sum(_cost(t) for t in preorders)),
                      "this_month": len(month_preorders)},
        "unknown_prices": {"paid_without_price": unknown_paid,
                           "committed_without_price": sum(1 for t in month_orders + month_preorders if t["price"] is None),
                           "undated_releases": undated},
        "annual": {"budget": annual_budget, "paid": paid_year,
                   "remaining": _money(annual_budget - paid_year) if annual_budget is not None else None},
        "series_budgets": series_budgets, "forecast": forecast,
        "history": [{"month": _shift(month, -i), "paid": _money(paid_by_month.get(_shift(month, -i), 0))} for i in range(11, -1, -1)],
        "collection": {"value_new": value_new, "paid_recorded": paid_total, "estimated_value": worth["estimated_value"]},
        # Payé réel (registre, tout l'historique) et valeur actuelle estimée (fictive) : jamais additionnés.
        "valuation": worth, "estimated_value": worth["estimated_value"],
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
    handled = {t["ref_id"] for t in todos if t["kind"] == "volume" and t["status"] in ("commande", "precommande", "achete")}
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
    with db.session() as connection:
        context = Context(connection)
    summary = overview(month, context)
    available = summary["available"] if budget is None else _money(budget)
    cat, editions, volumes, todos = context.cat, context.editions, context.volumes, context.todos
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
            status = "deja_possede" if v["state"] == "possede" else (
                "deja_commande" if handled.get(volume_id) in ("commande", "precommande", "achete") else "ok")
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
