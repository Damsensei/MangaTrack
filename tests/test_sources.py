"""Sources 4.1 : liens Amazon (ASIN), MangaUpdates, repli AniList et casting, liens externes,
concordance MangaCollec, capture de prix par le navigateur, favori et partage PWA.
Aucun appel réseau : openers simulés, base isolée (fixtures)."""
import json
import urllib.error
import urllib.parse
from pathlib import Path
from unittest import mock

import sqlite3
from contextlib import closing

from app import capture, config, connectors, db, enrich, mangaupdates, migrations, overrides, pricing, references, shops
from tests.test_features import Base, H, Response

AMAZON = {"id": "amazon", "name": "Amazon", "condition": "neuf", "url": "https://www.amazon.fr/s?k={isbn}",
          "buy_url": "https://www.amazon.fr/dp/{asin}"}
AMAZON_OLD = {**AMAZON, "buy_url": "https://www.amazon.fr/dp/{isbn10}"}
OTHER_ISBN10 = {"id": "autre", "name": "Autre", "condition": "neuf", "url": "https://autre.example/s?q={isbn}",
                "buy_url": "https://autre.example/p/{isbn10}"}

MU_SEARCH = {"total_hits": 3, "results": [
    {"record": {"series_id": 11, "title": "Sousou no Frieren dj - Fern", "type": "Doujinshi", "year": "2024",
                "url": "https://www.mangaupdates.com/series/dj"}, "hit_title": "Naruto"},
    {"record": {"series_id": 22, "title": "Naruto", "type": "Manga", "year": "1999", "bayesian_rating": 7.9,
                "rating_votes": 3000, "url": "https://www.mangaupdates.com/series/abc/naruto",
                "genres": [{"genre": "Action"}, {"genre": "Shounen"}]}, "hit_title": "Naruto"},
    {"record": {"series_id": 33, "title": "Naruto Gaiden", "type": "Manga", "year": "2015"}, "hit_title": "Naruto Gaiden"},
]}
MU_DETAIL = {"series_id": 22, "title": "Naruto", "url": "https://www.mangaupdates.com/series/abc/naruto", "year": "1999",
             "bayesian_rating": 7.92, "rating_votes": 3012, "status": "72 Volumes (Complete)", "completed": True,
             "genres": [{"genre": "Action"}, {"genre": "Shounen"}],
             "authors": [{"name": "KISHIMOTO Masashi", "type": "Author"}, {"name": "KISHIMOTO Masashi", "type": "Artist"}]}


def anilist_media(staff=3, characters=30):
    return {"id": 30011, "siteUrl": "https://anilist.co/manga/30011", "status": "FINISHED", "averageScore": 87,
            "meanScore": 88, "stats": {"scoreDistribution": [{"score": 90, "amount": 100}, {"score": 80, "amount": 50}]},
            "genres": ["Action"],
            "tags": [{"name": "Shounen", "category": "Demographic", "rank": 20, "isMediaSpoiler": False},
                     {"name": "Ninja", "category": "Theme-Other", "rank": 95, "isMediaSpoiler": False}],
            "staff": {"edges": [{"role": "Story & Art", "node": {"id": i, "siteUrl": f"https://anilist.co/staff/{i}",
                                 "name": {"full": f"Auteur {i}", "native": None}, "image": {"medium": None}}}
                                for i in range(staff)]},
            "characters": {"edges": [{"role": "MAIN" if i < 2 else "SUPPORTING",
                                      "node": {"id": i, "siteUrl": f"https://anilist.co/character/{i}",
                                               "name": {"full": f"Perso {i}", "native": None},
                                               "image": {"medium": f"https://s4.anilist.co/c/{i}.png"}}}
                                     for i in range(characters)]}}


