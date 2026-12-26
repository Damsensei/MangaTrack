"""Lot L1 de la refonte 4.0 : registre des dépenses, précommande, achat direct, listes,
préférences, fiche série, stats filtrables, sessions révocables, imports bornés, sauvegardes,
exports. Hors ligne, base isolée (fixtures)."""
import csv
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from app import auth, config, db, ledger, library, migrations, purchases, timeutil
from tests.test_features import Base, H
from tests.test_standalone import LEGACY_SCHEMA


def _in_days(days):
    return (date.fromisoformat(timeutil.today()) + timedelta(days=days)).isoformat()


class LedgerMigrationTests(unittest.TestCase):
    """v6 : reprise de l'existant sans double comptage ; v7 : précommandes reprises."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        config.DATA_DIR = Path(self.tmp.name)
        config.DB_PATH = config.DATA_DIR / "legacy.db"
        db.reset_for_tests()

    def tearDown(self):
        db.reset_for_tests()
        self.tmp.cleanup()

    def test_existing_spending_is_taken_over_once(self):
        legacy = sqlite3.connect(config.DB_PATH)
        legacy.executescript(LEGACY_SCHEMA)
        for column in ("purchased_at TEXT", "gift INTEGER", "ordered_at TEXT", "received_at TEXT", "shipping REAL", "refund REAL",
                       "condition TEXT", "order_ref TEXT", "target_price REAL"):
            legacy.execute(f"ALTER TABLE todos ADD COLUMN {column}")
        legacy.executescript("""
            CREATE TABLE copies (id INTEGER PRIMARY KEY AUTOINCREMENT, volume_id TEXT NOT NULL, condition TEXT, location TEXT,
                paid_price REAL, purchase_date TEXT, shop TEXT, special TEXT, note TEXT, status TEXT NOT NULL DEFAULT 'possede',
                sold_price REAL, sold_at TEXT, created_at TEXT NOT NULL);
            CREATE TABLE volume_notes (volume_id TEXT PRIMARY KEY, paid_price REAL, purchase_date TEXT, shop TEXT, condition TEXT,
                special TEXT, location TEXT, note TEXT, updated_at TEXT);
            INSERT INTO series VALUES('s1','Naruto','t',0,NULL,1,NULL);
            INSERT INTO editions VALUES('e1','s1',NULL,'p',NULL,4,NULL,0,0,10);
            INSERT INTO volumes(id, edition_id, number, release_date) VALUES
                ('v1','e1',1,'2001-01-01'),('v2','e1',2,'2001-02-01'),('v3','e1',3,'2001-03-01'),('v4','e1',4,'2099-01-01');
            -- v1 reçu via la liste : la réception a recopié 7,20 dans volume_notes (même argent).
            INSERT INTO todos(kind, ref_id, label, status, priority, price, shipping, refund, purchased_at, received_at, created_at, updated_at)
                VALUES('volume','v1','t.1','achete',2,7.2,1.5,1.0,'2026-03-10','2026-03-12','x','x');
            INSERT INTO volume_notes(volume_id, paid_price, purchase_date) VALUES('v1', 7.2, '2026-03-10');
            -- v2 acheté hors liste : seul le prix de l'exemplaire existe.
            INSERT INTO volume_notes(volume_id, paid_price, purchase_date) VALUES('v2', 6.5, '2026-04-02');
            -- doublon acheté puis revendu.
            INSERT INTO copies(volume_id, paid_price, purchase_date, status, sold_price, sold_at, created_at)
                VALUES('v3', 3.0, '2026-05-01', 'vendu', 4.0, '2026-06-01', 'x');
            -- commande d'un tome à paraître : reprise en précommande.
            INSERT INTO todos(kind, ref_id, label, status, priority, price, ordered_at, created_at, updated_at)
                VALUES('volume','v4','t.4','commande',2,7.2,'2026-01-05','x','x');
        """)
        legacy.commit()
        legacy.close()
        with db.session() as connection:
            self.assertEqual(migrations.current_version(connection), migrations.LATEST)
            lines = {(r["source"], r["volume_id"], r["kind"]): r["amount"] for r in connection.execute("SELECT * FROM ledger")}
            totals = ledger.summarize(ledger.rows(connection))
            status = connection.execute("SELECT status, expected_at FROM todos WHERE ref_id='v4'").fetchone()
            notes_kept = connection.execute("SELECT paid_price FROM volume_notes WHERE volume_id='v1'").fetchone()[0]
        self.assertNotIn(("exemplaire", "v1", "achat"), lines)  # pas de double comptage de v1
        self.assertEqual(lines[("todo", "v1", "achat")], 7.2)
        self.assertEqual(lines[("todo", "v1", "remboursement")], -1.0)
        self.assertEqual(lines[("exemplaire", "v2", "achat")], 6.5)
        self.assertEqual((totals["paid"], totals["resale"]), (round(7.2 + 1.5 - 1.0 + 6.5 + 3.0, 2), 4.0))
        self.assertEqual(notes_kept, 7.2)  # donnée d'origine jamais modifiée
        self.assertEqual(tuple(status), ("precommande", "2099-01-01"))
        self.assertEqual(len(list((config.DATA_DIR / "backups").glob("pre-migration-v0-*.db"))), 1)


class LedgerTests(Base):
    def overview(self, month=None):
        return self.client.get("/api/budget/overview" + (f"?month={month}" if month else "")).json()

    def add_todo(self, ref, price=7.0):
        self.client.post("/api/todos", headers=H, json={"kind": "volume", "ref_id": ref, "label": ref, "price": price})
        return next(t for t in self.client.get("/api/todos").json() if t["ref_id"] == ref)["id"]

    def test_every_paid_source_counts_once_in_budget_stats_and_data(self):
        self.client.put("/api/volumes/v-n1/personal", headers=H, json={"paid_price": 5.5, "purchase_date": timeutil.today()})
        self.client.post("/api/copies", headers=H, json={"volume_id": "v-n1", "paid_price": 3, "purchase_date": timeutil.today()})
        box = self.client.post("/api/boxes", headers=H, json={"edition_id": "e-ongoing", "title": "Coffret", "numbers": "1-2",
                                                              "price": 25, "owned": True, "paid_price": 20}).json()
        tid = self.add_todo("v-o2", 7.2)
        self.client.post(f"/api/todos/{tid}/receive", headers=H, json={})
        self.client.post("/api/ledger", headers=H, json={"kind": "port", "amount": 4, "booked_on": timeutil.today(), "label": "Colis"})
        expected = round(5.5 + 3 + 20 + 7.2 + 4, 2)
        self.assertEqual(self.overview()["paid"], expected)
        self.assertEqual(self.client.get("/api/ledger").json()["totals"]["paid"], expected)
        self.assertEqual(self.client.get("/api/data").json()["stats"]["totals"]["paid_total"], expected)
        stats = self.client.get("/api/stats").json()
        self.assertEqual(stats["finance"]["paid"], expected)
        year = next(y for y in stats["by_year"] if y["year"] == timeutil.today()[:4])
        self.assertEqual(year["spent"], expected)  # plus de règle « prix saisis si liste vide »
        sheet = self.client.get("/api/series/s-ongoing/sheet").json()
        self.assertEqual(sheet["spending"]["paid"], round(20 + 7.2, 2))
        self.assertIn(box["id"], {b["id"] for b in self.client.get("/api/boxes").json() if b["owned"]})

    def test_reception_does_not_double_count_and_note_edit_updates_list_purchase(self):
        tid = self.add_todo("v-o2", 7.2)
        self.client.post(f"/api/todos/{tid}/receive", headers=H, json={})
        self.client.put("/api/volumes/v-o2/personal", headers=H, json={"paid_price": 6.0, "location": "Étagère"})
        personal = self.client.get("/api/volumes/v-o2/personal").json()
        self.assertEqual((personal["notes"]["paid_price"], personal["paid_source"]), (6.0, "liste"))
        self.assertEqual(self.overview()["paid"], 6.0)
        self.client.patch(f"/api/todos/{tid}", headers=H, json={"price": 6.5})
        self.assertEqual(self.overview()["paid"], 6.5)
        self.client.delete(f"/api/todos/{tid}", headers=H)  # nettoyer la liste ne fait pas disparaître la dépense
        self.assertEqual(self.overview()["paid"], 6.5)

    def test_resale_and_refund_are_separate_and_dated(self):
        tid = self.add_todo("v-o2", 10)
        self.client.post(f"/api/todos/{tid}/receive", headers=H, json={})
        self.client.post(f"/api/todos/{tid}/refund", headers=H, json={"amount": 2})
        copy = self.client.post("/api/copies", headers=H, json={"volume_id": "v-o2", "paid_price": 4}).json()
        self.client.patch(f"/api/copies/{copy['copy_id']}", headers=H, json={"status": "vendu", "sold_price": 5})
        overview = self.overview()
        self.assertEqual((overview["refunds"], overview["resale"]), (2, 5))
        self.assertEqual(overview["paid"], 12)  # 10 − 2 + 4 : sans date d'achat, l'exemplaire est daté de sa saisie (v9)
        totals = self.client.get("/api/ledger").json()["totals"]
        self.assertEqual((totals["paid"], totals["resale"], totals["net"]), (12, 5, 7))

    def test_manual_line_only_deletable_when_manual(self):
        line = self.client.post("/api/ledger", headers=H, json={"kind": "remboursement", "amount": 3, "booked_on": "2026-02-01",
                                                                "label": "Avoir"}).json()
        lines = self.client.get("/api/ledger?from=2026-02&to=2026-02").json()["lines"]
        self.assertEqual([(x["kind"], x["amount"]) for x in lines], [("remboursement", -3)])
        self.assertEqual(self.client.get("/api/ledger?from=hier").status_code, 422)
        tid = self.add_todo("v-o2")
        self.client.post(f"/api/todos/{tid}/receive", headers=H, json={})
        other = next(x for x in self.client.get("/api/ledger").json()["lines"] if x["source"] == "todo")
        self.assertEqual(self.client.delete(f"/api/ledger/{other['id']}", headers=H).status_code, 422)
        self.assertEqual(self.client.delete(f"/api/ledger/{line['id']}", headers=H).status_code, 200)


class PreorderTests(Base):
    def local_future_volume(self, days=75):
        created = self.client.post("/api/local/series/create", headers=H, json={"title": "Future", "released": 2, "owned": "1-2"}).json()
        volume = self.client.post(f"/api/local/editions/{created['edition_id']}/volumes", headers=H,
                                  json={"number": 3, "release_date": _in_days(days)}).json()
        return volume["volume_id"] if "volume_id" in volume else volume["id"]

    def test_preorder_engaged_in_release_month_then_debited_at_reception(self):
        volume_id = self.local_future_volume()
        self.client.post("/api/todos", headers=H, json={"kind": "volume", "ref_id": volume_id, "label": "Future t.3", "price": 8})
        tid = self.client.get("/api/todos").json()[0]["id"]
        ordered = self.client.post(f"/api/todos/{tid}/order", headers=H, json={"ordered_at": "2026-01-10"}).json()
        self.assertEqual(ordered["status"], "precommande")
        volume = {v["id"]: v for v in self.client.get("/api/data").json()["volumes"]}[volume_id]
        self.assertEqual(volume["order_status"], "precommande")
        now = self.client.get("/api/budget/overview").json()
        release_month = _in_days(75)[:7]
        self.assertEqual(now["committed"], 0)  # pas engagée dès aujourd'hui pour un mois futur
        self.assertEqual(now["preorders"]["count"], 1)
        forecast = {f["month"]: f for f in now["forecast"]}
        self.assertEqual((forecast[release_month]["committed"], forecast[release_month]["count"]), (8, 0))  # jamais estimée en plus
        self.client.post(f"/api/todos/{tid}/receive", headers=H, json={})
        after = self.client.get("/api/budget/overview").json()
        self.assertEqual(after["paid"], 8)  # débitée au mois de réception
        self.assertEqual(self.client.get("/api/budget/overview?month=2026-01").json()["paid"], 0)  # janvier jamais réécrit
        self.assertEqual(sum(f["committed"] for f in after["forecast"]), 0)

    def test_order_of_released_volume_stays_a_plain_order(self):
        self.client.post("/api/todos", headers=H, json={"kind": "volume", "ref_id": "v-o2", "label": "t.2", "price": 7})
        tid = self.client.get("/api/todos").json()[0]["id"]
        self.assertEqual(self.client.post(f"/api/todos/{tid}/order", headers=H, json={}).json()["status"], "commande")
        self.assertEqual(self.client.get("/api/budget/overview").json()["committed"], 7)
        self.assertEqual(self.client.post(f"/api/todos/{tid}/cancel", headers=H).json()["status"], "a_acheter")

    def test_status_is_no_longer_writable_outside_the_state_machine(self):
        self.client.post("/api/todos", headers=H, json={"label": "libre"})
        tid = self.client.get("/api/todos").json()[0]["id"]
        refused = self.client.patch(f"/api/todos/{tid}", headers=H, json={"status": "achete"})
        self.assertEqual(refused.status_code, 422)
        self.assertIn("/receive", refused.json()["detail"])
        self.assertEqual(self.client.post("/api/todos", headers=H, json={"label": "x", "status": "achete"}).status_code, 422)


class DirectBuyTests(Base):
    def test_buy_volume_owned_ledger_and_guards(self):
        r = self.client.post("/api/volumes/v-o2/buy", headers=H, json={"price": 6.9, "shop": "Convention"})
        self.assertEqual((r.status_code, r.json()["mode"]), (200, "achat"))
        volume = {v["id"]: v for v in self.client.get("/api/data").json()["volumes"]}["v-o2"]
        self.assertEqual((volume["state"], volume["paid"]), ("possede", 6.9))
        self.assertEqual(self.client.post("/api/volumes/v-o2/buy", headers=H, json={}).status_code, 422)
        extra = self.client.post("/api/volumes/v-o2/buy", headers=H, json={"price": 2, "extra_copy": True}).json()
        self.assertEqual(extra["mode"], "exemplaire_supplementaire")
        self.assertEqual(self.client.get("/api/budget/overview").json()["paid"], 8.9)
        self.assertEqual(self.client.post("/api/volumes/inconnu/buy", headers=H, json={}).status_code, 422)

    def test_buy_closes_the_open_list_item_without_duplicate(self):
        self.client.post("/api/todos", headers=H, json={"kind": "volume", "ref_id": "v-o2", "label": "t.2", "price": 7})
        result = self.client.post("/api/volumes/v-o2/buy", headers=H, json={"price": 6, "purchased_at": "2026-02-03"}).json()
        self.assertEqual(result["mode"], "liste")
        todo = self.client.get("/api/todos").json()[0]
        self.assertEqual((todo["status"], todo["price"], todo["purchased_at"]), ("achete", 6, "2026-02-03"))
        self.assertEqual(self.client.get("/api/budget/overview?month=2026-02").json()["paid"], 6)
        self.assertEqual(len(self.client.get("/api/ledger").json()["lines"]), 1)


class ListsAndPreferencesTests(Base):
    def test_lists_crud_and_items(self):
        favs = self.client.post("/api/lists", headers=H, json={"kind": "favoris", "name": "Mes favoris"}).json()
        saved = self.client.post("/api/lists", headers=H, json={"kind": "filtre", "name": "À lire", "payload": {"q": "lu:non"}}).json()
        self.assertEqual(saved["payload"], {"q": "lu:non"})
        added = self.client.post(f"/api/lists/{favs['id']}/items", headers=H,
                                 json={"items": [{"ref_kind": "series", "ref_id": "s-naruto"}, {"ref_kind": "volume", "ref_id": "v-n1"}]})
        self.assertEqual(added.json(), {"added": 2, "count": 2})
        self.assertEqual(self.client.post(f"/api/lists/{saved['id']}/items", headers=H,
                                          json={"items": [{"ref_kind": "series", "ref_id": "x"}]}).status_code, 422)
        self.assertEqual([x["name"] for x in self.client.get("/api/lists?kind=filtre").json()], ["À lire"])
        renamed = self.client.put(f"/api/lists/{favs['id']}", headers=H, json={"name": "Coups de cœur"}).json()
        self.assertEqual((renamed["name"], renamed["count"]), ("Coups de cœur", 2))
        self.assertEqual(self.client.get("/api/series/s-naruto/sheet").json()["lists"][0]["name"], "Coups de cœur")
        self.client.delete(f"/api/lists/{favs['id']}/items?ref_kind=volume&ref_id=v-n1", headers=H)
        self.assertEqual(self.client.get(f"/api/lists/{favs['id']}").json()["items"][0]["ref_id"], "s-naruto")
        self.client.delete(f"/api/lists/{favs['id']}", headers=H)
        self.assertEqual(self.client.get(f"/api/lists/{favs['id']}").status_code, 404)
        self.assertEqual(self.client.post("/api/lists", headers=H, json={"kind": "autre", "name": "x"}).status_code, 422)
        big = {"q": "x" * 20000}
        self.assertEqual(self.client.post("/api/lists", headers=H, json={"kind": "filtre", "name": "x", "payload": big}).status_code, 422)

    def test_preferences_round_trip_and_bounds(self):
        self.assertEqual(self.client.get("/api/preferences").json(), {})
        prefs = {"widgets": [{"id": "budget", "hidden": False}], "library": {"view": "grille", "density": "compacte"}}
        self.assertEqual(self.client.put("/api/preferences", headers=H, json=prefs).json(), prefs)
        self.assertEqual(self.client.get("/api/preferences").json(), prefs)
        self.assertEqual(self.client.put("/api/preferences", headers=H, json={"x": "y" * 30000}).status_code, 422)
        deep = {"a": {"b": {"c": {"d": {"e": {"f": {"g": {"h": 1}}}}}}}}
        self.assertEqual(self.client.put("/api/preferences", headers=H, json=deep).status_code, 422)
        self.assertEqual(self.client.put("/api/preferences", headers=H, json=[1, 2]).status_code, 422)

    def test_series_priority_and_favorite_partial_update(self):
        self.client.put("/api/series/s-naruto/personal", headers=H, json={"rating": 9, "note": "culte"})
        r = self.client.put("/api/series/s-naruto/personal", headers=H, json={"priority": 1, "favorite": True}).json()
        self.assertEqual(r["personal"], {"rating": 9, "note": "culte", "priority": 1, "favorite": True})
        self.assertEqual(self.client.put("/api/series/s-naruto/personal", headers=H, json={"priority": 4}).status_code, 422)
        self.assertEqual(self.client.get("/api/series/s-naruto/sheet").json()["personal"]["favorite"], True)


class SheetAndDataTests(Base):
    def test_series_sheet_aggregates_everything(self):
        self.client.post("/api/todos", headers=H, json={"kind": "volume", "ref_id": "v-o3", "label": "t.3", "price": 7})
        tid = self.client.get("/api/todos").json()[0]["id"]
        self.client.post(f"/api/todos/{tid}/order", headers=H, json={})
        sheet = self.client.get("/api/series/s-ongoing/sheet").json()
        self.assertEqual(sheet["series"]["title"], "Saint Seiya - Les Chevaliers")
        edition = sheet["editions"][0]
        self.assertTrue(edition["in_collection"])
        self.assertEqual([v["number"] for v in edition["volumes"]], [1, 2, 3])
        self.assertEqual({v["number"]: v["order_status"] for v in edition["volumes"]}[3], "precommande")
        self.assertEqual(sheet["purchases"]["orders"][0]["status"], "precommande")
        self.assertEqual((sheet["progress"]["owned"], sheet["progress"]["released"]), (1, 2))
        self.assertGreater(sheet["completion_cost"], 0)
        self.assertIsInstance(sheet["related"], list)
        self.assertIsInstance(sheet["universe"], list)
        self.assertEqual(sheet["upcoming"][0]["number"], 3)
        for key in ("alt_titles", "synopsis", "authors", "genres"):
            self.assertIn(key, sheet["series"])
        self.assertEqual(self.client.get("/api/series/inconnue/sheet").status_code, 404)

    def test_data_without_related_and_with_etag(self):
        first = self.client.get("/api/data")
        self.assertNotIn("related", first.json()["editions"][0])
        self.assertNotIn("universe", first.json()["editions"][0])
        tag = first.headers["etag"]
        self.assertIn("no-cache", first.headers["cache-control"])
        again = self.client.get("/api/data", headers={"If-None-Match": tag})
        self.assertEqual((again.status_code, again.content), (304, b""))
        self.client.put("/api/volumes/v-o2/owned", headers=H, json={"owned": True})
        changed = self.client.get("/api/data", headers={"If-None-Match": tag})
        self.assertEqual(changed.status_code, 200)
        self.assertNotEqual(changed.headers["etag"], tag)
        self.assertEqual(self.client.get("/api/todos").headers["cache-control"], "no-store")


class StatsFilterTests(Base):
    def test_sections_and_filters(self):
        self.client.put("/api/volumes/v-n1/personal", headers=H, json={"paid_price": 5, "purchase_date": "2025-03-01"})
        self.client.put("/api/volumes/v-o1/personal", headers=H, json={"paid_price": 8, "purchase_date": "2026-03-01"})
        full = self.client.get("/api/stats").json()
        for section in ("overview", "collection", "finance", "reading", "by_author", "by_publisher", "by_kind", "by_edition",
                        "timeline", "progression", "by_series", "by_type", "by_year"):
            self.assertIn(section, full)
        self.assertEqual(full["finance"]["paid"], 13)
        period = self.client.get("/api/stats?from=2026-01&to=2026-12").json()
        self.assertEqual(period["finance"]["paid"], 8)
        naruto = self.client.get("/api/stats?series=s-naruto").json()
        self.assertEqual((naruto["overview"]["owned"], naruto["finance"]["paid"]), (3, 5))
        self.assertEqual(self.client.get("/api/stats?publisher=Inconnu").json()["overview"]["owned"], 0)
        self.assertEqual(self.client.get("/api/stats?from=2026-05&to=2026-01").status_code, 422)
        self.assertEqual(self.client.get("/api/stats?from=hier").status_code, 422)


class SessionTests(Base):
    def test_cookie_replayed_after_logout_is_refused(self):
        stolen = self.client.cookies.get(auth.COOKIE)
        self.assertEqual(self.client.get("/api/data").status_code, 200)
        self.client.post("/api/logout", headers=H)
        self.client.cookies.set(auth.COOKIE, stolen)
        self.assertEqual(self.client.get("/api/data").status_code, 401)

    def test_password_change_revokes_other_sessions_and_keeps_this_one(self):
        config.ADMIN_HASH = ""
        auth.create_account("dams", "un-long-mot-de-passe")
        self.client.post("/api/login", json={"username": "dams", "password": "un-long-mot-de-passe"}, headers=H)
        other = self.client.cookies.get(auth.COOKIE)
        r = self.client.post("/api/account/password", headers=H, json={"current": "un-long-mot-de-passe", "new": "nouveau-mot-de-passe"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get("/api/data").status_code, 200)  # nouveau cookie émis
        self.client.cookies.set(auth.COOKIE, other)
        self.assertEqual(self.client.get("/api/data").status_code, 401)


class ImportBoundsTests(Base):
    def workbook(self, rows):
        from openpyxl import Workbook
        book = Workbook()
        for row in rows:
            book.active.append(row)
        buffer = io.BytesIO()
        book.save(buffer)
        return buffer.getvalue()

    def test_xlsx_row_and_size_limits(self):
        content = self.workbook([["Série", "Tome"]] + [["Borne", i] for i in range(1, 21)])
        with mock.patch.object(library, "MAX_IMPORT_ROWS", 10):
            r = self.client.post("/api/import/xlsx?preview=true", headers=H, content=content)
        self.assertEqual(r.status_code, 422)
        self.assertIn("10 lignes", r.json()["detail"])
        with mock.patch.object(library, "XLSX_MAX_UNCOMPRESSED", 100):
            r = self.client.post("/api/import/xlsx?preview=true", headers=H, content=content)
        self.assertIn("décompressé", r.json()["detail"])
        self.assertEqual(self.client.post("/api/import/xlsx", headers=H, content=b"pas un zip").status_code, 422)
        ok = self.client.post("/api/import/xlsx?preview=true", headers=H, content=content).json()
        self.assertEqual(ok["to_create"][0]["volumes"], 20)

    def test_bulk_todos_up_to_5000_with_readable_errors(self):
        items = [{"kind": "libre", "label": f"article {i}"} for i in range(600)]
        self.assertEqual(self.client.post("/api/todos/bulk", headers=H, json={"items": items}).json()["added"], 600)
        too_many = self.client.post("/api/todos/bulk", headers=H, json={"items": [{"label": "x"}] * 5001})
        self.assertEqual(too_many.status_code, 422)
        self.assertIn("5001 éléments, 5000 au maximum", too_many.json()["detail"])
        self.assertEqual(too_many.json()["errors"][0]["type"], "too_long")


class BackupTests(Base):
    def test_restore_snapshots_first_and_rebuilds_ledger_of_old_backups(self):
        self.client.put("/api/volumes/v-n1/personal", headers=H, json={"paid_price": 5.5, "purchase_date": "2026-01-02"})
        saved = self.client.get("/api/backup/personal.json").json()
        self.assertEqual(saved["format"], "mangatrack/personal-v3")
        self.assertEqual(len(saved["tables"]["ledger"]), 1)
        old = json.loads(json.dumps(saved))
        old["format"] = "mangacollec-addon/personal-v2"  # ancien nom du projet
        for table in ("ledger", "lists", "list_items"):
            old["tables"].pop(table)
        with db.session() as connection:
            connection.execute("DELETE FROM ledger")
        restored = self.client.post("/api/backup/restore", headers=H, content=json.dumps(old)).json()["restored"]
        self.assertEqual(restored["ledger"], "reconstruit")
        self.assertTrue((config.DATA_DIR / "backups" / restored["_snapshot"]).is_file())
        self.assertEqual(self.client.get("/api/ledger").json()["totals"]["paid"], 5.5)

    def test_sqlite_export_excludes_secrets_by_default(self):
        with db.session() as connection:
            db.set_meta(connection, "discord_webhook", "https://discord.com/api/webhooks/secret")
            db.set_meta(connection, "session_secret", "cle-de-session")
        auth.create_account("dams", "un-long-mot-de-passe")
        default = self.client.get("/api/backup/full.sqlite")
        self.assertEqual(default.headers["x-backup-secrets"], "exclus")
        self.assertNotIn(b"cle-de-session", default.content)
        self.assertNotIn(b"webhooks/secret", default.content)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "copy.db"
            path.write_bytes(default.content)
            with closing(sqlite3.connect(path)) as copy:
                self.assertEqual(copy.execute("SELECT COUNT(*) FROM account").fetchone()[0], 0)
                self.assertGreater(copy.execute("SELECT COUNT(*) FROM volumes").fetchone()[0], 0)
        full = self.client.get("/api/backup/full.sqlite?secrets=1")
        self.assertIn(b"cle-de-session", full.content)


class ExportImportTests(Base):
    def test_csv_export_is_complete_and_never_sentinel(self):
        created = self.client.post("/api/local/series/create", headers=H, json={"title": "Sans date", "released": 2, "owned": "1"}).json()
        self.client.post("/api/volumes/v-n1/read", headers=H, json={"read": True, "read_at": "2026-02-02"})
        self.client.put("/api/volumes/v-n1/personal", headers=H, json={"paid_price": 6.5, "condition": "bon"})
        text = self.client.get("/api/export/collection.csv").text
        self.assertNotIn("0001-01-01", text)
        rows = list(csv.DictReader(io.StringIO(text.lstrip("﻿")), delimiter=";"))
        for column in ("Édition", "Lu", "Date de lecture", "Prix payé", "État", "Note", "Prêté à", "Commande"):
            self.assertIn(column, rows[0])
        n1 = next(r for r in rows if r["Série"] == "Naruto" and r["Tome"] == "1" and r["Édition"] == "")
        self.assertEqual((n1["Lu"], n1["Date de lecture"], n1["Prix payé"], n1["État"]), ("oui", "2026-02-02", "6.5", "bon"))
        self.assertTrue(created["series_id"])

    def test_import_respects_edition_column(self):
        self.client.post("/api/local/series/create", headers=H, json={"title": "Lame Sakura", "released": 3, "owned": "1"})
        csv_text = "Série;Édition;Tome;Possédé\nLame Sakura;Collector;2;oui\nLame Sakura;;3;oui\n"
        preview = self.client.post("/api/import/csv?preview=true", headers=H, content=csv_text.encode()).json()
        self.assertEqual((preview["added"], preview["to_create"][0]["edition"]), (1, "Collector"))
        self.client.post("/api/import/csv", headers=H, content=csv_text.encode())
        editions = {e["edition"]: e for e in self.client.get("/api/data").json()["editions"] if e["series"] == "Lame Sakura"}
        self.assertEqual(set(editions), {"Édition simple", "Collector"})
        self.assertEqual(editions["Édition simple"]["owned"], 2)  # t.1 + t.3 ; jamais le t.2 du Collector
        self.assertEqual(editions["Collector"]["owned"], 1)
        self.assertEqual(editions["Collector"]["series_id"], editions["Édition simple"]["series_id"])


class PerformanceTests(Base):
    def test_unit_price_is_memoized_per_edition(self):
        from app import catalog
        with db.session() as connection:
            cat = catalog.Catalog(connection)
        with mock.patch.object(catalog, "normalize", wraps=catalog.normalize) as spy:
            cat.unit_price(cat.editions["e-naruto"])
            first = spy.call_count
            for _ in range(49):
                cat.unit_price(cat.editions["e-naruto"])
        self.assertEqual(spy.call_count, first)  # calculé une fois, puis mémorisé

    def test_plan_builds_a_single_catalog(self):
        from app import catalog
        with mock.patch.object(catalog, "Catalog", wraps=catalog.Catalog) as spy:
            purchases.plan(budget=50)
        self.assertEqual(spy.call_count, 1)


if __name__ == "__main__":
    unittest.main()
