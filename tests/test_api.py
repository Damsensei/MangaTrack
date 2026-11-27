"""Tests HTTP de bout en bout avec TestClient (nécessite httpx)."""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SCHEDULER_ENABLED", "false")

from fastapi.testclient import TestClient  # noqa: E402

from app import auth, config, db, main, sync  # noqa: E402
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
        self.assertEqual(self.client.patch(f"/api/todos/{tid}", json={"status": "commande"}, headers=H).status_code, 200)
        self.assertEqual(self.client.patch(f"/api/todos/{tid}", json={"status": "inconnu"}, headers=H).status_code, 422)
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


if __name__ == "__main__":
    unittest.main()
