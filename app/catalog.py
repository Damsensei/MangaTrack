"""Vue métier de la collection : éditions, tomes, manquants, suggestions, valeur et statistiques."""
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from statistics import median

from . import connectors, db, demographics, ledger, overrides, timeutil

# Éditeur pas encore lu (page série non synchronisée) : libellé explicite plutôt que « ? ».
UNKNOWN_PUBLISHER = "Éditeur inconnu"
# Date sentinelle interne d'un tome paru dont la date réelle est inconnue (jamais affichée).
PAST = "0001-01-01"
COLLECTION_REMOVED = "collection_removed"

STATUS_LABELS = {
    "terminee": "Terminée",
    "en_cours": "En cours",
    "arret": "Arrêt de commercialisation",
    "inachevee": "Inachevée",
}


def edition_status(edition):
    if edition["commercial_stop"]:
        return "arret"
    if edition["not_finished"]:
        return "inachevee"
    if edition["last_volume_number"] is not None:
        return "terminee"
    return "en_cours"


def normalize(text):
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def franchise_key(title):
    """« Saint Seiya - Les Chevaliers… » -> « saint seiya » ; sert à rapprocher les séries d'un même univers."""
    head = re.split(r"\s[-–:]\s|:|\s\(|\sepisode\s", title or "", maxsplit=1, flags=re.I)[0]
    return normalize(head)


def author_label(row):
    return " ".join(part for part in (row["first_name"], row["name"]) if part) or "?"


# Sources des prix éditeur officiels (identifiants affichés par l'interface, achats-common.js).
OFFICIAL_BNF = "editeur:bnf"
# Libellé des prix tirés du tarif BnF d'une catégorie (prix public, pas une estimation).
TARIFF_PREFIX = "tarif BnF"
OFFICIAL_GOOGLE = "googlebooks"


def isbn_key(isbn):
    return re.sub(r"[^0-9Xx]", "", str(isbn or "")).upper()


