"""Fonctions v2 : enrichissement, recommandations, mode local, exemplaire, prêts, ISBN, cadeaux, sauvegardes."""
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("SCHEDULER_ENABLED", "false")

from fastapi.testclient import TestClient  # noqa: E402

from app import connectors, auth, backup, config, db, enrich, main, sync  # noqa: E402
from tests import fixtures as fx  # noqa: E402

H = {"X-Requested-With": "fetch"}


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def media(anilist_id, romaji, english=None, recos=()):
    return {"id": anilist_id, "siteUrl": f"https://anilist.co/manga/{anilist_id}", "format": "MANGA", "status": "FINISHED",
            "countryOfOrigin": "JP", "volumes": 72, "chapters": 700, "averageScore": 80, "meanScore": 80, "popularity": 1000,
            "favourites": 10, "title": {"romaji": romaji, "english": english, "native": None}, "synonyms": [],
            "startDate": {"year": 1999}, "endDate": {"year": 2014}, "genres": ["Action"],
            "tags": [{"name": "Ninja", "rank": 90, "isMediaSpoiler": False}, {"name": "Spoiler", "rank": 95, "isMediaSpoiler": True}],
            "description": "Un <b>ninja</b>.", "coverImage": {"large": "https://img/c.jpg"},
            "recommendations": {"nodes": [{"rating": r, "mediaRecommendation": {
                "id": i, "siteUrl": f"https://anilist.co/manga/{i}", "format": "MANGA", "countryOfOrigin": "JP",
                "averageScore": 75, "popularity": 500, "genres": ["Action"], "title": {"romaji": t, "english": None},
                "synonyms": [], "coverImage": {"large": None}}} for i, t, r in recos]}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        config.DATA_DIR = Path(self.tmp.name)
        config.DB_PATH = config.DATA_DIR / "features.db"
        config.MANGACOLLEC_USER = "tester"
        config.ADMIN_USER, config.ADMIN_PASSWORD = "admin", ""
        config.ADMIN_HASH = auth.hash_password("motdepasse")
        config.SESSION_SECRET, config.COOKIE_SECURE = "y" * 40, False
        auth._failures.clear()
        db.reset_for_tests()
        sync.run("complet", client=fx.FakeClient())
        self.client = TestClient(main.app)
        self.client.__enter__()
        self.client.post("/api/login", json={"username": "admin", "password": "motdepasse"}, headers=H)

    def tearDown(self):
        self.client.__exit__(None, None, None)
        db.reset_for_tests()
        self.tmp.cleanup()

    def volumes(self):
        return {v["id"]: v for v in self.client.get("/api/data").json()["volumes"]}


class EnrichTests(Base):
    def test_match_score_and_compact(self):
        info = enrich.compact(media(1, "NARUTO", "Naruto"), "Naruto")
        self.assertGreaterEqual(info["match"], 0.9)
        self.assertEqual(info["tags"], ["Ninja"])  # les tags « spoiler » sont exclus
        self.assertEqual(info["description_en"], "Un ninja.")
        self.assertLess(enrich.match_score("Saint Seiya", media(2, "Berserk")), 0.6)

    def test_series_info_fetch_cache_and_manual_fix(self):
        connectors.set_enabled("anilist", True)  # consentement explicite
        connectors.set_enabled("wikipedia", True)  # consentement explicite
        calls = []

        def opener(request, timeout):
            calls.append(request.full_url)
            if "graphql" in request.full_url:
                return Response(json.dumps({"data": {"Media": media(20, "NARUTO", "Naruto")}}).encode())
            if "list=search" in request.full_url:
                return Response(json.dumps({"query": {"search": [{"title": "Naruto"}]}}).encode())
            return Response(json.dumps({"title": "Naruto", "extract": "Naruto est un manga.", "type": "standard",
                                        "content_urls": {"desktop": {"page": "https://fr.wikipedia.org/wiki/Naruto"}}}).encode())

        with mock.patch.object(enrich, "_throttle"):
            info = enrich.series_info("s-naruto", opener=opener)
            self.assertEqual((info["anilist"]["anilist_id"], info["wiki"]["extract"]), (20, "Naruto est un manga."))
            enrich.series_info("s-naruto", opener=opener)  # cache 30 jours : aucun nouvel appel
        self.assertEqual(len(calls), 3)

    def test_community_recommendations_weighted_by_taste(self):
        with db.session() as connection:
            for series_id, title, recos in (("s-naruto", "NARUTO", [(100, "Hunter x Hunter", 40), (101, "Boruto", 10)]),
                                            ("s-ongoing", "Saint Seiya", [(100, "Hunter x Hunter", 5), (102, "Bleach", 30)])):
                info = enrich.compact(media(int(series_id == "s-naruto") + 1, title, recos=recos), title)
                info["match"] = 1.0
                connection.execute("INSERT INTO series_info(series_id, anilist_id, anilist_json, anilist_at) VALUES(?,?,?,?)",
                                   (series_id, info["anilist_id"], json.dumps(info), "2026-01-01"))
            connection.execute("INSERT INTO series_personal(series_id, rating, note, updated_at) VALUES('s-ongoing', 0, NULL, 'x')")  # pas aimé
        items = {i["title"]: i for i in self.client.get("/api/recommendations").json()["items"]}
        self.assertEqual(items["Hunter x Hunter"]["because"], ["Naruto"])
        self.assertNotIn("Bleach", items)  # Saint Seiya noté 0 : n'oriente plus les goûts
        self.assertTrue(items["Boruto"]["in_mangacollec"])  # rapproché du catalogue local
        self.assertEqual(items["Boruto"]["series_id"], "s-boruto")
        with db.session() as connection:
            connection.execute("UPDATE series_personal SET rating=10 WHERE series_id='s-ongoing'")
        items = {i["title"]: i for i in self.client.get("/api/recommendations").json()["items"]}
        self.assertEqual(items["Hunter x Hunter"]["because"], ["Naruto", "Saint Seiya - Les Chevaliers"])
        self.assertEqual(list(items)[0], "Hunter x Hunter")  # aimé par deux de vos séries : en tête


class LocalModeTests(Base):
    def test_local_possession_overrides_mangacollec(self):
        self.client.put("/api/volumes/v-o2/owned", headers=H, json={"owned": True})
        self.client.put("/api/volumes/v-n1/owned", headers=H, json={"owned": False})
        volumes = self.volumes()
        self.assertEqual((volumes["v-o2"]["state"], volumes["v-o2"]["local"]), ("possede", True))
        self.assertEqual(volumes["v-n1"]["state"], "manquant")
        sync.run("rapide", client=fx.FakeClient())  # une synchro MangaCollec ne les écrase pas
        self.assertEqual(self.volumes()["v-o2"]["state"], "possede")
        self.client.put("/api/volumes/v-o2/owned", headers=H, json={"owned": None})
        self.assertEqual(self.volumes()["v-o2"]["state"], "manquant")

    def test_local_follow_and_sync_without_mangacollec_profile(self):
        self.client.put("/api/editions/e-naruto-perfect/follow", headers=H, json={"following": True})
        self.assertEqual(self.volumes()["v-np1"]["state"], "manquant")
        config.MANGACOLLEC_USER = ""
        client = fx.FakeClient()
        sync.run("force", client=client)
        with db.session() as connection:
            self.assertEqual(connection.execute("SELECT status FROM sync_log ORDER BY id DESC").fetchone()[0], "ok")
        self.assertGreater(client.requests, 0)

    def test_add_series_from_mangacollec_link(self):
        with mock.patch("app.mangacollec.Client.series", return_value=fx.series_store("s-naruto")):
            r = self.client.post("/api/local/series", headers=H,
                                 json={"reference": "https://www.mangacollec.com/series/" + "0" * 8 + "-0000-0000-0000-" + "0" * 12})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["edition_id"], "e-naruto")  # édition la plus suivie
        self.assertEqual(self.client.post("/api/local/series", headers=H, json={"reference": "naruto"}).status_code, 422)


