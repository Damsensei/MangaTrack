"""Correctif 4.0.1 : date de débit toujours renseignée (D1, migration v9) et sauvegarde
pré-migration dans BACKUP_DIR (D5). Hors ligne, base isolée (fixtures)."""
import logging
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from app import config, db, ledger, migrations, timeutil
from tests.test_features import Base, H
from tests.test_standalone import LEGACY_SCHEMA

EXPECTED = 54.40  # scénario du rapport QA (validation-qa.md §5, D1)


class LedgerDateTests(Base):
    def scenario(self):
        """Achats datés et non datés de toutes les sources ; total attendu 54,40 €."""
        self.client.post("/api/todos", headers=H, json={"kind": "volume", "ref_id": "v-o2", "label": "t.2", "price": 7.2})
        tid = next(t for t in self.client.get("/api/todos").json() if t["ref_id"] == "v-o2")["id"]
        self.client.post(f"/api/todos/{tid}/order", headers=H, json={"shipping": 2})
        self.client.post(f"/api/todos/{tid}/receive", headers=H, json={})                       # 7,20 + 2,00
        r = self.client.post("/api/volumes/v-o3/buy", headers=H, json={"price": 6.5, "purchased_at": timeutil.today()})
        self.assertEqual(r.status_code, 200, r.text)                                                 # 6,50
        self.client.post("/api/boxes", headers=H, json={"edition_id": "e-ongoing", "title": "Coffret", "numbers": "1-2",
                                                        "price": 25, "owned": True, "paid_price": 20})  # 20,00 sans date
        self.client.post("/api/copies", headers=H, json={"volume_id": "v-n1", "paid_price": 4.8})  # 4,80 sans date
        self.client.put("/api/volumes/v-n2/personal", headers=H, json={"paid_price": 6.9})           # 6,90 sans date (D1)
        self.client.post("/api/ledger", headers=H, json={"kind": "port", "amount": 7, "booked_on": timeutil.today(),
                                                         "label": "Colis groupé"})                    # 7,00

    def assert_same_paid_everywhere(self, expected=EXPECTED):
        ledger_view = self.client.get("/api/ledger").json()
        self.assertEqual(ledger_view["totals"]["paid"], expected)
        self.assertNotIn("inconnu", {m["month"] for m in ledger_view["by_month"]})
        self.assertTrue(all(line["booked_on"] for line in ledger_view["lines"]))
        month = timeutil.today()[:7]
        overview = self.client.get(f"/api/budget/overview?month={month}").json()
        self.assertEqual(overview["paid"], expected)  # Budget du mois et Accueil
        self.assertEqual(sum(m["paid"] for m in ledger_view["by_month"]), expected)
        stats = self.client.get("/api/stats").json()
        self.assertEqual(stats["finance"]["paid"], expected)
        self.assertEqual(round(sum(y["spent"] for y in stats["by_year"]), 2), expected)
        self.assertEqual(self.client.get("/api/data").json()["stats"]["totals"]["paid_total"], expected)
        sheets = {sid: self.client.get(f"/api/series/{sid}/sheet").json()["spending"]["paid"]
                  for sid in ("s-ongoing", "s-naruto")}
        self.assertEqual(sheets, {"s-ongoing": round(7.2 + 2 + 6.5 + 20, 2), "s-naruto": round(4.8 + 6.9, 2)})
        self.assertEqual(round(sum(sheets.values()) + 7, 2), expected)  # + port groupé hors série

    def test_qa_scenario_same_paid_in_stats_budget_ledger_and_sheet(self):
        self.scenario()
        self.assert_same_paid_everywhere()

    def test_fallback_date_is_kept_until_a_real_purchase_date_is_entered(self):
        self.client.put("/api/volumes/v-n2/personal", headers=H, json={"paid_price": 6.9})
        with db.session() as connection:
            line = connection.execute("SELECT booked_on FROM ledger WHERE source='exemplaire' AND source_id='v-n2'").fetchone()
            self.assertEqual(line[0], timeutil.today())
            connection.execute("UPDATE ledger SET booked_on='2026-01-15' WHERE source='exemplaire'")  # saisi un autre jour
        self.client.put("/api/volumes/v-n2/personal", headers=H, json={"paid_price": 6.9, "location": "Étagère"})
        booked = self.client.get("/api/ledger").json()["lines"][0]["booked_on"]
        self.assertEqual(booked, "2026-01-15")  # ranger le tome ne déplace pas la dépense
        self.client.put("/api/volumes/v-n2/personal", headers=H, json={"paid_price": 6.9, "purchase_date": "2026-02-03"})
        self.assertEqual(self.client.get("/api/ledger").json()["lines"][0]["booked_on"], "2026-02-03")

    def test_v9_dates_existing_undated_lines_once_without_double_counting(self):
        self.scenario()
        with db.session() as connection:
            # État laissé par la 4.0 : lignes des sources sans date d'achat, sans date de débit.
            connection.execute("UPDATE ledger SET booked_on=NULL WHERE source IN ('copie','coffret') OR source_id='v-n2'")
            connection.execute("UPDATE volume_notes SET updated_at='2026-03-04T10:00:00+01:00' WHERE volume_id='v-n2'")
            connection.execute("UPDATE meta SET value='8' WHERE key='schema_version'")
            connection.commit()
            before = [tuple(r) for r in connection.execute("SELECT id, kind, amount, source, source_id FROM ledger ORDER BY id")]
            undated = connection.execute("SELECT COUNT(*) FROM ledger WHERE booked_on IS NULL").fetchone()[0]
            self.assertEqual(undated, 3)
            report = migrations.apply(connection, config.DB_PATH)
            self.assertEqual(report["applied"], list(range(9, migrations.LATEST + 1)))  # v9 puis les suivantes
            self.assertTrue(Path(report["backup"]).name.startswith("pre-migration-v8-"))
            after = [tuple(r) for r in connection.execute("SELECT id, kind, amount, source, source_id FROM ledger ORDER BY id")]
            self.assertEqual(after, before)  # mêmes lignes, mêmes montants
            dates = {r["source"]: r["booked_on"] for r in connection.execute(
                "SELECT source, booked_on FROM ledger WHERE source IN ('copie','coffret') OR source_id='v-n2'")}
            self.assertEqual(dates["exemplaire"], "2026-03-04")  # date de saisie de la note
            self.assertEqual(dates["copie"], timeutil.today())  # date de création de l'exemplaire
            self.assertEqual(migrations.apply(connection, config.DB_PATH)["applied"], [])  # pas de rejeu
            self.assertEqual(ledger.fill_missing_dates(connection), 0)  # idempotente
        backups = list((config.DATA_DIR / "backups").glob("pre-migration-v8-*.db"))
        self.assertEqual(len(backups), 1)
        with closing(sqlite3.connect(backups[0])) as copy:
            self.assertEqual(copy.execute("SELECT COUNT(*) FROM ledger WHERE booked_on IS NULL").fetchone()[0], 3)
        # Le mois de la note reprise n'est plus le mois courant : comparer sur l'ensemble.
        ledger_view = self.client.get("/api/ledger").json()
        self.assertEqual(ledger_view["totals"]["paid"], EXPECTED)
        self.assertEqual(self.client.get("/api/stats").json()["finance"]["paid"], EXPECTED)
        march = self.client.get("/api/budget/overview?month=2026-03").json()["paid"]
        current = self.client.get(f"/api/budget/overview?month={timeutil.today()[:7]}").json()["paid"]
        self.assertEqual(round(march + current, 2), EXPECTED)

    def test_fill_falls_back_to_line_creation_then_today(self):
        with db.session() as connection:
            now = timeutil.now_iso()
            connection.execute("""INSERT INTO ledger(kind, amount, booked_on, source, source_id, created_at, updated_at)
                                  VALUES('achat', 3, NULL, 'manuel', 'm1', '2025-12-24T09:00:00+01:00', ?),
                                        ('achat', 2, NULL, 'manuel', 'm2', 'x', ?),
                                        ('achat', 1, NULL, 'exemplaire', 'inconnu', '2025-11-02T09:00:00+01:00', ?)""",
                               (now, now, now))
            self.assertEqual(ledger.fill_missing_dates(connection), 3)
            dates = {r[0]: r[1] for r in connection.execute("SELECT source_id, booked_on FROM ledger")}
        self.assertEqual(dates, {"m1": "2025-12-24", "m2": timeutil.today(), "inconnu": "2025-11-02"})