class FakeApi:
    """Opener simulé pour MangaUpdates et AniList ; enregistre chaque requête."""

    def __init__(self, search=None, detail=None, media=None, fail=None):
        self.search, self.detail, self.media, self.fail = search or MU_SEARCH, detail or MU_DETAIL, media, fail
        self.calls = []

    def __call__(self, request, timeout):
        url = request.full_url
        body = json.loads(request.data) if request.data else None
        self.calls.append((url, request.get_method(), body, dict(request.header_items())))
        if self.fail:
            raise urllib.error.HTTPError(url, self.fail, "erreur", {}, None)
        if url.endswith("/series/search"):
            return Response(json.dumps(self.search).encode())
        if "/series/" in url:
            return Response(json.dumps(self.detail).encode())
        if "graphql.anilist.co" in url:
            return Response(json.dumps({"data": {"Media": self.media or anilist_media()}}).encode())
        raise AssertionError(f"requête inattendue : {url}")


def no_network(*args, **kwargs):
    raise AssertionError("appel réseau inattendu")


class SourcesBase(Base):
    def setUp(self):
        super().setUp()
        self._delay = mangaupdates.DELAY
        mangaupdates.DELAY = 0
        self._throttle = mock.patch.object(enrich, "_throttle", lambda: None)
        self._throttle.start()

    def tearDown(self):
        mangaupdates.DELAY = self._delay
        self._throttle.stop()
        super().tearDown()

    def row(self, series_id="s-naruto"):
        return references.series_row(series_id)


class AmazonLinkTests(SourcesBase):
    def buy(self, shop, **volume):
        return shops.links({"series": "X", "number": 1, **volume}, [shop])[0]

    def test_asin_first_then_isbn10_then_search(self):
        self.assertEqual(self.buy(AMAZON, isbn="9782505088288", asin="B0ASIN0001")["buy_url"], "https://www.amazon.fr/dp/B0ASIN0001")
        self.assertEqual(self.buy(AMAZON, isbn="9782505088288")["buy_url"], "https://www.amazon.fr/dp/2505088284")
        # ISBN 979 : pas d'ISBN-10 ; sans ASIN, seulement la recherche par ISBN
        link = self.buy(AMAZON, isbn="9791032712345")
        self.assertIsNone(link["buy_url"])
        self.assertEqual(link["url"], "https://www.amazon.fr/s?k=9791032712345")
        self.assertEqual(self.buy(AMAZON, isbn="9791032712345", asin="b0cxyz1234")["buy_url"], "https://www.amazon.fr/dp/B0CXYZ1234")
        self.assertIsNone(self.buy(AMAZON, isbn=None)["buy_url"])
        self.assertIsNone(self.buy(AMAZON, isbn="9791032712345", asin="pas un asin")["buy_url"])

    def test_saved_isbn10_template_prefers_asin_on_amazon_only(self):
        self.assertEqual(self.buy(AMAZON_OLD, isbn="9791032712345", asin="B0CXYZ1234")["buy_url"], "https://www.amazon.fr/dp/B0CXYZ1234")
        self.assertEqual(self.buy(AMAZON_OLD, isbn="9782505088288")["buy_url"], "https://www.amazon.fr/dp/2505088284")
        self.assertEqual(self.buy(OTHER_ISBN10, isbn="9782505088288", asin="B0CXYZ1234")["buy_url"], "https://autre.example/p/2505088284")
        self.assertIsNone(self.buy(OTHER_ISBN10, isbn="9791032712345", asin="B0CXYZ1234")["buy_url"])

    def test_volume_shops_route_uses_stored_asin(self):
        with db.session() as connection:
            connection.execute("UPDATE volumes SET asin='B0TESTASIN', isbn='9791032712345' WHERE id='v-n1'")
        links = {l["id"]: l for l in self.client.get("/api/volumes/v-n1/shops").json()["links"]}
        self.assertEqual(links["amazon"]["buy_url"], "https://www.amazon.fr/dp/B0TESTASIN")


