"""Recherche universelle et règle « collection = possession » : série trouvée en ligne suivie
sans possession, ajout de tomes à la liste d'achats, descriptif en cache connecteurs coupés.
Hors ligne, base isolée (fixtures)."""
import json

from app import connectors, db, timeutil
from tests.test_features import Base, H


class OnlineAdoptTests(Base):
    def adopt(self, **values):
        payload = {"title": "Rivages Lointains", "authors": "Aki Demo", "publisher": "Éditions Fictives",
                   "released": 4, "total": 6, "anilist_id": 424242, **values}
        return self.client.post("/api/catalog/online/adopt", json=payload, headers=H)

    def overview(self):
        return self.client.get("/api/stats").json()["overview"]

    def test_follow_creates_a_followed_series_without_any_owned_volume(self):
        before = self.overview()
        data_before = self.client.get("/api/data").json()["stats"]["totals"]
        response = self.adopt()
        self.assertEqual(response.status_code, 201, response.text)
        result = response.json()
        self.assertTrue(result["created"])
        self.assertEqual([v["number"] for v in result["volumes"]], [1, 2, 3, 4, 5, 6])
        data = self.client.get("/api/data").json()
        volumes = [v for v in data["volumes"] if v["edition_id"] == result["edition_id"]]
        self.assertEqual(len(volumes), 6)
        self.assertFalse(any(v["state"] == "possede" for v in volumes))
        edition = next(e for e in data["editions"] if e["id"] == result["edition_id"])
        self.assertEqual((edition["following"], edition["owned"]), ("suivie", 0))
        # Compteurs de possession inchangés : une série suivie non possédée n'est pas « dans la collection ».
        after = self.overview()
        for key in ("owned", "series", "editions_owned"):
            self.assertEqual(after[key], before[key], key)
        totals = data["stats"]["totals"]
        self.assertEqual((totals["series"], totals["volumes"]), (data_before["series"], data_before["volumes"]))
        found = next(r for r in self.client.get("/api/catalog/search?q=rivages").json()["local"] if r["series_id"] == result["series_id"])
        self.assertEqual((found["owned"], found["following"], found["removed"]), (0, True, False))
        with db.session() as connection:
            row = connection.execute("SELECT anilist_id, anilist_manual FROM series_info WHERE series_id=?",
                                     (result["series_id"],)).fetchone()
        self.assertEqual((row["anilist_id"], row["anilist_manual"]), (424242, 1))

    def test_same_online_result_reuses_the_local_series(self):
        first = self.adopt().json()
        again = self.adopt(title="Rivages lointains").json()
        self.assertFalse(again["created"])
        self.assertEqual(again["series_id"], first["series_id"])
        by_title = self.adopt(anilist_id=None, title="  RIVAGES LOINTAINS ").json()
        self.assertEqual(by_title["series_id"], first["series_id"])

    def test_purchase_only_series_is_neither_followed_nor_owned(self):
        result = self.adopt(follow=False).json()
        data = self.client.get("/api/data").json()
        self.assertFalse(any(e["series_id"] == result["series_id"] for e in data["editions"]))
        response = self.client.post(f"/api/series/{result['series_id']}/todos", json={"numbers": "1-3"}, headers=H)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["added_numbers"], [1, 2, 3])
        todos = [t for t in self.client.get("/api/todos").json() if t["label"].startswith("Rivages Lointains")]
        self.assertEqual(sorted(t["label"] for t in todos), ["Rivages Lointains t.1", "Rivages Lointains t.2", "Rivages Lointains t.3"])
        self.assertTrue(all(t["status"] == "a_acheter" and t["kind"] == "volume" for t in todos))
        sheet = self.client.get(f"/api/series/{result['series_id']}/sheet").json()
        self.assertFalse(sheet["in_collection"])
        self.assertEqual(sheet["progress"]["owned"], 0)
        repeat = self.client.post(f"/api/series/{result['series_id']}/todos", json={"numbers": "2-4"}, headers=H).json()
        self.assertEqual((repeat["added_numbers"], repeat["skipped_numbers"]), ([4], [2, 3]))
        beyond = self.client.post(f"/api/series/{result['series_id']}/todos", json={"numbers": "9"}, headers=H).json()
        self.assertEqual((beyond["added"], beyond["missing_numbers"]), (0, [9]))

    def test_series_todos_skip_owned_volumes_and_validate_input(self):
        result = self.adopt(owned="1").json()
        added = self.client.post(f"/api/series/{result['series_id']}/todos", json={"numbers": "1-2"}, headers=H).json()
        self.assertEqual((added["added_numbers"], added["skipped_numbers"]), ([2], [1]))
        self.assertEqual(self.client.post(f"/api/series/{result['series_id']}/todos", json={"numbers": "un"}, headers=H).status_code, 422)
        self.assertEqual(self.client.post("/api/series/inconnue/todos", json={"numbers": "1"}, headers=H).status_code, 404)
        self.assertEqual(self.adopt(title=" ").status_code, 422)
        self.assertEqual(self.adopt(cover="http://non-https").status_code, 422)

    def test_owned_only_through_explicit_numbers(self):
        result = self.adopt(owned="1-2").json()
        sheet = self.client.get(f"/api/series/{result['series_id']}/sheet").json()
        self.assertEqual(sheet["progress"]["owned"], 2)


