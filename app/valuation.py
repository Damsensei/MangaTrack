"""Deux montants distincts, jamais confondus :

- **Payé réel** : registre des dépenses `ledger` (app/ledger.py), inchangé ;
- **Valeur actuelle estimée** (fictive) : ce que coûterait aujourd'hui la collection possédée,
  au prix public neuf. Pour chaque tome possédé, premier prix connu dans cet ordre :
  1. prix neuf relevé sur une boutique configurée (le relevé le plus récent ; `boutique:<id>`) ;
  2. prix éditeur officiel, notice de dépôt légal BnF (`editeur:bnf`, app/bnf.py) ;
  3. prix catalogue Google Books en euros (`googlebooks`) ;
  4. estimation tirée des prix éditeur officiels des autres tomes de l'édition, puis de l'éditeur
     (`estimation`, même calcul que le prix neuf du catalogue) ;
  5. prix de référence de sa catégorie, barème fixe daté, non modifiable (`bareme:<catégorie>`).
  MangaCollec n'est jamais une source de prix. Les exemplaires supplémentaires possédés
  (table `copies`, statut « possede ») comptent chacun pour la même valeur.

Lecture seule, sans réseau (les relevés sont faits par app/pricing.py)."""
from collections import defaultdict

from . import catalog as catalog_module, db, demographics, ledger, pricing

CATEGORIES = {
    "poche": "Manga poche (shōnen, seinen, shōjo…)",
    "grand_format": "Grand format / Perfect",
    "kanzenban": "Kanzenban / édition deluxe",
    "collector": "Collector / édition limitée",
    "coffret": "Coffret (prix par tome)",
    "light_novel": "Light novel / roman",
    "artbook": "Artbook / fanbook / guide",
    "manhwa": "Manhwa / webtoon papier",
    "bd": "BD / comics",
}
# Date des valeurs par défaut du barème (ordre de grandeur des prix publics constatés).
REFERENCE_DATE = "2026-11-29"
GROUPS = ("categorie", "serie", "editeur", "demographie")
SOURCES = ("boutique", "editeur", "googlebooks", "estimation", "bareme")

# Mots-clés (normalisés : minuscules, sans accents) du titre d'édition, du plus spécifique au plus général.
_EDITION_KEYWORDS = (
    ("collector", ("collector", "collection limitee", "edition limitee", "limited", "tirage limite")),
    ("coffret", ("coffret", "box set", "boxset", "integrale coffret")),
    ("kanzenban", ("kanzenban", "deluxe", "luxe", "ultimate", "master edition", "prestige", "aizoban")),
    ("grand_format", ("perfect", "grand format", "big", "full color", "couleur", "originale grand", "remastered")),
    ("light_novel", ("light novel", "roman")),
)
_TYPE_CATEGORY = {"roman": "light_novel", "light novel": "light_novel", "guidebook": "artbook", "artbook": "artbook",
                  "manhwa": "manhwa", "manhua": "manhwa", "webtoon": "manhwa", "bd": "bd", "comics": "bd", "comic": "bd"}


def reference(settings=None):
    """Barème fixe (dernier recours, daté REFERENCE_DATE). Il n'est plus modifiable : une valeur
    `price_reference` encore enregistrée par une ancienne version est ignorée."""
    base = db.DEFAULT_SETTINGS["price_reference"]
    return {k: float(base[k]) for k in CATEGORIES}


def _has(text, words):
    padded = f" {text} "
    return any(f" {w} " in padded for w in words)


def category(cat, volume):
    """Catégorie d'un tome d'après les données locales : type de série, titre d'édition et de série."""
    edition = cat.editions.get(volume["edition_id"]) or {}
    series = cat.series.get(edition.get("series_id"), {})
    type_title = catalog_module.normalize(cat.types.get(series.get("type_id")) or "")
    edition_title = catalog_module.normalize(edition.get("title"))
    series_title = catalog_module.normalize(series.get("title"))
    if _TYPE_CATEGORY.get(type_title) in ("light_novel", "artbook"):
        return _TYPE_CATEGORY[type_title]
    if _has(series_title, ("artbook", "art book", "fanbook", "fan book", "databook", "data book", "guide book",
                           "guidebook", "illustrations")):
        return "artbook"
    for key, words in _EDITION_KEYWORDS:
        if _has(edition_title, words):
            return key
    if _has(series_title, ("light novel",)):
        return "light_novel"
    return _TYPE_CATEGORY.get(type_title, "poche")