class MangaUpdatesTests(SourcesBase):
    def test_disabled_by_default_and_no_network(self):
        self.assertFalse(connectors.is_enabled("mangaupdates"))
        with mock.patch("urllib.request.urlopen", no_network):
            result = self.client.get("/api/series/s-naruto/reference").json()
        self.assertFalse(result["available"])
        self.assertIsNone(result["rating"])
        self.assertIn("Aucune source", result["reason"])

    def test_best_match_alternate_title_year_and_doujinshi(self):
        best, score = mangaupdates.best_match("Naruto", MU_SEARCH["results"])
        self.assertEqual(best["record"]["series_id"], 22)
        self.assertEqual(score, 1.0)
        french = [{"record": {"series_id": 5, "title": "Kusuriya no Hitorigoto", "year": "2017"},
                   "hit_title": "Les carnets de l'apothicaire"}]
        self.assertEqual(mangaupdates.best_match("Les Carnets de l'apothicaire", french)[0]["record"]["series_id"], 5)
        self.assertIsNone(mangaupdates.best_match("Berserk", MU_SEARCH["results"])[0])
        frieren = [{"record": {"series_id": 7, "title": "Sousou no Frieren", "type": "Manga", "year": "2020"},
                    "hit_title": "Funeral Frieren"},
                   {"record": {"series_id": 8, "title": "Sousou no Frieren Anthology", "type": "Manga", "year": "2023"},
                    "hit_title": "Sousou no Frieren Anthology"}]
        self.assertEqual(mangaupdates.best_match("Frieren", frieren, year=2021)[0]["record"]["series_id"], 7)
        two = [{"record": {"series_id": 1, "title": "Monster", "year": "2030"}, "hit_title": "Monster"},
               {"record": {"series_id": 2, "title": "Monster", "year": "1994"}, "hit_title": "Monster"}]
        self.assertEqual(mangaupdates.best_match("Monster", two, year=2001)[0]["record"]["series_id"], 2)

    def test_status_and_demographic(self):
        self.assertEqual(mangaupdates.status_code("15 Volumes (Hiatus)"), "pause")
        self.assertEqual(mangaupdates.status_code("3 Volumes (Ongoing)"), "en_cours")
        self.assertEqual(mangaupdates.status_code("72 Volumes", completed=True), "termine")
        self.assertEqual(mangaupdates.demographic_hint(["Action", "Shounen"]), "shonen")
        self.assertIsNone(mangaupdates.demographic_hint(["Shounen", "Seinen"]))  # ambigu
        self.assertEqual(mangaupdates.demographic_hint(["Josei"]), "josei")

    def test_reference_fetch_credit_cache_and_refresh(self):
        connectors.set_enabled("mangaupdates", True)  # consentement explicite
        api = FakeApi()
        result = references.series_reference(self.row(), opener=api)
        self.assertEqual((result["source"], result["rating"], result["votes"]), ("mangaupdates", 7.92, 3012))
        self.assertEqual(result["credit"], "Données : MangaUpdates")
        self.assertEqual(result["url"], "https://www.mangaupdates.com/series/abc/naruto")
        self.assertEqual((result["status"], result["status_label"]), ("termine", "Terminé"))
        self.assertEqual(result["demographic_hint"], "shonen")
        self.assertIn("Shounen", result["genres"])
        self.assertEqual([c[1] for c in api.calls], ["POST", "GET"])
        self.assertEqual(api.calls[0][2]["search"], "Naruto")
        self.assertTrue(api.calls[0][3]["User-agent"].startswith("MangaTrack"))
        with mock.patch("urllib.request.urlopen", no_network):  # cache
            again = self.client.get("/api/series/s-naruto/reference").json()
        self.assertEqual(again["rating"], 7.92)
        references.series_reference(self.row(), refresh=True, opener=api)
        self.assertEqual(len(api.calls), 4)
        # hors ligne (détection démographique) : cache seulement
        offline = references.series_reference(self.row(), offline=True, opener=no_network)
        self.assertEqual(offline["demographic_hint"], "shonen")

    def test_not_found_is_cached_and_error_keeps_previous(self):
        connectors.set_enabled("mangaupdates", True)
        api = FakeApi(search={"results": []})
        result = references.series_reference(self.row(), opener=api)
        self.assertFalse(result["available"])
        calls = len(api.calls)
        references.series_reference(self.row(), opener=api)
        self.assertEqual(len(api.calls), calls)  # « introuvable » mis en cache
        references.series_reference(self.row("s-ongoing"), opener=FakeApi(search={"results": [
            {"record": {"series_id": 9, "title": "Saint Seiya - Les Chevaliers"}, "hit_title": "Saint Seiya - Les Chevaliers"}]}))
        failing = references.series_reference(self.row("s-ongoing"), refresh=True, opener=FakeApi(fail=503))
        self.assertTrue(failing["available"])
        self.assertEqual(failing["rating"], 7.92)
        self.assertIn("MangaUpdates : HTTP 503", failing["errors"])

    def test_disabling_hides_cached_reference(self):
        connectors.set_enabled("mangaupdates", True)
        references.series_reference(self.row(), opener=FakeApi())
        connectors.set_enabled("mangaupdates", False)
        self.assertFalse(references.series_reference(self.row(), opener=no_network)["available"])


