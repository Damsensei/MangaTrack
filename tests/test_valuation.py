"""Payé réel vs valeur actuelle estimée, barème par catégorie, relevés de prix polis
(robots.txt, refus, cache, jamais MangaCollec ni Google), Google Books et mode magasin.
Aucun appel réseau : openers simulés, base isolée (fixtures)."""
import io
import json
import time
import urllib.error
import urllib.parse
from types import SimpleNamespace
from unittest import mock

from app import connectors, db, pricing, timeutil, valuation
from tests.test_features import Base, H

PRODUCT = """<script type="application/ld+json">{{"@type":"Product","name":"{name}","isbn":"{isbn}",
  "image":"https://img.example/p.jpg","offers":{{"@type":"Offer","url":"https://a.example/p/{isbn}",
  "price":"{price}","priceCurrency":"EUR","availability":"https://schema.org/InStock"}}}}</script>"""
SHOP_A = {"id": "shopa", "name": "Boutique A", "condition": "neuf", "url": "https://a.example/s?q={isbn}", "auto": False,
          "preview": "jsonld", "browser_ua": False, "search_url": "https://a.example/s?q={query}"}
SHOP_B = {"id": "shopb", "name": "Boutique B", "condition": "neuf", "url": "https://b.example/s?q={isbn}", "auto": False,
          "preview": "jsonld", "browser_ua": False, "search_url": "https://b.example/s?q={query}"}
MANGACOLLEC = {"id": "mangacollec", "name": "MangaCollec", "condition": "neuf", "url": "https://www.mangacollec.com/s?q={isbn}",
               "auto": False, "preview": "jsonld", "browser_ua": False, "search_url": "https://www.mangacollec.com/s?q={query}"}
GOOGLE = {"id": "gg", "name": "Via Google", "condition": "neuf", "url": "https://www.google.com/search?q=site%3Ax.fr+{isbn}",
          "auto": False, "preview": "", "browser_ua": False, "search_url": "https://www.google.com/search?q={query}"}
VINTED = {"id": "occasion-x", "name": "Occasion X", "condition": "occasion", "url": "https://www.vinted.fr/catalog?search_text={query}",
          "auto": False, "preview": "vinted", "browser_ua": False}


class Resp(io.BytesIO):
    status = 200

    def __init__(self, body, url="https://a.example/"):
        super().__init__(body.encode() if isinstance(body, str) else body)
        self._url = url

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeWeb:
    """Opener simulé : robots.txt et pages par hôte ; garde la trace de chaque requête."""

    def __init__(self, robots=None, pages=None, errors=None, delay=0.0):
        self.robots, self.pages, self.errors, self.delay = robots or {}, pages or {}, errors or {}, delay
        self.calls = []

    def __call__(self, request, timeout):
        url = request.full_url
        self.calls.append((url, dict(request.header_items()), timeout))
        host = urllib.parse.urlparse(url).netloc
        if self.delay:
            time.sleep(self.delay)
        if url.endswith("/robots.txt"):
            if host not in self.robots:
                raise urllib.error.HTTPError(url, 404, "absent", {}, None)
            return Resp(self.robots[host], url)
        if host in self.errors:
            raise urllib.error.HTTPError(url, self.errors[host], "refus", {}, None)
        return Resp(self.pages.get(host, "<html>rien</html>"), url)

    def hosts(self):
        return {urllib.parse.urlparse(url).netloc for url, _, _ in self.calls}


def no_network(*args, **kwargs):
    raise AssertionError("appel réseau inattendu")


class ValuationBase(Base):
    def setUp(self):
        super().setUp()
        self.polite = pricing.Polite(delay=0)
        with db.session() as connection:
            db.set_setting(connection, "shops", [SHOP_A, SHOP_B, MANGACOLLEC, GOOGLE, VINTED])
            self.isbn = {r["id"]: r["isbn"] for r in connection.execute("SELECT id, isbn FROM volumes")}

    def enable(self, *ids):
        for connector_id in ids:
            connectors.set_enabled(connector_id, True)  # consentement explicite

    def value(self, **params):
        response = self.client.get("/api/valuation", params=params)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()


