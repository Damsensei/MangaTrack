"""Prix et valeur (navigateur réel) : mode magasin « En boutique », panneau tome « Prix et valeur »,
fiche série, Achats › Budget (payé réel vs valeur estimée), Paramètres (barème, recherche directe).

Aucun accès réseau réel : le serveur de test a ses connecteurs coupés (les boutiques répondent
`desactive`) et tout appel externe du navigateur est bloqué ; l'affichage des résultats et des refus
est vérifié avec des réponses simulées (`page.route`) de /api/shops/search et /api/volumes/*/prices.
Classe autonome (n'hérite pas des tests de test_e2e.BrowserTests) : seuls le serveur, les données
fictives et les outils sont réutilisés.

Lancement : E2E=1 python -m unittest tests.e2e.test_v4_prix -v
Captures : tests/e2e/screenshots/apres/prix/ (390, 768, 1440 px ; clair et sombre).
"""
import re
import unittest

from tests.e2e import test_e2e as base

SHOTS = base.SHOTS / "apres" / "prix"
H = {"X-Requested-With": "fetch"}
NOW = "2026-11-29T14:05:00+01:00"
SEARCH = re.compile(r"/api/shops/search")
PRICES = re.compile(r"/api/volumes/[^/?]+/prices")


def money(value):
    """Montant tel que l'affiche Intl fr-FR, comparé sans espaces (fines insécables comprises)."""
    return f"{value:,.2f}".replace(",", " ").replace(".", ",").replace(" ", "") + "€"


def flat(text):
    return re.sub(r"\s", "", text)


def shops_payload(term):
    return {"query": term, "isbn": None, "terms": term, "results": [
        {"shop": "bdfugue", "name": "BDfugue", "condition": "neuf", "status": "ok", "checked_at": NOW, "cached": False, "detail": None,
         "url_recherche": f"https://www.bdfugue.com/catalogsearch/result/?q={term}",
         "results": [{"title": "Tome simulé 3", "price": 7.2, "url": "https://www.bdfugue.com/produit-3", "image": None,
                      "in_stock": True, "isbn": None, "condition": "neuf"},
                     {"title": "Coffret simulé", "price": 21.6, "url": "https://www.bdfugue.com/coffret", "image": None,
                      "in_stock": False, "isbn": None, "condition": "neuf"}]},
        {"shop": "cultura", "name": "Cultura", "condition": "neuf", "status": "refuse", "results": [], "checked_at": NOW,
         "cached": False, "detail": "robots.txt", "url_recherche": f"https://www.cultura.com/search/results?search_query={term}"},
    ]}


def prices_payload(volume_id):
    return {"volume_id": volume_id, "isbn": "9782505088288", "owned": True,
            "valuation": {"price": 7.2, "source": "boutique:bdfugue", "source_kind": "boutique", "date": NOW,
                          "url": "https://www.bdfugue.com/produit-3", "category": "poche", "category_label": "Manga poche", "estimated": False},
            "shops": [{"shop": "bdfugue", "name": "BDfugue", "status": "ok", "price": 7.2, "url": "https://www.bdfugue.com/produit-3",
                       "in_stock": 1, "checked_at": NOW, "cached": True, "detail": None},
                      {"shop": "cultura", "name": "Cultura", "status": "refuse", "price": None, "url": "https://www.cultura.com/s?q=1",
                       "in_stock": None, "checked_at": NOW, "cached": False, "detail": "403"}],
            "googlebooks": {"status": "ok", "title": "Titre Google simulé", "publisher": "Éditeur simulé", "published": "2021-03-10",
                            "pages": 192, "description": "Résumé simulé du tome.", "price": None, "currency": None, "price_kind": None,
                            "url": "https://books.google.fr/books?id=simule", "checked_at": NOW, "cached": True, "detail": None},
            "bareme": {"category": "poche", "label": "Manga poche", "price": 7.5, "date": "2026-11-29", "estimated": True},
            "connectors": {"shops": True, "googlebooks": True}}


