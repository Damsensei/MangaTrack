"""v3 « application autonome » : critères de livraison vérifiables (docs/TEST-PLAN.md)."""
import json
import os
import socket
import sqlite3
import tempfile
import unittest
from contextlib import closing
import urllib.request
from pathlib import Path
from unittest import mock

os.environ.setdefault("SCHEDULER_ENABLED", "false")

from fastapi.testclient import TestClient  # noqa: E402

from app import auth, backup, config, connectors, db, main, migrations, sync, timeutil  # noqa: E402
from tests import fixtures as fx  # noqa: E402
from tests.test_features import Base, H  # noqa: E402

# Schéma v2.2 (avant migrations versionnées) : todos sans purchased_at ni gift.
LEGACY_SCHEMA = db.SCHEMA.replace("""CREATE UNIQUE INDEX IF NOT EXISTS todos_ref""", "--").split("-- Enrichissement")[0]


def _no_network(*_args, **_kwargs):
    raise AssertionError("Appel réseau externe interdit dans ce parcours")


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        config.DATA_DIR = Path(self.tmp.name)
        config.DB_PATH = config.DATA_DIR / "legacy.db"
        db.reset_for_tests()

    def tearDown(self):
        db.reset_for_tests()
        self.tmp.cleanup()

    def test_database_under_former_project_name_is_adopted(self):
        """Base mangacollec-addon.db (avant le renommage en MangaTrack) reprise telle quelle."""
        config.DB_PATH = config.DATA_DIR / "mangatrack.db"
        legacy = config.DATA_DIR / config.LEGACY_DB_NAME
        with closing(sqlite3.connect(legacy)) as connection, connection:
            connection.execute("CREATE TABLE marker (value TEXT)")
            connection.execute("INSERT INTO marker VALUES ('conservé')")
        with db.session() as connection:
            self.assertEqual(connection.execute("SELECT value FROM marker").fetchone()[0], "conservé")
        self.assertFalse(legacy.exists())
        self.assertTrue(config.DB_PATH.exists())

    def test_former_database_is_ignored_when_new_one_exists(self):
        config.DB_PATH = config.DATA_DIR / "mangatrack.db"
        config.DB_PATH.write_bytes(b"")
        legacy = config.DATA_DIR / config.LEGACY_DB_NAME
        legacy.write_bytes(b"ancien")
        self.assertFalse(db.adopt_legacy_db(config.DB_PATH))
        self.assertEqual(legacy.read_bytes(), b"ancien")

    def test_legacy_database_migrates_without_loss_and_with_backup(self):
        legacy = sqlite3.connect(config.DB_PATH)
        legacy.executescript(LEGACY_SCHEMA)
        legacy.executescript("""
            INSERT INTO series VALUES('s1','Naruto','t',0,NULL,1,NULL);
            INSERT INTO editions VALUES('e1','s1',NULL,'p',NULL,2,2,0,0,10);
            INSERT INTO volumes(id, edition_id, number, release_date) VALUES('v1','e1',1,'2001-01-01'),('v2','e1',2,'2001-02-01');
            INSERT INTO follows VALUES('e1',1);
            INSERT INTO possessions VALUES('v1','2020-01-01');
            INSERT INTO box_possessions VALUES('box-1','2020-01-01');
            INSERT INTO todos(kind, ref_id, label, status, priority, created_at, updated_at) VALUES('volume','v2','Naruto t.2','a_acheter',2,'x','x');
            INSERT INTO meta VALUES('last_collection_sync','2026-01-01');
        """)
        legacy.commit()
        before = migrations.inventory(legacy)
        legacy.close()
        with db.session() as connection:
            self.assertEqual(migrations.current_version(connection), migrations.LATEST)
            after = migrations.inventory(connection)
            columns = {r[1] for r in connection.execute("PRAGMA table_info(todos)")}
            # Installation existante : comportement conservé (MangaCollec actif).
            self.assertTrue(connectors.is_enabled("mangacollec", connection))
        for table, count in before.items():
            if table != "meta":
                self.assertEqual(after[table], count, table)
        self.assertTrue({"purchased_at", "gift", "received_at", "refund", "target_price"} <= columns)
        backups = list((config.DATA_DIR / "backups").glob("pre-migration-v0-*.db"))
        self.assertEqual(len(backups), 1)
        db.reset_for_tests()
        with db.session() as connection:
            self.assertEqual(migrations.current_version(connection), migrations.LATEST)
            self.assertEqual(migrations.inventory(connection), after)
        self.assertEqual(list((config.DATA_DIR / "backups").glob("pre-migration-v0-*.db")), backups)
        with closing(sqlite3.connect(backups[0])) as copy:  # rollback possible : la copie est l'état d'origine
            self.assertEqual(copy.execute("SELECT COUNT(*) FROM possessions").fetchone()[0], 1)

    def test_failed_migration_rolls_back(self):
        with db.session():
            pass
        db.reset_for_tests()
        with closing(sqlite3.connect(config.DB_PATH)) as connection:
            connection.execute("UPDATE meta SET value='2' WHERE key='schema_version'")
            connection.execute("DROP TABLE connectors")
            connection.commit()

        def broken(connection):
            connection.execute("CREATE TABLE connectors (id TEXT PRIMARY KEY, enabled INTEGER)")
            raise RuntimeError("panne simulée")

        with mock.patch.object(migrations, "MIGRATIONS", [(1, migrations._v1), (2, migrations._v2), (3, broken)]):
            with self.assertRaises(RuntimeError):
                with db.session():
                    pass
        db.reset_for_tests()
        with closing(sqlite3.connect(config.DB_PATH)) as connection:
            self.assertEqual(connection.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0], "2")
            self.assertIsNone(connection.execute("SELECT 1 FROM sqlite_master WHERE name='connectors'").fetchone())

    def test_fresh_install_has_every_connector_disabled_and_no_network(self):
        """Seules les sources de base (BnF, prix éditeur) sont actives ; aucune n'est appelée par ces routes."""
        config.MANGACOLLEC_USER = ""
        config.ADMIN_HASH = auth.hash_password("motdepasse")
        config.SESSION_SECRET, config.COOKIE_SECURE = "z" * 40, False
        auth._failures.clear()
        with mock.patch.object(urllib.request, "urlopen", _no_network), \
                mock.patch.object(socket, "create_connection", _no_network), \
                mock.patch("app.runtime.discord_webhook", return_value=""), mock.patch("app.runtime.brave_key", return_value=""), \
                mock.patch.object(config, "SMTP_HOST", ""):
            with TestClient(main.app) as client:
                client.post("/api/login", json={"username": "admin", "password": "motdepasse"}, headers=H)
                listed = client.get("/api/connectors").json()
                self.assertTrue(listed and not any(c["enabled"] for c in listed if not c["always_on"]), listed)
                self.assertEqual({c["id"] for c in listed if c["enabled"]}, {"bnf"})
                created = client.post("/api/local/series/create", headers=H, json={
                    "title": "Série maison", "publisher": "Indé", "released": 4, "owned": "1-2", "status": "en_cours"}).json()
                self.assertEqual(client.get("/api/data").status_code, 200)
                self.assertEqual(client.get("/api/budget/overview").status_code, 200)
                self.assertEqual(client.post("/api/plan", headers=H, json={}).status_code, 200)
                self.assertEqual(client.get("/api/isbn/9782723492607/identify").status_code, 200)
                self.assertEqual(client.post("/api/prices/check", headers=H, json={"volume_ids": ["x"]}).status_code, 409)
                self.assertTrue(created["series_id"].startswith("local-"))
                sync.run("complet")  # sans source active : relit seulement le local, sans réseau
                with db.session() as connection:
                    self.assertEqual(connection.execute("SELECT status FROM sync_log ORDER BY id DESC").fetchone()[0], "ok")