class CategoryTests(ValuationBase):
    def cat(self, type_title="Manga", edition_title=None, series_title="Série"):
        return SimpleNamespace(types={"t": type_title}, series={"s": {"type_id": "t", "title": series_title}},
                               editions={"e": {"series_id": "s", "title": edition_title}})

    def test_category_from_type_edition_and_series(self):
        cases = [
            (("Manga", None, "Naruto"), "poche"),
            (("Manga", "Perfect Edition", "Naruto"), "grand_format"),
            (("Manga", "Édition Deluxe", "Berserk"), "kanzenban"),
            (("Manga", "Kanzenban", "Dragon Ball"), "kanzenban"),
            (("Manga", "Collector", "One Piece"), "collector"),
            (("Manga", "Édition limitée", "One Piece"), "collector"),
            (("Manga", "Coffret", "Naruto"), "coffret"),
            (("Roman", None, "Re:Zero"), "light_novel"),
            (("Guidebook", None, "Naruto - Databook"), "artbook"),
            (("Manga", None, "Naruto - Artbook"), "artbook"),
            (("Manhwa", None, "Solo Leveling"), "manhwa"),
            (("Manhua", None, "X"), "manhwa"),
            (("BD", None, "Astérix"), "bd"),
            (("Global Manga", None, "Radiant"), "poche"),
        ]
        for (type_title, edition_title, series_title), expected in cases:
            with self.subTest(edition=edition_title, type=type_title):
                cat = self.cat(type_title, edition_title, series_title)
                self.assertEqual(valuation.category(cat, {"edition_id": "e"}), expected)

    def test_reference_is_fixed_and_not_editable(self):
        before = self.value()
        self.assertEqual(before["by_source"]["bareme"]["count"], 4)  # 4 tomes possédés, aucun prix connu
        self.assertEqual(before["estimated_value"], round(4 * db.DEFAULT_SETTINGS["price_reference"]["poche"], 2))
        self.assertEqual(before["reference_date"], valuation.REFERENCE_DATE)
        # Une ancienne interface qui envoie encore le barème : champ ignoré, valeur inchangée.
        r = self.client.put("/api/settings", headers=H, json={"price_reference": {"poche": 8}, "price_default": 1})
        self.assertEqual(r.status_code, 200, r.text)
        with db.session() as connection:  # même un barème resté en base n'est plus lu
            db.set_setting(connection, "price_reference", {"poche": 8})
        after = self.value()
        self.assertEqual(after["estimated_value"], before["estimated_value"])
        self.assertEqual(after["reference_date"], valuation.REFERENCE_DATE)