class AniListTests(SourcesBase):
    def setUp(self):
        super().setUp()
        with db.session() as connection:
            connection.execute("INSERT INTO series_info(series_id, anilist_id, anilist_at) VALUES('s-naruto', 30011, ?)",
                               ("2999-01-01T00:00:00",))

    def test_fallback_rating_demographic_without_rank_filter(self):
        connectors.set_enabled("anilist", True)
        api = FakeApi()
        result = self.client.get("/api/series/s-naruto/reference").json() if False else \
            references.series_reference(self.row(), opener=api)
        self.assertEqual((result["source"], result["rating"], result["votes"]), ("anilist", 8.7, 150))
        self.assertEqual(result["credit"], "Données : AniList")
        self.assertEqual(result["demographic_hint"], "shonen")  # tag « Demographic » de rang 20 retenu
        self.assertEqual(result["status"], "termine")
        self.assertEqual(api.calls[0][2]["variables"], {"id": 30011})

    def test_mangaupdates_first_then_anilist_when_absent(self):
        connectors.set_enabled("anilist", True)
        connectors.set_enabled("mangaupdates", True)
        self.assertEqual(references.series_reference(self.row(), opener=FakeApi())["source"], "mangaupdates")
        result = references.series_reference(self.row("s-ongoing"), opener=FakeApi(search={"results": []}))
        self.assertNotEqual(result["source"], "mangaupdates")

    def test_casting_local_authors_and_anilist_limited_to_25(self):
        without = self.client.get("/api/series/s-naruto/casting").json()
        self.assertEqual(without["authors"], [{"name": "Masashi Kishimoto", "role": "Auteur"}])
        self.assertEqual((without["staff"], without["characters"], without["source"]), ([], [], None))
        connectors.set_enabled("anilist", True)
        result = references.casting("s-naruto", opener=FakeApi())
        self.assertEqual(len(result["characters"]), 25)
        self.assertEqual(result["characters"][0], {"name": "Perso 0", "native": None, "role": "MAIN",
                                                   "image": "https://s4.anilist.co/c/0.png",
                                                   "url": "https://anilist.co/character/0"})
        self.assertEqual(result["staff"][0]["role"], "Story & Art")
        self.assertEqual(result["source"], "anilist")
        with mock.patch("urllib.request.urlopen", no_network):
            cached = self.client.get("/api/series/s-naruto/casting").json()
        self.assertEqual(len(cached["characters"]), 25)
        self.assertEqual(self.client.get("/api/series/inconnue/casting").status_code, 404)

    def test_anilist_disabled_makes_no_call(self):
        with mock.patch("urllib.request.urlopen", no_network):
            self.assertFalse(references.series_reference(self.row())["available"])
            self.assertEqual(references.casting("s-naruto")["staff"], [])