class StandaloneTests(Base):
    def data(self):
        return self.client.get("/api/data").json()

    def volume(self, volume_id):
        return {v["id"]: v for v in self.data()["volumes"]}[volume_id]

    def test_manual_correction_survives_sync_and_can_be_reverted(self):
        r = self.client.put("/api/catalog/volume/v-o3", headers=H, json={"field": "release_date", "value": "2031-05-04"})
        self.assertEqual(r.json()["mode"], "correction")
        sync.run("force", client=fx.FakeClient())
        self.assertEqual(self.volume("v-o3")["release_date"], "2031-05-04")
        self.client.put("/api/catalog/edition/e-ongoing", headers=H, json={"field": "title", "value": "Édition corrigée"})
        self.assertIn("Édition corrigée", {e["edition"] for e in self.data()["editions"]})
        self.assertEqual(self.client.put("/api/catalog/volume/v-o3", headers=H, json={"field": "edition_id", "value": "x"}).status_code, 422)
        self.client.delete("/api/catalog/volume/v-o3/corrections", headers=H)
        self.assertEqual(self.volume("v-o3")["release_date"], fx.day(7))

    def test_local_series_edit_is_direct(self):
        created = self.client.post("/api/local/series/create", headers=H, json={"title": "Indé", "released": 2, "owned": "1"}).json()
        r = self.client.put(f"/api/catalog/series/{created['series_id']}", headers=H, json={"field": "title", "value": "Indé (corrigé)"})
        self.assertEqual(r.json()["mode"], "direct")
        self.assertIn("Indé (corrigé)", {e["series"] for e in self.data()["editions"]})

    def test_personal_backup_restores_local_series_into_empty_install(self):
        created = self.client.post("/api/local/series/create", headers=H, json={"title": "Mon indé", "released": 3, "owned": "1-3"}).json()
        self.client.post("/api/copies", headers=H, json={"volume_id": "v-n1", "condition": "bon", "status": "a_vendre"})
        self.client.put("/api/catalog/volume/v-n2", headers=H, json={"field": "isbn", "value": "9781234567897"})
        saved = self.client.get("/api/backup/personal.json").json()
        self.assertEqual(saved["format"], backup.FORMAT)
        # Installation vide (autre dossier de données), puis restauration.
        self.client.__exit__(None, None, None)
        db.reset_for_tests()
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        config.DATA_DIR, config.DB_PATH = Path(other.name), Path(other.name) / "fresh.db"
        self.client = TestClient(main.app)
        self.client.__enter__()
        self.client.post("/api/login", json={"username": "admin", "password": "motdepasse"}, headers=H)
        restored = self.client.post("/api/backup/restore", headers=H, content=json.dumps(saved)).json()["restored"]
        self.assertEqual(restored["local_volumes"], 3)
        editions = {e["series_id"]: e for e in self.data()["editions"]}
        self.assertEqual(editions[created["series_id"]]["owned"], 3)
        with db.session() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM copies").fetchone()[0], 1)
            self.assertEqual(connection.execute("SELECT value FROM overrides WHERE entity_id='v-n2'").fetchone()[0], "9781234567897")
        # Rejeu de la même restauration : aucun doublon.
        self.client.post("/api/backup/restore", headers=H, content=json.dumps(saved))
        with db.session() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM volumes WHERE id LIKE 'local-%'").fetchone()[0], 3)

    def test_old_v1_backup_still_restores(self):
        saved = self.client.get("/api/backup/personal.json").json()
        saved["format"] = "mangacollec-addon/personal-v1"  # ancien nom du projet
        self.assertEqual(self.client.post("/api/backup/restore", headers=H, content=json.dumps(saved)).status_code, 200)

    def test_order_receive_refund_without_double_counting(self):
        self.client.post("/api/todos", headers=H, json={"kind": "volume", "ref_id": "v-o2", "label": "Saint Seiya t.2", "price": 7.2})
        todo = self.client.get("/api/todos").json()[0]
        self.client.post(f"/api/todos/{todo['id']}/order", headers=H, json={"shipping": 1.5, "shop": "Librairie"})
        overview = self.client.get("/api/budget/overview").json()
        self.assertEqual((overview["committed"], overview["paid"]), (8.7, 0))
        first = self.client.post(f"/api/todos/{todo['id']}/receive", headers=H, json={}).json()
        second = self.client.post(f"/api/todos/{todo['id']}/receive", headers=H, json={}).json()
        self.assertEqual((first["already"], second["already"]), (False, True))
        self.assertEqual(self.volume("v-o2")["state"], "possede")
        overview = self.client.get("/api/budget/overview").json()
        self.assertEqual((overview["committed"], overview["paid"]), (0, 8.7))
        self.assertEqual(self.client.post(f"/api/todos/{todo['id']}/refund", headers=H, json={"amount": 20}).status_code, 422)
        self.client.post(f"/api/todos/{todo['id']}/refund", headers=H, json={"amount": 1.5})
        self.assertEqual(self.client.get("/api/budget/overview").json()["paid"], 7.2)
        self.assertEqual(self.client.post(f"/api/todos/{todo['id']}/cancel", headers=H).status_code, 422)
        notes = self.client.get("/api/volumes/v-o2/personal").json()
        self.assertEqual(notes["notes"]["paid_price"], 7.2)

    def test_direct_reception_marks_owned_once(self):
        self.client.post("/api/todos", headers=H, json={"kind": "volume", "ref_id": "v-o2", "label": "t.2", "price": 7})
        todo = self.client.get("/api/todos").json()[0]
        for _ in range(2):
            self.client.post(f"/api/todos/{todo['id']}/receive", headers=H, json={})
        self.assertEqual(self.volume("v-o2")["state"], "possede")
        self.assertEqual(self.client.get("/api/budget/overview").json()["paid"], 7)

    def test_cancel_order_returns_to_wishlist(self):
        self.client.post("/api/todos", headers=H, json={"kind": "volume", "ref_id": "v-o2", "label": "t.2", "price": 7})
        todo = self.client.get("/api/todos").json()[0]
        self.client.post(f"/api/todos/{todo['id']}/order", headers=H, json={})
        self.client.post(f"/api/todos/{todo['id']}/cancel", headers=H)
        self.assertEqual(self.client.get("/api/todos").json()[0]["status"], "a_acheter")
        self.assertNotEqual(self.volume("v-o2")["state"], "possede")

    def test_strict_plan_never_exceeds_budget_and_skips_ordered(self):
        self.client.put("/api/settings", headers=H, json={"monthly_budget": 10, "budget_strict": True})
        self.assertEqual(self.client.post("/api/budgets", headers=H, json={"period": "mensuel", "amount": 5}).status_code, 422)
        plan = self.client.post("/api/plan", headers=H, json={}).json()
        self.assertTrue(plan["strict"])
        self.assertLessEqual(plan["plan"]["total"], 10)
        self.assertEqual(plan["plan"]["count"], 1)
        self.assertTrue(all(item["why"] for item in plan["plan"]["items"]))
        self.assertEqual(set(plan["alternatives"]), {"sorties", "completer", "economies"})
        chosen = plan["plan"]["items"][0]["id"]
        self.client.post("/api/todos", headers=H, json={"kind": "volume", "ref_id": chosen, "label": "x", "price": 7})
        todo = self.client.get("/api/todos").json()[0]
        self.client.post(f"/api/todos/{todo['id']}/order", headers=H, json={})
        again = self.client.post("/api/plan", headers=H, json={"budget": 100}).json()
        self.assertNotIn(chosen, {i["id"] for i in again["plan"]["items"]})

    def test_target_price_and_cart_simulation(self):
        self.client.post("/api/todos", headers=H, json={"kind": "volume", "ref_id": "v-o2", "label": "t.2"})
        todo = self.client.get("/api/todos").json()[0]
        self.client.put(f"/api/todos/{todo['id']}/target", headers=H, json={"target_price": 1})
        plan = self.client.post("/api/plan", headers=H, json={"budget": 100, "cart": ["v-o2", "v-n1", "inconnu"]}).json()
        self.assertNotIn("v-o2", {i["id"] for i in plan["plan"]["items"]})
        self.assertIn("prix cible", " ".join(s["why"] for s in plan["plan"]["skipped"]))
        statuses = {line["id"]: line["status"] for line in plan["cart"]["lines"]}
        self.assertEqual(statuses, {"v-o2": "ok", "v-n1": "deja_possede", "inconnu": "inconnu"})

    def test_multiple_copies_and_resale(self):
        first = self.client.post("/api/copies", headers=H, json={"volume_id": "v-o2", "paid_price": 5}).json()
        self.assertEqual(first["mode"], "premier")
        extra = self.client.post("/api/copies", headers=H, json={"volume_id": "v-o2", "condition": "abîmé"}).json()
        self.assertEqual(extra["mode"], "supplementaire")
        self.assertEqual(self.client.get("/api/volumes/v-o2/copies").json()["count"], 2)
        self.client.patch(f"/api/copies/{extra['copy_id']}", headers=H, json={"status": "vendu", "sold_price": 3})
        self.assertEqual(self.client.get("/api/volumes/v-o2/copies").json()["count"], 1)
        self.assertEqual(self.client.get("/api/budget/overview").json()["resale"], 3)

    def test_add_local_edition_to_external_series(self):
        r = self.client.post("/api/series/s-naruto/editions", headers=H, json={"title": "Collector", "released": 3, "owned": "1"})
        self.assertEqual(r.status_code, 201)
        editions = {e["id"]: e for e in self.data()["editions"]}
        new = editions[r.json()["edition_id"]]
        self.assertEqual((new["series"], new["edition"], new["owned"], new["released"]), ("Naruto", "Collector", 1, 3))
        self.assertEqual(self.client.post("/api/series/inconnue/editions", headers=H, json={"title": "X"}).status_code, 422)

    def test_owned_range_in_one_action(self):
        r = self.client.post("/api/editions/e-ongoing/owned-range", headers=H, json={"numbers": "1-3, 9"}).json()
        self.assertEqual((r["changed"], r["missing_numbers"]), (3, [9]))
        self.assertEqual(self.volume("v-o3")["state"], "possede")
        self.client.post("/api/editions/e-ongoing/owned-range", headers=H, json={"numbers": "2", "owned": False})
        self.assertNotEqual(self.volume("v-o2")["state"], "possede")
        self.assertEqual(self.client.post("/api/editions/e-ongoing/owned-range", headers=H, json={"numbers": "x"}).status_code, 422)

    def test_box_marks_contained_volumes(self):
        box = self.client.post("/api/boxes", headers=H, json={"edition_id": "e-ongoing", "title": "Coffret 1-3", "numbers": "1-3"}).json()
        self.client.put(f"/api/boxes/{box['id']}/owned", headers=H, json={"owned": True})
        self.assertEqual(self.volume("v-o2")["state"], "possede")
        listed = {b["id"]: b for b in self.client.get("/api/boxes").json()}
        self.assertTrue(listed[box["id"]]["owned"])
        self.assertTrue(listed["box-1"]["owned"])  # coffret MangaCollec connu par son identifiant

    def test_adoption_keeps_boxes_after_disabling_source(self):
        self.client.post("/api/sources/mangacollec/adopt", headers=H)
        self.client.put("/api/connectors/mangacollec", headers=H, json={"enabled": False})
        self.assertEqual(self.data()["stats"]["totals"]["boxes"], 1)
        sync.run("rapide", client=fx.FakeClient())
        self.assertEqual(self.data()["stats"]["totals"]["boxes"], 1)

    def test_reimport_is_idempotent(self):
        csv = "Série;Tome;Possédé\nMon import;1;oui\nMon import;2;oui\nMon import;3;non\n"
        for _ in range(2):
            self.client.post("/api/import/csv", headers=H, content=csv.encode("utf-8"))
        with db.session() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM series WHERE title='Mon import'").fetchone()[0], 1)
        edition = next(e for e in self.data()["editions"] if e["series"] == "Mon import")
        self.assertEqual(edition["owned"], 2)

    def test_undated_volume_is_not_missing(self):
        created = self.client.post("/api/local/series/create", headers=H, json={"title": "Annoncée", "released": 1, "total": 2}).json()
        volumes = [v for v in self.data()["volumes"] if v["edition_id"] == created["edition_id"]]
        self.assertEqual(sorted(v["state"] for v in volumes), ["date_inconnue", "manquant"])

    def test_manual_series_volumes_are_not_releases_of_the_month(self):
        created = self.client.post("/api/local/series/create", headers=H, json={"title": "Saisie", "released": 6, "owned": "1-2"}).json()
        volumes = [v for v in self.data()["volumes"] if v["edition_id"] == created["edition_id"]]
        self.assertTrue(all(v["release_date"] is None and not v["release_known"] for v in volumes))
        self.assertEqual(sorted({v["state"] for v in volumes}), ["manquant", "possede"])
        plan = self.client.post("/api/plan", headers=H, json={"budget": 500}).json()
        mine = [i for i in plan["plan"]["items"] if i["series"] == "Saisie"]
        self.assertEqual(len(mine), 4)
        self.assertFalse(any("Sortie du mois" in i["why"] for i in mine))
        forecast = self.client.get("/api/budget/overview").json()["forecast"]
        self.assertEqual(sum(f["count"] for f in forecast), 1)  # seul v-o3 (fixture, J+7)
        volume_id = volumes[2]["id"]
        self.client.put(f"/api/catalog/volume/{volume_id}", headers=H, json={"field": "release_date", "value": "2020-03-01"})
        self.assertEqual({v["id"]: v for v in self.data()["volumes"]}[volume_id]["release_date"], "2020-03-01")

    def test_connector_toggle_and_listing(self):
        self.client.put("/api/connectors/anilist", headers=H, json={"enabled": True})
        listed = {c["id"]: c for c in self.client.get("/api/connectors").json()}
        self.assertTrue(listed["anilist"]["enabled"] and listed["anilist"]["explicit"])
        self.assertFalse(listed["wikipedia"]["enabled"])
        self.assertEqual(self.client.put("/api/connectors/inconnu", headers=H, json={"enabled": True}).status_code, 422)
        self.assertEqual(self.client.get("/api/system/schema").json()["version"], migrations.LATEST)


