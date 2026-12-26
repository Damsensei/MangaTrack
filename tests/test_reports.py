"""Rapports de bug et idées (app/reports.py, migration v14). Aucun réseau : SMTP factice."""
from unittest import mock

from app import config, db, exports, migrations, timeutil
from tests.test_features import Base, H


class ReportsTests(Base):
    def create(self, **values):
        payload = {"kind": "bug", "title": "La recherche ne trouve rien", "description": "Boruto tome 4 : aucun résultat.",
                   "steps": "1. Taper « Boruto tome 4 »", "expected": "Le tome 4", **values}
        response = self.client.post("/api/reports", json=payload, headers=H)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_create_with_context_list_and_export(self):
        report = self.create(client={"user_agent": "Test", "viewport": "1440×900", "errors": ["TypeError: x"], "secret": "ignoré"})
        self.assertEqual(report["status"], "ouvert")
        self.assertEqual(report["context"]["server"]["version"], config.APP_VERSION)
        self.assertEqual(report["context"]["server"]["schema"], migrations.LATEST)
        self.assertEqual(report["context"]["client"]["errors"], ["TypeError: x"])
        self.assertNotIn("secret", report["context"]["client"])
        self.create(kind="idee", title="Mode sombre automatique", include_context=False, steps="", expected="")
        listing = self.client.get("/api/reports").json()
        self.assertEqual([i["kind"] for i in listing["items"]], ["idee", "bug"])
        self.assertIsNone(listing["items"][0]["context"])
        self.assertEqual(listing["repo"], config.UPDATE_REPO)
        response = self.client.get("/api/reports/export.md")
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment;", response.headers["content-disposition"])
        text = response.text
        self.assertIn("# Rapports MangaTrack (2)", text)
        self.assertIn("## [Bug] La recherche ne trouve rien", text)
        self.assertIn("### Étapes pour reproduire", text)
        single = self.client.get(f"/api/reports/export.md?ids={report['id']}")
        self.assertIn(f"mangatrack-rapport-{report['id']}-", single.headers["content-disposition"])
        self.assertNotIn("Mode sombre", single.text)

    def test_status_delete_and_validation(self):
        report = self.create()
        self.assertEqual(self.client.patch(f"/api/reports/{report['id']}", json={"status": "traite"}, headers=H).json()["status"], "traite")
        self.assertEqual(self.client.patch("/api/reports/999", json={"status": "traite"}, headers=H).status_code, 404)
        self.assertEqual(self.client.post("/api/reports", json={"title": "x"}, headers=H).status_code, 422)
        self.assertEqual(self.client.delete(f"/api/reports/{report['id']}", headers=H).status_code, 200)
        self.assertEqual(self.client.get("/api/reports/export.md").status_code, 404)

    def test_mail_requires_smtp_then_sends_markdown(self):
        report = self.create()
        self.assertEqual(self.client.post("/api/reports/mail", json={"to": ["moi@example.org"]}, headers=H).status_code, 400)
        with mock.patch.object(exports, "mail_enabled", return_value=True), mock.patch.object(exports, "send_mail") as send:
            response = self.client.post("/api/reports/mail", json={"to": ["moi@example.org"], "ids": [report["id"]]}, headers=H)
        self.assertEqual(response.status_code, 200, response.text)
        args, kwargs = send.call_args
        self.assertEqual(kwargs["mimetype"], "text/markdown")
        self.assertIn(b"La recherche ne trouve rien", args[4])

    def test_reports_are_in_personal_backup(self):
        from app import backup
        self.assertIn("bug_reports", backup.PERSONAL_TABLES)


class MigrationV14Tests(Base):
    def test_v14_on_a_v13_base_keeps_data_and_is_idempotent(self):
        with db.session() as connection:
            connection.execute("INSERT INTO local_possessions VALUES('v-o2', 1, ?)", (timeutil.now_iso(),))
            connection.execute("DROP TABLE bug_reports")
            connection.execute("UPDATE meta SET value='13' WHERE key='schema_version'")
            connection.commit()
            before = migrations.inventory(connection)
            report = migrations.apply(connection, config.DB_PATH)
            self.assertEqual(report["applied"], list(range(14, migrations.LATEST + 1)))
            after = migrations.inventory(connection)
            self.assertEqual(after.pop("bug_reports"), 0)
            before.pop("official_prices", None)  # v15 : déjà présente (base de test au dernier schéma)
            after.pop("official_prices", None)
            self.assertEqual(before, after)
            migrations._v14(connection)
            self.assertEqual(migrations.apply(connection, config.DB_PATH)["applied"], [])