@unittest.skipUnless(base.os.getenv("E2E") == "1" and base.sync_playwright, "E2E=1 et Playwright requis")
class PrixBrowserTests(unittest.TestCase):
    # Serveur isolé, données fictives et outils de test_e2e.BrowserTests, sans ses 17 tests.
    setUpClass = classmethod(base.BrowserTests.setUpClass.__func__)
    tearDownClass = classmethod(base.BrowserTests.tearDownClass.__func__)
    seed = classmethod(base.BrowserTests.seed.__func__)
    open = base.BrowserTests.open
    settle = base.BrowserTests.settle
    assert_no_overflow = base.BrowserTests.assert_no_overflow
    assert_clean_view = base.BrowserTests.assert_clean_view
    STRAY_TEXT = base.BrowserTests.STRAY_TEXT

    def setUp(self):
        SHOTS.mkdir(parents=True, exist_ok=True)

    def finish(self, external, errors):
        self.assertEqual(external, [], "aucune requête externe ne doit partir du navigateur")
        self.assertEqual([e for e in errors if "favicon" not in e], [])

    def mock(self, page, refused_only=False):
        def search(route):
            term = re.search(r"[?&](?:q|isbn)=([^&]*)", route.request.url).group(1)
            payload = shops_payload(term)
            if refused_only:
                payload["results"] = payload["results"][1:]
            route.fulfill(json=payload)
        page.route(SEARCH, search)
        page.route(PRICES, lambda r: r.fulfill(json=prices_payload(r.request.url.split("/api/volumes/")[1].split("/")[0])))

    def series_of(self, context, volume_id):
        data = context.request.get("/api/data").json()
        volume = next(v for v in data["volumes"] if v["id"] == volume_id)
        return next(e["series_id"] for e in data["editions"] if e["id"] == volume["edition_id"])

    # ------------------------------------------------------------------ API réelle : connecteurs coupés, aucun réseau
    def test_real_api_without_network(self):
        context, page, external, errors = self.open(390, 844)
        try:
            api = context.request
            res = api.get("/api/shops/search?q=Lame").json()
            self.assertTrue(res["results"], "boutiques avec recherche directe par défaut")
            self.assertEqual({r["status"] for r in res["results"]}, {"desactive"})
            self.assertTrue(all(r["url_recherche"].startswith("https://") for r in res["results"]))
            # Magasin sans simulation : statut « Désactivé » et lien vers le site, verdict toujours affiché.
            page.goto("/#/magasin?isbn=9782505088288")  # ISBN fictif posé par seed() sur un tome manquant
            page.locator(".shop-verdict").wait_for()
            page.locator(".shopres[data-status=desactive]").first.wait_for()
            link = page.locator(".shopres[data-status=desactive] a", has_text="Voir sur le site").first
            self.assertIn("noopener", link.get_attribute("rel"))
            self.assertEqual(link.get_attribute("target"), "_blank")
            # Panneau tome sans simulation : barème (estimation), boutiques désactivées, bouton coupé.
            owned = self.store_owned
            sid = self.series_of(context, owned["id"])
            page.goto(f"/#/serie/{sid}/tome/{owned['id']}")
            block = page.locator(".sheet .tome-value")
            block.locator(".value-amount").wait_for()
            self.assertIn("estimation", block.inner_text())
            self.assertIn("Barème", block.inner_text())
            self.assertTrue(block.get_by_role("button", name="Relever les prix").is_disabled())
            # Date de sortie et ISBN (copiable) dans le descriptif du tome.
            panel = page.locator(".sheet .tome-panel")
            self.assertEqual(panel.locator("[data-testid=tome-isbn]").inner_text(), "9782723492607")
            self.assertTrue(panel.get_by_role("button", name="Copier l'ISBN").is_visible())
            self.assertNotEqual(panel.locator("[data-testid=tome-sortie]").inner_text().strip(), "")
            page.keyboard.press("Escape")
            # Fiche série : « Valeur estimée » à côté de « Payé » ; relevé refusé (409) avec message clair.
            page.goto(f"/#/serie/{sid}")
            page.locator(".serie-spend-item[data-tone=value]").wait_for()
            page.get_by_role("button", name="Relever les prix de la série").click()
            msg = page.locator(".serie-price-msg[data-tone=warn]")
            msg.wait_for()
            self.assertIn("Relevé impossible", msg.inner_text())
            self.assert_clean_view(page, "serie-valeur")
        finally:
            context.close()
        # Le 409 attendu (connecteurs coupés) est journalisé par Chromium comme ressource en échec : pas une erreur JS.
        self.finish(external, [e for e in errors if "status of 409" not in e])

    # ------------------------------------------------------------------ mode magasin
    def test_store_mode_results_refusal_and_cart(self):
        for width in (390, 1440):
            with self.subTest(width=width):
                context, page, external, errors = self.open(width, 900)
                page.set_default_timeout(8000)
                self.mock(page)
                try:
                    page.goto("/#/magasin")
                    self.settle(page)
                    # Titre hors collection : résultats et refus quand même.
                    page.fill("input[name=q]", "Titre inconnu ailleurs")
                    page.keyboard.press("Enter")
                    page.get_by_role("heading", name="Pas dans votre collection").wait_for()
                    ok = page.locator(".shopres[data-shop=bdfugue]")
                    ok.locator(".shopres-item").first.wait_for()
                    self.assertEqual(ok.locator(".shopres-item").count(), 2)
                    self.assertIn("En stock", ok.inner_text())
                    self.assertIn("Indisponible", ok.inner_text())
                    first = ok.locator(".shopres-item a.shopres-title").first
                    self.assertEqual(first.get_attribute("href"), "https://www.bdfugue.com/produit-3")
                    self.assertIn("noopener", first.get_attribute("rel"))
                    self.assertEqual(ok.get_by_role("button", name=re.compile("panier")).count(), 0, "pas de panier hors collection")
                    refused = page.locator(".shopres[data-shop=cultura]")
                    self.assertIn("Refusé par le site", refused.inner_text())
                    self.assertTrue(refused.locator("a", has_text="Voir sur le site").get_attribute("href").startswith("https://www.cultura.com/"))
                    # ISBN d'un tome manquant : verdict immédiat, ajout au panier au prix trouvé.
                    page.fill("input[name=q]", "9782505088288")
                    page.keyboard.press("Enter")
                    page.locator(".shop-verdict[data-verdict=manquant]").wait_for()
                    page.locator(".shopres-head", has_text="ISBN 9782505088288").wait_for()
                    page.locator(".shopres[data-shop=bdfugue] .shopres-item").first.get_by_role("button").click()
                    price = page.locator(".cart-line .shop-price").first
                    price.wait_for()
                    self.assertEqual(price.input_value(), "7,2")
                    page.locator("[data-testid=panier-total]").wait_for()
                    self.assertEqual(flat(page.locator("[data-testid=panier-total]").inner_text()), money(7.2))
                    self.assert_clean_view(page, f"magasin-{width}")
                    page.locator(".shop-online").screenshot(path=str(SHOTS / f"test-magasin-{width}.png"))
                    page.get_by_role("button", name="Vider").click()
                finally:
                    context.close()
                self.finish(external, errors)

    # ------------------------------------------------------------------ panneau tome (simulé)
    def test_volume_panel_price_block(self):
        context, page, external, errors = self.open(390, 844)
        page.set_default_timeout(8000)
        self.mock(page)
        try:
            owned = self.store_owned
            page.goto(f"/#/serie/{self.series_of(context, owned['id'])}/tome/{owned['id']}")
            block = page.locator(".sheet .tome-value")
            block.locator(".value-google").wait_for()
            self.assertEqual(flat(block.locator("[data-testid=valeur-tome]").inner_text()), money(7.2))
            text = block.inner_text()
            for expected in ("prix observé", "Boutique BDfugue", "Refusé par le site", "Titre Google simulé", "Éditeur simulé"):
                self.assertIn(expected, text)
            self.assertIn("noopener", block.locator(".value-shop[data-status=refuse] a").get_attribute("rel"))
            # Relever : refresh=1 demandé au serveur.
            seen = []
            page.on("request", lambda r: seen.append(r.url) if PRICES.search(r.url) else None)
            block.get_by_role("button", name="Relever les prix").click()
            page.get_by_text("Prix relevés.").wait_for()
            self.assertTrue(any("refresh=1" in u for u in seen), seen)
            self.assert_no_overflow(page, "tome-prix")
        finally:
            context.close()
        self.finish(external, errors)

    # ------------------------------------------------------------------ budget (API réelle)
    def test_budget_paid_vs_estimated_value(self):
        context, page, external, errors = self.open(1440, 900)
        page.set_default_timeout(8000)
        try:
            api = context.request.get("/api/valuation?group=categorie").json()
            page.goto("/#/achats/budget")
            card = page.locator("[data-testid=budget-valeur]")
            card.locator("[data-testid=valeur-estimee]").wait_for()
            self.assertEqual(flat(card.locator("[data-testid=valeur-paye]").inner_text()), money(api["paid_total"]))
            self.assertEqual(flat(card.locator("[data-testid=valeur-estimee]").inner_text()), money(api["estimated_value"]))
            self.assertIn(f"{api['coverage']} % des tomes avec un prix observé", card.inner_text())
            self.assertIn("estimation", card.inner_text())
            self.assertIn("jamais additionnés", card.inner_text())
            self.assertEqual(card.locator(".value-source-row").count(), 3)
            card.get_by_role("group", name="Regrouper par").get_by_role("button", name="Série").click()
            card.locator(".value-table a[href^='#/serie/']").first.wait_for()
            series = context.request.get("/api/valuation?group=serie").json()["groups"]
            self.assertEqual(card.locator(".value-table tbody tr").count(), min(len(series), 12))
            self.assert_clean_view(page, "budget-valeur")
        finally:
            context.close()
        self.finish(external, errors)

    # ------------------------------------------------------------------ paramètres (API réelle)
    def test_settings_reference_and_search_url(self):
        context, page, external, errors = self.open(390, 844)
        page.set_default_timeout(8000)
        api = context.request
        try:
            page.goto("/#/parametres/prix")
            card = page.locator("[data-testid=bareme]")
            card.locator("input").first.wait_for()
            poche = card.get_by_label(re.compile(r"^Manga poche"))
            poche.fill("0")
            card.get_by_role("button", name="Enregistrer").click()
            page.get_by_text("Prix de référence entre").wait_for()
            self.assertEqual(poche.get_attribute("aria-invalid"), "true")
            poche.fill("8.10")
            card.get_by_role("button", name="Enregistrer").click()
            page.get_by_text("Barème enregistré").wait_for()
            self.assertEqual(api.get("/api/settings").json()["price_reference"]["poche"], 8.1)
            self.assertIsNone(api.get("/api/valuation").json()["reference_date"])
            card.get_by_role("button", name="Rétablir les valeurs par défaut").click()
            page.locator("dialog[open]").get_by_role("button", name="Rétablir").click()
            page.get_by_text("Barème par défaut rétabli.").wait_for()
            self.assertEqual(api.get("/api/settings").json()["price_reference"]["poche"], 7.5)
            self.assertEqual(api.get("/api/valuation").json()["reference_date"], "2026-11-29")
            self.assertEqual(poche.input_value(), "7.5")
            # Recherche directe : vider celle de Vinted la coupe (pas de retour à la valeur par défaut).
            page.get_by_role("button", name="Modifier Vinted").click()
            dialog = page.locator("dialog[open]")
            dialog.get_by_label("Recherche directe (mode magasin)").fill("")
            dialog.get_by_role("button", name="Valider").click()
            page.get_by_role("button", name="Enregistrer les boutiques").click()
            page.get_by_text("Boutiques enregistrées.").wait_for()
            shops = {s["id"]: s for s in api.get("/api/settings").json()["shops"]}
            self.assertEqual(shops["vinted"]["search_url"], "")
            self.assertTrue(shops["bdfugue"]["search_url"].startswith("https://"))
            ids = {r["shop"] for r in api.get("/api/shops/search?q=x").json()["results"]}
            self.assertNotIn("vinted", ids)
        finally:
            # Remise en état pour les autres scénarios (boutiques par défaut).
            shops = api.get("/api/settings").json()["shops"]
            for s in shops:
                if s["id"] == "vinted":
                    s["search_url"] = "https://www.vinted.fr/catalog?search_text={query}"
            api.put("/api/settings", headers=H, data={"shops": shops})
            context.close()
        self.finish(external, errors)

    # ------------------------------------------------------------------ captures 390 / 768 / 1440, clair et sombre
    def test_screenshots_all_widths_and_themes(self):
        owned = self.store_owned
        for scheme in ("light", "dark"):
            for width in (390, 768, 1440):
                with self.subTest(scheme=scheme, width=width):
                    context, page, external, errors = self.open(width, 900)
                    page.emulate_media(color_scheme=scheme)
                    page.set_default_timeout(8000)
                    self.mock(page)
                    tag = f"{width}-{scheme}"
                    try:
                        page.goto("/#/magasin?isbn=9782505088288")
                        page.locator(".shopres-item").first.wait_for()
                        self.assert_clean_view(page, f"magasin-{tag}")
                        page.screenshot(path=str(SHOTS / f"magasin-{tag}.png"), full_page=True)
                        sid = self.series_of(context, owned["id"])
                        page.goto(f"/#/serie/{sid}")
                        page.locator(".serie-spend-item[data-tone=value]").wait_for()
                        self.assert_clean_view(page, f"serie-{tag}")
                        page.screenshot(path=str(SHOTS / f"serie-{tag}.png"), full_page=True)
                        page.goto(f"/#/serie/{sid}/tome/{owned['id']}")
                        page.locator(".sheet .value-google").wait_for()
                        self.assert_no_overflow(page, f"tome-{tag}")
                        page.locator(".sheet .tome-value").scroll_into_view_if_needed()
                        page.screenshot(path=str(SHOTS / f"tome-{tag}.png"))
                        page.keyboard.press("Escape")
                        page.goto("/#/achats/budget")
                        page.locator("[data-testid=valeur-estimee]").wait_for()
                        self.settle(page)
                        self.assert_clean_view(page, f"budget-{tag}")
                        page.screenshot(path=str(SHOTS / f"budget-{tag}.png"), full_page=True)
                        page.goto("/#/parametres/prix")
                        page.locator("[data-testid=bareme] input").first.wait_for()
                        self.assert_clean_view(page, f"parametres-{tag}")
                        page.screenshot(path=str(SHOTS / f"parametres-{tag}.png"), full_page=True)
                    finally:
                        context.close()
                    self.finish(external, errors)


if __name__ == "__main__":
    unittest.main()
