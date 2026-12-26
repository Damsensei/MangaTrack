"""Prix éditeur officiels (BnF, app/bnf.py) : lecture UNIMARC, cache et durées de validité,
connecteur désactivé = aucun réseau, place dans la cascade des prix, routes et migration v15.
Aucun appel réseau : opener simulé, base isolée (fixtures)."""
from datetime import timedelta
from unittest import mock

from app import bnf, catalog, config, connectors, db, migrations, pricing, timeutil
from tests.test_features import Base, H
from tests.test_valuation import FakeWeb, no_network

ISBN = "9782505117438"


def record(isbn, price="7,10 EUR", title="Boruto", part="18"):
    sub_price = f'<mxc:subfield code="d">{price}</mxc:subfield>' if price else ""
    return ('<srw:record><srw:recordData><mxc:record>'
            f'<mxc:datafield tag="010" ind1=" " ind2=" "><mxc:subfield code="a">{isbn}</mxc:subfield>'
            '<mxc:subfield code="b">br.</mxc:subfield>' + sub_price + '</mxc:datafield>'
            f'<mxc:datafield tag="200" ind1="1" ind2=" "><mxc:subfield code="a">{title}</mxc:subfield>'
            f'<mxc:subfield code="h">{part}</mxc:subfield></mxc:datafield>'
            '</mxc:record></srw:recordData></srw:record>')


def response(*records):
    return ('<?xml version="1.0"?><srw:searchRetrieveResponse xmlns:srw="http://www.loc.gov/zing/srw/">'
            f'<srw:numberOfRecords>{len(records)}</srw:numberOfRecords><srw:records>{"".join(records)}'
            '</srw:records></srw:searchRetrieveResponse>')


class ParseTests(Base):
    def test_price_formats(self):
        self.assertEqual(bnf.parse_price("7,10 EUR"), 7.1)
        self.assertEqual(bnf.parse_price("Br. : 6.95 €"), 6.95)
        self.assertIsNone(bnf.parse_price("12 USD"))
        self.assertIsNone(bnf.parse_price(""))

    def test_record_matching_isbn_with_price(self):
        xml = response(record("978-2-505-00000-1", "99 EUR"), record("978-2-505-11743-8"))
        status, card = bnf.parse_records(xml, ISBN)
        self.assertEqual((status, card["price"], card["currency"]), ("ok", 7.1, "EUR"))
        self.assertEqual(card["title"], "Boruto — 18")

    def test_record_without_price_or_other_isbn(self):
        self.assertEqual(bnf.parse_records(response(record(ISBN, price=None)), ISBN)[0], "introuvable")
        self.assertEqual(bnf.parse_records(response(record("9780000000002")), ISBN), ("introuvable", None))

    def test_query_uses_official_sru(self):
        url = bnf.query_url("978-2-505-11743-8")
        self.assertTrue(url.startswith("https://catalogue.bnf.fr/api/SRU?"))
        self.assertIn("9782505117438", url)