class PrioritySourceTests(ValuationBase):
    def test_shop_then_googlebooks_then_reference_never_mangacollec(self):
        now = timeutil.now_iso()
        with db.session() as connection:
            rows = [("v-n1", "shopa", "neuf", 7.60, 1, "https://a.example/p", "ok", now),
                    ("v-n2", "mangacollec", "neuf", 99.0, 1, "https://www.mangacollec.com/x", "ok", now),  # jamais retenu
                    ("v-n3", "occasion-x", "occasion", 2.0, 1, "https://www.vinted.fr/items/1", "ok", now),     # occasion : non
                    ("v-o1", "shopb", "neuf", 50.0, None, "https://b.example/p", "refuse", now)]          # pas un prix
            connection.executemany("INSERT INTO prices(volume_id, shop, condition, price, in_stock, url, status, fetched_at) VALUES(?,?,?,?,?,?,?,?)", rows)
            for volume_id, price in (("v-n1", 1.0), ("v-n2", 6.99)):
                connection.execute("INSERT INTO book_info(isbn, status, price, currency, payload, fetched_at) VALUES(?,?,?,?,?,?)",
                                   (self.isbn[volume_id], "ok", price, "EUR", "{}", now))
        result = self.value(group="categorie")
        # v-n3 et v-o1 : aucun prix propre ni tarif BnF de catégorie relevé → barème.
        reference = db.DEFAULT_SETTINGS["price_reference"]["poche"]
        self.assertEqual(result["estimated_value"], round(7.60 + 6.99 + 2 * reference, 2))
        self.assertEqual({k: v["count"] for k, v in result["by_source"].items()},
                         {"boutique": 1, "manuel": 0, "editeur": 0, "googlebooks": 1, "estimation": 0, "bareme": 2})
        self.assertEqual(result["unknown"], 2)
        self.assertEqual(result["coverage"], 50)
        detail = self.client.get("/api/volumes/v-n1/prices").json()
        self.assertEqual((detail["valuation"]["source"], detail["valuation"]["price"]), ("boutique:shopa", 7.6))
        self.assertEqual(self.client.get("/api/volumes/v-n2/prices").json()["valuation"]["source"], "googlebooks")
        self.assertEqual(self.client.get("/api/volumes/v-n3/prices").json()["valuation"]["source"], "bareme:poche")
        self.assertEqual(self.client.get("/api/volumes/v-o1/prices").json()["valuation"]["source"], "bareme:poche")

    def test_paid_is_unchanged_and_never_mixed_with_value(self):
        self.client.post("/api/ledger", headers=H, json={"kind": "achat", "amount": 6.5, "booked_on": "2026-03-02",
                                                         "label": "t.1", "volume_id": "v-n1"})
        self.client.post("/api/ledger", headers=H, json={"kind": "port", "amount": 3, "booked_on": "2026-03-02",
                                                         "label": "port groupé"})
        ledger_paid = self.client.get("/api/ledger").json()["totals"]["paid"]
        stats_before = self.client.get("/api/stats").json()["finance"]["paid"]
        budget_before = self.client.get("/api/budget/overview?month=2026-03").json()
        with db.session() as connection:
            connection.execute("INSERT INTO prices(volume_id, shop, condition, price, in_stock, url, status, fetched_at) VALUES('v-n1','shopa','neuf',12.0,1,'https://a.example','ok',?)",
                               (timeutil.now_iso(),))
        result = self.value(group="serie")
        self.assertEqual(result["paid_total"], ledger_paid)
        self.assertEqual(ledger_paid, 9.5)
        groups = {g["key"]: g for g in result["groups"]}
        self.assertEqual(groups["s-naruto"]["paid"], 6.5)
        self.assertEqual(groups["non_rattache"]["paid"], 3.0)  # port sans tome : payé, aucune valeur
        self.assertEqual(groups["non_rattache"]["value"], 0)
        stats = self.client.get("/api/stats").json()["finance"]
        self.assertEqual(stats["paid"], stats_before)
        self.assertEqual(stats["valuation"]["paid"], stats_before)
        self.assertEqual(stats["estimated_value"], result["estimated_value"])
        budget = self.client.get("/api/budget/overview?month=2026-03").json()
        self.assertEqual((budget["paid"], budget["collection"]["paid_recorded"]),
                         (budget_before["paid"], budget_before["collection"]["paid_recorded"]))
        self.assertEqual(budget["valuation"]["paid"], ledger_paid)
        self.assertEqual(budget["estimated_value"], result["estimated_value"])
        self.assertNotEqual(budget["estimated_value"], budget_before["estimated_value"])  # le relevé compte
        series_scope = self.client.get("/api/stats?series=s-ongoing").json()["finance"]
        self.assertEqual(series_scope["valuation"]["owned"], 1)  # v-o1 seulement

    def test_groups_by_publisher_and_invalid_group(self):
        result = self.value(group="editeur")
        self.assertEqual([g["label"] for g in result["groups"]], ["Kana"])
        self.assertEqual(self.client.get("/api/valuation?group=autre").status_code, 422)


