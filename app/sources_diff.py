"""Écarts entre MangaTrack et les sources synchronisées (MangaCollec aujourd'hui, d'autres sites ensuite).

MangaTrack affiche une collection « effective » : la dernière copie lue de MangaCollec, puis les
saisies locales par-dessus (ajouts, retraits, séries retirées). Chaque source est comparée à cette
vue effective, telle que l'utilisateur la voit (catalog.Catalog), pour trois types d'éléments :
- volume  : tome possédé (True) ou non (False) ;
- edition : édition suivie (True), abandonnée (False) ou absente (None) ;
- box     : coffret possédé (True) ou non (False).

Arbitrage, écart par écart (table `source_decisions`) :
- push   : MangaTrack fait foi, l'écart est « à reporter » sur la source. Après la synchronisation
           suivante, `reconcile` le ferme si la source est à jour ;
- source : reprendre la valeur de la source dans MangaTrack (saisie locale réécrite, aucune décision gardée) ;
- ignore : écart assumé, plus proposé tant que la valeur MangaTrack ne change pas ;
- reset  : annuler la décision.
Une décision porte la valeur MangaTrack au moment du choix (`expected`) : si l'utilisateur change
ensuite l'élément dans MangaTrack, la décision devient caduque et l'écart est à nouveau proposé.

Rien n'est écrit sur une source : MangaCollec n'offre aucune écriture autorisée (pas d'API officielle,
API de l'application protégée contre les clients tiers ; docs/sources-et-limites.md). Le report se fait
par l'utilisateur, guidé par la liste `outgoing`.

Ajouter un site : une entrée dans SOURCES avec `snapshot(connection)` qui renvoie
({"volume": {...}, "edition": {...}, "box": {...}}, None) ou (None, raison), et `url(series_id)`.
"""
import json

from . import catalog as catalog_module
from . import config, connectors, db, overrides, runtime, timeutil

KINDS = ("volume", "edition", "box")
CHOICES = ("push", "source", "ignore", "reset")
_KIND_ORDER = {"edition": 0, "volume": 1, "box": 2}


# ---- sources comparables ---------------------------------------------------------------------
def _mangacollec_active(connection):
    return db.get_meta(connection, "mangacollec_disabled") != "1" and connectors.is_enabled("mangacollec", connection)


def _mangacollec_base(connection):
    """Dernière copie lue de la collection publique MangaCollec (tables follows, possessions, box_possessions)."""
    return {
        "volume": {r["volume_id"]: True for r in connection.execute("SELECT volume_id FROM possessions")},
        "edition": {r["edition_id"]: bool(r["following"]) for r in connection.execute("SELECT edition_id, following FROM follows")},
        "box": {r["box_id"]: True for r in connection.execute("SELECT box_id FROM box_possessions")},
    }


def _mangacollec_snapshot(connection):
    if not _mangacollec_active(connection):
        return None, "Connecteur MangaCollec inactif."
    if not runtime.mangacollec_user():
        return None, "Aucun profil MangaCollec : renseigner le pseudo dans Connecteurs."
    if not db.get_meta(connection, "user"):
        return None, "Collection MangaCollec pas encore lue : lancer une synchronisation."
    return _mangacollec_base(connection), None


SOURCES = {
    "mangacollec": {
        "name": "MangaCollec",
        "snapshot": _mangacollec_snapshot,
        "last_sync": lambda connection: db.get_meta(connection, "last_collection_sync"),
        "url": lambda series_id: f"{config.MANGACOLLEC_BASE}/series/{series_id}",
    },
}


# ---- état MangaTrack -------------------------------------------------------------------------
def _series_of(cat, kind, ref):
    if kind == "volume":
        volume = cat.volumes.get(ref)
        edition_id = volume["edition_id"] if volume else None
    elif kind == "box":
        edition_id = (cat.boxes.get(ref) or {}).get("edition_id")
    else:
        edition_id = ref
    return (cat.editions.get(edition_id) or {}).get("series_id"), edition_id


def mangatrack_state(cat):
    """Collection effective, sans les séries retirées de la collection (elles n'y apparaissent plus)."""
    removed = cat.removed_series

    def kept(kind, ref):
        return _series_of(cat, kind, ref)[0] not in removed

    return {
        "volume": {ref: True for ref in cat.possessions if kept("volume", ref)},
        "edition": {ref: bool(value) for ref, value in cat.follows.items() if kept("edition", ref)},
        "box": {ref: True for ref in cat.collection_boxes},
    }


def _compare(mine, theirs):
    """(kind, ref, valeur MangaTrack, valeur source) pour chaque élément qui diffère."""
    for kind in KINDS:
        a, b = mine.get(kind, {}), theirs.get(kind, {})
        for ref in set(a) | set(b):
            va, vb = a.get(ref), b.get(ref)
            if kind != "edition":
                va, vb = bool(va), bool(vb)
            if va != vb:
                yield kind, ref, va, vb