if __name__ == "__main__":
    unittest.main()


class ReadingTests(Base):
    def overview(self):
        return self.client.get("/api/reading").json()

    def test_reading_lists_and_stats(self):
        # Collection fictive : Naruto t.1-3 possédés, Saint Seiya t.1 possédé.
        first = self.overview()
        self.assertEqual((first["stats"]["read_volumes"], first["stats"]["pile"]), (0, 4))
        self.assertEqual({x["series"] for x in first["not_started"]}, {"Naruto", "Saint Seiya - Les Chevaliers"})
        self.client.post("/api/volumes/v-n1/read", headers=H, json={})
        data = self.overview()
        progress = {x["series"]: x for x in data["in_progress"]}
        self.assertEqual((progress["Naruto"]["read"], progress["Naruto"]["next"]["number"]), (1, 2))
        stats = data["stats"]
        self.assertEqual((stats["read_volumes"], stats["this_month"], stats["pile"], stats["percent_read"]), (1, 1, 3, 25))
        self.assertEqual(stats["pages_read"], 192)
        # Compatibilité : « lu jusqu'au tome 3 » = 3 tomes lus ; l'édition passe en « terminée ».
        self.client.put("/api/editions/e-naruto/reading", headers=H, json={"read_upto": 3})
        data = self.overview()
        self.assertIn("Naruto", {x["series"] for x in data["finished"]})
        self.assertEqual({e["id"]: e for e in self.client.get("/api/data").json()["editions"]}["e-naruto"]["to_read"], 0)
        self.client.post("/api/volumes/v-n3/read", headers=H, json={"read": False})
        self.assertEqual({e["id"]: e for e in self.client.get("/api/data").json()["editions"]}["e-naruto"]["read_upto"], 2)

    def test_reading_queue_order_and_auto_removal(self):
        self.client.post("/api/reading/queue/e-ongoing", headers=H)
        self.client.post("/api/reading/queue/e-naruto", headers=H)
        self.assertEqual([x["edition_id"] for x in self.overview()["queue"]], ["e-ongoing", "e-naruto"])
        self.client.put("/api/reading/queue", headers=H, json={"edition_ids": ["e-naruto", "e-ongoing"]})
        self.assertEqual([x["edition_id"] for x in self.overview()["queue"]], ["e-naruto", "e-ongoing"])
        self.client.post("/api/volumes/v-o1/read", headers=H, json={})  # seul tome possédé : lecture finie
        self.assertEqual([x["edition_id"] for x in self.overview()["queue"]], ["e-naruto"])
        self.assertEqual(self.client.post("/api/reading/queue/inconnue", headers=H).status_code, 422)

    def test_legacy_read_upto_is_migrated_to_reads(self):
        with db.session() as connection:
            connection.execute("INSERT OR REPLACE INTO reading VALUES('e-naruto', 2, '2025-01-01')")
            migrations._v5(connection)
        stats = self.overview()["stats"]
        self.assertEqual((stats["read_volumes"], stats["undated_reads"]), (2, 2))


