"""Correctifs de la validation utilisateurs 4.0 (docs/audit-4.0/validation-utilisateurs.md) :
budget non défini tant qu'il n'est pas saisi, colonnes personnelles de l'import CSV."""
from app import db, ledger, library
from tests.test_features import Base, H


class BudgetNotConfiguredTests(Base):
    def test_no_fake_budget_until_the_user_sets_one(self):
        settings = self.client.get("/api/settings").json()
        self.assertEqual((settings["monthly_budget"], settings["budget_configured"]), (None, False))
        overview = self.client.get("/api/budget/overview").json()
        self.assertEqual((overview["budget_configured"], overview["budget"], overview["budget_base"]), (False, 0, 0))
        saved = self.client.put("/api/settings", headers=H, json={"monthly_budget": 60}).json()
        self.assertEqual((saved["monthly_budget"], saved["budget_configured"]), (60, True))
        overview = self.client.get("/api/budget/overview").json()
        self.assertEqual((overview["budget_configured"], overview["budget"]), (True, 60))
        # Autre réglage envoyé seul : le budget saisi n'est pas touché.
        self.client.put("/api/settings", headers=H, json={"shipping_per_order": 2})
        self.assertEqual(self.client.get("/api/settings").json()["monthly_budget"], 60)

    def test_existing_base_keeps_a_stored_budget_even_equal_to_60(self):
        with db.session() as connection:
            db.set_setting(connection, "monthly_budget", 60.0)
        self.assertTrue(self.client.get("/api/budget/overview").json()["budget_configured"])
        with db.session() as connection:
            connection.execute("DELETE FROM settings WHERE key='monthly_budget'")
        self.assertFalse(self.client.get("/api/settings").json()["budget_configured"])

    def test_plan_still_works_without_budget(self):
        r = self.client.post("/api/plan", headers=H, json={"strategy": "equilibre"})
        self.assertEqual(r.status_code, 200, r.text)


class CsvPersonalColumnsTests(Base):
    CSV = ("Série;Édition;Tome;Possédé;Lu;Date de lecture;Prix payé;Emplacement;Note;Date de sortie\n"
           "Naruto;;2;oui;oui;2026-05-04;6,50 €;Carton 9;8/10;2001-01-01\n")

    def post(self, text, preview=False):
        return self.client.post("/api/import/csv" + ("?preview=true" if preview else ""),
                                headers={**H, "Content-Type": "text/csv"}, content=text.encode()).json()

    def notes(self, volume_id):
        with db.session() as connection:
            row = connection.execute("SELECT * FROM volume_notes WHERE volume_id=?", (volume_id,)).fetchone()
            read = connection.execute("SELECT read_at FROM reads WHERE volume_id=?", (volume_id,)).fetchone()
            paid = ledger.paid_by_volume_one(connection, volume_id)["total"]
            line = connection.execute("SELECT booked_on FROM ledger WHERE volume_id=?", (volume_id,)).fetchone()
        return (dict(row) if row else {}), (read[0] if read else "absent"), paid, (line[0] if line else None)

    def test_preview_announces_personal_and_ignored_columns_and_writes_nothing(self):
        r = self.post(self.CSV, preview=True)
        self.assertEqual(r["personal"], {"read": 1, "paid": 1, "location": 1, "note": 1})
        self.assertEqual(r["ignored_columns"], ["Date de sortie"])
        self.assertEqual(self.notes("v-n2"), ({}, "absent", 0, None))

    def test_read_paid_location_and_note_are_imported_once(self):
        r = self.post(self.CSV)
        self.assertEqual(r["personal"], {"read": 1, "paid": 1, "location": 1, "note": 1})
        self.assertIn("1 lus, 1 prix payés", r["summary"])
        notes, read_at, paid, booked = self.notes("v-n2")
        self.assertEqual((notes["location"], notes["note"], notes["paid_price"]), ("Carton 9", "8/10", 6.5))
        self.assertEqual((read_at, paid), ("2026-05-04", 6.5))
        self.assertTrue(booked)  # au registre, avec une date de débit
        self.assertEqual(self.client.get("/api/ledger").json()["totals"]["paid"], 6.5)
        again = self.post(self.CSV)  # réimport : aucun double comptage, rien de nouveau
        self.assertEqual(again["personal"], {"read": 0, "paid": 0, "location": 0, "note": 0})
        self.assertEqual(self.client.get("/api/ledger").json()["totals"]["paid"], 6.5)
        other = self.post(self.CSV.replace("6,50 €", "9"))
        self.assertEqual(len(other["personal_conflicts"]), 1)  # prix différent : signalé, pas appliqué
        self.assertEqual(self.client.get("/api/ledger").json()["totals"]["paid"], 6.5)

    def test_own_export_round_trip_changes_nothing(self):
        self.post(self.CSV)
        before = self.client.get("/api/ledger").json()["totals"]["paid"]
        rows = library.rows_from_csv(self.client.get("/api/export/collection.csv").content.decode("utf-8-sig"))
        result = library.import_rows(rows)
        self.assertEqual(result["personal_conflicts"], [])
        self.assertEqual(result["personal"]["paid"], 0)
        self.assertEqual(self.client.get("/api/ledger").json()["totals"]["paid"], before)
        self.assertIn("Date de sortie", result["ignored_columns"])

    def test_personal_columns_on_a_series_created_by_the_import(self):
        r = self.post("Série;Tome;Possédé;Lu;Prix payé;Ajouté le\nBlue Lock;1;oui;oui;7,20;03/02/2026\n")
        self.assertEqual(r["created"], ["Blue Lock"])
        self.assertEqual(r["personal"]["paid"], 1)
        line = next(x for x in self.client.get("/api/ledger").json()["lines"])
        self.assertEqual((line["amount"], line["booked_on"]), (7.2, "2026-02-03"))


class ServiceWorkerPrecacheTests(Base):
    def test_sw_lists_every_v4_module_and_is_versioned(self):
        import json
        import re
        from app import main
        r = self.client.get("/sw.js")
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/javascript", r.headers["content-type"])
        self.assertIn(main.ASSET_VERSION, r.text)
        precache = json.loads(re.search(r"const PRECACHE = (\[.*?\]);", r.text).group(1))
        self.assertIn("/", precache)
        self.assertIn("/assets/v4/main.js", precache)
        pages = sorted(p.stem for p in (main.V4_STATIC / "pages").glob("*.js"))
        self.assertTrue(pages)
        for name in pages:
            self.assertIn(f"/assets/v4/pages/{name}.js", precache)
        self.assertIn("/assets/v4/css/pages/stats.css", precache)
        self.assertFalse([u for u in precache if u.startswith("/api/")])  # jamais de données privées
        for url in precache[:5] + [u for u in precache if u.endswith("parametres.js")]:
            self.assertEqual(self.client.get(url).status_code, 200, url)  # adresses réellement servies