class LegacyBaseMigrationTests(unittest.TestCase):
    """Base historique (prix saisis sans date, comme en 3.3) migrée jusqu'à la v9."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        config.DATA_DIR = Path(self.tmp.name)
        config.DB_PATH = config.DATA_DIR / "legacy.db"
        db.reset_for_tests()

    def tearDown(self):
        db.reset_for_tests()
        self.tmp.cleanup()

    def test_undated_prices_of_a_legacy_base_are_dated_and_counted_once(self):
        legacy = sqlite3.connect(config.DB_PATH)
        legacy.executescript(LEGACY_SCHEMA)
        for column in ("purchased_at TEXT", "gift INTEGER"):
            legacy.execute(f"ALTER TABLE todos ADD COLUMN {column}")
        legacy.executescript("""
            CREATE TABLE volume_notes (volume_id TEXT PRIMARY KEY, paid_price REAL, purchase_date TEXT, shop TEXT, condition TEXT,
                special TEXT, location TEXT, note TEXT, updated_at TEXT);
            INSERT INTO series VALUES('s1','Naruto','t',0,NULL,1,NULL);
            INSERT INTO editions VALUES('e1','s1',NULL,'p',NULL,2,NULL,0,0,10);
            INSERT INTO volumes(id, edition_id, number, release_date) VALUES ('v1','e1',1,'2001-01-01'),('v2','e1',2,'2001-02-01');
            INSERT INTO volume_notes(volume_id, paid_price, updated_at) VALUES('v1', 6.9, '2026-10-05T18:00:00+02:00');
            INSERT INTO volume_notes(volume_id, paid_price) VALUES('v2', 5.0);
        """)
        legacy.commit()
        legacy.close()
        with db.session() as connection:
            self.assertEqual(migrations.current_version(connection), migrations.LATEST)
            lines = {r["source_id"]: (r["amount"], r["booked_on"]) for r in connection.execute("SELECT * FROM ledger")}
        self.assertEqual(lines, {"v1": (6.9, "2026-10-05"), "v2": (5.0, timeutil.today())})


class PreMigrationBackupDirTests(unittest.TestCase):
    """D5 : sauvegarde pré-migration hors du volume de données quand BACKUP_DIR est utilisable."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        self.data.mkdir()
        self.db_path = self.data / "base.db"
        self.connection = sqlite3.connect(self.db_path)
        self.connection.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
        self.connection.commit()

    def tearDown(self):
        self.connection.close()
        self.tmp.cleanup()

    def test_backup_goes_to_backup_dir_when_writable(self):
        target_dir = Path(self.tmp.name) / "nas"
        target_dir.mkdir()
        with mock.patch.dict(os.environ, {"BACKUP_DIR": str(target_dir)}):
            target = migrations.backup_before(self.connection, self.db_path, 8)
        self.assertEqual(target.parent, target_dir)
        self.assertTrue(target.name.startswith("pre-migration-v8-"))
        self.assertFalse((self.data / "backups").exists())
        with closing(sqlite3.connect(target)) as copy:
            self.assertEqual(copy.execute("SELECT name FROM sqlite_master").fetchone()[0], "meta")

    def test_falls_back_to_data_dir_with_a_log_when_backup_dir_is_unusable(self):
        missing = Path(self.tmp.name) / "absent"
        with mock.patch.dict(os.environ, {"BACKUP_DIR": str(missing)}), \
                self.assertLogs("mangacollec_addon.migrations", logging.WARNING) as logs:
            target = migrations.backup_before(self.connection, self.db_path, 8)
        self.assertEqual(target.parent, self.data / "backups")
        self.assertIn("BACKUP_DIR", logs.output[0])
        self.assertFalse(missing.exists())

    def test_falls_back_when_writing_in_backup_dir_fails(self):
        target_dir = Path(self.tmp.name) / "nas"
        target_dir.mkdir()
        real_connect = sqlite3.connect

        def connect(path, *args, **kwargs):
            if Path(path).parent == target_dir:
                raise sqlite3.OperationalError("disque plein")
            return real_connect(path, *args, **kwargs)

        with mock.patch.dict(os.environ, {"BACKUP_DIR": str(target_dir)}), \
                mock.patch("app.migrations.sqlite3.connect", side_effect=connect), \
                self.assertLogs("mangacollec_addon.migrations", logging.WARNING):
            target = migrations.backup_before(self.connection, self.db_path, 8)
        self.assertEqual(target.parent, self.data / "backups")

    def test_without_backup_dir_keeps_data_dir(self):
        env = {k: v for k, v in os.environ.items() if k != "BACKUP_DIR"}
        with mock.patch.dict(os.environ, env, clear=True):
            target = migrations.backup_before(self.connection, self.db_path, 8)
        self.assertEqual(target.parent, self.data / "backups")


if __name__ == "__main__":
    unittest.main()