class PricingTests(Base):
    def test_publisher_official_price_applied_and_settings_ignored(self):
        """Prix éditeur BnF de 3 tomes témoins Kana : tous les tomes poche Kana prennent ce tarif de
        catégorie ; les anciens prix par défaut modifiables ne sont plus lus."""
        from app import catalog
        with db.session() as connection:
            cat = catalog.Catalog(connection)
            for volume_id, price in (("v-n1", 6.9), ("v-n2", 7.1), ("v-n3", 7.3)):
                connection.execute("INSERT INTO official_prices(isbn, status, price, currency, fetched_at) VALUES(?,?,?,?,?)",
                                   (catalog.isbn_key(cat.volumes[volume_id]["isbn"]), "ok", price, "EUR", timeutil.now_iso()))
            db.set_setting(connection, "price_by_publisher", {"Kana": 99})
        volumes = {v["id"]: v for v in self.client.get("/api/data").json()["volumes"]}
        self.assertEqual((volumes["v-n1"]["price_new"], volumes["v-n1"]["price_source"]), (7.1, "tarif BnF Manga poche · Kana"))
        self.assertEqual((volumes["v-o2"]["price_new"], volumes["v-o2"]["price_source"]), (7.1, "tarif BnF Manga poche · Kana"))
        self.assertEqual(self.client.get("/api/prices/learn").status_code, 404)

    def test_direct_buy_link_by_isbn10(self):
        from app import shops
        links = {l["id"]: l for l in shops.links({"isbn": "9782505088288", "series": "X", "number": 1}, db.DEFAULT_SETTINGS["shops"])}
        self.assertEqual(links["amazon"]["buy_url"], "https://www.amazon.fr/dp/2505088284")
        self.assertIsNone(links["fnac"]["buy_url"])
        no_isbn = {l["id"]: l for l in shops.links({"isbn": None, "series": "X", "number": 1}, db.DEFAULT_SETTINGS["shops"])}
        self.assertIsNone(no_isbn["amazon"]["buy_url"])


