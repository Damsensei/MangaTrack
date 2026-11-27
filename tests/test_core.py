"""Tests métier : lecture MangaCollec, synchronisation, catalogue, prix, alertes, exports, auth."""
import io
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path

os.environ.setdefault("SCHEDULER_ENABLED", "false")

from app import auth, catalog, config, db, exports, mangacollec, notify, shops, sync  # noqa: E402
from tests import fixtures as fx  # noqa: E402


class DatabaseCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        config.DATA_DIR = Path(self.tmp.name)
        config.DB_PATH = config.DATA_DIR / "test.db"
        config.MANGACOLLEC_USER = "tester"
        db.reset_for_tests()

    def tearDown(self):
        db.reset_for_tests()
        self.tmp.cleanup()

    def full_sync(self, client=None, notifier=None):
        self.assertTrue(sync.run("complet", client=client or fx.FakeClient(), notifier=notifier))

    def payload(self):
        with db.session() as connection:
            return catalog.payload(connection)


class ParsingTests(unittest.TestCase):
    def test_extract_store_and_collection(self):
        store = mangacollec.extract_store(fx.page(fx.collection_store()))
        parsed = mangacollec.parse_collection(store, "tester")
        self.assertEqual(len(parsed["follows"]), 2)
        self.assertEqual(len(parsed["possessions"]), 4)
        self.assertEqual(len(parsed["box_possessions"]), 1)
        self.assertEqual(parsed["user"]["username"], "tester")

    def test_missing_store_is_explicit(self):
        with self.assertRaises(mangacollec.SourceError):
            mangacollec.extract_store("<html>maintenance</html>")
        with self.assertRaises(mangacollec.SourceError):
            mangacollec.parse_collection({"publicCollection": {}}, "tester")

    def test_client_never_sends_session_token(self):
        seen = []

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def opener(request, timeout):
            seen.append(request)
            return Response(fx.page(fx.collection_store()).encode())

        client = mangacollec.Client(base="https://mc.example", delay=0, opener=opener)
        client.collection("tester")
        self.assertEqual(seen[0].full_url, "https://mc.example/user/tester/collection")
        self.assertNotIn("Authorization", seen[0].headers)


