"""Registre des dépenses (`ledger`) : source unique de « payé ».

Chaque somme réellement débitée ou encaissée est une ligne, rattachée à sa source :
- `todo`       : article de la liste reçu (achat = prix, port = frais, remboursement < 0) ;
- `exemplaire` : prix payé saisi sur le premier exemplaire d'un tome (volume_notes) ;
- `copie`      : exemplaire supplémentaire (achat ; revente > 0 si vendu) ;
- `coffret`    : coffret acheté avec un prix payé ;
- `manuel`     : ligne saisie à la main (frais de port groupés, achat hors catalogue…).

Règles :
- payé = somme des lignes `achat`, `port`, `remboursement` ; la revente est à part ;
- date de débit = `booked_on`, toujours renseignée (v9) : date d'achat si connue, sinon date de
  saisie de la somme (note du tome, exemplaire, coffret, article reçu), sinon jour de l'écriture.
  Une date de repli est posée une fois et conservée : modifier ensuite la note (emplacement,
  état…) ne déplace pas la dépense ; une vraie date d'achat saisie plus tard la remplace.
  Sans cela, un prix saisi sans date comptait dans Stats mais dans aucun mois du Budget ;
- une même somme n'est jamais comptée deux fois : le prix d'un exemplaire n'est pas
  repris quand le tome a déjà une ligne d'achat issue de la liste (la réception
  recopiait ce prix dans volume_notes jusqu'à la v5) ;
- supprimer un article reçu de la liste ne supprime pas la dépense (la ligne reste).

Les fonctions prennent une connexion ouverte (appelées dans la transaction de l'écriture
d'origine ou d'une migration) et n'ouvrent jamais de session.
"""
import re
import secrets
import sqlite3

from . import timeutil

PAID_KINDS = ("achat", "port", "remboursement")
KINDS = PAID_KINDS + ("revente",)
SOURCES = ("todo", "exemplaire", "copie", "coffret", "manuel")
PAID_SQL = "kind IN ('achat','port','remboursement')"

SCHEMA = """
CREATE TABLE IF NOT EXISTS ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    amount REAL NOT NULL,
    booked_on TEXT,
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    volume_id TEXT, box_id TEXT, shop TEXT, label TEXT,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ledger_source ON ledger(source, source_id, kind);
CREATE INDEX IF NOT EXISTS ledger_booked ON ledger(booked_on);
CREATE INDEX IF NOT EXISTS ledger_volume ON ledger(volume_id)
"""


def _money(value):
    return round(float(value or 0), 2)


_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def _day(value):
    """AAAA-MM-JJ tiré d'une date ou d'un horodatage ISO ; None si absent ou illisible."""
    return value[:10] if isinstance(value, str) and _DAY.match(value) else None


def _put(connection, source, source_id, kind, amount, booked_on, volume_id=None, box_id=None, shop=None, label=None,
         keep_date=False, fallback=None):
    """Écrit (ou retire si montant nul) la ligne unique (source, source_id, kind).

    `booked_on` = date de débit connue ; à défaut `fallback` (date de saisie), sinon aujourd'hui :
    ces dates de repli ne remplacent jamais une date déjà posée sur la ligne."""
    source_id = str(source_id)
    if amount is None or abs(_money(amount)) < 0.005:
        connection.execute("DELETE FROM ledger WHERE source=? AND source_id=? AND kind=?", (source, source_id, kind))
        return
    now = timeutil.now_iso()
    if _day(booked_on) is None:
        booked_on, keep_date = _day(fallback) or now[:10], True
    date_sql = "COALESCE(ledger.booked_on, excluded.booked_on)" if keep_date else "excluded.booked_on"
    connection.execute(
        f"""INSERT INTO ledger(kind, amount, booked_on, source, source_id, volume_id, box_id, shop, label, created_at, updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(source, source_id, kind) DO UPDATE SET amount=excluded.amount, booked_on={date_sql},
            volume_id=excluded.volume_id, box_id=excluded.box_id, shop=excluded.shop, label=excluded.label,
            updated_at=excluded.updated_at""",  # noqa: S608 - fragment fixe
        (kind, _money(amount), _day(booked_on), source, source_id, volume_id, box_id, shop, label, now, now))


def _drop(connection, source, source_id):
    connection.execute("DELETE FROM ledger WHERE source=? AND source_id=?", (source, str(source_id)))


