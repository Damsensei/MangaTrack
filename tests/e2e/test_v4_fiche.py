"""Fiche série façon BetaSeries (besoins D2, D3, D4, D6, C3) et page #/capture (B4), navigateur réel.

Serveur isolé (méthodes empruntées à test_e2e.BrowserTests, sans ses tests) : connecteurs coupés, appels
externes bloqués. Les réponses de /reference, /casting, /concordance et /api/connectors sont simulées
par page.route pour vérifier l'affichage « connecteurs actifs » ; l'état réel (connecteurs coupés) est aussi vérifié.
Lancement : E2E=1 python -m unittest tests.e2e.test_v4_fiche -v
Captures : tests/e2e/screenshots/apres/fiche/.
"""
import base64
import unittest
import urllib.parse

from tests.e2e import test_e2e as base

SHOTS = base.SHOTS / "apres" / "fiche"
H = {"X-Requested-With": "fetch"}
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
REF = {"rating": 8.4, "votes": 1234, "scale": 10, "source": "mangaupdates", "credit": "Données : MangaUpdates",
       "url": "https://www.mangaupdates.com/series/fiche-test", "status": "en_cours", "status_label": "En cours",
       "status_detail": "15 Volumes (Ongoing)", "genres": ["Action"], "demographic_hint": "seinen", "title": "Fiche Test",
       "available": True, "errors": []}
CAST = {"authors": [{"name": "Autrice Fictive", "role": "Scénario"}],
        "staff": [{"name": "Dessinateur Fictif", "native": "架空", "role": "Art", "image": "https://s4.anilist.co/file/staff/1.png", "url": "https://anilist.co/staff/1"}],
        "characters": [{"name": "Héroïne Fictive", "native": "ヒロイン", "role": "MAIN", "image": "https://s4.anilist.co/file/char/1.png", "url": "https://anilist.co/character/1"},
                       {"name": "Rival Fictif", "native": None, "role": "SUPPORTING", "image": None, "url": None}],
        "source": "anilist", "credit": "Données : AniList", "url": "https://anilist.co/manga/1", "errors": []}
SAME = {"available": True, "source": "mangacollec", "identical": True, "differences": 0,
        "fields": [{"field": "title", "label": "Titre", "entity": "series", "id": "x", "local": "Fiche Test", "remote": "Fiche Test", "same": True}]}
DIFF = {"available": True, "source": "mangacollec", "identical": False, "differences": 2, "fields": [
    {"field": "publisher", "label": "Éditeur", "entity": "edition", "id": "e", "edition": "Simple", "local": "Éditions Fictives", "remote": "Fictives Éd.", "same": False},
    {"field": "isbn", "label": "ISBN", "entity": "volume", "id": "v", "edition": "Simple", "number": 3, "local": "9782505000017", "remote": None, "same": False}]}
HOSTILE = '<img src=x onerror="document.title=1">'


def isbn13(prefix12):
    total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(prefix12))
    return prefix12 + str((10 - total % 10) % 10)


