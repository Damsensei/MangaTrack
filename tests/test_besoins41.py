"""Besoins 4.1 (docs/BESOINS-4.1.md) : envies B5, démographie C3, couverture par tome D5,
date de sortie et ISBN par tome D1, migration v11. Hors ligne, base isolée (fixtures)."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from app import config, db, demographics, migrations
from tests.test_features import Base, H

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 64


class MigrationV11Tests(Base):
    def test_v11_on_a_v10_copy_adds_columns_once_with_backup(self):
        with db.session() as connection:
            connection.execute("INSERT INTO series_personal(series_id, rating, note, priority, updated_at) VALUES('s-naruto', 4, 'top', 1, 'x')")
            connection.commit()
            # Retour à l'état v10 : colonnes absentes, version 10.
            connection.execute("ALTER TABLE series_personal DROP COLUMN wish")
            connection.execute("ALTER TABLE series DROP COLUMN demographic")
            connection.execute("UPDATE meta SET value='10' WHERE key='schema_version'")
            connection.commit()
            before = migrations.inventory(connection)
            report = migrations.apply(connection, config.DB_PATH)
            self.assertEqual(report["applied"], list(range(11, migrations.LATEST + 1)))
            self.assertTrue(Path(report["backup"]).name.startswith("pre-migration-v10-"))
            self.assertEqual(migrations.inventory(connection), before)  # aucune ligne ajoutée ni perdue
            self.assertIn("wish", migrations._columns(connection, "series_personal"))
            self.assertIn("demographic", migrations._columns(connection, "series"))
            row = connection.execute("SELECT rating, note, priority, wish FROM series_personal WHERE series_id='s-naruto'").fetchone()
            self.assertEqual(tuple(row), (4, "top", 1, 0))
            self.assertEqual(migrations.apply(connection, config.DB_PATH)["applied"], [])  # pas de rejeu
            migrations._v11(connection)  # idempotente (colonnes déjà là)
            self.assertEqual(migrations.current_version(connection), migrations.LATEST)
        backups = list((config.DATA_DIR / "backups").glob("pre-migration-v10-*.db"))
        self.assertEqual(len(backups), 1)
        with closing(sqlite3.connect(backups[0])) as copy:
            self.assertNotIn("wish", {r[1] for r in copy.execute("PRAGMA table_info(series_personal)")})
            self.assertEqual(copy.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0], "10")


class DemographicDetectionTests(Base):
    def test_variants_are_normalized(self):
        for text, code in (("Shōnen", "shonen"), ("Shounen", "shonen"), ("SHONEN", "shonen"), ("Shônen", "shonen"),
                           ("Seinen", "seinen"), ("Shōjo", "shojo"), ("Shoujo", "shojo"), ("Josei", "josei"),
                           ("Kodomo", "kodomo"), ("Kids", "kodomo"), ("Shonen manga", "shonen")):
            self.assertEqual(demographics.normalize_value(text), code, text)
        for text in ("Shōnen-ai", "Shoujo Ai", "Action", "", None):
            self.assertIsNone(demographics.normalize_value(text), text)

    def test_detect_order_and_ambiguity(self):
        self.assertEqual(demographics.detect(["Action", "Shonen"], ["Seinen"]), ("shonen", "genre"))
        self.assertEqual(demographics.detect(["Action"], ["Shounen"], ["Action"]), ("shonen", "anilist"))
        self.assertEqual(demographics.detect(["Shonen", "Seinen"], ["Seinen"]), ("seinen", "anilist"))  # genres ambigus
        self.assertEqual(demographics.detect(["Shonen", "Seinen"]), ("shonen", "genre"))  # rien d'autre : la première
        self.assertEqual(demographics.detect([], [], [], "Kodomo"), ("kodomo", "type"))
        self.assertEqual(demographics.detect(["Romance"], ["Shoujo Ai"]), (None, None))

    def test_detected_from_genres_and_anilist_then_corrected(self):
        sheet = self.client.get("/api/series/s-naruto/sheet").json()["series"]
        self.assertEqual((sheet["demographic"], sheet["demographic_source"], sheet["demographic_label"]),
                         ("shonen", "genre", "Shōnen"))
        with db.session() as connection:  # série sans genre : tag AniList en cache
            connection.execute("UPDATE series SET kinds_ids=NULL WHERE id='s-ongoing'")
            connection.execute("INSERT INTO series_info(series_id, anilist_json) VALUES('s-ongoing', ?)",
                               (json.dumps({"tags": ["Seinen", "Mythology"], "genres": ["Action"]}),))
        editions = {e["id"]: e for e in self.client.get("/api/data").json()["editions"]}
        self.assertEqual((editions["e-ongoing"]["demographic"], editions["e-ongoing"]["demographic_source"]), ("seinen", "anilist"))
        # Correction manuelle (variante acceptée) : prime sur la détection.
        fixed = self.client.put("/api/catalog/series/s-naruto", headers=H, json={"field": "demographic", "value": "Shōjo"})
        self.assertEqual(fixed.json()["value"], "shojo")
        sheet = self.client.get("/api/series/s-naruto/sheet").json()["series"]
        self.assertEqual((sheet["demographic"], sheet["demographic_source"]), ("shojo", "correction"))
        bad = self.client.put("/api/catalog/series/s-naruto", headers=H, json={"field": "demographic", "value": "mecha"})
        self.assertEqual(bad.status_code, 422)
        self.client.delete("/api/catalog/series/s-naruto/corrections?field=demographic", headers=H)
        self.assertEqual(self.client.get("/api/series/s-naruto/sheet").json()["series"]["demographic"], "shonen")

    def test_local_series_correction_is_written_directly(self):
        created = self.client.post("/api/local/series/create", headers=H, json={"title": "Série locale", "released": 2, "owned": "1"}).json()
        series_id = created["series_id"]
        self.assertIsNone(self.client.get(f"/api/series/{series_id}/sheet").json()["series"]["demographic"])
        result = self.client.put(f"/api/catalog/series/{series_id}", headers=H, json={"field": "demographic", "value": "autre"}).json()
        self.assertEqual(result["mode"], "direct")
        self.assertEqual(self.client.get(f"/api/series/{series_id}/sheet").json()["series"]["demographic"], "autre")

    def test_stats_by_demographic_and_filter(self):
        self.client.post("/api/volumes/v-n1/read", headers=H, json={"read": True})
        stats = self.client.get("/api/stats").json()
        rows = {r["name"]: r for r in stats["by_demographic"]}
        self.assertEqual(set(rows), {"shonen"})
        shonen = rows["shonen"]
        self.assertEqual(shonen["owned"], stats["overview"]["owned"])
        self.assertEqual(shonen["read"], 1)
        self.assertEqual(shonen["label"], "Shōnen")
        for key in ("paid", "value", "series_count", "read_rate", "missing", "estimated_value"):
            self.assertIn(key, shonen)
        self.assertEqual(shonen["estimated_value"], stats["finance"]["estimated_value"])
        self.client.put("/api/catalog/series/s-ongoing", headers=H, json={"field": "demographic", "value": "seinen"})
        seinen = self.client.get("/api/stats?demographic=seinen").json()
        self.assertEqual(seinen["overview"]["owned"], 1)  # v-o1 seulement
        self.assertEqual([r["name"] for r in seinen["by_demographic"]], ["seinen"])
        self.assertEqual(self.client.get("/api/stats?demographic=mecha").status_code, 422)
        groups = self.client.get("/api/valuation?group=demographie").json()["groups"]
        self.assertEqual({g["key"] for g in groups if g["count"]}, {"shonen", "seinen"})


class WishlistTests(Base):
    def paid(self):
        return self.client.get("/api/ledger").json()["totals"]["paid"]

    def test_series_wish_and_listed_volumes_with_priorities(self):
        paid_before = self.paid()
        self.assertEqual(self.client.get("/api/wishlist").json()["items"], [])
        put = self.client.put("/api/wishlist/series/s-boruto", headers=H, json={"wish": True, "priority": 1})
        self.assertEqual(put.json(), {"series_id": "s-boruto", "wish": True, "priority": 1})
        self.client.post("/api/todos", headers=H, json={"kind": "volume", "ref_id": "v-o3", "label": "Saint Seiya t.3",
                                                         "priority": 3, "price": 7.5})
        body = self.client.get("/api/wishlist").json()
        items = {i["id"]: i for i in body["items"]}
        self.assertEqual([i["id"] for i in body["items"]], ["s-boruto", "v-o3"])  # priorité 1 puis 3
        boruto = items["s-boruto"]
        self.assertEqual((boruto["kind"], boruto["status"], boruto["wish"], boruto["following"]), ("series", "envie", True, False))
        volume = items["v-o3"]
        self.assertEqual((volume["cost"], volume["price_source"], volume["status"], volume["priority"]), (7.5, "liste", "a_acheter", 3))
        self.assertIsNotNone(volume["next_release"])  # tome à paraître (J+7)
        totals = {p["priority"]: p for p in body["totals"]["by_priority"]}
        self.assertEqual((totals[1]["count"], totals[3]["count"], totals[3]["cost"]), (1, 1, 7.5))
        self.assertEqual(body["totals"]["cost"], round(boruto["cost"] + 7.5, 2))
        # Ni suivi, ni possession, ni dépense.
        data = self.client.get("/api/data").json()
        self.assertNotIn("e-boruto", {e["id"] for e in data["editions"]})
        self.assertEqual(self.paid(), paid_before)
        self.assertTrue(self.client.get("/api/series/s-boruto/sheet").json()["personal"]["wish"])
        # Tri par sortie : le tome à paraître passe devant la série sans date annoncée.
        self.assertEqual(self.client.get("/api/wishlist?sort=release").json()["items"][0]["id"], "v-o3")
        self.assertEqual(self.client.get("/api/wishlist?sort=nimporte").status_code, 422)
        # Retrait des envies.
        self.client.put("/api/wishlist/series/s-boruto", headers=H, json={"wish": False})
        self.assertEqual([i["id"] for i in self.client.get("/api/wishlist").json()["items"]], ["v-o3"])

    def test_followed_unowned_series_and_estimated_cost(self):
        created = self.client.post("/api/local/series/create", headers=H, json={"title": "Envie locale", "released": 3}).json()
        body = self.client.get("/api/wishlist").json()
        item = next(i for i in body["items"] if i["id"] == created["series_id"])
        self.assertEqual((item["status"], item["volumes"], item["priority"]), ("suivie", 3, 2))
        self.assertTrue(item["cost_estimated"])  # barème (aucun prix connu)
        self.assertGreater(item["cost"], 0)
        # Un tome de la série mis en liste n'est pas compté deux fois.
        volume_id = self.client.get(f"/api/series/{created['series_id']}/sheet").json()["editions"][0]["volumes"][0]["id"]
        self.client.post("/api/todos", headers=H, json={"kind": "volume", "ref_id": volume_id, "label": "t.1", "price": 1.0})
        after = {i["id"]: i for i in self.client.get("/api/wishlist").json()["items"]}
        self.assertEqual(after[created["series_id"]]["volumes_in_list"], 1)
        self.assertAlmostEqual(after[created["series_id"]]["cost"] + after[volume_id]["cost"],
                               round(item["cost"] * 2 / 3 + 1.0, 2), places=2)

    def test_wish_refused_for_owned_or_unknown_series(self):
        self.assertEqual(self.client.put("/api/wishlist/series/s-naruto", headers=H, json={"wish": True}).status_code, 422)
        self.assertEqual(self.client.put("/api/wishlist/series/inconnue", headers=H, json={"wish": True}).status_code, 404)
        self.assertEqual(self.client.put("/api/wishlist/series/s-boruto", headers=H, json={"wish": True, "priority": 4}).status_code, 422)


class VolumeCoverTests(Base):
    def upload(self, volume_id, data, content_type="image/png"):
        return self.client.post(f"/api/volumes/{volume_id}/cover", content=data, headers={**H, "Content-Type": content_type})

    def test_upload_serves_and_replaces_cover(self):
        first = self.upload("v-n2", PNG)
        self.assertEqual(first.status_code, 200, first.text)
        image = first.json()["image"]
        self.assertRegex(image, r"^/api/covers/[0-9a-f]{32}\.png$")
        volume = self.volumes()["v-n2"]
        self.assertEqual((volume["image"], volume["image_custom"]), (image, True))
        served = self.client.get(image)
        self.assertEqual((served.status_code, served.headers["content-type"], served.content), (200, "image/png", PNG))
        self.assertIn("img-src 'self'", served.headers["content-security-policy"])
        second = self.upload("v-n2", WEBP, "image/webp").json()["image"]
        self.assertTrue(second.endswith(".webp"))
        self.assertEqual(self.client.get(image).status_code, 404)  # ancien fichier supprimé
        self.assertEqual(len(list((config.DATA_DIR / "covers").glob("*"))), 1)
        self.assertEqual(self.upload("v-n3", JPEG, "image/jpeg").status_code, 200)
        removed = self.client.delete("/api/volumes/v-n2/cover", headers=H).json()
        self.assertTrue(removed["removed"])
        self.assertEqual(self.volumes()["v-n2"]["image"], "https://img.example/v-n2.jpg")  # retour à la source
        self.assertEqual(self.client.get(second).status_code, 404)

    def test_upload_refused_for_bad_type_size_or_volume(self):
        self.assertEqual(self.upload("v-n2", b"GIF89a" + b"\x00" * 20, "image/gif").status_code, 415)
        self.assertEqual(self.upload("v-n2", b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/svg+xml").status_code, 415)
        self.assertEqual(self.upload("v-n2", PNG, "image/jpeg").status_code, 415)  # type annoncé ≠ contenu
        self.assertEqual(self.upload("v-n2", b"", "image/png").status_code, 415)
        self.assertEqual(self.upload("v-n2", PNG + b"\x00" * (2 * 1024 * 1024)).status_code, 413)
        self.assertEqual(self.upload("inconnu", PNG).status_code, 404)
        self.assertFalse((config.DATA_DIR / "covers").exists() and any((config.DATA_DIR / "covers").iterdir()))
        self.assertEqual(self.client.get("/api/covers/..%2Ffeatures.db").status_code, 404)
        self.assertEqual(self.client.get("/api/covers/" + "a" * 32 + ".png").status_code, 404)

    def test_cover_route_requires_session(self):
        image = self.upload("v-n2", PNG).json()["image"]
        self.client.post("/api/logout", headers=H)
        self.assertEqual(self.client.get(image).status_code, 401)

    def test_image_url_correction_https_only(self):
        ok = self.client.put("/api/catalog/volume/v-n1", headers=H, json={"field": "image", "value": "https://img.example/a.webp"})
        self.assertEqual(ok.status_code, 200)
        volume = self.volumes()["v-n1"]
        self.assertEqual((volume["image"], volume["image_custom"]), ("https://img.example/a.webp", True))
        for bad in ("http://img.example/a.jpg", "https://", "javascript:alert(1)", "https://a b/c.jpg", "/api/covers/x.png"):
            response = self.client.put("/api/catalog/volume/v-n1", headers=H, json={"field": "image", "value": bad})
            self.assertEqual(response.status_code, 422, bad)
        self.client.delete("/api/catalog/volume/v-n1/corrections?field=image", headers=H)
        self.assertFalse(self.volumes()["v-n1"]["image_custom"])


class VolumeDetailsTests(Base):
    def test_release_date_and_isbn_for_source_and_local_volumes(self):
        created = self.client.post("/api/local/series/create", headers=H,
                                   json={"title": "Tomes locaux", "released": 2, "owned": "1", "isbn_first": "978-2-505-00000-1"}).json()
        series_id = created["series_id"]
        self.client.put("/api/catalog/volume/v-n1", headers=H, json={"field": "isbn", "value": "9782505000002"})
        data = self.client.get("/api/data").json()["volumes"]
        source = next(v for v in data if v["id"] == "v-n1")
        self.assertEqual(source["isbn"], "9782505000002")
        self.assertRegex(source["release_date"], r"^\d{4}-\d{2}-\d{2}$")
        sheet = self.client.get(f"/api/series/{series_id}/sheet").json()
        volumes = sheet["editions"][0]["volumes"]
        self.assertEqual(volumes[0]["isbn"], "9782505000001")
        for volume in volumes:
            self.assertIn("release_date", volume)
            self.assertIn("release_known", volume)
            self.assertIn("isbn", volume)
        local_id = volumes[1]["id"]
        self.client.put(f"/api/catalog/volume/{local_id}", headers=H, json={"field": "release_date", "value": "2026-01-15"})
        self.client.put(f"/api/catalog/volume/{local_id}", headers=H, json={"field": "isbn", "value": "9782505000003"})
        again = {v["id"]: v for v in self.client.get(f"/api/series/{series_id}/sheet").json()["editions"][0]["volumes"]}
        self.assertEqual((again[local_id]["release_date"], again[local_id]["isbn"]), ("2026-01-15", "9782505000003"))