class ExternalLinksTests(SourcesBase):
    def test_search_links_without_network(self):
        with mock.patch("urllib.request.urlopen", no_network):
            result = self.client.get("/api/series/s-naruto/external-links").json()
        links = {l["id"]: l for l in result["links"]}
        self.assertEqual(links["mangacollec"]["url"], "https://www.mangacollec.com/series/s-naruto")
        self.assertEqual(links["manga-sanctuary"]["kind"], "recherche")
        self.assertIn("keywords=Naruto", links["manga-sanctuary"]["url"])
        self.assertIn("Lien seulement", links["manga-sanctuary"]["note"])
        self.assertIn("RechTexte=978", links["bedetheque"]["url"])  # recherche par ISBN
        self.assertIn("q=Naruto", links["manga-news"]["url"])
        self.assertEqual(links["mangaupdates"]["kind"], "recherche")
        self.assertEqual(links["anilist"]["kind"], "recherche")
        self.assertTrue(all(l["url"].startswith("https://") for l in result["links"]))

    def test_mangacollec_link_only_when_active(self):
        connectors.set_enabled("mangacollec", False)
        ids = [l["id"] for l in self.client.get("/api/series/s-naruto/external-links").json()["links"]]
        self.assertNotIn("mangacollec", ids)


class ConcordanceTests(SourcesBase):
    def test_identical_then_correction_differs(self):
        result = self.client.get("/api/series/s-naruto/concordance").json()
        self.assertTrue(result["available"])
        self.assertTrue(result["identical"], [f for f in result["fields"] if not f["same"]])
        self.assertEqual(result["source"], "mangacollec")
        self.assertIn("isbn", {f["field"] for f in result["fields"]})
        overrides.write("series", "s-naruto", "title", "Naruto (corrigé)")
        overrides.write("volume", "v-n2", "isbn", "9780000000001")
        result = self.client.get("/api/series/s-naruto/concordance").json()
        self.assertFalse(result["identical"])
        diff = {f["field"]: f for f in result["fields"] if not f["same"]}
        self.assertEqual((diff["title"]["local"], diff["title"]["remote"]), ("Naruto (corrigé)", "Naruto"))
        self.assertEqual(diff["isbn"]["id"], "v-n2")
        self.assertEqual(result["differences"], 2)

    def test_unavailable_when_inactive_or_local(self):
        connectors.set_enabled("mangacollec", False)
        result = self.client.get("/api/series/s-naruto/concordance").json()
        self.assertFalse(result["available"])
        self.assertIn("inactif", result["reason"])
        self.assertEqual(self.client.get("/api/series/nope/concordance").status_code, 404)