class CollectorTests(Base):
    def test_isbn_lookup_13_and_10(self):
        isbn = fx.ONGOING_VOLS[1]["isbn"]
        r = self.client.get(f"/api/isbn/{isbn}").json()
        self.assertEqual((r["found"], r["volume"]["state"]), (True, "manquant"))
        self.assertFalse(self.client.get("/api/isbn/9999999999999").json()["found"])

    def test_volume_notes_and_loans(self):
        self.client.put("/api/volumes/v-n1/personal", headers=H, json={
            "paid_price": 5.5, "purchase_date": "2025-06-01", "condition": "très bon", "special": "dédicacé", "location": "Étagère 2"})
        self.assertEqual(self.client.get("/api/volumes/v-n1/personal").json()["notes"]["special"], "dédicacé")
        r = self.client.post("/api/loans", headers=H, json={"borrower": "Léo", "volume_ids": ["v-n1", "v-n2"]}).json()
        self.assertEqual(r["added"], 2)
        self.assertEqual(self.client.post("/api/loans", headers=H, json={"borrower": "Zoé", "volume_ids": ["v-n1"]}).json()["added"], 0)
        data = self.client.get("/api/data").json()
        self.assertEqual((data["stats"]["totals"]["loans"], data["stats"]["totals"]["paid_total"]), (2, 5.5))
        loan = next(x for x in self.client.get("/api/loans").json() if x["volume_id"] == "v-n1")
        self.assertEqual(loan["label"], "Naruto t.1")
        self.client.post(f"/api/loans/{loan['id']}/return", headers=H)
        self.assertEqual(self.client.get("/api/data").json()["stats"]["totals"]["loans"], 1)

    def test_series_rating(self):
        self.client.put("/api/series/s-naruto/personal", headers=H, json={"rating": 9, "note": "culte"})
        self.assertEqual({e["id"]: e for e in self.client.get("/api/data").json()["editions"]}["e-naruto"]["rating"], 9)
        self.assertEqual(self.client.put("/api/series/s-naruto/personal", headers=H, json={"rating": 11}).status_code, 422)