class SyncAndCatalogTests(DatabaseCase):
    def test_full_sync_builds_collection(self):
        self.full_sync()
        data = self.payload()
        states = {v["id"]: v["state"] for v in data["volumes"]}
        self.assertEqual(states["v-n1"], "possede")
        self.assertEqual(states["v-o2"], "manquant")
        self.assertEqual(states["v-o3"], "a_paraitre")
        self.assertNotIn("v-np1", states)  # autre édition hors collection : proposée en suggestion seulement
        naruto = next(e for e in data["editions"] if e["id"] == "e-naruto")
        self.assertTrue(naruto["complete"])
        self.assertEqual(naruto["status"], "terminee")
        self.assertEqual(naruto["authors"], ["Masashi Kishimoto"])
        self.assertEqual(naruto["publisher"], "Kana")
        totals = data["stats"]["totals"]
        self.assertEqual((totals["volumes"], totals["missing"], totals["upcoming"], totals["boxes"]), (4, 1, 1, 1))
        self.assertAlmostEqual(totals["value_new"], 4 * 7.20)
        self.assertAlmostEqual(totals["value_used"], round(4 * round(7.20 * 0.55, 2), 2))

    def test_suggestions_author_universe_and_editions(self):
        self.full_sync()
        suggestions = {s["id"]: s for s in self.payload()["suggestions"]}
        self.assertEqual(suggestions["s-boruto"]["category"], "auteur")
        self.assertIn("Masashi Kishimoto (auteur original) — Naruto", suggestions["s-boruto"]["reasons"])
        self.assertIn("Même univers que Naruto", suggestions["s-boruto"]["reasons"])
        self.assertEqual(suggestions["s-lost"]["category"], "univers")
        self.assertEqual(suggestions["e-naruto-perfect"]["category"], "edition")
        self.assertNotIn("s-naruto", suggestions)

    def test_related_series_and_ownership(self):
        self.full_sync()
        data = self.payload()
        editions = {e["id"]: e for e in data["editions"]}
        naruto_related = {r["series_id"]: r for r in editions["e-naruto"]["related"]}
        self.assertFalse(naruto_related["s-boruto"]["in_collection"])
        self.assertEqual(set(naruto_related["s-boruto"]["via"]), {"Masashi Kishimoto", "même univers"})
        saint_seiya_related = {r["series_id"]: r for r in editions["e-ongoing"]["related"]}
        self.assertIn("s-lost", saint_seiya_related)  # « Saint Seiya » dans les deux titres
        suggestions = {s["id"]: s for s in data["suggestions"]}
        self.assertEqual((suggestions["e-naruto-perfect"]["in_collection"], suggestions["e-naruto-perfect"]["owned_in_series"]), (True, 3))
        self.assertEqual((suggestions["s-boruto"]["in_collection"], suggestions["s-boruto"]["owned_in_series"]), (False, 0))

    def test_dismissed_suggestion_disappears(self):
        self.full_sync()
        with db.session() as connection:
            connection.execute("INSERT INTO dismissed VALUES('suggestion','s-boruto')")
        self.assertNotIn("s-boruto", {s["id"] for s in self.payload()["suggestions"]})

    def test_quick_sync_reads_only_collection(self):
        client = fx.FakeClient()
        sync.run("rapide", client=client)
        self.assertEqual(client.requests, 1)

    def test_second_sync_refreshes_only_stale_series(self):
        self.full_sync()
        client = fx.FakeClient()
        self.full_sync(client)
        self.assertEqual(client.requests, 1)  # cache frais : collection seule

    def test_new_upcoming_volume_triggers_notifier_once(self):
        self.full_sync()
        announced = []
        new_vol = fx.volume("v-o4", "e-ongoing", 4, fx.day(60))
        store = fx.series_store("s-ongoing")
        store["volumes"]["data"]["v-o4"] = new_vol
        client = fx.FakeClient(series_pages={"s-ongoing": store})
        self.assertTrue(sync.run("force", client=client, notifier=announced.extend))
        self.assertEqual(announced, ["v-o4"])

    def test_price_priority_manual_then_shop(self):
        self.full_sync()
        with db.session() as connection:
            connection.execute("INSERT INTO edition_prices VALUES('e-naruto', 9.5)")
            connection.execute("INSERT INTO prices VALUES('v-n1','fnac','neuf',6.99,1,'u','ok','now')")
            connection.execute("INSERT INTO prices VALUES('v-n2','fnac','neuf',NULL,NULL,'u','bloque','now')")
        volumes = {v["id"]: v for v in self.payload()["volumes"]}
        self.assertEqual((volumes["v-n1"]["price_new"], volumes["v-n1"]["price_source"]), (6.99, "fnac"))
        self.assertEqual((volumes["v-n2"]["price_new"], volumes["v-n2"]["price_source"]), (9.5, "manuel"))

    def test_special_edition_keyword_price(self):
        self.full_sync()
        with db.session() as connection:
            cat = catalog.Catalog(connection)
            self.assertEqual(cat.unit_price(cat.editions["e-naruto-perfect"])[0], 13.5)

    def test_sync_error_is_logged_not_raised(self):
        class Broken(fx.FakeClient):
            def collection(self, username):
                raise mangacollec.SourceError("HTTP 503")

        sync.run("complet", client=Broken())
        with db.session() as connection:
            row = connection.execute("SELECT status, detail FROM sync_log").fetchone()
        self.assertEqual(row["status"], "erreur")
        self.assertIn("503", row["detail"])
        self.assertFalse(sync.state["running"])