class CaptureTests(SourcesBase):
    def prices(self):
        with db.session() as connection:
            return [dict(r) for r in connection.execute("SELECT * FROM prices")]

    def isbn(self, volume_id="v-n1"):
        with db.session() as connection:
            return connection.execute("SELECT isbn FROM volumes WHERE id=?", (volume_id,)).fetchone()[0]

    def test_get_capture_redirects_to_front_without_writing(self):
        before = self.prices()
        url = "https://www.bdfugue.com/naruto-tome-1-9782505088288"
        r = self.client.get("/capture", params={"url": url, "title": "Naruto T01", "price": "6,99 €", "currency": "eur",
                                                "isbn": "", "shop": ""}, follow_redirects=False)
        self.assertEqual(r.status_code, 303)
        location = r.headers["location"]
        self.assertTrue(location.startswith("/#/capture?"))
        params = dict(urllib.parse.parse_qsl(location.split("?", 1)[1]))
        self.assertEqual(params, {"url": url, "title": "Naruto T01", "price": "6.99", "currency": "EUR",
                                  "isbn": "9782505088288", "shop": "bdfugue"})
        self.assertEqual(self.prices(), before)

    def test_share_target_text_and_amazon_asin(self):
        r = self.client.get("/capture", params={"title": "Frieren", "text": "Regarde https://www.amazon.fr/dp/B0CXYZ1234?tag=x"},
                            follow_redirects=False)
        params = dict(urllib.parse.parse_qsl(r.headers["location"].split("?", 1)[1]))
        self.assertEqual((params["asin"], params["shop"]), ("B0CXYZ1234", "amazon"))
        self.assertTrue(params["url"].startswith("https://www.amazon.fr/dp/"))
        bad = self.client.get("/capture", params={"url": "javascript:alert(1)", "price": "5000"}, follow_redirects=False)
        self.assertEqual(bad.headers["location"], "/#/capture?")

    def test_capture_without_session_relaunches_once_then_login(self):
        self.client.cookies.clear()
        r = self.client.get("/capture", params={"url": "https://www.fnac.com/a1", "price": "7"}, follow_redirects=False)
        self.assertEqual(r.status_code, 200)
        self.assertIn('http-equiv="refresh"', r.text)
        self.assertIn("_r=1", r.text)
        self.assertNotIn("<script", r.text)
        again = self.client.get("/capture", params={"url": "https://www.fnac.com/a1", "_r": "1"}, follow_redirects=False)
        self.assertEqual((again.status_code, again.headers["location"]), (303, "/login"))
        self.assertEqual(self.client.get("/api/capture/bookmarklet").status_code, 401)

    def test_post_capture_records_validated_price(self):
        isbn = self.isbn()
        r = self.client.post("/api/prices/capture", headers=H, json={
            "isbn": isbn, "shop": "fnac", "price": 6.99, "url": "https://www.fnac.com/a123/Naruto-T01"})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual((r.json()["source"], r.json()["volume_id"], r.json()["condition"]), ("capture", "v-n1", "neuf"))
        row = [p for p in self.prices() if p["shop"] == "fnac"][0]
        self.assertEqual((row["volume_id"], row["price"], row["status"]), ("v-n1", 6.99, "ok"))
        self.assertEqual(row["source"], "capture")
        with db.session() as connection:
            self.assertIsNone(db.get_meta(connection, "price_captures"))  # plus de journal temporaire (v12)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM price_history WHERE shop='fnac'").fetchone()[0], 1)
        by_volume = self.client.post("/api/prices/capture", headers=H, json={
            "volume_id": "v-n2", "price": 4.5, "url": "https://www.vinted.fr/items/42", "condition": "occasion"})
        self.assertEqual((by_volume.status_code, by_volume.json()["shop"]), (201, "vinted"))

    def test_post_capture_rejections(self):
        isbn = self.isbn()
        base = {"isbn": isbn, "price": 6.99, "url": "https://www.fnac.com/a1"}
        cases = [({"url": "http://www.fnac.com/a1"}, 422), ({"url": "https://evil.example/fnac.com"}, 422),
                 ({"url": "https://www.mangacollec.com/volumes/x"}, 422), ({"price": 0}, 422), ({"price": 1000}, 422),
                 ({"shop": "amazon"}, 422), ({"isbn": "9789999999999"}, 404), ({"isbn": None}, 422)]
        for change, status in cases:
            with self.subTest(change=change):
                r = self.client.post("/api/prices/capture", headers=H, json={**base, **change})
                self.assertEqual(r.status_code, status, r.text)
        self.assertEqual(self.client.post("/api/prices/capture", json=base).status_code, 403)  # sans X-Requested-With
        self.assertEqual([p for p in self.prices() if p["shop"] == "fnac"], [])

    def test_bookmarklet_code(self):
        result = self.client.get("/api/capture/bookmarklet").json()
        code = result["bookmarklet"]
        self.assertTrue(code.startswith("javascript:(function(){"))
        self.assertIn('"http://testserver"+\'/capture?\'', code)
        self.assertIn("application/ld+json", code)
        self.assertIn("gtin13", code)
        self.assertIn("product:price:amount", code)
        self.assertIn("window.open", code)
        self.assertNotIn("fetch(", code)
        self.assertNotIn("%", code)
        self.assertNotIn("\n", code)

    def test_manifest_share_target(self):
        manifest = json.loads((Path(__file__).parent.parent / "app" / "static" / "manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertEqual(manifest["share_target"], {"action": "/capture", "method": "GET",
                                                    "params": {"title": "title", "text": "text", "url": "url"}})

    def test_price_parsing(self):
        self.assertEqual(capture.parse_price("1 234,50"), None)
        self.assertEqual(capture.parse_price("12,50 €"), 12.5)
        self.assertEqual(capture.parse_price("1.234,50"), None)
        self.assertEqual(capture.parse_price("7.2"), 7.2)
        self.assertEqual(capture.parse_price("abc"), None)