# ---- synchronisation depuis les données d'origine ------------------------------------------
def sync_todo(connection, todo_id):
    """Article de la liste : lignes présentes seulement une fois reçu (statut « achete »).

    Article supprimé : ses lignes sont conservées (la dépense a eu lieu)."""
    row = connection.execute("SELECT * FROM todos WHERE id=?", (todo_id,)).fetchone()
    if row is None:
        return
    volume_id = row["ref_id"] if row["kind"] == "volume" else None
    if row["status"] != "achete":
        _drop(connection, "todo", todo_id)
    else:
        booked = row["purchased_at"] or row["received_at"]
        common = {"volume_id": volume_id, "shop": row["shop"], "label": row["label"], "fallback": row["updated_at"]}
        _put(connection, "todo", todo_id, "achat", row["price"], booked, **common)
        _put(connection, "todo", todo_id, "port", row["shipping"], booked, **common)
        refunded_on = _column(row, "refunded_at") or booked
        _put(connection, "todo", todo_id, "remboursement", -_money(row["refund"]) if row["refund"] else None,
             refunded_on, keep_date=True, **common)
    if volume_id:
        sync_volume_note(connection, volume_id)


def _column(row, name):
    return row[name] if name in row.keys() else None


def has_list_purchase(connection, volume_id):
    return connection.execute("SELECT 1 FROM ledger WHERE source='todo' AND kind='achat' AND volume_id=? LIMIT 1",
                              (volume_id,)).fetchone() is not None


def sync_volume_note(connection, volume_id):
    """Prix payé du premier exemplaire, sauf si le tome a déjà un achat issu de la liste."""
    note = connection.execute("SELECT paid_price, purchase_date, shop, updated_at FROM volume_notes WHERE volume_id=?",
                              (volume_id,)).fetchone()
    if note is None or note["paid_price"] is None or has_list_purchase(connection, volume_id):
        _drop(connection, "exemplaire", volume_id)
        return
    _put(connection, "exemplaire", volume_id, "achat", note["paid_price"], note["purchase_date"], volume_id=volume_id,
         shop=note["shop"], fallback=note["updated_at"])


def sync_copy(connection, copy_id):
    row = connection.execute("SELECT * FROM copies WHERE id=?", (copy_id,)).fetchone()
    if row is None:
        _drop(connection, "copie", copy_id)
        return
    common = {"volume_id": row["volume_id"], "shop": row["shop"]}
    _put(connection, "copie", copy_id, "achat", row["paid_price"], row["purchase_date"], fallback=row["created_at"], **common)
    sold = row["sold_price"] if row["status"] == "vendu" else None
    _put(connection, "copie", copy_id, "revente", sold, row["sold_at"], **common)


def sync_box(connection, box_id):
    row = connection.execute("SELECT * FROM local_box_possessions WHERE box_id=?", (box_id,)).fetchone()
    paid = _column(row, "paid_price") if row is not None and row["owned"] else None
    if paid is None:
        _drop(connection, "coffret", box_id)
        return
    title = connection.execute("SELECT title FROM boxes WHERE id=?", (box_id,)).fetchone()
    _put(connection, "coffret", box_id, "achat", paid, _column(row, "purchase_date"), box_id=box_id,
         shop=_column(row, "shop"), label=title["title"] if title else None, fallback=row["updated_at"])


def rebuild(connection):
    """Reconstruit le registre depuis les données d'origine (migration, restauration ancienne).
    Les lignes saisies à la main sont conservées. Ordre : liste d'abord (prioritaire), puis
    exemplaires (ignorés si déjà achetés via la liste), copies, coffrets."""
    connection.execute("DELETE FROM ledger WHERE source <> 'manuel'")
    for row in connection.execute("SELECT id FROM todos WHERE status='achete'").fetchall():
        sync_todo(connection, row[0])
    for row in connection.execute("SELECT volume_id FROM volume_notes WHERE paid_price IS NOT NULL").fetchall():
        sync_volume_note(connection, row[0])
    for row in connection.execute("SELECT id FROM copies").fetchall():
        sync_copy(connection, row[0])
    for row in connection.execute("SELECT box_id FROM local_box_possessions").fetchall():
        sync_box(connection, row[0])


# Date de repli des lignes sans date, par source : (requête, colonnes candidates dans l'ordre).
_FALLBACK_SQL = {
    "exemplaire": ("SELECT purchase_date, updated_at FROM volume_notes WHERE volume_id=?", None),
    "todo": ("SELECT purchased_at, received_at, updated_at, created_at FROM todos WHERE id=?", None),
    "copie": ("SELECT purchase_date, created_at FROM copies WHERE id=?", "revente"),
    "coffret": ("SELECT purchase_date, updated_at FROM local_box_possessions WHERE box_id=?", None),
}