@unittest.skipUnless(base.os.getenv("E2E") == "1" and base.sync_playwright, "E2E=1 et Playwright requis")
class FicheBrowserTests(unittest.TestCase):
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

    def make(self, context, title, isbn=None):
        made = context.request.post("/api/local/series/create", headers=H, data={
            "title": title, "publisher": "Éditions Fictives", "released": 4, "owned": "1-2"})
        self.assertTrue(made.ok, made.text())
        made = made.json()
        volumes = [v for v in context.request.get("/api/data").json()["volumes"] if v["edition_id"] == made["edition_id"]]
        made["v3"] = next(v["id"] for v in volumes if v["number"] == 3)
        if isbn:
            done = context.request.put(f"/api/catalog/volume/{made['v3']}", headers=H, data={"field": "isbn", "value": isbn})
            self.assertTrue(done.ok, done.text())
        return made

    @staticmethod
    def simulate(page, reference=REF, concordance=SAME, casting=None, anilist=False):
        page.route("**/api/series/*/reference*", lambda r: r.fulfill(json={"series_id": "x", **reference}))
        page.route("**/api/series/*/concordance", lambda r: r.fulfill(json={"series_id": "x", **concordance}))
        if casting:
            page.route("**/api/series/*/casting*", lambda r: r.fulfill(json={"series_id": "x", **casting}))
            page.route("https://s4.anilist.co/**", lambda r: r.fulfill(body=PNG, content_type="image/png"))
        if anilist:
            page.route("**/api/connectors", lambda r: r.fulfill(json=[{"id": "anilist", "enabled": True}]))

    def finish(self, context, external, errors, allow=()):
        context.close()
        self.assertEqual(external, [])
        self.assertEqual([e for e in errors if "favicon" not in e and not any(a in e for a in allow)], [])

    @staticmethod
    def go(page, path):
        """Ouvre une route après une création par l'API : rechargement pour relire /api/data."""
        page.goto(path)
        page.reload()

    # ------------------------------------------------------------------ en-tête (note simulée)
    def test_header_reference_widths_and_themes(self):
        for width in (390, 768, 1440):
            for scheme in ("light", "dark"):
                with self.subTest(width=width, scheme=scheme):
                    context, page, external, errors = self.open(width, 900)
                    page.emulate_media(color_scheme=scheme)
                    page.set_default_timeout(8000)
                    try:
                        sid = self.make(context, f"Fiche Test {width} {scheme}")["series_id"]
                        self.simulate(page)
                        self.go(page, f"/#/serie/{sid}")
                        self.settle(page)
                        self.assertGreater(page.locator(".vol-grid .vol").count(), 0, "grille des tomes affichée")
                        score = page.locator(".serie-ref .ref-score")
                        score.wait_for()
                        self.assertIn("8,4", score.inner_text())
                        credit = page.get_by_role("link", name="Données : MangaUpdates")
                        self.assertEqual(credit.get_attribute("href"), REF["url"])
                        self.assertIn("1 234 votes".replace(" ", " "), page.locator(".ref-meta").inner_text().replace(" ", " ").replace("\xa0", " "))
                        page.get_by_text("VO : En cours").wait_for()
                        page.locator(".demo-badge").wait_for()
                        page.locator(".concord-slot").get_by_text("Identique à MangaCollec").wait_for()
                        pills = page.locator(".serie-buy .shop-pill")
                        pills.first.wait_for()
                        hrefs = pills.evaluate_all("els => els.map(e => e.getAttribute('href'))")
                        self.assertTrue(hrefs and all(h.startswith("https://") for h in hrefs), hrefs)
                        self.assertEqual(page.locator(".serie-buy img").count(), 0, "logos = monogrammes locaux")
                        tabs = page.get_by_role("navigation", name="Rubriques de la série")
                        for name in ("Tomes", "Casting", "Univers", "Infos"):
                            tabs.get_by_role("link", name=name).wait_for()
                        self.assert_clean_view(page, f"fiche-{width}-{scheme}")
                        page.screenshot(path=str(SHOTS / f"fiche-{width}-{scheme}.png"), full_page=True)
                    finally:
                        self.finish(context, external, errors)

    # ------------------------------------------------------------------ casting
    def test_casting_tab_with_anilist_and_disabled(self):
        context, page, external, errors = self.open(390, 844)
        page.set_default_timeout(8000)
        try:
            sid = self.make(context, "Casting Test")["series_id"]
            # Connecteurs coupés (état réel) : auteurs locaux + invitation à activer AniList.
            self.go(page, f"/#/serie/{sid}/casting")
            self.settle(page)
            page.get_by_text("Activez AniList dans Paramètres › Connecteurs pour voir les personnages").wait_for()
            self.assert_clean_view(page, "casting-coupe")
            page.screenshot(path=str(SHOTS / "casting-390-coupe.png"), full_page=True)
            # AniList simulé : équipe et personnages avec image.
            self.simulate(page, casting=CAST, anilist=True)
            page.reload()
            self.settle(page)
            page.get_by_role("heading", name="Personnages").wait_for()
            page.get_by_text("Héroïne Fictive").wait_for()
            self.assertIn("Principal", page.locator(".person", has_text="Héroïne Fictive").inner_text())
            self.assertEqual(page.locator(".person", has_text="Héroïne Fictive").locator("img").get_attribute("src"), CAST["characters"][0]["image"])
            self.assertEqual(page.locator(".person", has_text="Rival Fictif").locator(".person-initials").inner_text(), "RF")
            page.get_by_text("Autrice Fictive").wait_for()
            page.get_by_text("Données : AniList").wait_for()
            self.assert_clean_view(page, "casting")
            page.screenshot(path=str(SHOTS / "casting-390.png"), full_page=True)
        finally:
            self.finish(context, external, errors)

    # ------------------------------------------------------------------ concordance, sources, univers
    def test_concordance_differences_and_disabled_state(self):
        context, page, external, errors = self.open(1440, 900)
        page.set_default_timeout(8000)
        try:
            sid = self.make(context, "Concordance Test")["series_id"]
            self.simulate(page, concordance=DIFF)
            self.go(page, f"/#/serie/{sid}/infos")
            self.settle(page)
            page.locator(".concord-slot").get_by_text("2 écarts avec MangaCollec").wait_for()
            table = page.locator(".concord-table")
            table.wait_for()
            self.assertIn("Fictives Éd.", table.inner_text())
            self.assertIn("Éditions Fictives", table.inner_text())
            self.assertIn("tome 3", table.inner_text())
            sites = page.locator(".other-sites .site-row")
            sites.first.wait_for()
            names = page.locator(".other-sites .site-main > a").all_inner_texts()
            for name in ("MangaUpdates", "AniList", "Manga-Sanctuary", "Bédéthèque", "Manga-News"):
                self.assertTrue(any(name in n for n in names), (name, names))
            self.assertIn("Lien seulement", page.locator('.site-row[data-site="manga-sanctuary"]').inner_text())
            self.assert_clean_view(page, "infos-ecarts")
            page.screenshot(path=str(SHOTS / "infos-ecarts-1440.png"), full_page=True)
            # État réel, connecteurs coupés : pas de note, pas de badge de concordance, raison affichée.
            page.unroute("**/api/series/*/reference*")
            page.unroute("**/api/series/*/concordance")
            page.reload()
            self.settle(page)
            page.locator(".ref-none").get_by_role("link", name="activer MangaUpdates ou AniList").wait_for()
            page.locator(".concord").get_by_text("Connecteur MangaCollec inactif.").wait_for()  # raison renvoyée par /concordance
            self.assertEqual(page.locator(".concord-slot .tag").count(), 0)
            self.assert_clean_view(page, "infos-coupe")
            page.screenshot(path=str(SHOTS / "infos-1440-coupe.png"), full_page=True)
            self.go(page, f"/#/serie/{sid}/univers")
            self.settle(page)
            page.locator(".serie-universe").get_by_text("Aucune série liée").wait_for()
        finally:
            self.finish(context, external, errors)

    def test_demographic_correction(self):
        context, page, external, errors = self.open(768, 900)
        page.set_default_timeout(8000)
        try:
            sid = self.make(context, "Demographie Test")["series_id"]
            self.go(page, f"/#/serie/{sid}")
            self.settle(page)
            page.locator(".demo-badge").click()
            page.get_by_role("menuitem", name="Seinen").click()
            page.get_by_text("Démographie : Seinen.").wait_for()
            self.assertEqual(page.locator(".demo-badge").get_attribute("data-demo"), "seinen")
            sheet = context.request.get(f"/api/series/{sid}/sheet").json()["series"]
            self.assertEqual(sheet["demographic"], "seinen")
            page.locator(".demo-badge").click()
            page.get_by_role("menuitem", name="Détection automatique").click()
            page.get_by_text("retour à la détection automatique").wait_for()
            self.assertNotEqual(context.request.get(f"/api/series/{sid}/sheet").json()["series"]["demographic_source"], "correction")
        finally:
            self.finish(context, external, errors)

    # ------------------------------------------------------------------ capture de prix
    def test_capture_hostile_params_save_and_refusal(self):
        for width, scheme in ((390, "light"), (768, "dark"), (1440, "light")):
            isbn = isbn13(f"97825050{width:04d}")  # un ISBN par passage : reconnaissance sans ambiguïté
            with self.subTest(width=width, scheme=scheme):
                context, page, external, errors = self.open(width, 900)
                page.emulate_media(color_scheme=scheme)
                page.set_default_timeout(8000)
                dialogs = []
                page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
                try:
                    made = self.make(context, f"Capture Test {width}", isbn=isbn)
                    prices = lambda: context.request.get(f"/api/volumes/{made['v3']}/shops").json()["prices"]  # noqa: E731
                    before = len(prices())
                    query = urllib.parse.urlencode({"url": "https://www.bdfugue.com/capture-test", "title": HOSTILE,
                                                    "text": "<b>gras</b> & <script>x()</script>", "price": "6.99", "isbn": isbn})
                    page.goto(f"/capture?{query}")  # vrai point d'entrée : 303 vers /#/capture
                    page.wait_for_url("**/#/capture?**")
                    self.settle(page)
                    received = page.locator(".capture-received")
                    received.get_by_text(HOSTILE).wait_for()
                    self.assertEqual(page.locator("#view img[src=x]").count(), 0, "paramètre jamais interprété en HTML")
                    self.assertEqual(page.locator("#view b, #view script").count(), 0)
                    self.assertEqual(dialogs, [])
                    self.assertNotEqual(page.title(), "1")
                    page.locator(".capture-volume").get_by_text(f"Capture Test {width} — tome 3").wait_for()
                    self.assertEqual(len(prices()), before, "aucune écriture sans clic")
                    self.assertEqual(page.get_by_label("Prix (€)").input_value(), "6.99")
                    self.assert_clean_view(page, f"capture-{width}")
                    page.screenshot(path=str(SHOTS / f"capture-{width}-{scheme}.png"), full_page=True)
                    # Refus 422 : domaine hors boutiques configurées.
                    page.get_by_label("Adresse de la page produit").fill("https://boutique.invalid/produit")
                    page.get_by_role("button", name="Enregistrer le prix").click()
                    page.locator(".capture-error").get_by_text("Refusé : Adresse hors des boutiques configurées").wait_for()
                    self.assertEqual(len(prices()), before)
                    # Enregistrement.
                    page.get_by_label("Adresse de la page produit").fill("https://www.bdfugue.com/capture-test")
                    page.get_by_label("Prix (€)").fill("7.49")
                    page.get_by_role("button", name="Enregistrer le prix").click()
                    page.get_by_text("Prix enregistré : 7,49").wait_for()
                    saved = [p for p in prices() if p["shop"] == "bdfugue"]
                    self.assertEqual([(p["price"], p["source"]) for p in saved], [(7.49, "capture")])
                    self.assertTrue(page.get_by_role("button", name="Enregistrer le prix").is_disabled())
                    # Favori.
                    page.get_by_text("Installer le favori").click()
                    link = page.locator(".bookmarklet-link")
                    link.wait_for()
                    self.assertTrue(link.get_attribute("href").startswith("javascript:"))
                    link.click()
                    page.get_by_text("Glissez ce bouton").wait_for()
                    self.assert_clean_view(page, f"capture-fin-{width}")
                    if width == 390:
                        page.screenshot(path=str(SHOTS / "capture-390-enregistre.png"), full_page=True)
                finally:
                    # Le refus 422 volontaire est journalisé par le navigateur (« Failed to load resource … 422 »).
                    self.finish(context, external, errors, allow=("status of 422",))
                self.assertEqual(dialogs, [])

    def test_capture_without_isbn_uses_selector(self):
        context, page, external, errors = self.open(390, 844)
        page.set_default_timeout(8000)
        try:
            made = self.make(context, "Selecteur Test")
            page.goto("/#/capture?" + urllib.parse.urlencode({"url": "https://www.bdfugue.com/sans-isbn", "price": "5.00", "title": "Sans ISBN"}))
            page.reload()
            self.settle(page)
            page.get_by_text("Aucun ISBN reconnu").wait_for()
            page.get_by_role("button", name="Enregistrer le prix").click()
            page.locator(".capture-error").get_by_text("Choisissez le tome concerné.").wait_for()
            page.get_by_label("Série").select_option(made["series_id"])
            page.get_by_label("Tome", exact=True).select_option(made["v3"])
            page.get_by_role("button", name="Enregistrer le prix").click()
            page.get_by_text("Prix enregistré : 5,00").wait_for()
            self.assert_clean_view(page, "capture-selecteur")
            # Favori aussi proposé dans Paramètres › Budget, prix et boutiques.
            page.goto("/#/parametres/prix")
            self.settle(page)
            self.assertTrue(page.locator(".bookmarklet-link").get_attribute("href").startswith("javascript:"))
            self.assert_clean_view(page, "parametres-favori")
        finally:
            self.finish(context, external, errors)


if __name__ == "__main__":
    unittest.main()