class MigrationV12Tests(SourcesBase):
    def test_v12_on_a_v11_copy_adds_source_and_takes_over_capture_log(self):
        with db.session() as connection:
            connection.executemany(
                "INSERT INTO prices(volume_id, shop, condition, price, in_stock, url, status, fetched_at) VALUES(?,?,?,?,?,?,?,?)",
                [("v-n1", "fnac", "neuf", 6.99, None, "https://www.fnac.com/a1", "ok", "2026-11-30T10:00:00"),
                 ("v-n2", "fnac", "neuf", 7.5, None, "https://www.fnac.com/a2", "ok", "2026-11-30T11:00:00"),
                 ("v-n3", "bdfugue", "neuf", 6.9, 1, "https://www.bdfugue.com/x", "ok", "2026-11-29T09:00:00")])
            connection.commit()
            # Retour à l'état v11 : pas de colonne source, journal temporaire des captures.
            connection.execute("ALTER TABLE prices DROP COLUMN source")
            log = [{"volume_id": "v-n1", "shop": "fnac", "condition": "neuf", "price": 6.99, "url": "https://www.fnac.com/a1",
                    "at": "2026-11-30T10:00:00"},
                   {"volume_id": "v-n2", "shop": "fnac", "condition": "neuf", "price": 7.0, "url": "https://www.fnac.com/a2",
                    "at": "2026-11-29T08:00:00"}]  # relevé remplacé depuis : pas une capture
            db.set_meta(connection, "price_captures", json.dumps(log))
            connection.execute("UPDATE meta SET value='11' WHERE key='schema_version'")
            connection.commit()
            prices_before = [tuple(r) for r in connection.execute("SELECT * FROM prices ORDER BY volume_id")]
            report = migrations.apply(connection, config.DB_PATH)
            self.assertEqual(report["applied"], list(range(12, migrations.LATEST + 1)))  # v12 puis les suivantes
            self.assertTrue(Path(report["backup"]).name.startswith("pre-migration-v11-"))
            sources = dict(connection.execute("SELECT volume_id, source FROM prices").fetchall())
            self.assertEqual(sources, {"v-n1": "capture", "v-n2": None, "v-n3": None})
            self.assertEqual([tuple(r)[:8] for r in connection.execute("SELECT * FROM prices ORDER BY volume_id")], prices_before)
            self.assertIsNone(db.get_meta(connection, "price_captures"))
            migrations._v12(connection)  # idempotente
            self.assertEqual(migrations.apply(connection, config.DB_PATH)["applied"], [])
        backups = list((config.DATA_DIR / "backups").glob("pre-migration-v11-*.db"))
        self.assertEqual(len(backups), 1)
        with closing(sqlite3.connect(backups[0])) as copy:
            self.assertNotIn("source", {r[1] for r in copy.execute("PRAGMA table_info(prices)")})
            self.assertIsNotNone(copy.execute("SELECT value FROM meta WHERE key='price_captures'").fetchone())

    def test_automatic_readings_are_marked_releve(self):
        with db.session() as connection:
            pricing._store_shop(connection, "v-n1", {"shop": "bdfugue", "price": 6.9, "in_stock": 1,
                                                     "url": "https://www.bdfugue.com/x", "status": "ok",
                                                     "checked_at": "2026-11-30T10:00:00"})
            self.assertEqual(connection.execute("SELECT source FROM prices WHERE volume_id='v-n1'").fetchone()[0], "releve")