class NotifyTests(DatabaseCase):
    def setUp(self):
        super().setUp()
        config.DISCORD_WEBHOOK_URL = "https://discord.example/webhook"
        self.posts = []

    def tearDown(self):
        config.DISCORD_WEBHOOK_URL = ""
        super().tearDown()

    def opener(self, request, timeout):
        import json
        self.posts.append(json.loads(request.data))

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False
        return Response()

    def test_release_reminder_sent_once(self):
        self.full_sync()
        self.assertEqual(notify.notify_releases(self.opener), 1)  # v-o3 sort dans 7 jours
        embed = self.posts[0]["embeds"][0]
        self.assertIn("tome 3", embed["title"])
        self.assertIn("amazon.fr", embed["description"])
        self.assertEqual(notify.notify_releases(self.opener), 0)

    def test_owned_or_unfollowed_volumes_are_not_notified(self):
        self.full_sync()
        with db.session() as connection:
            connection.execute("INSERT INTO possessions VALUES('v-o3', '2026-01-01')")
            self.assertEqual(notify.release_items(connection), [])

    def test_disabled_setting_blocks_sending(self):
        self.full_sync()
        with db.session() as connection:
            db.set_setting(connection, "notify_enabled", False)
        self.assertEqual(notify.notify_releases(self.opener), 0)
        self.assertEqual(self.posts, [])


class ShopTests(unittest.TestCase):
    def test_links_use_isbn_or_query(self):
        volume = {"isbn": "9782505088288", "series": "Saint Seiya", "number": 9}
        links = {l["id"]: l["url"] for l in shops.links(volume, db.DEFAULT_SETTINGS["shops"])}
        self.assertIn("9782505088288", links["amazon"])
        self.assertIn("Saint+Seiya+tome+9", links["vinted"])
        no_isbn = shops.links({"isbn": None, "series": "X", "number": 1}, db.DEFAULT_SETTINGS["shops"])
        self.assertIn("X+tome+1", no_isbn[0]["url"])

    def test_parse_jsonld_offer(self):
        html = """<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product",
          "offers":{"@type":"Offer","price":"7.20","availability":"https://schema.org/InStock"}}</script>"""
        self.assertEqual(shops.parse_offers(html), [(7.2, True)])

    def test_check_reports_blocked_site(self):
        def opener(request, timeout):
            raise urllib.error.HTTPError(request.full_url, 503, "busy", {}, None)
        result = shops.check({"id": "x", "condition": "neuf", "url": "https://shop.example"}, opener)
        self.assertEqual((result["status"], result["price"]), ("bloque", None))


class ExportAndAuthTests(unittest.TestCase):
    def test_workbook_neutralises_formulas(self):
        from openpyxl import load_workbook
        content = exports.workbook_bytes([("Liste", [{"key": "a", "label": "A"}, {"key": "p", "label": "Prix", "type": "money"}],
                                           [["=HYPERLINK(\"x\")", 7.2], {"a": "ok", "p": 1}])])
        sheet = load_workbook(io.BytesIO(content)).active
        self.assertEqual(sheet["A2"].value, "'=HYPERLINK(\"x\")")
        self.assertEqual(sheet["B2"].value, 7.2)
        self.assertEqual(sheet["A3"].value, "ok")

    def test_session_cookie_signature(self):
        config.SESSION_SECRET, config.ADMIN_USER = "s" * 32, "admin"
        config.ADMIN_HASH = auth.hash_password("x")
        token = auth.issue("admin")
        self.assertEqual(auth.read(token), "admin")
        self.assertIsNone(auth.read(token[:-2] + "AA"))
        self.assertIsNone(auth.read("bogus"))

    def test_password_hash(self):
        config.ADMIN_USER = "admin"
        stored = auth.hash_password("secret")
        self.assertTrue(auth.verify_password("admin", "secret", stored))
        self.assertFalse(auth.verify_password("admin", "wrong", stored))
        self.assertFalse(auth.verify_password("other", "secret", stored))


if __name__ == "__main__":
    unittest.main()