class Catalog:
    """Charge en mémoire les tables utiles (quelques milliers de lignes) puis calcule les vues."""

    def __init__(self, connection):
        self.connection = connection
        self.settings = db.all_settings(connection)
        self.today = timeutil.today()
        q = connection.execute
        self.types = {r["id"]: r["title"] for r in q("SELECT * FROM types")}
        self.kinds = {r["id"]: r["title"] for r in q("SELECT * FROM kinds")}
        self.publishers = {r["id"]: r["title"] for r in q("SELECT * FROM publishers")}
        self.jobs = {r["id"]: r["title"] for r in q("SELECT * FROM jobs")}
        self.authors = {r["id"]: author_label(r) for r in q("SELECT * FROM authors")}
        # Corrections manuelles (verrouillées) appliquées par-dessus les sources.
        fixes = overrides.load(connection)
        self.series = {r["id"]: overrides.apply(dict(r), "series", fixes) for r in q("SELECT * FROM series")}
        self.editions = {r["id"]: overrides.apply(dict(r), "edition", fixes) for r in q("SELECT * FROM editions")}
        # Connecteur MangaCollec : ignoré s'il est désactivé (la base locale fait alors seule foi).
        self.mangacollec_enabled = db.get_meta(connection, "mangacollec_disabled") != "1"
        self.follows = {r["edition_id"]: bool(r["following"]) for r in q("SELECT * FROM follows")} if self.mangacollec_enabled else {}
        self.possessions = {r["volume_id"]: r["created_at"] for r in q("SELECT * FROM possessions")} if self.mangacollec_enabled else {}
        # Saisies locales : priment sur toute source. following : 1 suivi, 0 abandonné, -1 retiré.
        raw_follows = {r["edition_id"]: r["following"] for r in q("SELECT * FROM local_follows")}
        self.local_follows = {e: bool(f) for e, f in raw_follows.items() if f >= 0}
        self.removed_editions = {e for e, f in raw_follows.items() if f < 0}
        self.local_possessions = {r["volume_id"]: (bool(r["owned"]), r["updated_at"]) for r in q("SELECT * FROM local_possessions")}
        self.follows.update(self.local_follows)
        for edition_id in self.removed_editions:
            self.follows.pop(edition_id, None)
        for volume_id, (owned, stamp) in self.local_possessions.items():
            if owned:
                self.possessions.setdefault(volume_id, stamp)
            else:
                self.possessions.pop(volume_id, None)
        # Coffrets possédés : source active, puis saisies locales prioritaires.
        self.box_possessions = {r["box_id"]: r["created_at"] for r in q("SELECT * FROM box_possessions")} if self.mangacollec_enabled else {}
        for r in q("SELECT * FROM local_box_possessions"):
            if r["owned"]:
                self.box_possessions.setdefault(r["box_id"], r["updated_at"])
            else:
                self.box_possessions.pop(r["box_id"], None)
        self.personal = {r["series_id"]: dict(r) for r in q("SELECT * FROM series_personal")}
        # Payé par tome : registre des dépenses (source unique, tous exemplaires confondus).
        self.paid = ledger.paid_by_volume(connection)
        self.paid_total = round(q(f"SELECT COALESCE(SUM(amount), 0) FROM ledger WHERE {ledger.PAID_SQL}").fetchone()[0], 2)  # noqa: S608
        # Commande en cours d'un tome : null | commande | precommande.
        self.order_status = {r["ref_id"]: r["status"] for r in q(
            "SELECT ref_id, status FROM todos WHERE kind='volume' AND status IN ('commande','precommande')")}
        self.boxes = {r["id"]: dict(r) for r in q("SELECT * FROM boxes")}
        self.loaned = {r["volume_id"]: r["borrower"] for r in q("SELECT volume_id, borrower FROM loans WHERE returned_at IS NULL")}
        self.edition_prices = {r["edition_id"]: r["unit_price"] for r in q("SELECT * FROM edition_prices")}
        self.reading = {r["edition_id"]: r["read_upto"] for r in q("SELECT * FROM reading")}
        self.reads = {r["volume_id"]: r["read_at"] for r in q("SELECT volume_id, read_at FROM reads")}
        self.dismissed = {(r["kind"], r["ref_id"]) for r in q("SELECT * FROM dismissed")}
        self.todo_refs = {(r["kind"], r["ref_id"]) for r in q("SELECT kind, ref_id FROM todos WHERE ref_id IS NOT NULL")}
        self.volumes_by_edition = defaultdict(list)
        self.volumes = {}
        for r in q("SELECT * FROM volumes ORDER BY number"):
            row = overrides.apply(dict(r), "volume", fixes)
            if row.get("date_precision") == "paru" and "release_date" not in row.get("corrected", ()):
                # Paru, date réelle inconnue : compte comme paru, jamais comme « sortie du mois ».
                row["release_date"] = PAST
            self.volumes[row["id"]] = row
            self.volumes_by_edition[row["edition_id"]].append(row)
        self.prices = defaultdict(dict)
        for r in q("SELECT * FROM prices WHERE price IS NOT NULL AND status='ok'"):
            best = self.prices[r["volume_id"]].get(r["condition"])
            if best is None or r["price"] < best["price"]:
                self.prices[r["volume_id"]][r["condition"]] = dict(r)
        # Prix neuf « actuel » d'un tome : relevé le plus récent d'une boutique configurée pour la
        # valeur (neuf, hors MangaCollec) ; à date égale, le moins cher. Voir price_info().
        from .pricing import price_shops  # import local : pricing dépend de ce module
        value_shops = {s["id"] for s in price_shops(self.settings.get("shops") or [])}
        self.shop_new = {}
        for r in q("SELECT volume_id, shop, price, url, fetched_at FROM prices "
                   "WHERE status='ok' AND condition='neuf' AND price > 0"):
            if r["shop"] not in value_shops:
                continue
            best = self.shop_new.get(r["volume_id"])
            if best is None or (r["fetched_at"] or "", -r["price"]) > (best["fetched_at"] or "", -best["price"]):
                self.shop_new[r["volume_id"]] = dict(r)
        # Exemplaires supplémentaires possédés (table copies) : chacun compte dans la valeur.
        self.extra_copies = {r[0]: r[1] for r in q(
            "SELECT volume_id, COUNT(*) FROM copies WHERE status='possede' GROUP BY volume_id")}
        self._price_info = {}
        # Prix catalogue Google Books d'un tome (par ISBN).
        self.official = {}
        self.official_dates = {}
        for r in q("SELECT isbn, price, fetched_at FROM book_info WHERE status='ok' AND currency='EUR' AND price > 0"):
            self.official[isbn_key(r["isbn"])] = (round(r["price"], 2), OFFICIAL_GOOGLE)
            self.official_dates[isbn_key(r["isbn"])] = r["fetched_at"]
        # Prix éditeur BnF des tomes témoins (app/bnf.py) : ils ne valent pas pour leur seul tome,
        # ils fondent le tarif de leur catégorie (bnf_tariffs), sur lequel s'appuie chaque tome.
        self.bnf_samples = {isbn_key(r["isbn"]): round(r["price"], 2)
                            for r in q("SELECT isbn, price FROM official_prices WHERE status='ok' AND price > 0")}
        self._tariffs = None
        self._group = {}
        self.series_authors = defaultdict(list)
        self.author_series = defaultdict(set)
        self.task_jobs = {}
        for r in q("SELECT * FROM tasks"):
            job = self.jobs.get(r["job_id"], "")
            self.series_authors[r["series_id"]].append((r["author_id"], job))
            self.author_series[r["author_id"]].add(r["series_id"])
            self.task_jobs[(r["author_id"], r["series_id"])] = job
        owned_editions = {v["edition_id"] for vid, v in self.volumes.items() if vid in self.possessions}
        self.removed_series = {ref for kind, ref in self.dismissed if kind == COLLECTION_REMOVED}
        self.collection_editions = {
            eid for eid in set(self.follows) | owned_editions
            if eid in self.editions and self.editions[eid]["series_id"] not in self.removed_series
        }
        self.collection_series = {self.editions[e]["series_id"] for e in self.collection_editions}
        self.collection_boxes = {
            box_id for box_id in self.box_possessions
            if self.editions.get(self.boxes.get(box_id, {}).get("edition_id"), {}).get("series_id") not in self.removed_series
        }
        self.owned_by_series = Counter()
        for volume_id in self.possessions:
            volume = self.volumes.get(volume_id)
            if volume and volume["edition_id"] in self.editions:
                self.owned_by_series[self.editions[volume["edition_id"]]["series_id"]] += 1
        self.series_titles = {s: " " + normalize(row["title"]) + " " for s, row in self.series.items()}
        self.series_keys = {s: franchise_key(row["title"]) for s, row in self.series.items()}
        self._related = {}
        self._done = {}
        self._universe = {}
        self.editions_by_series = defaultdict(list)
        for edition in self.editions.values():
            self.editions_by_series[edition["series_id"]].append(edition)
        # Mots-clés « édition spéciale » normalisés une fois (et non à chaque tome).
        self._unit = {}
        self._demographic = {}
        # Tags et genres AniList en cache (démographie) : lus ici, pendant la session (connexion partagée).
        self._anilist_labels = {}
        for r in q("""SELECT series_id, json_extract(anilist_json, '$.tags'), json_extract(anilist_json, '$.genres')
                      FROM series_info WHERE anilist_json IS NOT NULL AND json_valid(anilist_json)"""):
            labels = []
            for raw in (r[1], r[2]):
                try:
                    value = json.loads(raw) if raw else []
                except ValueError:
                    value = []
                labels.append([str(x) for x in value if isinstance(x, str)] if isinstance(value, list) else [])
            self._anilist_labels[r[0]] = tuple(labels)

    # ---- démographie (app/demographics.py) ------------------------------
    def anilist_labels(self, series_id):
        """(tags, genres) AniList en cache pour la série (sans réseau)."""
        return self._anilist_labels.get(series_id, ([], []))

    def demographic(self, series_id):
        """(code, source) : correction manuelle, sinon détection (genres, AniList, type)."""
        if series_id not in self._demographic:
            series = self.series.get(series_id, {})
            if series.get("demographic"):
                found = (series["demographic"], "correction")
            else:
                kinds = json.loads(series["kinds_ids"]) if series.get("kinds_ids") else []
                tags, genres = self.anilist_labels(series_id)
                found = demographics.detect([self.kinds.get(k) for k in kinds], tags, genres,
                                            self.types.get(series.get("type_id")))
            self._demographic[series_id] = found
        return self._demographic[series_id]

    def is_removed_from_collection(self, series_id):
        editions = self.editions_by_series.get(series_id, [])
        return series_id in self.removed_series or (
            bool(editions) and all(e["id"] in self.removed_editions for e in editions)
        )

    # ---- prix ----------------------------------------------------------
    def unit_price(self, edition):
        """Prix unitaire d'une édition (manuel, spécial, éditeur, type, défaut), mémorisé."""
        found = self._unit.get(edition["id"])
        if found is None:
            found = self._unit[edition["id"]] = self._unit_price(edition)
        return found

    def official_of(self, volume):
        """(prix, source) éditeur officiel d'un tome, ou None."""
        return self.official.get(isbn_key(volume.get("isbn")))

    def price_group(self, edition):
        """(catégorie, éditeur) de prix d'une édition, catégories du barème (valuation.category) ;
        None pour un coffret (l'ISBN d'un coffret porte le prix du lot, pas d'un tome)."""
        if edition["id"] not in self._group:
            from . import valuation  # import local : valuation dépend de ce module
            key = valuation.category(self, {"edition_id": edition["id"]})
            self._group[edition["id"]] = None if key == "coffret" else (key, self.publishers.get(edition.get("publisher_id")) or "")
        return self._group[edition["id"]]

    def bnf_tariffs(self):
        """Tarif BnF par catégorie : médiane des prix éditeur des tomes témoins, par (catégorie,
        éditeur) et par catégorie seule. {"pair": {(cat, éditeur): (prix, n)}, "category": {cat: (prix, n)}}."""
        if self._tariffs is None:
            pairs, categories = defaultdict(list), defaultdict(list)
            if self.bnf_samples:
                for edition in self.editions.values():
                    prices = [self.bnf_samples[k] for k in (isbn_key(v.get("isbn")) for v in self.volumes_by_edition.get(edition["id"], []))
                              if k in self.bnf_samples]
                    group = self.price_group(edition) if prices else None
                    if group:
                        pairs[group].extend(prices)
                        categories[group[0]].extend(prices)
            self._tariffs = {"pair": {k: (round(median(v), 2), len(v)) for k, v in pairs.items()},
                             "category": {k: (round(median(v), 2), len(v)) for k, v in categories.items()}}
        return self._tariffs

    def bnf_tariff(self, edition):
        """(prix, libellé) du tarif BnF de la catégorie d'une édition (avec son éditeur si connu), ou None."""
        group = self.price_group(edition)
        if not group:
            return None
        from .valuation import CATEGORIES  # import local : valuation dépend de ce module
        name = CATEGORIES[group[0]].split(" (")[0]
        tariffs = self.bnf_tariffs()
        if group in tariffs["pair"] and group[1]:
            return tariffs["pair"][group][0], f"{TARIFF_PREFIX} {name} · {group[1]}"
        if group[0] in tariffs["category"]:
            return tariffs["category"][group[0]][0], f"{TARIFF_PREFIX} {name}"
        return None

    @staticmethod
    def _bareme_label(key):
        from .valuation import CATEGORIES  # import local : valuation dépend de ce module
        return f"prix moyen {CATEGORIES[key].split(' (')[0]} (barème)"

    def _unit_price(self, edition):
        """Prix d'une édition sans prix propre au tome : saisi par l'utilisateur, sinon tarif BnF de
        sa catégorie (relevé une fois sur quelques tomes témoins), sinon barème fixe par catégorie
        (`price_reference`, non modifiable) — le même que price_info()."""
        if edition["id"] in self.edition_prices:
            return self.edition_prices[edition["id"]], "manuel"
        tariff = self.bnf_tariff(edition)
        if tariff:
            return tariff
        from .valuation import category, reference  # import local : valuation dépend de ce module
        key = category(self, {"edition_id": edition["id"]})
        return reference()[key], self._bareme_label(key)

    def price_info(self, volume):
        """Prix neuf d'un tome — **la seule cascade de MangaTrack** (catalogue, valeur estimée, plan
        d'achat, envies, exports, statistiques) :

        1. relevé neuf le plus récent d'une boutique configurée (`boutique`) ;
        2. prix saisi par l'utilisateur pour l'édition (`manuel`) ;
        3. prix catalogue Google Books en euros (`googlebooks`) ;
        4. tarif BnF de la catégorie (et de l'éditeur) de l'édition (`editeur`) ;
        5. barème fixe par catégorie, daté (`bareme`, estimé).

        Retour : {price, source, source_kind, label, date, url, category, category_label, estimated,
        legacy} ; `legacy` = ancien libellé `price_source` des vues (id boutique, « manuel »…)."""
        found = self._price_info.get(volume["id"])
        if found is not None:
            return found
        from .valuation import CATEGORIES, REFERENCE_DATE, category, reference  # import local
        key = category(self, volume)
        common = {"category": key, "category_label": CATEGORIES[key], "label": None, "url": None, "estimated": False}
        edition = self.editions.get(volume["edition_id"]) or {}
        shop = self.shop_new.get(volume["id"])
        official = self.official_of(volume)
        tariff = self.bnf_tariff(edition) if edition else None
        if shop:
            found = {**common, "price": round(shop["price"], 2), "source": f"boutique:{shop['shop']}", "source_kind": "boutique",
                     "date": shop["fetched_at"], "url": shop["url"], "legacy": shop["shop"]}
        elif edition.get("id") in self.edition_prices:
            found = {**common, "price": round(float(self.edition_prices[edition["id"]]), 2), "source": "manuel",
                     "source_kind": "manuel", "date": None, "legacy": "manuel"}
        elif official:
            found = {**common, "price": official[0], "source": OFFICIAL_GOOGLE, "source_kind": "googlebooks",
                     "date": self.official_dates.get(isbn_key(volume.get("isbn"))), "legacy": OFFICIAL_GOOGLE}
        elif tariff:
            found = {**common, "price": tariff[0], "source": OFFICIAL_BNF, "source_kind": "editeur", "label": tariff[1],
                     "date": None, "legacy": tariff[1]}
        else:
            found = {**common, "price": reference()[key], "source": f"bareme:{key}", "source_kind": "bareme",
                     "date": REFERENCE_DATE, "estimated": True, "legacy": self._bareme_label(key)}
        self._price_info[volume["id"]] = found
        return found

    def copies_of(self, volume_id):
        """Exemplaires possédés d'un tome possédé : 1 + exemplaires supplémentaires."""
        return 1 + self.extra_copies.get(volume_id, 0)

    def volume_price(self, volume, edition=None):
        """(neuf, occasion, source) d'un tome ; neuf = price_info(), occasion = relevé, sinon ratio."""
        info = self.price_info(volume)
        new = info["price"]
        found = self.prices.get(volume["id"], {})
        used = found["occasion"]["price"] if "occasion" in found else round(new * float(self.settings["used_ratio"]), 2)
        return new, used, info["legacy"]

    # ---- éditions & tomes ---------------------------------------------
    def series_meta(self, series_id):
        series = self.series.get(series_id, {})
        kinds = json.loads(series["kinds_ids"]) if series.get("kinds_ids") else []
        authors = []
        for author_id, job in self.series_authors.get(series_id, []):
            label = self.authors.get(author_id)
            if label and label not in authors:
                authors.append(label)
        return {
            "series": series.get("title") or "?",
            "type": self.types.get(series.get("type_id"), "?"),
            "kinds": sorted(self.kinds[k] for k in kinds if k in self.kinds),
            "authors": authors,
            "adult": bool(series.get("adult")),
            "demographic": self.demographic(series_id)[0],
            "demographic_source": self.demographic(series_id)[1],
        }

    def related(self, series_id, limit=12):
        """Séries liées (mêmes auteurs, même univers dans les deux sens) avec l'état dans la collection."""
        if series_id in self._related:
            return self._related[series_id]
        found = defaultdict(set)
        for author_id, _ in self.series_authors.get(series_id, []):
            who = self.authors.get(author_id, "?")
            for other in self.author_series.get(author_id, ()):
                if other != series_id and other in self.series:
                    found[other].add(who)
        own_key, own_title = self.series_keys.get(series_id, ""), self.series_titles.get(series_id, "")
        for other, title in self.series_titles.items():
            if other == series_id:
                continue
            other_key = self.series_keys[other]
            if (len(own_key) >= 5 and f" {own_key} " in title) or (len(other_key) >= 5 and f" {other_key} " in own_title):
                found[other].add("même univers")
        rows = [{"series_id": other, "title": self.series[other]["title"], "owned": self.owned_by_series.get(other, 0),
                 "in_collection": other in self.collection_series, "via": sorted(via)} for other, via in found.items()]
        rows.sort(key=lambda r: (not r["in_collection"], normalize(r["title"])))
        self._related[series_id] = rows[:limit]
        return self._related[series_id]

    # ---- univers : databooks, hors-séries, dérivés --------------------------------
    def _edition_done(self, edition_id):
        released = [v for v in self.volumes_by_edition.get(edition_id, [])
                    if v["release_date"] and v["release_date"] <= self.today and not v["not_sold"]]
        return bool(released) and all(v["id"] in self.possessions for v in released)

    def series_done(self, series_id):
        """Série possédée en entier dans au moins une de ses éditions."""
        if series_id not in self._done:
            self._done[series_id] = any(self._edition_done(e["id"]) for e in self.editions_by_series.get(series_id, []))
        return self._done[series_id]

    def extra_kind(self, series_id):
        series = self.series.get(series_id, {})
        type_title = self.types.get(series.get("type_id"), "")
        title = normalize(series.get("title"))
        for pattern, label in ((r"\bhors serie\b", "Hors-série"), (r"\bdata ?book\b", "Databook"),
                               (r"\bfan ?book\b", "Fanbook"), (r"\bart ?book\b|\billustrations?\b", "Artbook"),
                               (r"\bguide\b|\bofficial\b", "Guide")):
            if re.search(pattern, title):
                return label
        return {"Guidebook": "Guide", "Anime Comics": "Anime comics", "Roman": "Roman"}.get(type_title, "Série dérivée")

    def universe(self, series_id):
        """Autres séries du même univers (titre de franchise commun) exigées pour une collection complète.

        Une série écartée dans Idées (« Pas intéressé ») n'est plus exigée."""
        if series_id in self._universe:
            return self._universe[series_id]
        own_key, own_title = self.series_keys.get(series_id, ""), self.series_titles.get(series_id, "")
        rows = []
        for other, title in self.series_titles.items():
            if other == series_id or ("suggestion", other) in self.dismissed:
                continue
            other_key = self.series_keys[other]
            if (len(own_key) >= 5 and f" {own_key} " in title) or (len(other_key) >= 5 and f" {other_key} " in own_title):
                # Depuis un extra, la série mère : « Berserk » pour « Berserk - Official Guide Book »,
                # « Bleach » pour « Bleach 13th Blades » (titre qui commence par le sien).
                parent = title.strip() == own_key or own_title.strip().startswith(title.strip() + " ")
                kind = "Série principale" if parent else self.extra_kind(other)
                rows.append({"series_id": other, "title": self.series[other]["title"], "kind": kind,
                             "owned": self.owned_by_series.get(other, 0), "complete": self.series_done(other)})
        self._universe[series_id] = sorted(rows, key=lambda r: (r["complete"], normalize(r["title"])))
        return self._universe[series_id]

    def edition_view(self, edition_id, links=False):
        """Vue d'une édition. `links` : séries liées et univers (coûteux, O(séries)) —
        seulement pour la fiche série, jamais dans /api/data."""
        edition = self.editions[edition_id]
        meta = self.series_meta(edition["series_id"])
        volumes = self.volumes_by_edition.get(edition_id, [])
        owned = [v for v in volumes if v["id"] in self.possessions]
        released = [v for v in volumes if v["release_date"] and v["release_date"] <= self.today and not v["not_sold"]]
        upcoming = [v for v in volumes if v["release_date"] and v["release_date"] > self.today]
        missing = [v for v in released if v["id"] not in self.possessions]
        value_new = value_used = 0.0
        for v in owned:
            new, used, _ = self.volume_price(v, edition)
            value_new += new * self.copies_of(v["id"])
            value_used += used * self.copies_of(v["id"])
        missing_cost = sum(self.volume_price(v, edition)[0] for v in missing)
        unit, unit_source = self.unit_price(edition)
        acquired = sorted(self.possessions[v["id"]] for v in owned if self.possessions[v["id"]])
        cover = next((v["image_url"] for v in volumes if v["image_url"]), None)
        total = edition["volumes_count"] or len(volumes)
        read_upto = self.reading.get(edition_id)
        # Tome par tome (reads) ; « lu jusqu'au tome N » n'est plus qu'un résumé.
        unread = [v for v in owned if v["id"] not in self.reads]
        read_count = sum(1 for v in volumes if v["id"] in self.reads)
        status = edition_status(edition)
        following = self.follows.get(edition_id)
        return {
            "id": edition_id,
            "series_id": edition["series_id"],
            **meta,
            "edition": edition.get("title") or "Édition simple",
            "publisher": self.publishers.get(edition["publisher_id"], UNKNOWN_PUBLISHER),
            "status": status,
            "status_label": STATUS_LABELS[status],
            "following": "suivie" if following else ("abandonnée" if following is False else "non suivie"),
            "owned": len(owned),
            "released": len(released),
            "total": total,
            "missing": len(missing),
            "upcoming": len(upcoming),
            "complete": bool(released) and not missing,
            "completion": round(100 * len(owned) / len(released)) if released else 0,
            "unit_price": unit,
            "unit_price_source": unit_source,
            "value_new": round(value_new, 2),
            "value_used": round(value_used, 2),
            "missing_cost": round(missing_cost, 2),
            "popularity": edition["follow_count"] or 0,
            "cover": cover,
            "first_acquired": acquired[0][:10] if acquired else None,
            "last_acquired": acquired[-1][:10] if acquired else None,
            "next_release": upcoming[0]["release_date"] if upcoming else None,
            **({"related": self.related(edition["series_id"]), "universe": self.universe(edition["series_id"])} if links else {}),
            # Pile à lire : sans saisie, l'édition n'est pas comptée (lecture non suivie).
            "read_upto": read_upto,
            "read_count": read_count,
            "reading_state": ("lu" if owned and not unread and read_count else "en_cours" if read_count else "non_commence"),
            "to_read": len(unread) if read_upto is not None else None,
            "to_read_value": round(sum(self.volume_price(v, edition)[0] for v in unread), 2) if read_upto is not None else None,
            "rating": (self.personal.get(edition["series_id"]) or {}).get("rating"),
            "local_follow": edition_id in self.local_follows,
        }

    def volume_view(self, volume, edition_view):
        edition = self.editions[volume["edition_id"]]
        new, used, source = self.volume_price(volume, edition)
        owned = volume["id"] in self.possessions
        if owned:
            state = "possede"
        elif volume["release_date"] and volume["release_date"] > self.today:
            state = "a_paraitre"
        elif not volume["release_date"]:
            # Annoncé sans date (ou date inconnue) : ni manquant, ni daté ; affiché à part.
            state = "date_inconnue"
        elif self.follows.get(volume["edition_id"]):
            state = "manquant"
        else:
            state = "non_suivi"
        return {
            "id": volume["id"],
            "edition_id": volume["edition_id"],
            "series": edition_view["series"],
            "edition": edition_view["edition"],
            "publisher": edition_view["publisher"],
            "type": edition_view["type"],
            "number": volume["number"],
            "title": volume["title"],
            "release_date": None if volume["release_date"] == PAST else volume["release_date"],
            "release_known": volume["release_date"] != PAST,
            "isbn": volume["isbn"],
            "asin": volume["asin"],
            "image": volume["image_url"],
            # Couverture choisie pour ce tome (adresse corrigée ou fichier téléversé).
            "image_custom": "image_url" in volume.get("corrected", ()) or (volume["image_url"] or "").startswith("/api/covers/"),
            "state": state,
            "acquired_at": (self.possessions.get(volume["id"]) or "")[:10] or None,
            "price_new": new,
            "price_used": used,
            "price_source": source,
            "copies": self.extra_copies.get(volume["id"], 0) if owned else 0,  # exemplaires en plus
            "popularity": volume["popularity"] or 0,
            "pages": volume["nb_pages"],
            "in_todo": ("volume", volume["id"]) in self.todo_refs,
            "local": volume["id"] in self.local_possessions,
            "paid": self.paid.get(volume["id"]),
            "loaned_to": self.loaned.get(volume["id"]),
            "order_status": self.order_status.get(volume["id"]),
            # Lecture indépendante de la possession (tome emprunté, lu en bibliothèque…).
            "read": volume["id"] in self.reads,
            "read_at": self.reads.get(volume["id"]),
        }

    def collection(self):
        editions = {e: self.edition_view(e) for e in self.collection_editions if e in self.editions}
        volumes = []
        for edition_id, view in editions.items():
            for volume in self.volumes_by_edition.get(edition_id, []):
                volumes.append(self.volume_view(volume, view))
        return editions, volumes

    # ---- suggestions ---------------------------------------------------
    def series_card(self, series_id):
        editions = [e for e in self.editions.values() if e["series_id"] == series_id]
        if not editions:
            return None
        main = max(editions, key=lambda e: e["follow_count"] or 0)
        volumes = self.volumes_by_edition.get(main["id"], [])
        return {
            **self.series_meta(series_id),
            "publisher": self.publishers.get(main["publisher_id"], UNKNOWN_PUBLISHER),
            "edition": main.get("title") or "Édition simple",
            "edition_id": main["id"],
            "status_label": STATUS_LABELS[edition_status(main)],
            "total": main["volumes_count"] or len(volumes),
            "popularity": sum(e["follow_count"] or 0 for e in editions),
            "cover": next((v["image_url"] for v in volumes if v["image_url"]), None),
            "cost": round(self.unit_price(main)[0] * (main["volumes_count"] or len(volumes)), 2),
        }

    def suggestions(self):
        found = {}

        def add(key, category, card, reason, weight):
            if card is None or key in self.removed_series or ("suggestion", key) in self.dismissed:
                return
            entry = found.setdefault(key, {"id": key, "category": category, **card, "reasons": [], "score": 0})
            if reason not in entry["reasons"]:
                entry["reasons"].append(reason)
                entry["score"] += weight

        owned_titles = {s: self.series[s]["title"] for s in self.collection_series if s in self.series}
        # 1. Autres séries des mêmes auteurs (ex. Naruto -> Boruto via « Auteur original »).
        for series_id in self.collection_series:
            for author_id, _ in self.series_authors.get(series_id, []):
                for other in self.author_series.get(author_id, ()):
                    if other in self.collection_series or other not in self.series:
                        continue
                    who = self.authors.get(author_id, "?")
                    job = self.task_jobs.get((author_id, other), "")  # rôle sur la série proposée
                    add(other, "auteur", self.series_card(other),
                        f"{who} ({job.lower() or 'auteur'}) — {owned_titles.get(series_id, '?')}", 10)
        # 2. Même univers : titre contenant la franchise d'une série possédée.
        keys = {franchise_key(t): t for t in owned_titles.values() if len(franchise_key(t)) >= 5}
        for series_id, series in self.series.items():
            if series_id in self.collection_series:
                continue
            title = " " + normalize(series["title"]) + " "
            for key, source in keys.items():
                if f" {key} " in title:
                    add(series_id, "univers", self.series_card(series_id), f"Même univers que {source}", 15)
        # 3. Autres éditions des séries possédées (rééditions, perfect…) : masquées par défaut.
        for edition in self.editions.values():
            if edition["id"] in self.collection_editions or edition["series_id"] not in self.collection_series:
                continue
            if ("suggestion", edition["id"]) in self.dismissed:
                continue
            meta = self.series_meta(edition["series_id"])
            volumes = self.volumes_by_edition.get(edition["id"], [])
            parent = edition.get("parent_edition_id") in self.collection_editions
            found[edition["id"]] = {
                "id": edition["id"], "category": "liee" if parent else "edition", **meta,
                "publisher": self.publishers.get(edition["publisher_id"], UNKNOWN_PUBLISHER),
                "edition": edition.get("title") or "Édition simple", "edition_id": edition["id"],
                "status_label": STATUS_LABELS[edition_status(edition)],
                "total": edition["volumes_count"] or len(volumes),
                "popularity": edition["follow_count"] or 0,
                "cover": next((v["image_url"] for v in volumes if v["image_url"]), None),
                "cost": round(self.unit_price(edition)[0] * (edition["volumes_count"] or len(volumes)), 2),
                "reasons": ["Édition liée à une édition suivie" if parent else "Autre édition d'une série possédée"],
                "score": 5 if parent else 1,
            }
        result = list(found.values())
        for entry in result:
            entry["score"] += round(math.log10(1 + entry["popularity"]), 2)
            entry["in_todo"] = ("suggestion", entry["id"]) in self.todo_refs
            # Série de l'idée déjà commencée (cas des autres éditions / éditions liées).
            series_id = self.editions[entry["edition_id"]]["series_id"] if entry["edition_id"] in self.editions else entry["id"]
            entry["series_id"] = series_id
            entry["in_collection"] = series_id in self.collection_series
            entry["owned_in_series"] = self.owned_by_series.get(series_id, 0)
        return sorted(result, key=lambda e: -e["score"])