class CachedInfoTests(Base):
    def test_cached_synopsis_stays_when_connectors_are_disabled(self):
        connectors.set_enabled("anilist", False)
        connectors.set_enabled("wikipedia", False)
        series_id = self.client.post("/api/local/series/create", json={"title": "Brume Démo", "released": 2}, headers=H).json()["series_id"]
        anilist = {"anilist_id": 77, "url": "https://anilist.co/manga/77", "match": 1.0, "title": "Brume Demo", "title_en": None,
                   "native": None, "score": 81, "popularity": 1200, "favourites": 3, "status": "FINISHED", "volumes": 9,
                   "chapters": 80, "years": [2010, 2014], "country": "JP", "format": "MANGA", "genres": ["Drama"],
                   "tags": ["Ninja"], "description_en": "A demo story.", "cover": None, "recommendations": []}
        wiki = {"title": "Brume Démo", "extract": "Résumé de démonstration en français.", "url": "https://fr.wikipedia.org/wiki/Brume", "thumbnail": None}
        with db.session() as connection:
            connection.execute("INSERT INTO series_info(series_id, anilist_id, anilist_json, anilist_at, anilist_manual, wiki_json, wiki_at) "
                               "VALUES(?,?,?,?,0,?,?)", (series_id, 77, json.dumps(anilist), "2000-01-01T00:00:00+00:00",
                                                         json.dumps(wiki), "2000-01-01T00:00:00+00:00"))
        info = self.client.get(f"/api/series/{series_id}/info?refresh=true").json()
        self.assertEqual(info["wiki"]["extract"], "Résumé de démonstration en français.")
        self.assertEqual(info["anilist"]["score"], 81)
        self.assertTrue(info["errors"])
        self.assertTrue(all("désactivé" in e for e in info["errors"]))
        sheet = self.client.get(f"/api/series/{series_id}/sheet").json()
        self.assertEqual(sheet["series"]["synopsis_source"], "Wikipédia")
        saved = self.client.put(f"/api/series/{series_id}/personal", json={"rating": 8, "note": "Très bien"}, headers=H).json()
        self.assertEqual((saved["personal"]["rating"], saved["personal"]["note"]), (8, "Très bien"))
        self.assertIsNotNone(timeutil.now_iso())


class SynopsisLanguageTests(Base):
    """Langue des résumés (Paramètres › Apparence) : français par défaut, jamais l'autre langue."""
    ANILIST = {"anilist_id": 77, "url": "https://anilist.co/manga/77", "description_en": "A demo story.", "genres": []}
    WIKI = {"title": "Brume", "extract": "Résumé en français.", "url": "https://fr.wikipedia.org/wiki/Brume"}

    def cache(self, wiki, anilist):
        series_id = self.client.post("/api/local/series/create", json={"title": "Brume Démo", "released": 1}, headers=H).json()["series_id"]
        with db.session() as connection:
            connection.execute("INSERT INTO series_info(series_id, anilist_id, anilist_json, anilist_at, anilist_manual, wiki_json, wiki_at) "
                               "VALUES(?,?,?,?,0,?,?)", (series_id, 77, json.dumps(anilist) if anilist else None, timeutil.now_iso(),
                                                         json.dumps(wiki) if wiki else None, timeutil.now_iso()))
        return series_id

    def synopsis(self, series_id):
        return self.client.get(f"/api/series/{series_id}/sheet").json()["series"]

    def test_function_never_falls_back_to_another_language(self):
        from app import enrich
        self.assertEqual(enrich.synopsis(self.WIKI, self.ANILIST, "fr")["text"], "Résumé en français.")
        self.assertEqual(enrich.synopsis(self.WIKI, self.ANILIST, "en")["text"], "A demo story.")
        missing = enrich.synopsis(None, self.ANILIST, "fr")
        self.assertEqual((missing["text"], missing["lang"], missing["other"]), (None, "fr", "en"))
        self.assertEqual(enrich.synopsis(None, None, "fr")["other"], None)
        self.assertEqual(enrich.synopsis(self.WIKI, None, "xx")["lang"], "fr")  # valeur inconnue → français

    def test_french_by_default_then_english_after_setting(self):
        self.assertEqual(self.client.get("/api/settings").json()["content_language"], "fr")
        series_id = self.cache(None, self.ANILIST)
        series = self.synopsis(series_id)
        self.assertEqual((series["synopsis"], series["synopsis_lang"], series["synopsis_other"]), (None, "fr", "en"))
        info = self.client.get(f"/api/series/{series_id}/info").json()
        self.assertIsNone(info["synopsis"]["text"])
        self.assertEqual(self.client.put("/api/settings", json={"content_language": "en"}, headers=H).status_code, 200)
        series = self.synopsis(series_id)
        self.assertEqual((series["synopsis"], series["synopsis_source"], series["synopsis_lang"]), ("A demo story.", "AniList", "en"))

    def test_english_setting_hides_french_text(self):
        self.client.put("/api/settings", json={"content_language": "en"}, headers=H)
        series = self.synopsis(self.cache(self.WIKI, None))
        self.assertEqual((series["synopsis"], series["synopsis_other"]), (None, "fr"))

    def test_invalid_language_is_rejected(self):
        self.assertEqual(self.client.put("/api/settings", json={"content_language": "de"}, headers=H).status_code, 422)