def fill_missing_dates(connection):
    """Date de débit des lignes qui n'en ont pas (registre antérieur à la v9).

    Ordre : date d'achat de la source, date de saisie de la source, création de la ligne
    (reprise v6 ou saisie), jour de la reprise. Seul `booked_on` est écrit : ni montant ni
    nombre de lignes ne changent (aucun double comptage possible). Idempotente."""
    today = timeutil.today()
    filled = 0
    for line in connection.execute("SELECT id, kind, source, source_id, created_at FROM ledger WHERE booked_on IS NULL").fetchall():
        candidates = []
        query = _FALLBACK_SQL.get(line["source"])
        if query and line["kind"] != query[1]:  # revente : la date d'achat de l'exemplaire ne vaut pas
            try:
                found = connection.execute(query[0], (line["source_id"],)).fetchone()
            except sqlite3.OperationalError:  # colonne absente d'une base ancienne : repli suivant
                found = None
            candidates.extend(found or ())
        candidates += [line["created_at"], today]
        day = next(d for d in map(_day, candidates) if d)
        connection.execute("UPDATE ledger SET booked_on=? WHERE id=?", (day, line["id"]))
        filled += 1
    return filled


# ---- lignes manuelles -------------------------------------------------------------------------
def add_manual(connection, kind, amount, booked_on, label=None, shop=None, volume_id=None):
    if kind not in KINDS:
        raise ValueError("Type de ligne inconnu.")
    if kind == "remboursement":
        amount = -abs(amount)
    elif kind in ("achat", "port", "revente"):
        amount = abs(amount)
    source_id = secrets.token_hex(8)
    _put(connection, "manuel", source_id, kind, amount, booked_on, volume_id=volume_id, shop=shop, label=label)
    return connection.execute("SELECT id FROM ledger WHERE source='manuel' AND source_id=?", (source_id,)).fetchone()[0]


def delete_manual(connection, line_id):
    row = connection.execute("SELECT source FROM ledger WHERE id=?", (line_id,)).fetchone()
    if row is None:
        raise ValueError("Ligne inconnue.")
    if row[0] != "manuel":
        raise ValueError("Seules les lignes saisies à la main se suppriment ici (modifier l'achat d'origine sinon).")
    connection.execute("DELETE FROM ledger WHERE id=?", (line_id,))


# ---- lecture ---------------------------------------------------------------------------------
def rows(connection, start=None, end=None):
    """Lignes du registre, filtrées sur la date de débit (bornes incluses, AAAA-MM-JJ ou AAAA-MM)."""
    sql, args = "SELECT * FROM ledger", []
    clauses = []
    if start:
        clauses.append("booked_on >= ?")
        args.append(start)
    if end:
        clauses.append("booked_on <= ?")
        args.append(end + ("-31" if len(end) == 7 else ""))
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    return [dict(r) for r in connection.execute(sql + " ORDER BY booked_on IS NULL, booked_on DESC, id DESC", args)]


def paid_by_volume(connection):
    return {r[0]: _money(r[1]) for r in connection.execute(
        f"SELECT volume_id, SUM(amount) FROM ledger WHERE volume_id IS NOT NULL AND {PAID_SQL} GROUP BY volume_id")}  # noqa: S608


def paid_by_volume_one(connection, volume_id):
    """Payé pour un tome (tous exemplaires) et part du premier exemplaire (liste ou exemplaire)."""
    total = first = 0.0
    for r in connection.execute(f"SELECT source, amount FROM ledger WHERE volume_id=? AND {PAID_SQL}", (volume_id,)):  # noqa: S608
        total += r[1]
        if r[0] in ("todo", "exemplaire"):
            first += r[1]
    return {"total": _money(total), "first": _money(first) if first else None}


def summarize(lines):
    """Totaux d'un ensemble de lignes : payé (achats + port − remboursements), revente à part."""
    total = {"purchases": 0.0, "shipping": 0.0, "refunds": 0.0, "resale": 0.0}
    for line in lines:
        key = {"achat": "purchases", "port": "shipping", "remboursement": "refunds", "revente": "resale"}[line["kind"]]
        total[key] += line["amount"] if line["kind"] != "remboursement" else -line["amount"]
    paid = total["purchases"] + total["shipping"] - total["refunds"]
    return {"paid": _money(paid), "purchases": _money(total["purchases"]), "shipping": _money(total["shipping"]),
            "refunds": _money(total["refunds"]), "resale": _money(total["resale"]),
            "net": _money(paid - total["resale"]), "lines": len(lines)}
