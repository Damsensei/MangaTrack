"""Pages MangaCollec factices reproduisant la structure réelle de APP$SERVERDATA.DATA_STORE."""
import json
from datetime import date, timedelta

TODAY = date.today()


def day(offset):
    return (TODAY + timedelta(days=offset)).isoformat()


def table(*items):
    return {"data": {i["id"]: i for i in items}, "ordered": None}


TYPE_MANGA = {"id": "t-manga", "title": "Manga", "to_display": False}
KANA = {"id": "p-kana", "title": "Kana", "closed": False, "editions_count": 500, "no_amazon": False}
SHONEN = {"id": "k-shonen", "title": "Shonen", "series_ids": None, "series_count": 900}
KISHIMOTO = {"id": "a-kishi", "name": "Kishimoto", "first_name": "Masashi", "tasks_count": 3}
JOB_AUTHOR = {"id": "j-auteur", "title": "Auteur"}
JOB_ORIGINAL = {"id": "j-orig", "title": "Auteur original"}


def series(sid, title, kinds=("k-shonen",)):
    return {"id": sid, "title": title, "type_id": "t-manga", "adult_content": False,
            "editions_count": 1, "tasks_count": 1, "kinds_ids": list(kinds)}


def edition(eid, sid, count, last=None, title=None, follow=1000, parent=None):
    return {"id": eid, "title": title, "series_id": sid, "publisher_id": "p-kana", "parent_edition_id": parent,
            "volumes_count": count, "last_volume_number": last, "commercial_stop": False,
            "not_finished": False, "follow_editions_count": follow}


def volume(vid, eid, number, release, isbn=None):
    # ISBN factice unique par tome (dérivé de l'identifiant), pour les recherches par ISBN.
    unique = sum((i + 1) * ord(c) for i, c in enumerate(vid)) % 10**10
    return {"id": vid, "title": None, "number": number, "content": None, "release_date": release,
            "image_url": f"https://img.example/{vid}.jpg", "isbn": isbn or f"978{unique:010d}",
            "asin": None, "nb_pages": 192, "edition_id": eid, "not_sold": False, "possessions_count": 500}


NARUTO = series("s-naruto", "Naruto")
NARUTO_ED = edition("e-naruto", "s-naruto", 3, last=3)
NARUTO_PERFECT = edition("e-naruto-perfect", "s-naruto", 2, title="Perfect Edition", follow=50)
NARUTO_VOLS = [volume(f"v-n{i}", "e-naruto", i, day(-1000 + i)) for i in (1, 2, 3)]
ONGOING = series("s-ongoing", "Saint Seiya - Les Chevaliers")
ONGOING_ED = edition("e-ongoing", "s-ongoing", 3)
ONGOING_VOLS = [volume("v-o1", "e-ongoing", 1, day(-60)), volume("v-o2", "e-ongoing", 2, day(-30)),
                volume("v-o3", "e-ongoing", 3, day(7))]
BORUTO = series("s-boruto", "Boruto - Naruto Next Generations")
BORUTO_ED = edition("e-boruto", "s-boruto", 20, follow=5000)
LOST = series("s-lost", "Saint Seiya - The Lost Canvas")
LOST_ED = edition("e-lost", "s-lost", 25)
TYPE_GUIDE = {"id": "t-guide", "title": "Guidebook", "to_display": False}
DATABOOK = {**series("s-naruto-db", "Naruto - Databook"), "type_id": "t-guide"}
DATABOOK_ED = edition("e-naruto-db", "s-naruto-db", 1, last=1)
DATABOOK_VOL = volume("v-ndb", "e-naruto-db", 1, day(-500))


def page(store):
    return ("<html><script>\n globalThis.APP$SERVERDATA = {\n  SESSION_TOKEN: {\"access_token\":\"x\"},\n"
            f"  DATA_STORE: {json.dumps(store)},\n }};\n</script></html>")


def collection_store(extra_possessions=()):
    possessions = [{"id": f"p{i}", "volume_id": vid, "user_id": "u", "created_at": f"{day(-40 + i)}T10:00:00.000Z"}
                   for i, vid in enumerate(["v-n1", "v-n2", "v-n3", "v-o1", *extra_possessions])]
    return {
        "volumes": table(*NARUTO_VOLS, *ONGOING_VOLS),
        "editions": table(NARUTO_ED, ONGOING_ED),
        "series": table(NARUTO, ONGOING),
        "types": table(TYPE_MANGA),
        "publishers": {"data": {}, "ordered": None},
        "publicUser": {"tester": {"username": "tester", "is_premium": False, "possessions_count": len(possessions)}},
        "publicCollection": {"tester": [
            [[{"id": "f1", "edition_id": "e-naruto", "user_id": "u", "following": True},
              {"id": "f2", "edition_id": "e-ongoing", "user_id": "u", "following": True}], possessions],
            [[], [{"id": "b1", "box_id": "box-1", "user_id": "u", "created_at": "2024-10-12T19:22:39.391Z"}]],
            [[], []]]},
    }


def series_store(sid):
    if sid == "s-naruto":
        return {"volumes": table(*NARUTO_VOLS, volume("v-np1", "e-naruto-perfect", 1, day(-200))),
                "editions": table(NARUTO_ED, NARUTO_PERFECT), "series": table(NARUTO),
                "publishers": table(KANA), "kinds": table(SHONEN), "types": table(TYPE_MANGA),
                "authors": table(KISHIMOTO), "jobs": table(JOB_AUTHOR),
                "tasks": table({"id": "task-n", "author_id": "a-kishi", "job_id": "j-auteur", "series_id": "s-naruto"})}
    return {"volumes": table(*ONGOING_VOLS), "editions": table(ONGOING_ED), "series": table(ONGOING),
            "publishers": table(KANA), "kinds": table(SHONEN), "types": table(TYPE_MANGA),
            "authors": {"data": {}, "ordered": None}, "tasks": {"data": {}, "ordered": None}}


def author_store():
    return {"volumes": table(volume("v-b1", "e-boruto", 1, day(-900)), DATABOOK_VOL),
            "editions": table(NARUTO_ED, BORUTO_ED, LOST_ED, DATABOOK_ED), "series": table(NARUTO, BORUTO, LOST, DATABOOK),
            "types": table(TYPE_MANGA, TYPE_GUIDE),
            "authors": table(KISHIMOTO), "jobs": table(JOB_AUTHOR, JOB_ORIGINAL),
            "tasks": table({"id": "task-n", "author_id": "a-kishi", "job_id": "j-auteur", "series_id": "s-naruto"},
                           {"id": "task-b", "author_id": "a-kishi", "job_id": "j-orig", "series_id": "s-boruto"},
                           {"id": "task-db", "author_id": "a-kishi", "job_id": "j-auteur", "series_id": "s-naruto-db"})}


class FakeClient:
    """Remplace mangacollec.Client : sert les stores ci-dessus sans réseau."""

    def __init__(self, collection=None, series_pages=None):
        self.requests = 0
        self._collection = collection or collection_store()
        self._series = series_pages or {}

    def collection(self, username):
        self.requests += 1
        return self._collection

    def series(self, sid):
        self.requests += 1
        return self._series.get(sid) or series_store(sid)

    def author(self, aid):
        self.requests += 1
        return author_store()