class SettingsCompletionTests(Base):
    def test_saved_shops_get_new_default_fields(self):
        with db.session() as connection:
            old = [{k: v for k, v in s.items() if k != "buy_url"} for s in db.DEFAULT_SETTINGS["shops"]]
            old[1]["name"] = "Amazon perso"
            db.set_setting(connection, "shops", old)
            shops_saved = {s["id"]: s for s in db.get_setting(connection, "shops")}
        self.assertEqual(shops_saved["amazon"]["buy_url"], "https://www.amazon.fr/dp/{asin}")
        self.assertEqual(shops_saved["amazon"]["name"], "Amazon perso")


class BulkReadTests(Base):
    def test_read_until_marks_previous_and_unread_from_marks_next(self):
        r = self.client.post("/api/volumes/v-n3/read-until", headers=H, json={}).json()
        self.assertEqual(r["changed"], 3)
        data = self.client.get("/api/data").json()
        volumes = {v["id"]: v for v in data["volumes"]}
        self.assertTrue(all(volumes[v]["read"] for v in ("v-n1", "v-n2", "v-n3")))
        naruto = {e["id"]: e for e in data["editions"]}["e-naruto"]
        self.assertEqual((naruto["read_count"], naruto["reading_state"], naruto["to_read"]), (3, "lu", 0))
        self.client.post("/api/volumes/v-n2/read-until", headers=H, json={"read": False})
        volumes = {v["id"]: v for v in self.client.get("/api/data").json()["volumes"]}
        self.assertEqual([volumes[v]["read"] for v in ("v-n1", "v-n2", "v-n3")], [True, False, False])
        # Lire un tome non possédé (emprunté) est permis : lecture ≠ possession.
        self.client.post("/api/volumes/v-o2/read-until", headers=H, json={})
        volumes = {v["id"]: v for v in self.client.get("/api/data").json()["volumes"]}
        self.assertTrue(volumes["v-o2"]["read"] and volumes["v-o2"]["state"] != "possede")