# ---- présentation ----------------------------------------------------------------------------
def _state_label(kind, value):
    if kind == "edition":
        return {True: "Suivie", False: "Abandonnée", None: "Absente"}[value]
    return "Possédé" if value else "Absent"


def _side(kind, mine, theirs):
    if kind == "edition":
        if mine is None:
            return "source_only"
        if theirs is None:
            return "mangatrack_only"
        return "different"
    return "mangatrack_only" if mine else "source_only"


def _pushable(cat, kind, ref):
    """Un élément créé dans MangaTrack (identifiant local-…) n'existe pas sur la source."""
    series_id, edition_id = _series_of(cat, kind, ref)
    return not any(str(x or "").startswith(overrides.LOCAL) for x in (ref, edition_id, series_id))


def _item(cat, kind, ref, mine, theirs):
    series_id, edition_id = _series_of(cat, kind, ref)
    series = cat.series.get(series_id) or {}
    edition = cat.editions.get(edition_id) or {}
    item = {
        "kind": kind, "ref_id": ref, "series_id": series_id,
        "series_title": series.get("title") or "Série inconnue du catalogue local",
        "edition_id": edition_id, "edition_title": edition.get("title") or ("Édition simple" if edition else None),
        "mangatrack": mine, "source": theirs,
        "mangatrack_label": _state_label(kind, mine), "source_label": _state_label(kind, theirs),
        "side": _side(kind, mine, theirs), "pushable": _pushable(cat, kind, ref),
        "series_removed": series_id in cat.removed_series,
    }
    if kind == "volume":
        item["number"] = (cat.volumes.get(ref) or {}).get("number")
    elif kind == "box":
        item["box_title"] = (cat.boxes.get(ref) or {}).get("title") or "Coffret"
    return item


def _sort_key(item):
    return (item["series_title"].casefold(), item["edition_title"] or "", _KIND_ORDER[item["kind"]],
            item.get("number") if item.get("number") is not None else float("inf"), item["ref_id"])


def _ranges(numbers):
    from . import library  # import tardif : library importe catalog
    return library._ranges(numbers)


def _outgoing(spec, items):
    """Changements « à reporter », regroupés par série avec un lien vers la page de la source."""
    groups = {}
    for item in items:
        group = groups.setdefault(item["series_id"] or "", {
            "series_id": item["series_id"], "series_title": item["series_title"],
            "url": spec["url"](item["series_id"]) if item["series_id"] else None,
            "add": {}, "remove": {}, "actions": [], "count": 0})
        group["count"] += 1
        edition = item["edition_title"] or "Édition inconnue"
        if item["kind"] == "volume":
            target = group["add"] if item["mangatrack"] else group["remove"]
            target.setdefault(edition, []).append(item.get("number"))
        elif item["kind"] == "edition":
            verb = {True: "Suivre", False: "Marquer abandonnée", None: "Retirer de la collection"}[item["mangatrack"]]
            group["actions"].append(f"{verb} : {edition}")
        else:
            verb = "Cocher" if item["mangatrack"] else "Décocher"
            group["actions"].append(f"{verb} le coffret « {item['box_title']} » ({edition})")
    result = []
    for group in groups.values():
        lines = list(group.pop("actions"))
        for key, verb in (("add", "Cocher"), ("remove", "Décocher")):
            for edition, numbers in group.pop(key).items():
                known = [n for n in numbers if isinstance(n, int)]
                unknown = len(numbers) - len(known)
                text = f"{verb} t. {_ranges(known)}" if known else f"{verb} {unknown} tome(s)"
                if known and unknown:
                    text += f" et {unknown} tome(s) sans numéro"
                lines.append(f"{text} : {edition}")
        group["lines"] = sorted(lines)
        result.append(group)
    return sorted(result, key=lambda g: g["series_title"].casefold())


# ---- rapport, décisions, vérification ---------------------------------------------------------
def _decisions(connection):
    return {(r["source"], r["kind"], r["ref_id"]): dict(r) for r in connection.execute("SELECT * FROM source_decisions")}


def _current(connection, cat, spec):
    snapshot, reason = spec["snapshot"](connection)
    if snapshot is None:
        return None, reason
    return {(kind, ref): (mine, theirs) for kind, ref, mine, theirs in _compare(mangatrack_state(cat), snapshot)}, None