class ShopScanTests(ValuationBase):
    def volume(self, volume_id="v-n1"):
        return {"id": volume_id, "isbn": self.isbn[volume_id], "number": 1, "series": "Naruto"}

    def test_robots_refusal_403_and_no_mangacollec_or_google(self):
        self.enable("shops")
        isbn = self.isbn["v-n1"]
        web = FakeWeb(robots={"a.example": "User-agent: *\nDisallow: /s"}, errors={"b.example": 403})
        with db.session() as connection:
            shop_list = db.get_setting(connection, "shops")
        rows = {r["shop"]: r for r in pricing.shop_prices(self.volume(), shop_list, refresh=True, opener=web, polite=self.polite)}
        self.assertEqual(set(rows), {"shopa", "shopb", "gg"})   # ni MangaCollec ni occasion
        self.assertEqual(rows["shopa"]["status"], "refuse")
        self.assertIn("robots.txt", rows["shopa"]["detail"])
        self.assertEqual(rows["shopb"]["status"], "refuse")
        self.assertEqual(rows["shopb"]["url"], f"https://b.example/s?q={isbn}")  # lien direct proposé
        self.assertEqual(rows["gg"]["status"], "refuse")
        self.assertTrue(rows["gg"]["url"].startswith("https://www.google.com/"))
        self.assertNotIn(f"https://a.example/s?q={isbn}", [u for u, _, _ in web.calls])  # page interdite non lue
        self.assertEqual(web.hosts(), {"a.example", "b.example"})  # aucune requête mangacollec ni google
        for url, headers, timeout in web.calls:
            self.assertTrue(headers["User-agent"].startswith("MangaTrack"))
            self.assertLessEqual(timeout, pricing.TIMEOUT)
            self.assertFalse({"Referer", "Cookie", "Sec-ch-ua"} & set(headers))

    def test_price_found_cached_and_failure_keeps_previous_price(self):
        self.enable("shops")
        isbn = self.isbn["v-n1"]
        web = FakeWeb(pages={"a.example": PRODUCT.format(name="Naruto tome 1", isbn=isbn, price="7.20"),
                             "b.example": "<html>aucun résultat</html>"})
        with db.session() as connection:
            shop_list = [SHOP_A, SHOP_B]
            db.set_setting(connection, "shops", shop_list)
        rows = {r["shop"]: r for r in pricing.shop_prices(self.volume(), shop_list, refresh=False, opener=web, polite=self.polite)}
        self.assertEqual((rows["shopa"]["status"], rows["shopa"]["price"], rows["shopa"]["in_stock"]), ("ok", 7.2, 1))
        self.assertEqual(rows["shopb"]["status"], "introuvable")
        count = len(web.calls)
        again = pricing.shop_prices(self.volume(), shop_list, refresh=False, opener=web, polite=self.polite)
        self.assertEqual(len(web.calls), count)  # cache en base : aucune nouvelle requête
        self.assertTrue(all(r["cached"] for r in again))
        broken = FakeWeb(errors={"a.example": 429, "b.example": 403})
        pricing.shop_prices(self.volume(), shop_list, refresh=True, opener=broken, polite=pricing.Polite(delay=0))
        with db.session() as connection:
            row = connection.execute("SELECT status, price FROM prices WHERE volume_id='v-n1' AND shop='shopa'").fetchone()
        self.assertEqual((row["status"], row["price"]), ("ok", 7.2))  # un refus n'efface pas le prix relevé
        self.assertEqual(self.value()["by_source"]["boutique"]["count"], 1)

    def test_disabled_connectors_make_no_request_and_refresh_route(self):
        with mock.patch("urllib.request.urlopen", side_effect=no_network), mock.patch.object(pricing, "_network", no_network):
            detail = self.client.get("/api/volumes/v-n1/prices?refresh=1").json()
            self.assertTrue(all(r["status"] == "desactive" for r in detail["shops"]))
            self.assertEqual(detail["googlebooks"]["status"], "desactive")
            self.assertEqual(self.client.post("/api/prices/refresh", headers=H, json={"series_id": "s-naruto"}).status_code, 409)
        self.enable("shops")
        web = FakeWeb(pages={"a.example": PRODUCT.format(name="Naruto 1", isbn=self.isbn["v-n1"], price="7.20")})
        with mock.patch.object(pricing, "_network", lambda request, timeout, redirects=False: web(request, timeout)), \
                mock.patch.object(pricing, "public_url", lambda url: True), mock.patch.object(pricing, "_spawn", lambda run: run()), \
                mock.patch.object(pricing, "POLITE", pricing.Polite(delay=0)):
            r = self.client.post("/api/prices/refresh", headers=H, json={"series_id": "s-naruto"})
            self.assertEqual(r.status_code, 202, r.text)
            self.assertEqual(r.json()["volume_ids"][:3], ["v-n1", "v-n2", "v-n3"])  # possédés d'abord
            status = self.client.get("/api/prices/refresh").json()
        self.assertFalse(status["running"])
        self.assertEqual(status["done"], status["total"])
        self.assertNotIn("www.mangacollec.com", web.hosts())
        self.assertEqual(self.client.post("/api/prices/refresh", headers=H, json={}).status_code, 422)
        too_many = {"volume_ids": [f"v{i}" for i in range(pricing.MAX_REFRESH + 1)]}
        self.assertEqual(self.client.post("/api/prices/refresh", headers=H, json=too_many).status_code, 422)

    def test_domain_delay(self):
        clock, slept = [100.0], []
        polite = pricing.Polite(delay=2.0, clock=lambda: clock[0], sleep=slept.append)
        polite.wait("a.example")
        polite.wait("a.example")
        polite.wait("b.example")
        self.assertEqual(slept, [2.0])