class DiscoverTests(Base):
    def test_discover_sheet_summary_links_and_shops(self):
        from app import enrich
        enrich._discover_cache.clear()
        media = {"id": 42, "siteUrl": "https://anilist.co/manga/42", "title": {"romaji": "Naruto", "english": "Naruto", "native": "ナルト"},
                 "description": "A <b>ninja</b> story.", "status": "FINISHED", "volumes": 72, "averageScore": 80,
                 "startDate": {"year": 1999}, "endDate": {"year": 2014}, "genres": ["Action"], "tags": [], "coverImage": {"large": "https://img/c.jpg"}}
        with mock.patch.object(enrich, "anilist_fetch", return_value=media):
            sheet = self.client.get("/api/discover/42").json()
        # Résumés en français par défaut : sans Wikipédia FR, aucun texte anglais n'est affiché.
        self.assertEqual((sheet["title"], sheet["summary"], sheet["summary_source"]), ("Naruto", "", None))
        self.assertEqual((sheet["summary_lang"], sheet["summary_other"]), ("fr", "en"))
        self.client.put("/api/settings", json={"content_language": "en"}, headers=H)
        english = self.client.get("/api/discover/42").json()  # même cache, résumé selon la langue choisie
        self.assertEqual((english["summary"], english["summary_source"], english["summary_lang"]), ("A ninja story.", "AniList", "en"))
        self.assertEqual(sheet["years"], [1999, 2014])
        self.assertTrue(sheet["in_collection"])  # Naruto est dans la collection fictive
        self.assertIn("Naruto+tome+1", {s["id"]: s["url"] for s in sheet["shops"]}["vinted"])
        self.assertNotIn("google", " ".join(link["url"] for link in sheet["links"]))
        with mock.patch.object(enrich, "anilist_fetch", return_value=None):
            self.assertEqual(self.client.get("/api/discover/43").status_code, 422)


