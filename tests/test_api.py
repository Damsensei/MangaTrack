"""Tests HTTP de bout en bout avec TestClient (nécessite httpx)."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("SCHEDULER_ENABLED", "false")

from fastapi.testclient import TestClient  # noqa: E402

from app import connectors, auth, config, db, main, shops, sync, timeutil  # noqa: E402
from tests import fixtures as fx  # noqa: E402

H = {"X-Requested-With": "fetch"}


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        config.DATA_DIR = Path(self.tmp.name)
        config.DB_PATH = config.DATA_DIR / "api.db"
        config.MANGACOLLEC_USER = "tester"
        config.ADMIN_USER = "admin"
        config.ADMIN_HASH = auth.hash_password("motdepasse")
        config.SESSION_SECRET = "x" * 40
        config.COOKIE_SECURE = False
        config.SCHEDULER_ENABLED = False
        auth._failures.clear()
        db.reset_for_tests()
        sync.run("complet", client=fx.FakeClient())
        self.client = TestClient(main.app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        db.reset_for_tests()
        self.tmp.cleanup()

    def login(self):
        response = self.client.post("/api/login", json={"username": "admin", "password": "motdepasse"}, headers=H)
        self.assertEqual(response.status_code, 200)

    def test_requires_login(self):
        self.assertEqual(self.client.get("/api/data").status_code, 401)
        self.assertEqual(self.client.get("/", follow_redirects=False).status_code, 303)
        self.assertEqual(self.client.get("/assets/app.js").status_code, 401)
        self.assertEqual(self.client.get("/assets/style.css").status_code, 200)
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})

    def test_bad_password_and_throttle(self):
        for _ in range(5):
            r = self.client.post("/api/login", json={"username": "admin", "password": "non"}, headers=H)
            self.assertEqual(r.status_code, 401)
        r = self.client.post("/api/login", json={"username": "admin", "password": "motdepasse"}, headers=H)
        self.assertEqual(r.status_code, 429)

    def test_mutations_require_fetch_header(self):
        self.login()
        r = self.client.post("/api/todos", json={"label": "x"})
        self.assertEqual(r.status_code, 403)

    def test_data_and_security_headers(self):
        self.login()
        r = self.client.get("/api/data")
        self.assertEqual(r.status_code, 200)
        self.assertIn("default-src 'self'", r.headers["content-security-policy"])
        body = r.json()
        self.assertEqual(body["stats"]["totals"]["volumes"], 4)
        self.assertTrue(body["suggestions"])

    def test_todo_lifecycle_and_duplicates(self):
        self.login()
        item = {"kind": "volume", "ref_id": "v-o2", "label": "Saint Seiya t.2", "price": 7.2}
        self.assertEqual(self.client.post("/api/todos/bulk", json={"items": [item, item]}, headers=H).json()["added"], 1)
        todos = self.client.get("/api/todos").json()
        self.assertEqual(len(todos), 1)
        tid = todos[0]["id"]
        # Le statut ne change plus par PATCH (422 explicite) : machine à états via /order.
        refused = self.client.patch(f"/api/todos/{tid}", json={"status": "commande"}, headers=H)
        self.assertEqual(refused.status_code, 422)
        self.assertIn("/order", refused.json()["detail"])
        self.assertEqual(self.client.post(f"/api/todos/{tid}/order", json={}, headers=H).json()["status"], "commande")
        self.assertEqual(self.client.get("/api/todos").json()[0]["status"], "commande")
        self.client.delete(f"/api/todos/{tid}", headers=H)
        self.assertEqual(self.client.get("/api/todos").json(), [])

    def test_exports(self):
        self.login()
        r = self.client.post("/api/export", headers=H, json={
            "title": "Manquants", "columns": [{"key": "series", "label": "Série"}], "rows": [["Naruto"]]})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b"PK"))
        self.assertIn("manquants-", r.headers["content-disposition"])
        workbook = self.client.get("/api/export/workbook.xlsx")
        self.assertEqual(workbook.status_code, 200)

    def test_mail_without_smtp_is_explicit(self):
        self.login()
        r = self.client.post("/api/mail", headers=H, json={"to": ["a@example.org"]})
        self.assertEqual(r.status_code, 400)

    def test_settings_and_edition_price(self):
        self.login()
        r = self.client.put("/api/settings", headers=H, json={"used_ratio": 0.5, "notify_days_before": [3, 0]})
        self.assertEqual(r.json()["used_ratio"], 0.5)
        self.assertEqual(self.client.put("/api/settings", headers=H, json={"notify_days_before": [99]}).status_code, 422)
        self.client.put("/api/editions/e-naruto/price", headers=H, json={"unit_price": 10})
        editions = {e["id"]: e for e in self.client.get("/api/data").json()["editions"]}
        self.assertEqual(editions["e-naruto"]["value_new"], 30)

    def test_shop_search_preview_cache_and_price(self):
        connectors.set_enabled("shops", True)  # consentement explicite
        self.login()
        product = ('<script type="application/ld+json">{"@type":"Product","name":"Saint Seiya 2","image":"https://i/x.jpg",'
                   '"offers":{"@type":"Offer","price":"6.90","availability":"https://schema.org/InStock"}}</script>')
        vinted = ('<img src="https://img/v.webp" alt="Saint Seiya tome 2, état: Bon état, 2.00 €, 2.80 €" '
                  'data-testid="product-item-id-7--image--img"/>'
                  '<img src="https://img/w.webp" alt="Saint Seiya tome 12, état: Bon état, 1.00 €, 1.70 €" '
                  'data-testid="product-item-id-8--image--img"/>')
        calls = []

        def fake_fetch(url, browser_ua=False, opener=None):
            calls.append(url)
            return "ok", (vinted if "vinted" in url else product), url

        with mock.patch.object(shops, "_fetch", side_effect=fake_fetch):
            r = self.client.post("/api/search", headers=H, json={"volume_id": "v-o2"}).json()
            by_shop = {x["shop"]: x for x in r["results"]}
            self.assertEqual(by_shop["bdfugue"]["results"][0]["price"], 6.9)
            self.assertIn(fx.ONGOING_VOLS[1]["isbn"], by_shop["bdfugue"]["url"])
            self.assertEqual(by_shop["vinted"]["results"][0]["total"], 2.8)
            self.assertEqual([x["match"] for x in by_shop["vinted"]["results"]], [True, False])  # tome 12 ≠ tome 2
            self.assertTrue(by_shop["bdfugue"]["results"][0]["match"])  # fiche trouvée par ISBN
            self.assertIn("tome+2", by_shop["vinted"]["url"])
            self.assertEqual(by_shop["amazon"]["status"], "lien")
            self.assertEqual(len(calls), 2)  # seules les boutiques avec aperçu sont interrogées
            again = self.client.post("/api/search", headers=H, json={"volume_id": "v-o2"}).json()
            self.assertTrue(all(x.get("cached") for x in again["results"] if x["status"] == "ok"))
            self.assertEqual(len(calls), 2)
        volumes = {v["id"]: v for v in self.client.get("/api/data").json()["volumes"]}
        self.assertEqual((volumes["v-o2"]["price_new"], volumes["v-o2"]["price_source"]), (6.9, "bdfugue"))
        self.assertEqual(self.client.post("/api/search", headers=H, json={"query": ""}).status_code, 422)

    def test_shop_search_engine_fallback_for_blocked_sites(self):
        self.login()
        isbn = fx.ONGOING_VOLS[1]["isbn"]
        engine_calls = []

        def fake_brave(q, key, opener=None):
            engine_calls.append(q)
            return [{"title": "Saint Seiya T02", "url": "https://www.fnac.com/a9", "snippet": f"EAN {isbn} 6,99 €", "image": None},
                    {"title": "Saint Seiya T03", "url": "https://www.amazon.fr/dp/x", "snippet": "EAN 9780000000000", "image": None},
                    {"title": "Saint Seiya tome 2 bon état", "url": "https://www.leboncoin.fr/ad/livres/1", "snippet": "3 €", "image": None},
                    {"title": "Saint Seiya tome 12", "url": "https://www.leboncoin.fr/ad/livres/2", "snippet": "4 €", "image": None}]

        config.BRAVE_API_KEY = "cle-test"
        try:
            with mock.patch.object(shops, "_fetch", return_value=("bloque", "", "u")), \
                 mock.patch.object(shops, "brave_search", side_effect=fake_brave):
                r = self.client.post("/api/search", headers=H, json={"volume_id": "v-o2"}).json()
                self.client.post("/api/search", headers=H, json={"volume_id": "v-o2"})  # 2e appel : cache
        finally:
            config.BRAVE_API_KEY = ""
        self.assertEqual(len(engine_calls), 2)  # neuf par ISBN + occasion par « série tome N », puis cache
        new, used = engine_calls
        self.assertTrue(new.startswith(f'"{isbn}" ('))
        for site in ("site:bdfugue.com", "site:amazon.fr", "site:fnac.com", "site:bazardumanga.com"):
            self.assertIn(site, new)
        self.assertTrue(used.startswith("Saint Seiya - Les Chevaliers tome 2 ("))
        self.assertIn("site:vinted.fr OR site:leboncoin.fr", used)
        by_shop = {x["shop"]: x for x in r["results"]}
        self.assertEqual(by_shop["fnac"]["status"], "moteur")
        self.assertEqual(by_shop["fnac"]["results"][0]["price"], 6.99)
        self.assertEqual(by_shop["amazon"]["status"], "lien")  # résultat écarté par le filtre ISBN
        self.assertEqual([x["url"] for x in by_shop["leboncoin"]["results"]], ["https://www.leboncoin.fr/ad/livres/1"])
        self.assertIn("google.com/search", by_shop["amazon"]["google_url"])
        self.assertEqual(r["engine"]["matches"], 2)

    def test_shop_search_without_engine_key(self):
        self.login()
        with mock.patch.object(shops, "_fetch", return_value=("bloque", "", "u")):
            r = self.client.post("/api/search", headers=H, json={"query": "Naruto tome 3"}).json()
        self.assertEqual(r["engine"]["status"], "desactive")
        self.assertEqual(r["number"], 3)

    def test_purchase_date_follows_status(self):
        self.login()
        self.client.post("/api/todos", headers=H, json={"kind": "volume", "ref_id": "v-o2", "label": "t2", "price": 7})
        tid = self.client.get("/api/todos").json()[0]["id"]
        get = lambda: self.client.get("/api/todos").json()[0]  # noqa: E731
        self.client.post(f"/api/todos/{tid}/receive", headers=H, json={})
        self.assertEqual(get()["purchased_at"], timeutil.today())
        # Date de débit corrigée : le registre suit (une seule ligne, déplacée de mois).
        self.client.patch(f"/api/todos/{tid}", headers=H, json={"purchased_at": "2026-01-15"})
        self.client.post(f"/api/todos/{tid}/receive", headers=H, json={})  # ne réécrit pas la date
        self.assertEqual(get()["purchased_at"], "2026-01-15")
        lines = self.client.get("/api/ledger").json()["lines"]
        self.assertEqual([(line["booked_on"], line["amount"]) for line in lines], [("2026-01-15", 7)])
        self.assertEqual(self.client.put("/api/settings", headers=H, json={"monthly_budget": 80}).json()["monthly_budget"], 80)

    def test_reading_progress_and_to_read(self):
        self.login()
        self.assertIsNone({e["id"]: e for e in self.client.get("/api/data").json()["editions"]}["e-naruto"]["to_read"])
        self.client.put("/api/editions/e-naruto/reading", headers=H, json={"read_upto": 1})
        data = self.client.get("/api/data").json()
        naruto = {e["id"]: e for e in data["editions"]}["e-naruto"]
        self.assertEqual((naruto["read_upto"], naruto["to_read"], naruto["to_read_value"]), (1, 2, 14.4))
        self.assertEqual((data["stats"]["totals"]["to_read"], data["stats"]["totals"]["reading_tracked"]), (2, 1))
        self.client.put("/api/editions/e-naruto/reading", headers=H, json={"read_upto": None})
        self.assertEqual(self.client.get("/api/data").json()["stats"]["totals"]["reading_tracked"], 0)

    def test_calendar_feed_with_secret_address(self):
        self.login()
        self.assertEqual(self.client.get("/calendar/inconnu.ics").status_code, 404)
        token = self.client.post("/api/calendar", headers=H, json={}).json()["token"]
        anonymous = TestClient(main.app)  # un agenda n'a pas de session
        feed = anonymous.get(f"/calendar/{token}.ics")
        self.assertEqual(feed.status_code, 200)
        self.assertIn("text/calendar", feed.headers["content-type"])
        body = feed.text
        self.assertIn("BEGIN:VCALENDAR", body)
        self.assertIn("UID:v-o3@mangacollec-addon", body)
        self.assertIn("DTSTART;VALUE=DATE:" + fx.day(7).replace("-", ""), body)
        self.assertNotIn("v-o2@", body)  # déjà paru : pas dans le planning
        self.assertTrue(all(len(line.encode()) <= 75 for line in body.split("\r\n")))
        new = self.client.post("/api/calendar", headers=H, json={}).json()["token"]
        self.assertEqual(anonymous.get(f"/calendar/{token}.ics").status_code, 404)  # ancienne adresse révoquée
        self.client.post("/api/calendar", headers=H, json={"action": "disable"})
        self.assertEqual(anonymous.get(f"/calendar/{new}.ics").status_code, 404)

    def test_plain_password_file_is_hashed_at_startup(self):
        self.client.__exit__(None, None, None)
        config.ADMIN_HASH, config.ADMIN_PASSWORD = "", "genere-par-ansible"
        try:
            with TestClient(main.app) as client:
                r = client.post("/api/login", json={"username": "admin", "password": "genere-par-ansible"}, headers=H)
                self.assertEqual(r.status_code, 200)
        finally:
            config.ADMIN_PASSWORD = ""
        self.client.__enter__()

    def test_notify_without_webhook(self):
        self.login()
        self.assertEqual(self.client.post("/api/notify/test", headers=H).status_code, 400)


class SetupTests(unittest.TestCase):
    """Assistant de première installation : ouvert au réseau local tant qu'aucun compte n'existe."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        config.DATA_DIR = Path(self.tmp.name)
        config.DB_PATH = config.DATA_DIR / "setup.db"
        config.ADMIN_HASH = config.ADMIN_PASSWORD = config.SESSION_SECRET = ""
        config.MANGACOLLEC_USER = config.DISCORD_WEBHOOK_URL = ""
        config.COOKIE_SECURE = False
        db.reset_for_tests()
        self.patch = mock.patch.object(sync, "run_async")  # pas de synchronisation réseau
        self.run_async = self.patch.start()

    def tearDown(self):
        self.patch.stop()
        db.reset_for_tests()
        self.tmp.cleanup()

    def client(self, ip):
        return TestClient(main.app, client=(ip, 50000))

    def body(self, **changes):
        return {"username": "dams", "password": "un-long-mot-de-passe", "mangacollec_user": "dams93",
                "discord_webhook": "https://discord.com/api/webhooks/1/abc", **changes}

    def test_first_visit_redirects_to_setup_then_never_again(self):
        with self.client("192.168.1.20") as client:
            self.assertEqual(client.get("/", follow_redirects=False).headers["location"], "/setup")
            self.assertEqual(client.get("/login", follow_redirects=False).headers["location"], "/setup")
            self.assertTrue(client.get("/api/setup").json()["needed"])
            r = client.post("/api/setup", json=self.body(), headers=H)
            self.assertEqual(r.status_code, 201)
            self.run_async.assert_called_once()
            self.assertEqual(client.get("/api/status").json()["user"], "dams93")  # cookie posé par l'assistant
            self.assertEqual(client.post("/api/setup", json=self.body(username="pirate"), headers=H).status_code, 409)
            self.assertEqual(client.get("/setup", follow_redirects=False).headers["location"], "/login")
        # Redémarrage / redéploiement : le compte et la clé de session sont dans le volume.
        config.SESSION_SECRET = ""
        db.reset_for_tests()
        with self.client("192.168.1.20") as client:
            self.assertFalse(client.get("/api/setup").json()["needed"])
            r = client.post("/api/login", json={"username": "dams", "password": "un-long-mot-de-passe"}, headers=H)
            self.assertEqual(r.status_code, 200)

    def test_setup_refused_outside_local_network(self):
        with self.client("8.8.8.8") as client:
            self.assertEqual(client.post("/api/setup", json=self.body(), headers=H).status_code, 403)
            self.assertTrue(client.get("/api/setup").json()["needed"])

    def test_setup_validates_input(self):
        with self.client("10.0.0.5") as client:
            self.assertEqual(client.post("/api/setup", json=self.body(password="court"), headers=H).status_code, 422)
            self.assertEqual(client.post("/api/setup", json=self.body(discord_webhook="https://evil.example/x"), headers=H).status_code, 422)
            self.assertEqual(client.post("/api/setup", json=self.body(mangacollec_user=""), headers=H).status_code, 422)

    def test_deployment_secret_takes_precedence(self):
        config.ADMIN_PASSWORD = "secret-de-semaphore"
        with self.client("192.168.1.20") as client:
            self.assertFalse(client.get("/api/setup").json()["needed"])
            r = client.post("/api/login", json={"username": "admin", "password": "secret-de-semaphore"}, headers=H)
            self.assertEqual(r.status_code, 200)
        config.ADMIN_PASSWORD = ""

    def test_change_password_after_setup(self):
        with self.client("192.168.1.20") as client:
            client.post("/api/setup", json=self.body(), headers=H)
            self.assertEqual(client.post("/api/account/password", headers=H,
                                         json={"current": "faux", "new": "nouveau-mot-de-passe"}).status_code, 403)
            self.assertEqual(client.post("/api/account/password", headers=H,
                                         json={"current": "un-long-mot-de-passe", "new": "nouveau-mot-de-passe"}).status_code, 200)
            client.post("/api/logout", headers=H)
            r = client.post("/api/login", json={"username": "dams", "password": "nouveau-mot-de-passe"}, headers=H)
            self.assertEqual(r.status_code, 200)


if __name__ == "__main__":
    unittest.main()