class GoogleBooksTests(ValuationBase):
    PAYLOAD = {"totalItems": 1, "items": [{"volumeInfo": {
        "title": "Naruto", "subtitle": "Tome 1", "publisher": "Kana", "publishedDate": "2002-03-01",
        "description": "<p>Naruto est un jeune ninja.</p>", "canonicalVolumeLink": "https://books.google.com/x"},
        "saleInfo": {"country": "FR", "listPrice": {"amount": 6.85, "currencyCode": "EUR"},
                     "retailPrice": {"amount": 6.5, "currencyCode": "EUR"}}}]}

    def test_summary_price_cache_and_valuation(self):
        calls = []

        def opener(request, timeout):
            calls.append(request)
            return Resp(json.dumps(self.PAYLOAD))
        isbn = self.isbn["v-n2"]
        with mock.patch("urllib.request.urlopen", side_effect=no_network), mock.patch.object(pricing, "_network", no_network):
            self.assertEqual(pricing.googlebooks(isbn, refresh=True)["status"], "desactive")  # désactivé : aucun appel
        self.enable("googlebooks")
        card = pricing.googlebooks(isbn, refresh=False, opener=opener)
        self.assertEqual((card["status"], card["title"], card["publisher"], card["published"]),
                         ("ok", "Naruto Tome 1", "Kana", "2002-03-01"))
        self.assertEqual((card["price"], card["price_kind"]), (6.85, "listPrice"))
        self.assertEqual(card["description"], "Naruto est un jeune ninja.")
        self.assertIn("q=isbn%3A" + isbn, calls[0].full_url)
        self.assertIn("googleapis.com/books/v1/volumes", calls[0].full_url)
        self.assertTrue(calls[0].get_header("User-agent").startswith("MangaTrack"))
        pricing.googlebooks(isbn, refresh=False, opener=opener)
        self.assertEqual(len(calls), 1)  # cache 30 jours
        detail = self.client.get("/api/volumes/v-n2/prices").json()
        self.assertEqual((detail["valuation"]["source"], detail["valuation"]["price"]), ("googlebooks", 6.85))
        self.assertEqual(detail["googlebooks"]["title"], "Naruto Tome 1")

    def test_non_euro_price_ignored_and_quota_refusal(self):
        status, card = pricing.parse_googlebooks({"items": [{"volumeInfo": {"title": "X"},
                                                             "saleInfo": {"listPrice": {"amount": 9, "currencyCode": "USD"}}}]})
        self.assertEqual((status, card["price"]), ("ok", None))
        self.assertEqual(pricing.parse_googlebooks({"totalItems": 0})[0], "introuvable")

        def quota(request, timeout):
            raise urllib.error.HTTPError(request.full_url, 429, "quota", {}, None)
        found = pricing.fetch_googlebooks("9782505000000", opener=quota)
        self.assertEqual(found["status"], "refuse")
        self.assertNotIn("key=", found["detail"])