class Prices:
    """Prix connus (boutiques configurées, Google Books) et barème, lus une fois par requête."""

    def __init__(self, connection, cat):
        self.cat = cat
        self.reference = reference()
        self.reference_date = REFERENCE_DATE
        shop_ids = {s["id"] for s in pricing.price_shops(cat.settings.get("shops") or [])}
        self.shops = {}
        for r in connection.execute("SELECT volume_id, shop, price, url, fetched_at FROM prices "
                                    "WHERE status='ok' AND condition='neuf' AND price > 0"):
            if r["shop"] not in shop_ids:
                continue
            best = self.shops.get(r["volume_id"])
            # Le plus récent d'abord (valeur « actuelle ») ; à date égale, le moins cher.
            if best is None or (r["fetched_at"] or "", -r["price"]) > (best["fetched_at"] or "", -best["price"]):
                self.shops[r["volume_id"]] = dict(r)
        self.books = {r["isbn"]: dict(r) for r in connection.execute(
            "SELECT isbn, price, fetched_at FROM book_info WHERE status='ok' AND currency='EUR' AND price > 0")}

    def value(self, volume):
        """{price, source, source_kind, date, category, category_label, estimated} d'un tome."""
        key = category(self.cat, volume)
        common = {"category": key, "category_label": CATEGORIES[key]}
        found = self.shops.get(volume["id"])
        if found:
            return {**common, "price": round(found["price"], 2), "source": f"boutique:{found['shop']}",
                    "source_kind": "boutique", "date": found["fetched_at"], "url": found["url"], "estimated": False}
        edition = self.cat.editions.get(volume["edition_id"])
        official = self.cat.official_of(volume)
        if official and official[1] == catalog_module.OFFICIAL_BNF:
            return {**common, "price": official[0], "source": "editeur:bnf", "source_kind": "editeur",
                    "date": None, "url": None, "estimated": False}
        book = self.books.get(volume.get("isbn") or "")
        if book:
            return {**common, "price": round(book["price"], 2), "source": "googlebooks", "source_kind": "googlebooks",
                    "date": book["fetched_at"], "url": None, "estimated": False}
        if edition and key not in ("collector", "coffret"):
            price, label = self.cat.unit_price(edition)
            if "(prix éditeur)" in label:
                return {**common, "price": round(price, 2), "source": "estimation", "source_kind": "estimation",
                        "label": label, "date": None, "url": None, "estimated": True}
        return {**common, "price": self.reference[key], "source": f"bareme:{key}", "source_kind": "bareme",
                "date": self.reference_date, "url": None, "estimated": True}


def owned_volumes(cat, volume_ids=None):
    """Tomes possédés hors séries retirées de la collection (même périmètre que Stats/Collection)."""
    result = []
    for volume_id in cat.possessions:
        volume = cat.volumes.get(volume_id)
        if not volume or volume["edition_id"] not in cat.collection_editions:
            continue
        if volume_ids is not None and volume_id not in volume_ids:
            continue
        result.append(volume)
    return result


def _group_key(cat, volume, group, value):
    edition = cat.editions.get(volume["edition_id"]) or {}
    if group == "categorie":
        return value["category"], value["category_label"]
    if group == "editeur":
        name = cat.publishers.get(edition.get("publisher_id"), catalog_module.UNKNOWN_PUBLISHER)
        return name, name
    series_id = edition.get("series_id")
    if group == "demographie":
        code = cat.demographic(series_id)[0] if series_id else None
        return code or "inconnu", demographics.LABELS.get(code, "Inconnu")
    return series_id, cat.series.get(series_id, {}).get("title") or "?"


def _empty_sources():
    return {s: {"count": 0, "value": 0.0} for s in SOURCES}