class StatsTests(Base):
    def test_stats_by_author_series_and_year(self):
        self.client.post("/api/volumes/v-n2/read-until", headers=H, json={})
        data = self.client.get("/api/stats").json()
        author = {r["name"]: r for r in data["by_author"]}["Masashi Kishimoto"]
        self.assertEqual((author["owned"], author["read"], author["to_read"], author["read_rate"]), (3, 2, 1, 67))
        series = {r["name"]: r for r in data["by_series"]}
        self.assertEqual((series["Naruto"]["read"], series["Saint Seiya - Les Chevaliers"]["owned"]), (2, 1))
        this_year = next(y for y in data["by_year"] if y["year"] == fx.TODAY.isoformat()[:4])
        self.assertEqual(this_year["read"], 2)
        self.assertGreaterEqual(sum(y["released_owned"] for y in data["by_year"]), 4)


class LocalAuthorTests(Base):
    def test_manual_series_with_authors_feeds_author_stats(self):
        self.client.post("/api/local/series/create", headers=H, json={"title": "Indé", "released": 2, "owned": "1-2",
                                                                       "authors": "Masashi Kishimoto, Jeanne Démo"})
        authors = {r["name"]: r for r in self.client.get("/api/stats").json()["by_author"]}
        self.assertEqual(authors["Masashi Kishimoto"]["owned"], 5)  # auteur existant réutilisé (3 Naruto + 2)
        self.assertEqual(authors["Jeanne Démo"]["owned"], 2)