# ---- statistiques -------------------------------------------------------
def _top(counter, values=None, limit=None):
    items = counter.most_common(limit)
    return [{"label": k, "count": v, **({"value": round(values[k], 2)} if values is not None else {})} for k, v in items]


def statistics(catalog, editions, volumes):
    owned = [v for v in volumes if v["state"] == "possede"]
    followed = [e for e in editions.values() if e["following"] == "suivie"]
    value_new = sum(v["price_new"] * (1 + v.get("copies", 0)) for v in owned)
    value_used = sum(v["price_used"] * (1 + v.get("copies", 0)) for v in owned)
    missing = [v for v in volumes if v["state"] == "manquant"]
    upcoming = [v for v in volumes if v["state"] == "a_paraitre" and catalog.follows.get(v["edition_id"])]

    by_pub, pub_value = Counter(), defaultdict(float)
    by_type, type_value = Counter(), defaultdict(float)
    by_kind, by_author = Counter(), Counter()
    for v in owned:
        e = editions[v["edition_id"]]
        by_pub[v["publisher"]] += 1
        pub_value[v["publisher"]] += v["price_new"] * (1 + v.get("copies", 0))
        by_type[v["type"]] += 1
        type_value[v["type"]] += v["price_new"] * (1 + v.get("copies", 0))
        for kind in e["kinds"]:
            by_kind[kind] += 1
        for author in e["authors"]:
            by_author[author] += 1

    months = Counter(v["acquired_at"][:7] for v in owned if v["acquired_at"])
    cumulative, running = [], 0
    for month in sorted(months):
        running += months[month]
        cumulative.append({"label": month, "count": running})
    years = Counter(v["release_date"][:4] for v in owned if v["release_date"])
    last12 = sorted(months)[-12:]
    now_month = catalog.today[:7]
    recent = [m for m in months if m > _shift_month(now_month, -12)]
    status = Counter(e["status_label"] for e in followed)
    complete = [e for e in followed if e["complete"]]
    pages = sum(v["pages"] or 0 for v in owned)
    acquisitions = sorted((v for v in owned if v["acquired_at"]), key=lambda v: v["acquired_at"])

    def edition_row(e, key):
        return {"label": f'{e["series"]} — {e["edition"]}' if e["edition"] != "Édition simple" else e["series"],
                "count": e[key]}

    return {
        "totals": {
            "volumes": len(owned),
            "editions": len(followed),
            "series": len({e["series_id"] for e in editions.values() if e["owned"]}),
            "boxes": len(catalog.collection_boxes),
            "publishers": len(by_pub),
            "authors": len(by_author),
            "value_new": round(value_new, 2),
            "value_used": round(value_used, 2),
            "average_price": round(value_new / len(owned), 2) if owned else 0,
            "missing": len(missing),
            "missing_cost": round(sum(v["price_new"] for v in missing), 2),
            "upcoming": len(upcoming),
            "upcoming_cost": round(sum(v["price_new"] for v in upcoming), 2),
            "complete_editions": len(complete),
            "completion": round(100 * len(owned) / (len(owned) + len(missing))) if owned else 0,
            "pages": pages,
            "shelf_cm": round(len(owned) * 1.6),  # tranche moyenne d'un tankōbon ≈ 1,6 cm
            "pace_12m": round(sum(months[m] for m in recent) / 12, 1),
            "best_month": max(months.items(), key=lambda kv: kv[1], default=(None, 0)),
            "first_acquisition": acquisitions[0]["acquired_at"] if acquisitions else None,
            "last_acquisition": acquisitions[-1]["acquired_at"] if acquisitions else None,
            "priced_volumes": sum(1 for v in owned if v["price_source"] in {s["id"] for s in catalog.settings["shops"]}),
            "reading_tracked": sum(1 for e in editions.values() if e["read_upto"] is not None),
            "to_read": sum(e["to_read"] or 0 for e in editions.values()),
            "to_read_value": round(sum(e["to_read_value"] or 0 for e in editions.values()), 2),
            # Payé = registre des dépenses entier (tomes, coffrets, port, remboursements).
            "paid_total": catalog.paid_total,
            "paid_volumes": sum(1 for v in owned if v["paid"] is not None),
            "loans": sum(1 for v in owned if v["loaned_to"]),
            "local_changes": len(catalog.local_possessions) + len(catalog.local_follows),
        },
        "by_publisher": _top(by_pub, pub_value),
        "by_type": _top(by_type, type_value),
        "by_kind": _top(by_kind, limit=15),
        "by_author": _top(by_author, limit=15),
        "by_status": _top(status),
        "acquisitions_month": [{"label": m, "count": months[m]} for m in last12],
        "acquisitions_cumulative": cumulative,
        "release_years": [{"label": y, "count": years[y]} for y in sorted(years)],
        "top_series": [edition_row(e, "owned") for e in sorted(editions.values(), key=lambda e: -e["owned"])[:10]],
        "top_value": [{"label": r["label"], "count": e["value_new"]} for e, r in
                      ((e, edition_row(e, "value_new")) for e in sorted(editions.values(), key=lambda e: -e["value_new"])[:10])],
        "most_popular": [edition_row(e, "popularity") for e in sorted(followed, key=lambda e: -e["popularity"])[:10]],
        "least_popular": [edition_row(e, "popularity") for e in sorted(
            (e for e in followed if e["owned"]), key=lambda e: e["popularity"])[:10]],
        "closest_to_complete": [{"label": edition_row(e, "missing")["label"], "count": e["missing"]} for e in sorted(
            (e for e in followed if e["missing"]), key=lambda e: e["missing"])[:10]],
    }


def _shift_month(month, delta):
    year, mon = map(int, month.split("-"))
    index = year * 12 + mon - 1 + delta
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def payload(connection):
    catalog = Catalog(connection)
    editions, volumes = catalog.collection()
    user = db.get_meta(connection, "user")
    return {
        "user": json.loads(user) if user else None,
        "last_sync": db.get_meta(connection, "last_collection_sync"),
        "last_full_sync": db.get_meta(connection, "last_full_sync"),
        "today": catalog.today,
        # Sources actives : l'interface n'affiche MangaCollec (liens, popularité, synchro) que s'il est actif.
        "sources": {"mangacollec": connectors.is_enabled("mangacollec", connection)},
        "settings": catalog.settings,
        "editions": sorted(editions.values(), key=lambda e: (normalize(e["series"]), e["edition"])),
        "volumes": volumes,
        "suggestions": catalog.suggestions(),
        "stats": statistics(catalog, editions, volumes),
    }