class FetchTests(Base):
    def setUp(self):
        super().setUp()
        self.polite = pricing.Polite(delay=0)
        self.web = FakeWeb(pages={"catalogue.bnf.fr": response(record(ISBN))})

    def test_bnf_is_a_base_source_always_enabled(self):
        self.assertTrue(connectors.is_enabled("bnf"))  # actif dès l'installation, sans réglage
        with self.assertRaises(ValueError):
            connectors.set_enabled("bnf", False)
        self.assertEqual(self.client.put("/api/connectors/bnf", headers=H, json={"enabled": False}).status_code, 422)
        self.assertTrue(connectors.is_enabled("bnf"))

    def test_cache_only_mode_never_calls_the_network(self):
        found = bnf.official_price(ISBN, refresh=None, opener=no_network, polite=self.polite)
        self.assertEqual(found["status"], "non_releve")

    def test_price_read_once_and_kept(self):
        found = bnf.official_price(ISBN, opener=self.web, polite=self.polite)
        self.assertEqual((found["status"], found["price"]), ("ok", 7.1))
        calls = len(self.web.calls)
        with db.session() as connection:  # un an plus tard : toujours pas relu (relevé une seule fois)
            old = (timeutil.now() - timedelta(days=400)).isoformat()
            connection.execute("UPDATE official_prices SET fetched_at=? WHERE isbn=?", (old, ISBN))
        again = bnf.official_price(ISBN, opener=no_network, polite=self.polite)
        self.assertEqual((again["price"], again["cached"]), (7.1, True))
        self.assertEqual(len(self.web.calls), calls)
        with db.session() as connection:  # seule une erreur est retentée, après un jour
            connection.execute("UPDATE official_prices SET status='erreur' WHERE isbn=?", (ISBN,))
        bnf.official_price(ISBN, opener=self.web, polite=self.polite)
        self.assertGreater(len(self.web.calls), calls)

    def test_error_never_replaces_a_known_price(self):
        bnf.official_price(ISBN, opener=self.web, polite=self.polite)
        failing = FakeWeb(errors={"catalogue.bnf.fr": 503})
        found = bnf.official_price(ISBN, refresh=True, opener=failing, polite=self.polite)
        self.assertIn(found["status"], ("erreur", "refuse"))
        with db.session() as connection:
            row = connection.execute("SELECT status, price FROM official_prices WHERE isbn=?", (ISBN,)).fetchone()
        self.assertEqual((row["status"], row["price"]), ("ok", 7.1))

    def test_manual_price_refresh_does_not_query_bnf(self):
        # La BnF est relevée seule (planificateur) : le relevé des prix lancé à la main ne l'interroge pas.
        with db.session() as connection:
            volume_id = next(iter(catalog.Catalog(connection).volumes))
        with mock.patch.object(bnf, "official_price", side_effect=AssertionError("BnF interrogée")):
            pricing.refresh_volumes([volume_id], opener=no_network, polite=self.polite)

    def test_status_route(self):
        bnf.official_price(ISBN, opener=self.web, polite=self.polite)
        state = self.client.get("/api/prices/official/status").json()
        self.assertEqual((state["enabled"], state["known"], state["running"]), (True, 1, False))


def set_official(connection, volume_id, price, status="ok"):
    isbn = catalog.isbn_key(catalog.Catalog(connection).volumes[volume_id]["isbn"])
    connection.execute("INSERT OR REPLACE INTO official_prices(isbn, status, price, currency, fetched_at) VALUES(?,?,?,?,?)",
                       (isbn, status, price, "EUR", timeutil.now_iso()))
    return isbn


class CategoryTariffTests(Base):
    """Le prix BnF est relevé par catégorie (catégories du barème × éditeur), une seule fois, sur
    quelques tomes témoins ; chaque tome de la catégorie s'appuie sur ce tarif."""
    LABEL = "tarif BnF Manga poche · Kana"

    def test_category_tariff_applies_to_every_tome_of_the_category(self):
        with db.session() as connection:
            set_official(connection, "v-n1", 6.85)
            set_official(connection, "v-o1", 7.25)
            isbn = catalog.isbn_key(catalog.Catalog(connection).volumes["v-o2"]["isbn"])
            connection.execute("INSERT INTO book_info(isbn, status, price, currency, payload, fetched_at) VALUES(?,?,?,?,?,?)",
                               (isbn, "ok", 9.99, "EUR", "{}", timeutil.now_iso()))
        volumes = {v["id"]: v for v in self.client.get("/api/data").json()["volumes"]}
        # Médiane des témoins (6,85 et 7,25) pour tous les tomes poche Kana, témoins compris.
        for volume_id in ("v-n1", "v-n2", "v-n3", "v-o1", "v-o3"):
            self.assertEqual((volumes[volume_id]["price_new"], volumes[volume_id]["price_source"]), (7.05, self.LABEL), volume_id)
        # Un prix propre au tome (Google Books) reste prioritaire.
        self.assertEqual((volumes["v-o2"]["price_new"], volumes["v-o2"]["price_source"]), (9.99, "googlebooks"))
        valuation = self.client.get("/api/volumes/v-n3/prices").json()["valuation"]
        self.assertEqual((valuation["source_kind"], valuation["price"], valuation["label"]), ("editeur", 7.05, self.LABEL))

    def test_witnesses_are_few_recent_and_read_only_once(self):
        with db.session() as connection:
            cat = catalog.Catalog(connection)
            isbn = {vid: catalog.isbn_key(v["isbn"]) for vid, v in cat.volumes.items()}
            pending = bnf.pending_isbns(connection)
        poche_isbns = {isbn[v] for v in ("v-n1", "v-n2", "v-n3", "v-o1", "v-o2", "v-o3")}
        poche = [i for i in pending if i in poche_isbns]
        # 3 témoins : le plus récent de chaque édition d'abord, jamais un tome à paraître.
        self.assertEqual(poche, [isbn["v-o2"], isbn["v-n3"], isbn["v-o1"]])
        with db.session() as connection:
            for volume_id in ("v-o2", "v-n3"):
                set_official(connection, volume_id, 7.0)
            set_official(connection, "v-o1", None, status="introuvable")
            # Il manque un témoin : un autre tome est pris ; un tome déjà lu n'est jamais relu.
            self.assertIn(isbn["v-n2"], bnf.pending_isbns(connection))
            set_official(connection, "v-n2", 7.2)
            self.assertFalse(set(bnf.pending_isbns(connection)) & poche_isbns)  # catégorie complète : plus rien
        state = self.client.get("/api/prices/official/status").json()
        row = next(r for r in state["tariffs"] if r["category"] == "poche")
        self.assertEqual((row["publisher"], row["price"], row["samples"]), ("Kana", 7.0, 3))