def report():
    """Écarts par source, avec la décision prise pour chacun et la liste à reporter."""
    sources = []
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
        decisions = _decisions(connection)
        for source_id, spec in SOURCES.items():
            entry = {"id": source_id, "name": spec["name"], "last_sync": spec["last_sync"](connection)}
            current, reason = _current(connection, cat, spec)
            if current is None:
                sources.append({**entry, "available": False, "reason": reason, "items": [], "outgoing": [],
                                "counts": {"total": 0, "to_decide": 0, "push": 0, "ignore": 0}})
                continue
            items = []
            for (kind, ref), (mine, theirs) in current.items():
                item = _item(cat, kind, ref, mine, theirs)
                decision = decisions.get((source_id, kind, ref))
                item["decision"] = decision["choice"] if decision and decision["expected"] == json.dumps(mine) else None
                items.append(item)
            items.sort(key=_sort_key)
            push = [i for i in items if i["decision"] == "push"]
            sources.append({**entry, "available": True, "reason": None, "items": items, "outgoing": _outgoing(spec, push),
                            "counts": {"total": len(items), "to_decide": sum(1 for i in items if not i["decision"]),
                                       "push": len(push), "ignore": sum(1 for i in items if i["decision"] == "ignore")}})
    return {"sources": sources, "to_decide": sum(s["counts"]["to_decide"] for s in sources)}


def _write_local(connection, cat, kind, ref, value, base):
    """Applique dans MangaTrack la valeur d'une source. La saisie locale est supprimée quand elle
    redevient identique à la copie MangaCollec (couche de base), sinon réécrite."""
    now = timeutil.now_iso()
    series_id = _series_of(cat, kind, ref)[0]
    if series_id in cat.removed_series and (value or (kind == "edition" and value is not None)):
        # Série retirée de la collection : reprendre la source la réintègre.
        connection.execute("DELETE FROM dismissed WHERE kind=? AND ref_id=?", (catalog_module.COLLECTION_REMOVED, series_id))
    same_as_base = base.get(kind, {}).get(ref) == value if kind == "edition" else bool(base.get(kind, {}).get(ref)) == bool(value)
    table, column = {"volume": ("local_possessions", "volume_id"), "edition": ("local_follows", "edition_id"),
                     "box": ("local_box_possessions", "box_id")}[kind]
    if same_as_base:
        connection.execute(f"DELETE FROM {table} WHERE {column}=?", (ref,))  # noqa: S608 - noms internes
        return
    if kind == "edition":
        stored = {True: 1, False: 0, None: -1}[value]
        connection.execute("INSERT OR REPLACE INTO local_follows VALUES(?,?,?)", (ref, stored, now))
    else:
        connection.execute(f"INSERT OR REPLACE INTO {table}({column}, owned, updated_at) VALUES(?,?,?)",  # noqa: S608
                           (ref, int(bool(value)), now))


def decide(source_id, choice, refs):
    """Applique un choix à une liste de (kind, ref_id). Ignore les éléments qui ne diffèrent plus."""
    if source_id not in SOURCES:
        raise ValueError("Source inconnue.")
    if choice not in CHOICES:
        raise ValueError("Choix inconnu.")
    spec = SOURCES[source_id]
    applied, skipped, not_pushable = 0, 0, 0
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
        current, reason = _current(connection, cat, spec)
        if current is None:
            raise ValueError(reason)
        base = _mangacollec_base(connection) if _mangacollec_active(connection) else {}
        now = timeutil.now_iso()
        for kind, ref in refs:
            if (kind, ref) not in current:
                skipped += 1
                continue
            mine, theirs = current[(kind, ref)]
            key = (source_id, kind, ref)
            if choice in ("reset", "source"):
                connection.execute("DELETE FROM source_decisions WHERE source=? AND kind=? AND ref_id=?", key)
                if choice == "source":
                    _write_local(connection, cat, kind, ref, theirs, base)
            else:
                if choice == "push" and not _pushable(cat, kind, ref):
                    not_pushable += 1
                    continue
                connection.execute(
                    """INSERT INTO source_decisions(source, kind, ref_id, choice, expected, decided_at) VALUES(?,?,?,?,?,?)
                       ON CONFLICT(source, kind, ref_id) DO UPDATE SET choice=excluded.choice,
                       expected=excluded.expected, decided_at=excluded.decided_at""",
                    (*key, choice, json.dumps(mine), now))
            applied += 1
    return {"applied": applied, "skipped": skipped, "not_pushable": not_pushable}


def reconcile(connection):
    """Après une synchronisation : ferme les décisions dont l'écart a disparu (report fait sur la
    source, ou même changement des deux côtés) et celles devenues caduques. Retourne le nombre
    de reports constatés sur la source."""
    decisions = _decisions(connection)
    if not decisions:
        return 0
    cat = catalog_module.Catalog(connection)
    resolved = 0
    for source_id, spec in SOURCES.items():
        current, _ = _current(connection, cat, spec)
        if current is None:
            continue  # source illisible ou inactive : les décisions restent en attente
        for (source, kind, ref), decision in decisions.items():
            if source != source_id:
                continue
            gone = (kind, ref) not in current
            stale = not gone and decision["expected"] != json.dumps(current[(kind, ref)][0])
            if gone or stale:
                connection.execute("DELETE FROM source_decisions WHERE source=? AND kind=? AND ref_id=?", (source, kind, ref))
                resolved += int(gone and decision["choice"] == "push")
    return resolved