class GiftAndBackupTests(Base):
    def test_gift_page_public_read_only(self):
        self.client.post("/api/todos", headers=H, json={"kind": "volume", "ref_id": "v-o2", "label": "Saint Seiya t.2", "price": 7.2})
        self.client.post("/api/todos", headers=H, json={"label": "Secret", "price": 1})
        secret_id = next(t["id"] for t in self.client.get("/api/todos").json() if t["label"] == "Secret")
        self.client.patch(f"/api/todos/{secret_id}", headers=H, json={"gift": False})
        token = self.client.post("/api/gift", headers=H, json={"action": "create"}).json()["token"]
        visitor = TestClient(main.app)
        page = visitor.get(f"/gift/{token}")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Saint Seiya t.2", page.text)
        self.assertIn("ISBN " + fx.ONGOING_VOLS[1]["isbn"], page.text)
        self.assertNotIn("Secret", page.text)
        self.assertEqual(visitor.get("/gift/mauvais").status_code, 404)
        self.assertEqual(visitor.get("/api/todos").status_code, 401)

    def test_backup_export_restore_and_scheduled(self):
        self.client.post("/api/todos", headers=H, json={"label": "À garder", "price": 3})
        exported = self.client.get("/api/backup/personal.json").json()
        self.client.delete(f"/api/todos/{self.client.get('/api/todos').json()[0]['id']}", headers=H)
        self.assertEqual(self.client.get("/api/todos").json(), [])
        r = self.client.post("/api/backup/restore", headers={**H, "Content-Type": "application/json"}, content=json.dumps(exported))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get("/api/todos").json()[0]["label"], "À garder")
        self.assertEqual(self.client.post("/api/backup/restore", headers=H, json={"format": "autre"}).status_code, 422)
        self.assertTrue(self.client.get("/api/backup/full.sqlite").content.startswith(b"SQLite format 3"))
        with tempfile.TemporaryDirectory() as directory, mock.patch.dict(os.environ, {"BACKUP_DIR": directory}):
            self.assertIsNotNone(backup.run_scheduled())
            self.assertEqual(len(list(Path(directory).glob("mangacollec-addon-*"))), 2)


if __name__ == "__main__":
    unittest.main()