class MigrationV15Tests(Base):
    def test_v15_on_a_v14_base_keeps_data_and_is_idempotent(self):
        with db.session() as connection:
            connection.execute("INSERT INTO local_possessions VALUES('v-o2', 1, ?)", (timeutil.now_iso(),))
            connection.execute("DROP TABLE official_prices")
            connection.execute("UPDATE meta SET value='14' WHERE key='schema_version'")
            connection.commit()
            before = migrations.inventory(connection)
            report = migrations.apply(connection, config.DB_PATH)
            self.assertEqual(report["applied"], [15])
            after = migrations.inventory(connection)
            self.assertEqual(after.pop("official_prices"), 0)
            self.assertEqual(before, after)
            migrations._v15(connection)
            self.assertEqual(migrations.apply(connection, config.DB_PATH)["applied"], [])


class VisitorHeadersTests(Base):
    """Relevé lancé par l'utilisateur : User-Agent et langue de son navigateur, jamais ses cookies."""
    UA = "Mozilla/5.0 (X11; Linux x86_64) Firefox/133.0"

    def test_user_triggered_fetch_sends_the_visitor_browser_headers(self):
        from app import shops
        seen = []

        def opener(request, timeout):
            seen.append(dict(request.header_items()))
            raise shops.urllib.error.URLError("hors ligne")
        token = shops.VISITOR.set(shops.visitor_headers(self.UA, "fr-FR,fr;q=0.8"))
        try:
            shops.preview_all([{"id": "a", "name": "A", "condition": "neuf", "url": "https://a.example/s", "preview": "jsonld",
                                "browser_ua": False}], opener=opener)
        finally:
            shops.VISITOR.reset(token)
        shops._fetch("https://a.example/s", opener=opener)  # hors requête : identité de l'application
        self.assertEqual(seen[0]["User-agent"], self.UA)
        self.assertEqual(seen[0]["Accept-language"], "fr-FR,fr;q=0.8")
        self.assertNotIn("Cookie", seen[0])
        self.assertEqual(seen[1]["User-agent"], config.USER_AGENT)

    def test_invalid_header_is_not_forwarded(self):
        from app import shops
        self.assertIsNone(shops.visitor_headers("x\r\nCookie: a=b"))
        self.assertIsNone(shops.visitor_headers(""))
        self.assertEqual(shops.visitor_headers(self.UA, "fr\nX"), {"User-Agent": self.UA})

    def test_middleware_sets_visitor_for_api_requests(self):
        from unittest import mock
        from app import shops
        connectors.set_enabled("shops", True)
        captured = []

        def fake(links, opener=None):
            captured.append(shops.VISITOR.get())
            return [{**l, "shop": l["id"], "status": "aucun", "results": [], "fetched_at": timeutil.now_iso()} for l in links]
        with mock.patch.object(shops, "preview_all", side_effect=fake):
            r = self.client.post("/api/search", headers={**H, "User-Agent": self.UA},
                                 json={"isbn": "9782505117438", "refresh": True})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(captured[0], {"User-Agent": self.UA})  # ni cookie ni autre en-tête
        self.assertIsNone(shops.VISITOR.get())