def compute(connection, cat=None, group="categorie", volume_ids=None, lines=None):
    """Payé réel (registre) et valeur actuelle estimée ; `volume_ids` restreint le périmètre
    (le payé est alors celui des lignes rattachées à ces tomes ou à leurs coffrets)."""
    if group not in GROUPS:
        raise ValueError(f"Regroupement inconnu (attendu : {', '.join(GROUPS)}).")
    cat = cat or catalog_module.Catalog(connection)
    prices = Prices(connection, cat)
    copies = defaultdict(int)
    for r in connection.execute("SELECT volume_id, COUNT(*) FROM copies WHERE status='possede' GROUP BY volume_id"):
        copies[r[0]] = r[1]
    volumes = owned_volumes(cat, volume_ids)
    by_source = _empty_sources()
    groups = {}

    def bucket(key, label):
        if key not in groups:
            groups[key] = {"key": key, "label": label, "count": 0, "paid": 0.0, "value": 0.0, "by_source": _empty_sources()}
        return groups[key]

    estimated_value = 0.0
    for volume in volumes:
        value = prices.value(volume)
        quantity = 1 + copies.get(volume["id"], 0)
        amount = value["price"] * quantity
        estimated_value += amount
        by_source[value["source_kind"]]["count"] += quantity
        by_source[value["source_kind"]]["value"] += amount
        row = bucket(*_group_key(cat, volume, group, value))
        row["count"] += quantity
        row["value"] += amount
        row["by_source"][value["source_kind"]]["count"] += quantity
        row["by_source"][value["source_kind"]]["value"] += amount

    lines = ledger.rows(connection) if lines is None else lines
    scope_editions = {v["edition_id"] for v in volumes} if volume_ids is not None else None
    kept = []
    for line in lines:
        if line["kind"] not in ledger.PAID_KINDS:
            continue
        volume = cat.volumes.get(line["volume_id"]) if line["volume_id"] else None
        box = cat.boxes.get(line["box_id"]) if line["box_id"] else None
        if volume_ids is not None and not (line["volume_id"] in volume_ids
                                           or (box and box["edition_id"] in scope_editions)):
            continue
        kept.append(line)
        if volume and volume["edition_id"] in cat.editions:
            kind = category(cat, volume)
            key, label = _group_key(cat, volume, group, {"category": kind, "category_label": CATEGORIES[kind]})
        elif box and box["edition_id"] in cat.editions:
            key, label = (("coffret", CATEGORIES["coffret"]) if group == "categorie"
                          else _group_key(cat, {"edition_id": box["edition_id"]}, group, {}))
        else:
            key, label = "non_rattache", "Non rattaché (saisie manuelle, port…)"
        bucket(key, label)["paid"] += line["amount"]

    paid_total = ledger.summarize(kept)["paid"]
    rows = sorted(groups.values(), key=lambda r: (-r["value"], -r["paid"], str(r["label"])))
    for row in rows:
        row["paid"], row["value"] = round(row["paid"], 2), round(row["value"], 2)
        for item in row["by_source"].values():
            item["value"] = round(item["value"], 2)
    for item in by_source.values():
        item["value"] = round(item["value"], 2)
    owned = sum(s["count"] for s in by_source.values())
    # Prix observé = boutique, prix éditeur BnF ou Google Books ; l'estimation (moyenne éditeur) n'en est pas un.
    known = owned - by_source["bareme"]["count"] - by_source["estimation"]["count"]
    return {
        "paid_total": paid_total,
        "estimated_value": round(estimated_value, 2),
        "difference": round(estimated_value - paid_total, 2),
        "owned": owned,
        "by_source": by_source,
        # Tomes sans prix observé : valeur estimée (moyenne des prix éditeur) ou barème.
        "unknown": by_source["bareme"]["count"] + by_source["estimation"]["count"],
        "coverage": round(100 * known / owned) if owned else 0,
        "group": group,
        "groups": rows,
        "reference": prices.reference,
        "reference_date": prices.reference_date,
        "reference_labels": CATEGORIES,
        "estimated": True,
        "note": "Valeur estimée au prix public neuf ; le payé réel vient du registre des dépenses.",
    }


def summary(connection, cat=None, volume_ids=None, lines=None):
    """Résumé pour Budget et Stats : {paid, estimated_value, by_source, unknown, coverage}."""
    result = compute(connection, cat, "categorie", volume_ids, lines)
    return {"paid": result["paid_total"], "estimated_value": result["estimated_value"],
            "difference": result["difference"], "by_source": result["by_source"], "unknown": result["unknown"],
            "coverage": result["coverage"], "owned": result["owned"]}


def volume_prices(volume_id, refresh=False, opener=None, polite=None):
    """Relevés d'un tome (boutiques, Google Books, barème) et sa valeur retenue.

    `refresh` False : cache seulement (aucun réseau) ; True : nouveau relevé (connecteurs actifs)."""
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
        volume = cat.volumes.get(volume_id)
        if not volume or volume["edition_id"] not in cat.editions:
            raise LookupError("Tome inconnu.")
        target = pricing._volume(cat, volume_id)
        shop_list = cat.settings["shops"]
    network = True if refresh else None
    rows = pricing.shop_prices(target, shop_list, refresh=network, opener=opener, polite=polite)
    book = pricing.googlebooks(target["isbn"], refresh=network, opener=opener)
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
        prices = Prices(connection, cat)
        value = prices.value(cat.volumes[volume_id])
        key = value["category"]
        return {
            "volume_id": volume_id, "isbn": target["isbn"], "owned": volume_id in cat.possessions,
            "valuation": value,
            "shops": rows,
            "googlebooks": book,
            "bareme": {"category": key, "label": CATEGORIES[key], "price": prices.reference[key],
                       "date": prices.reference_date, "estimated": True},
            "connectors": {"shops": pricing.connectors.is_enabled("shops"),
                           "googlebooks": pricing.connectors.is_enabled("googlebooks")},
        }
