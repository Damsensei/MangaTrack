"""Corrections manuelles du catalogue.

- Entité créée dans l'application (`local-…`) : la valeur est écrite directement, l'application
  en est la source.
- Entité d'une source externe (MangaCollec…) : la correction est stockée dans `overrides`
  et appliquée par-dessus les données de la source à chaque lecture. Une synchronisation
  réécrit la table source mais jamais `overrides` : la correction est donc verrouillée,
  jusqu'à son annulation explicite (retour à la valeur de la source).
"""
import re
from urllib.parse import urlsplit

from . import db, demographics, timeutil

LOCAL = "local-"
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _text(limit):
    def check(value):
        value = (str(value).strip() if value is not None else "")
        if len(value) > limit:
            raise ValueError(f"{limit} caractères au maximum.")
        return value or None
    return check


def _int(low, high):
    def check(value):
        if value in (None, ""):
            return None
        number = int(value)
        if not low <= number <= high:
            raise ValueError(f"Valeur entre {low} et {high}.")
        return number
    return check


def _bool(value):
    if value in (None, ""):
        return None
    return 1 if str(value).lower() in ("1", "true", "oui", "yes") else 0


def _date(value):
    if value in (None, ""):
        return None
    if not DATE.match(str(value)):
        raise ValueError("Date au format AAAA-MM-JJ.")
    return str(value)


def _isbn(value):
    digits = re.sub(r"[^0-9Xx]", "", str(value or ""))
    if digits and len(digits) not in (10, 13):
        raise ValueError("ISBN à 10 ou 13 chiffres.")
    return digits or None


def _url(value):
    """Adresse https:// complète (hôte présent, sans espace ni caractère de contrôle, ≤ 2000)."""
    value = (str(value or "")).strip()
    if not value:
        return None
    try:
        parts = urlsplit(value)
    except ValueError:
        parts = None
    if (parts is None or parts.scheme != "https" or not parts.hostname or len(value) > 2000
            or any(c.isspace() or ord(c) < 32 for c in value)):
        raise ValueError("Adresse https:// attendue.")
    return value


# Champs corrigeables : table, colonne, validation.
FIELDS = {
    "series": ("series", {"title": _text(200), "adult": _bool, "demographic": demographics.check}),
    "edition": ("editions", {"title": _text(200), "publisher_id": _text(80), "volumes_count": _int(0, 2000),
                             "last_volume_number": _int(0, 2000), "commercial_stop": _bool, "not_finished": _bool}),
    "volume": ("volumes", {"title": _text(200), "release_date": _date, "isbn": _isbn, "image_url": _url,
                           "nb_pages": _int(0, 5000), "not_sold": _bool}),
}


# Noms courts acceptés par l'API (`field:"image"` = couverture du tome).
ALIASES = {("volume", "image"): "image_url", ("volume", "pages"): "nb_pages"}


def _field(entity, field):
    return ALIASES.get((entity, field), field)


def _check(entity, field):
    if entity not in FIELDS or field not in FIELDS[entity][1]:
        raise ValueError("Champ non modifiable.")
    return FIELDS[entity]


def set_field(entity, entity_id, field, value):
    field = _field(entity, field)
    _table, fields = _check(entity, field)
    value = fields[field](value)
    return write(entity, entity_id, field, value)


def write(entity, entity_id, field, value):
    """Écrit une valeur **déjà validée** (usage interne : couverture téléversée, chemin local)."""
    table, _fields = _check(entity, field)
    with db.session() as connection:
        if not connection.execute(f"SELECT 1 FROM {table} WHERE id=?", (entity_id,)).fetchone():  # noqa: S608 - table interne
            raise ValueError("Élément inconnu.")
        if str(entity_id).startswith(LOCAL):
            connection.execute(f"UPDATE {table} SET {field}=? WHERE id=?", (value, entity_id))  # noqa: S608 - liste blanche
            if entity == "volume" and field == "release_date":
                connection.execute("UPDATE volumes SET date_precision=NULL WHERE id=?", (entity_id,))
            return {"mode": "direct", "value": value}
        connection.execute(
            """INSERT INTO overrides(entity, entity_id, field, value, updated_at) VALUES(?,?,?,?,?)
               ON CONFLICT(entity, entity_id, field) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at""",
            (entity, entity_id, field, None if value is None else str(value), timeutil.now_iso()))
    return {"mode": "correction", "value": value}


def clear(entity, entity_id, field=None):
    """Annule une correction (ou toutes celles de l'élément) : retour à la valeur de la source."""
    field = _field(entity, field) if field else field
    with db.session() as connection:
        images = [r[0] for r in connection.execute(
            "SELECT value FROM overrides WHERE entity=? AND entity_id=? AND field='image_url'", (entity, entity_id))
            if field in (None, "image_url")]
        if field:
            _check(entity, field)
            count = connection.execute("DELETE FROM overrides WHERE entity=? AND entity_id=? AND field=?",
                                       (entity, entity_id, field)).rowcount
        else:
            count = connection.execute("DELETE FROM overrides WHERE entity=? AND entity_id=?", (entity, entity_id)).rowcount
    from . import covers  # couverture téléversée devenue inutile : fichier supprimé
    for value in images:
        covers.discard(value)
    return {"cleared": count}


def load(connection):
    """{(entity, id): {field: valeur typée}}"""
    result = {}
    for row in connection.execute("SELECT entity, entity_id, field, value FROM overrides"):
        entity = row["entity"]
        if entity not in FIELDS or row["field"] not in FIELDS[entity][1]:
            continue
        value = row["value"]
        if value is not None and row["field"] in ("volumes_count", "last_volume_number", "nb_pages",
                                                   "adult", "commercial_stop", "not_finished", "not_sold"):
            value = int(value)
        result.setdefault((entity, row["entity_id"]), {})[row["field"]] = value
    return result


def apply(row, entity, loaded):
    """Applique les corrections sur une ligne (dict) et note les champs corrigés."""
    changes = loaded.get((entity, row["id"]))
    if changes:
        row.update(changes)
        row["corrected"] = sorted(changes)
    return row