class StoreSearchTests(ValuationBase):
    def test_search_returns_products_limited_and_cached(self):
        self.enable("shops")
        products = "".join(PRODUCT.format(name=f"Frieren tome {i}", isbn=f"97820000000{i:02d}", price="7.45") for i in range(1, 9))
        web = FakeWeb(pages={"a.example": products}, errors={"b.example": 403})
        result = pricing.search("Frieren", opener=web, polite=self.polite)
        by_shop = {r["shop"]: r for r in result["results"]}
        self.assertEqual(set(by_shop), {"shopa", "shopb"})  # ni MangaCollec, ni Google, ni boutique sans search_url
        self.assertEqual(by_shop["shopa"]["status"], "ok")
        self.assertEqual(len(by_shop["shopa"]["results"]), pricing.SEARCH_RESULTS)
        first = by_shop["shopa"]["results"][0]
        self.assertEqual((first["title"], first["price"], first["isbn"]), ("Frieren tome 1", 7.45, "9782000000001"))
        self.assertEqual(by_shop["shopa"]["url_recherche"], "https://a.example/s?q=Frieren")
        self.assertEqual((by_shop["shopb"]["status"], by_shop["shopb"]["url_recherche"]), ("refuse", "https://b.example/s?q=Frieren"))
        count = len(web.calls)
        pricing.search("Frieren", opener=web, polite=self.polite)
        self.assertEqual(len(web.calls), count + 1)  # shopa en cache ; le refus est retenté (robots.txt en cache)
        self.assertNotIn("www.mangacollec.com", web.hosts())

    def test_search_route_disabled_isbn_and_time_budget(self):
        with mock.patch("urllib.request.urlopen", side_effect=no_network), mock.patch.object(pricing, "_network", no_network):
            r = self.client.get("/api/shops/search", params={"q": "Dandadan"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(all(item["status"] == "desactive" and item["url_recherche"] for item in r.json()["results"]))
        self.assertEqual(self.client.get("/api/shops/search").status_code, 422)
        self.enable("shops")
        slow = FakeWeb(delay=0.6)
        started = time.monotonic()
        result = pricing.search("", isbn="978-2-505-00000-1", wanted={"shopa"}, opener=slow, polite=self.polite, budget=0.3)
        self.assertLess(time.monotonic() - started, 0.6)
        self.assertEqual(result["terms"], "9782505000001")
        self.assertEqual([(r["shop"], r["status"], r["detail"]) for r in result["results"]], [("shopa", "erreur", "Délai dépassé.")])


class PoliteNetworkTests(ValuationBase):
    """Lot 2 de l'audit 2026-12 : robots.txt RFC 9309, redirections revérifiées, garde SSRF."""

    def test_robots_rfc9309_wildcards_longest_match_and_groups(self):
        robots = pricing.Robots("""
# commentaire
User-agent: *
Disallow: /*?q=
Disallow: /prive
Allow: /prive/public$
Disallow: /*.pdf$

User-agent: MangaTrack
User-agent: autre
Disallow: /mt-interdit
""")
        ua, other = "MangaTrack/4.0 (+https://example)", "Mozilla/5.0"
        self.assertFalse(robots.can_fetch(other, "https://s.example/catalog?q=naruto"))   # joker « * »
        self.assertTrue(robots.can_fetch(other, "https://s.example/catalog"))
        self.assertFalse(robots.can_fetch(other, "https://s.example/prive/x"))
        self.assertTrue(robots.can_fetch(other, "https://s.example/prive/public"))         # règle la plus longue
        self.assertFalse(robots.can_fetch(other, "https://s.example/prive/public/x"))      # « $ » = fin de chemin
        self.assertFalse(robots.can_fetch(other, "https://s.example/doc.pdf"))
        self.assertTrue(robots.can_fetch(other, "https://s.example/doc.pdf?x=1"))
        # Groupe nommé : il remplace « * » pour cet agent (pas de cumul).
        self.assertTrue(robots.can_fetch(ua, "https://s.example/catalog?q=naruto"))
        self.assertFalse(robots.can_fetch(ua, "https://s.example/mt-interdit/1"))
        tie = pricing.Robots("User-agent: *\nDisallow: /a\nAllow: /a\n")
        self.assertTrue(tie.can_fetch(other, "https://s.example/a"))                      # égalité : Allow
        self.assertTrue(pricing.Robots("User-agent: *\nDisallow:\n").can_fetch(other, "https://s.example/x"))
        self.assertFalse(pricing.Robots(everything=False).can_fetch(other, "https://s.example/"))

    def test_wildcard_disallow_is_respected_end_to_end(self):
        web = FakeWeb(robots={"a.example": "User-agent: *\nDisallow: /*?q="},
                      pages={"a.example": PRODUCT.format(name="Naruto 1", isbn="9782505000001", price="7.20")})
        got = pricing.polite_get("https://a.example/s?q=9782505000001", opener=web, polite=self.polite)
        self.assertEqual((got["status"], got["detail"]), ("refuse", "Refusé par robots.txt."))
        self.assertEqual([u for u, _, _ in web.calls], ["https://a.example/robots.txt"])  # page jamais lue

    def test_redirect_rechecks_robots_of_target_host(self):
        calls = []

        def network(request, timeout):
            url = request.full_url
            calls.append(url)
            if url == "https://a.example/robots.txt":
                raise urllib.error.HTTPError(url, 404, "absent", {}, None)
            if url == "https://b.example/robots.txt":
                return Resp("User-agent: *\nDisallow: /fiche", url)
            if url.startswith("https://a.example/"):
                raise urllib.error.HTTPError(url, 302, "ailleurs", {"Location": "https://b.example/fiche/1"}, None)
            raise AssertionError(f"page interdite lue : {url}")
        got = pricing.polite_get("https://a.example/s?q=1", opener=network, polite=self.polite)
        self.assertEqual((got["status"], got["url"]), ("refuse", "https://b.example/fiche/1"))
        self.assertEqual(calls, ["https://a.example/robots.txt", "https://a.example/s?q=1", "https://b.example/robots.txt"])

    def test_redirect_to_excluded_host_and_redirect_loop(self):
        def to_mangacollec(request, timeout):
            if request.full_url.endswith("/robots.txt"):
                raise urllib.error.HTTPError(request.full_url, 404, "absent", {}, None)
            raise urllib.error.HTTPError(request.full_url, 301, "x", {"Location": "https://www.mangacollec.com/x"}, None)
        got = pricing.polite_get("https://a.example/s", opener=to_mangacollec, polite=self.polite)
        self.assertEqual((got["status"], got["detail"]), ("refuse", "Source exclue des relevés de prix."))

        def loop(request, timeout):
            if request.full_url.endswith("/robots.txt"):
                raise urllib.error.HTTPError(request.full_url, 404, "absent", {}, None)
            raise urllib.error.HTTPError(request.full_url, 302, "x", {"Location": "/s"}, None)
        got = pricing.polite_get("https://a.example/s", opener=loop, polite=self.polite)
        self.assertEqual((got["status"], got["detail"]), ("erreur", "Trop de redirections."))

    def test_public_url_guard(self):
        resolve = lambda ip: (lambda host, port, type=0: [(2, 1, 6, "", (ip, port))])  # noqa: E731
        self.assertTrue(pricing.public_url("https://shop.example/x", resolver=resolve("93.184.216.34")))
        for ip in ("127.0.0.1", "10.0.0.8", "192.168.1.20", "169.254.169.254", "::1", "fd00::1"):
            self.assertFalse(pricing.public_url("https://shop.example/x", resolver=resolve(ip)), ip)
        self.assertFalse(pricing.public_url("file:///etc/passwd"))
        self.assertFalse(pricing.public_url("https://u:p@shop.example/"))
        # Sans opener (réseau réel), une adresse non publique n'est ni lue ni interrogée pour robots.txt.
        with mock.patch.object(pricing, "_network", no_network):
            got = pricing.polite_get("https://127.0.0.1/admin", polite=self.polite)
        self.assertEqual(got["status"], "refuse")

    def test_shop_url_problem(self):
        self.assertIsNone(pricing.shop_url_problem("https://www.bdfugue.com/s?q={isbn}"))
        self.assertIsNone(pricing.shop_url_problem("https://93.184.216.34/s"))
        for url in ("http://shop.example/s", "https://localhost/s", "https://box.lan/s", "https://192.168.0.1/s", "https://nas/s"):
            self.assertIsNotNone(pricing.shop_url_problem(url), url)

    def test_isbn_search_flags_exact_match(self):
        self.enable("shops")
        products = (PRODUCT.format(name="Frieren tome 1", isbn="9782000000001", price="7.45")
                    + PRODUCT.format(name="Frieren tome 2", isbn="9782000000002", price="6.10"))
        web = FakeWeb(pages={"a.example": products})
        result = pricing.search("", isbn="9782000000001", wanted={"shopa"}, opener=web, polite=self.polite)
        items = result["results"][0]["results"]
        self.assertEqual([(r["isbn"], r["match"]) for r in items], [("9782000000001", True), ("9782000000002", False)])
        count = len(web.calls)
        pricing.search("", isbn="9782000000001", wanted={"shopa"}, opener=web, polite=self.polite)
        self.assertEqual(len(web.calls), count)                     # cache 6 h
        pricing.search("", isbn="9782000000001", wanted={"shopa"}, opener=web, polite=self.polite, refresh=True)
        self.assertEqual(len(web.calls), count + 1)                 # refresh : page relue (robots.txt en cache)


class SinglePriceTests(ValuationBase):
    """Lot 3 de l'audit 2026-12 : une seule cascade de prix, la même valeur partout (R11/T3)."""

    def test_same_value_everywhere_with_manual_price_and_copy(self):
        now = timeutil.now_iso()
        with db.session() as connection:
            connection.execute("INSERT INTO prices(volume_id, shop, condition, price, in_stock, url, status, fetched_at) "
                               "VALUES('v-n1','shopa','neuf',7.60,1,'https://a.example/p','ok',?)", (now,))
            connection.execute("INSERT INTO book_info(isbn, status, price, currency, payload, fetched_at) VALUES(?,?,?,?,?,?)",
                               (self.isbn["v-n2"], "ok", 6.99, "EUR", "{}", now))
            edition_o = connection.execute("SELECT edition_id FROM volumes WHERE id='v-o1'").fetchone()[0]
            # Prix saisi pour l'édition : prioritaire sur Google Books, ignoré jusqu'ici par la valorisation.
            connection.execute("INSERT INTO edition_prices VALUES(?, 9.10)", (edition_o,))
            connection.execute("INSERT INTO book_info(isbn, status, price, currency, payload, fetched_at) VALUES(?,?,?,?,?,?)",
                               (self.isbn["v-o1"], "ok", 5.00, "EUR", "{}", now))
            connection.execute("INSERT INTO copies(volume_id, status, created_at) VALUES('v-n1','possede',?)", (now,))
        worth = self.value()["estimated_value"]
        data = self.client.get("/api/data").json()
        stats = self.client.get("/api/stats").json()
        library = round(sum(e["value_new"] for e in data["editions"]), 2)
        self.assertEqual(worth, round(2 * 7.60 + 6.99 + 9.10 + db.DEFAULT_SETTINGS["price_reference"]["poche"], 2))
        self.assertEqual(library, worth)                                  # en-tête de la bibliothèque
        self.assertEqual(stats["collection"]["value_new"], worth)         # tuile Stats › Finances
        self.assertEqual(data["stats"]["totals"]["value_new"], worth)
        volumes = {v["id"]: v for v in data["volumes"]}
        self.assertEqual((volumes["v-o1"]["price_new"], volumes["v-o1"]["price_source"]), (9.10, "manuel"))
        detail = self.client.get("/api/volumes/v-o1/prices").json()["valuation"]
        self.assertEqual((detail["price"], detail["source_kind"]), (9.10, "manuel"))
        self.assertEqual(self.value()["by_source"]["manuel"]["count"], 1)
