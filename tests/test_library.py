"""Collection locale indépendante : séries locales, retrait, connecteur MangaCollec, imports, propagation."""
import io
import json
import os
import unittest
from unittest import mock

os.environ.setdefault("SCHEDULER_ENABLED", "false")

from app import connectors, library, sync  # noqa: E402
from tests import fixtures as fx  # noqa: E402
from tests.test_features import Base, H  # noqa: E402


class LocalLibraryTests(Base):
    def series_states(self):
        return {e["series"]: e for e in self.client.get("/api/data").json()["editions"]}

    def test_create_local_series_add_volume_and_delete(self):
        r = self.client.post("/api/local/series/create", headers=H, json={
            "title": "Mon manga indé", "publisher": "Petit éditeur", "released": 5, "owned": "1-3", "status": "en_cours"})
        self.assertEqual(r.status_code, 201)
        created = r.json()
        edition = self.series_states()["Mon manga indé"]
        self.assertEqual((edition["owned"], edition["released"], edition["missing"], edition["publisher"]), (3, 5, 2, "Petit éditeur"))
        added = self.client.post(f"/api/local/editions/{created['edition_id']}/volumes", headers=H, json={"owned": True}).json()
        self.assertEqual(added["number"], 6)
        self.assertEqual(self.series_states()["Mon manga indé"]["owned"], 4)
        self.assertEqual(self.client.post("/api/local/editions/e-naruto/volumes", headers=H, json={}).status_code, 422)
        self.client.delete(f"/api/local/series/{created['series_id']}", headers=H)
        self.assertNotIn("Mon manga indé", self.series_states())
        self.assertEqual(self.client.delete("/api/local/series/s-naruto", headers=H).status_code, 422)

    def test_remove_and_restore_mangacollec_series(self):
        self.client.post("/api/series/s-naruto/remove", headers=H)
        self.assertNotIn("Naruto", self.series_states())
        sync.run("rapide", client=fx.FakeClient())  # la synchro MangaCollec ne le remet pas
        self.assertNotIn("Naruto", self.series_states())
        self.client.post("/api/series/s-naruto/restore", headers=H)
        self.assertEqual(self.series_states()["Naruto"]["owned"], 3)

    def test_adopt_then_disable_mangacollec_keeps_everything(self):
        before = self.client.get("/api/data").json()["stats"]["totals"]["volumes"]
        r = self.client.post("/api/sources/mangacollec/adopt", headers=H).json()
        self.assertEqual((r["owned"], r["follows"]), (4, 2))
        self.client.put("/api/sources/mangacollec", headers=H, json={"enabled": False})
        self.assertEqual(self.client.get("/api/data").json()["stats"]["totals"]["volumes"], before)
        client = fx.FakeClient()
        sync.run("complet", client=client)
        self.assertEqual(self.client.get("/api/sources").json()["mangacollec"]["enabled"], False)
        self.assertEqual(self.client.get("/api/data").json()["stats"]["totals"]["volumes"], before)

    def test_disable_without_adoption_empties_mangacollec_part(self):
        self.client.put("/api/sources/mangacollec", headers=H, json={"enabled": False})
        self.assertEqual(self.client.get("/api/data").json()["stats"]["totals"]["volumes"], 0)

    def test_csv_import_preview_writes_nothing(self):
        before = self.client.get("/api/data").json()["stats"]["totals"]["volumes"]
        csv_text = "Série;Tome;Possédé\nNaruto;2;non\nSaint Seiya - Les Chevaliers;2;oui\nNouvelle;1;oui\n"
        r = self.client.post("/api/import/csv?preview=true", headers=H, content=csv_text.encode()).json()
        self.assertTrue(r["preview"])
        self.assertEqual((r["added"], r["conflicts_count"], [c["title"] for c in r["to_create"]]), (1, 1, ["Nouvelle"]))
        self.assertEqual(self.client.get("/api/data").json()["stats"]["totals"]["volumes"], before)
        self.assertNotIn("Nouvelle", self.series_states())

    def test_csv_import_matches_isbn_series_and_creates(self):
        isbn = fx.ONGOING_VOLS[1]["isbn"]
        csv_text = ("Série;Tome;ISBN;Possédé\n"
                    f";;{isbn};oui\n"                      # par ISBN : Saint Seiya t.2
                    "Naruto;2;;non\n"                      # par série + tome : n'est plus possédé
                    "Blue Lock;1;;oui\nBlue Lock;2;;oui\nBlue Lock;4;;non\n"  # inconnue : créée
                    "Inconnu sans tome;;;oui\n")
        r = self.client.post("/api/import/csv?name=test", headers={**H, "Content-Type": "text/csv"}, content=csv_text.encode()).json()
        self.assertEqual(r["created"], ["Blue Lock"])
        self.assertEqual(r["unmatched_count"], 1)
        volumes = {v["id"]: v for v in self.client.get("/api/data").json()["volumes"]}
        # « non » sur un tome possédé : conflit signalé, jamais appliqué sans demande explicite.
        self.assertEqual((volumes["v-o2"]["state"], volumes["v-n2"]["state"]), ("possede", "possede"))
        self.assertEqual(r["conflicts_count"], 1)
        self.client.post("/api/import/csv?allow_unown=true", headers={**H, "Content-Type": "text/csv"}, content=b"Serie;Tome;Possede\nNaruto;2;non\n")
        volumes = {v["id"]: v for v in self.client.get("/api/data").json()["volumes"]}
        self.assertEqual(volumes["v-n2"]["state"], "manquant")
        blue = self.series_states()["Blue Lock"]
        self.assertEqual((blue["owned"], blue["released"]), (2, 4))
        bad = self.client.post("/api/import/csv", headers={**H, "Content-Type": "text/csv"}, content=b"a;b\n1;2\n")
        self.assertEqual(bad.status_code, 422)

    def test_xlsx_and_isbn_list_import(self):
        from openpyxl import Workbook
        book = Workbook()
        book.active.append(["Titre", "Numéro"])
        book.active.append(["Saint Seiya - Les Chevaliers", 2])
        buffer = io.BytesIO()
        book.save(buffer)
        r = self.client.post("/api/import/xlsx", headers={**H, "Content-Type": "application/octet-stream"}, content=buffer.getvalue()).json()
        self.assertEqual(r["matched"], 1)
        r = self.client.post("/api/import/isbn", headers=H, json={"text": f"{fx.ONGOING_VOLS[2]['isbn']}\n9789999999991"}).json()
        self.assertEqual((r["matched"], r["unmatched_count"]), (1, 1))

    def test_export_is_reimportable(self):
        content = self.client.get("/api/export/collection.csv").content.decode("utf-8-sig")
        self.assertTrue(content.startswith("Série;Édition;Éditeur;Tome;ISBN;Possédé"))
        rows = library.rows_from_csv(content)
        self.assertIn(["Naruto", "", "Kana", "1"], [r[:4] for r in rows])
        self.assertEqual(library.import_rows(rows)["unmatched_count"], 0)

    def test_catalog_search_and_follow_known_series(self):
        found = {r["series_id"]: r for r in self.client.get("/api/catalog/search?q=boruto").json()["local"]}
        self.assertFalse(found["s-boruto"]["in_collection"])
        self.client.post("/api/catalog/series/s-boruto/follow", headers=H)
        self.assertIn("Boruto - Naruto Next Generations", self.series_states())

    def test_outbox_merges_and_closes_per_tool(self):
        self.client.put("/api/settings", headers=H, json={"tools": [
            {"id": "mangacollec", "name": "MangaCollec", "url": "{mangacollec}", "active": True}]})
        self.client.put("/api/volumes/v-o2/owned", headers=H, json={"owned": True})
        self.client.put("/api/volumes/v-o3/owned", headers=H, json={"owned": True})
        items = self.client.get("/api/outbox").json()
        self.assertEqual(len(items), 1)  # même série, même action : regroupé
        item = items[0]
        self.assertEqual((item["action_label"], item["detail"]), ("Tome(s) possédé(s)", "t.2, t.3"))
        self.assertEqual(item["links"][0]["url"], "https://www.mangacollec.com/series/s-ongoing")
        with mock.patch.dict(library.db.DEFAULT_SETTINGS, {}):
            self.client.put("/api/settings", headers=H, json={"tools": [
                {"id": "mangacollec", "name": "MangaCollec", "url": "{mangacollec}", "active": True},
                {"id": "nautiljon", "name": "Nautiljon", "url": "https://n.example/?q={query}", "active": True}]})
        item = self.client.get("/api/outbox").json()[0]
        self.assertEqual([l["tool"] for l in item["links"]], ["mangacollec", "nautiljon"])
        self.assertIn("q=Saint+Seiya", item["links"][1]["url"])
        self.client.post(f"/api/outbox/{item['id']}/done", headers=H, json={"tool": "mangacollec"})
        self.assertEqual([l["tool"] for l in self.client.get("/api/outbox").json()[0]["links"]], ["nautiljon"])
        self.client.post(f"/api/outbox/{item['id']}/done", headers=H, json={"tool": "nautiljon"})
        self.assertEqual(self.client.get("/api/outbox").json(), [])

    def test_isbn_identify_open_library(self):
        connectors.set_enabled("openlibrary", True)  # consentement explicite
        connectors.set_enabled("googlebooks", True)  # consentement explicite
        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        payload = json.dumps({"title": "One Piece - Édition originale Tome 01", "publishers": ["Glénat"]}).encode()
        result = library.isbn_lookup("9782723488525", opener=lambda req, timeout: Resp(payload))
        self.assertEqual((result["series_guess"], result["number"], result["publisher"]), ("One Piece", 1, "Glénat"))

    def test_parse_numbers(self):
        self.assertEqual(library.parse_numbers("1-3, 5 ; 7à8"), {1, 2, 3, 5, 7, 8})
        with self.assertRaises(ValueError):
            library.parse_numbers("un")


if __name__ == "__main__":
    unittest.main()
