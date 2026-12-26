"""Parcours navigateur (Playwright Python) du front 4.0 : installation neuve, sans compte externe,
réseau externe bloqué, largeurs 390, 768, 1440 et 1920 px. Les onze scénarios historiques v3
(tours, réception, hors ligne, import Excel, coffret, magasin, lecture, thème, connecteurs) sont
portés sur les sélecteurs v4 ; la fiche série a ses propres scénarios (test_v4_serie.py).

Lancement : E2E=1 python -m unittest tests.e2e.test_e2e -v
(prérequis : pip install -r requirements-dev.txt && python -m playwright install chromium)
Captures : tests/e2e/screenshots/ (données fictives, non suivies par Git).
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHOTS = Path(__file__).parent / "screenshots"
PASSWORD = "motdepasse-e2e"

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover - CI sans Playwright
    sync_playwright = None


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(os.getenv("E2E") == "1" and sync_playwright, "E2E=1 et Playwright requis")
class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.port = free_port()
        cls.base = f"http://127.0.0.1:{cls.port}"
        env = {**os.environ, "DATA_DIR": cls.tmp.name, "SCHEDULER_ENABLED": "false", "COOKIE_SECURE": "false",
               "ADMIN_USER": "admin", "ADMIN_PASSWORD": PASSWORD, "SESSION_SECRET": "e" * 40, "MANGACOLLEC_USER": "",
               "DISCORD_WEBHOOK_URL": "", "BRAVE_API_KEY": "", "SMTP_HOST": "", "PYTHONDONTWRITEBYTECODE": "1"}
        cls.server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(cls.port)],
                                      cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                urllib.request.urlopen(cls.base + "/health", timeout=1)
                break
            except OSError:
                time.sleep(0.2)
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch()
        SHOTS.mkdir(exist_ok=True)
        cls.seed()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.server.terminate()
        cls.server.wait(10)
        cls.tmp.cleanup()

    @classmethod
    def seed(cls):
        """Collection fictive créée par l'API : séries manuelles, achats, budget."""
        context = cls.browser.new_context(base_url=cls.base)
        api = context.request
        headers = {"X-Requested-With": "fetch"}
        assert api.post("/api/login", data={"username": "admin", "password": PASSWORD}, headers=headers).ok
        made = {}
        for title, released, total, owned, publisher in (("Lame d'Encre", 12, 14, "1-9", "Éditions Fictives"),
                                                         ("Brume Céleste", 5, 5, "1-5", "Studio Démo"),
                                                         ("Le Dernier Sabre", 20, 20, "1-17", "Éditions Fictives")):
            made[title] = api.post("/api/local/series/create", headers=headers, data={
                "title": title, "publisher": publisher, "released": released, "total": total, "owned": owned,
                "status": "terminee" if released == total else "en_cours"}).json()
        data = api.get("/api/data").json()
        # Ordre déterministe (l'ordre de l'API n'est pas garanti) : Lame d'Encre t.10-12, puis Le Dernier Sabre t.18-20.
        missing = sorted((v for v in data["volumes"] if v["state"] == "manquant"), key=lambda v: (v["series"], v["number"]))
        for v in missing[:3]:
            api.post("/api/todos", headers=headers, data={"kind": "volume", "ref_id": v["id"],
                                                          "label": f"{v['series']} t.{v['number']}", "price": 7.5})
        todos = api.get("/api/todos").json()
        api.post(f"/api/todos/{todos[0]['id']}/order", headers=headers, data={"shipping": 2})
        api.put("/api/settings", headers=headers, data={"monthly_budget": 40, "budget_strict": True})
        cls.volume_id = missing[0]["id"]
        cls.offline_volume = missing[1]["id"]
        # ISBN fictifs (clé valide) pour le mode magasin : un tome manquant, un possédé.
        owned = next(v for v in data["volumes"] if v["state"] == "possede")
        cls.store_missing, cls.store_owned = missing[-1], owned
        api.put(f"/api/catalog/volume/{missing[-1]['id']}", headers=headers, data={"field": "isbn", "value": "9782505088288"})
        api.put(f"/api/catalog/volume/{owned['id']}", headers=headers, data={"field": "isbn", "value": "9782723492607"})
        context.close()

    def open(self, width, height):
        context = self.browser.new_context(base_url=self.base, viewport={"width": width, "height": height})
        page = context.new_page()
        external, errors = [], []

        def route(route_obj):
            url = route_obj.request.url
            if url.startswith(self.base):
                return route_obj.continue_()
            external.append(url)
            return route_obj.abort()

        page.route("**/*", route)
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto("/login")
        page.fill("input[name=username]", "admin")
        page.fill("input[name=password]", PASSWORD)
        page.click("button[type=submit]")
        page.wait_for_url("**/")
        page.wait_for_selector("#view .tiles, #view .card", timeout=15000)
        return context, page, external, errors

    def mobile_tomes_selection(self, page):
        """Sous 768 px, unité et sélection sont dans le Sheet « Affichage » de la Collection."""
        page.get_by_role("button", name="Affichage", exact=True).click()
        sheet = page.locator(".sheet")
        sheet.get_by_role("group", name="Unité").get_by_role("button", name="Tomes").click()
        sheet.get_by_role("button", name="Sélectionner des éléments").click()
        sheet.wait_for(state="detached")

    def assert_no_overflow(self, page, label):
        width = page.evaluate("document.documentElement.scrollWidth")
        inner = page.evaluate("window.innerWidth")
        self.assertLessEqual(width, inner + 1, f"débordement horizontal : {label} ({width} > {inner})")


    # Texte parasite : « null »/« undefined » écrits par replaceChildren (nœud texte isolé).
    STRAY_TEXT = """() => { const w = document.createTreeWalker(document.getElementById('view'), NodeFilter.SHOW_TEXT);
      const bad = []; while (w.nextNode()) { const t = w.currentNode.textContent.trim();
        if (t === 'null' || t === 'undefined') bad.push(t); } return bad; }"""

    def settle(self, page, timeout=8000):
        """Page v4 rendue : routeur au repos, titre présent, squelettes de chargement remplacés."""
        page.locator("#view:not([aria-busy])").wait_for(timeout=timeout)
        page.locator("#view h1").first.wait_for(timeout=timeout)
        page.locator("#view .skeleton").first.wait_for(state="detached", timeout=timeout)  # (wait_for_function : bloqué par la CSP)
        page.wait_for_timeout(250)

    def assert_clean_view(self, page, label):
        self.assert_no_overflow(page, label)
        self.assertEqual(page.evaluate(self.STRAY_TEXT), [], f"texte parasite : {label}")

    def tour(self, widths, name, expert=False):
        """Tour v4 des pages (ancien tour v3 desktop/mobile) : 0 erreur JS, 0 requête externe,
        0 réponse HTTP en erreur, 0 débordement horizontal, aucun texte « null »."""
        context = self.browser.new_context(base_url=self.base)
        data = context.request
        assert data.post("/api/login", data={"username": "admin", "password": PASSWORD}, headers={"X-Requested-With": "fetch"}).ok
        payload = data.get("/api/data").json()
        context.close()
        edition = next(e for e in payload["editions"] if e["series"] == "Lame d'Encre")
        tome = next(v for v in payload["volumes"] if v["edition_id"] == edition["id"] and v["number"] == 1)
        routes = ("", "collection", "collection/lecture", "collection/prets", "collection/doublons", "collection/idees",
                  "achats", "achats/budget", "achats/plan", "achats/calendrier", "achats/suivies",
                  "stats", "stats/collection", "stats/lecture", "stats/finances", "stats/auteurs", "stats/editeurs",
                  "stats/genres", "stats/editions", "stats/temps", "stats/progression",
                  "parametres", "parametres/donnees", "parametres/prix", "parametres/notifications", "parametres/connecteurs",
                  "parametres/apparence", "parametres/compte", "parametres/avance", "magasin", "ajout",
                  f"serie/{edition['series_id']}", f"serie/{edition['series_id']}/tome/{tome['id']}")
        for width in widths:
            with self.subTest(width=width):
                context, page, external, errors = self.open(width, 900)
                bad_responses = []
                page.on("response", lambda r: bad_responses.append(f"{r.status} {r.url}") if r.status >= 400 else None)
                try:
                    if expert:  # options avancées : Système, journal, report ⇄
                        page.evaluate("localStorage.setItem('mt4:expert', '1')")
                    for path in routes:
                        page.goto(f"/#/{path}")
                        self.settle(page)
                        self.assert_clean_view(page, f"{name}-{width}/{path}")
                        page.screenshot(path=str(SHOTS / f"tour-{name}-{width}-{path.replace('/', '-') or 'accueil'}.png"), full_page=True)
                    # Commandes en cours : actions explicites de la liste d'achats.
                    page.goto("/#/achats")
                    self.settle(page)
                    page.get_by_role("button", name="Reçu", exact=True).first.wait_for()
                finally:
                    context.close()
                self.assertEqual(external, [], "aucune requête externe ne doit partir du navigateur")
                self.assertEqual([e for e in errors if "favicon" not in e], [])
                self.assertEqual(bad_responses, [])

    def test_v4_responsive_routes_and_collection_return(self):
        routes = (
            ("", "[data-widget]"), ("collection", ".lib-results a[href^='#/serie']"),
            ("collection/lecture", ".lib-read-list"), ("achats", "h1"),
            ("achats/budget", "h1"), ("achats/calendrier", "h1"),
            ("stats", ".stat-tiles"), ("stats/auteurs", ".stats-body .card"),
            ("stats/editeurs", ".stats-body table"), ("stats/genres", ".stats-body .card"),
            ("parametres", "h1"), ("parametres/donnees", "h1"), ("magasin", "h1"), ("ajout", "h1"),
        )
        for width in (390, 768, 1440, 1920):
            with self.subTest(width=width):
                context, page, external, errors = self.open(width, 900)
                bad_responses = []
                page.on("response", lambda r: bad_responses.append(r.url) if r.status >= 400 else None)
                try:
                    for path, selector in routes:
                        page.goto(f"/#/{path}")
                        page.locator("#view:not([aria-busy])").wait_for(timeout=5000)
                        page.locator(f"#view {selector}").first.wait_for(timeout=5000)
                        self.assert_no_overflow(page, path)
                        page.screenshot(path=str(SHOTS / f"v4-{width}-{path.replace('/', '-') or 'accueil'}.png"))
                    page.goto("/#/collection")
                    search = page.get_by_role("searchbox", name="Rechercher dans la collection")
                    search.fill("Lame")
                    page.wait_for_url("**/#/collection?q=Lame")
                    page.locator(".lib-results a[href^='#/serie']").first.click()
                    page.wait_for_url("**/#/serie/*")
                    page.locator(".vol-grid .vol[data-state=possede]").first.wait_for()
                    unread = page.locator(".vol-grid .vol[data-state=possede]").first
                    foreground = unread.evaluate("(el) => getComputedStyle(el).backgroundColor")
                    reference = unread.evaluate("""(el) => {
                        const read = el.cloneNode(true);
                        read.dataset.state = "lu";
                        el.after(read);
                        const color = getComputedStyle(read).backgroundColor;
                        read.remove();
                        return color;
                    }""")
                    self.assertNotEqual(foreground, reference)
                    page.locator(".back-link").click()
                    page.wait_for_url("**/#/collection?q=Lame")
                    self.assertEqual(search.input_value(), "Lame")
                    page.goto("/#/collection?q=100%25%3F%26")
                    self.assertEqual(search.input_value(), "100%?&")
                finally:
                    context.close()
                self.assertEqual(external, [])
                self.assertEqual(errors, [])
                self.assertEqual(bad_responses, [])


    def test_v4_collection_actions_and_local_store_lookup(self):
        context, page, external, errors = self.open(390, 844)
        try:
            page.goto("/#/collection?q=Lame")
            page.locator(".lib-results a[href^='#/serie']").first.click()
            # Mode Collection : toucher un tome ouvre son panneau (en mode Lecture, il marque 1→N lus).
            unread = page.locator(".vol-grid a.vol[data-state=possede]").first
            page.set_default_timeout(6000)
            vid = unread.get_attribute("data-volume-id")
            tile = page.locator(f'.vol[data-volume-id="{vid}"]')
            unread.click()
            page.get_by_role("button", name="Marquer lu", exact=True).click()
            page.get_by_role("button", name="Marquer non lu", exact=True).wait_for()
            self.assertEqual(tile.get_attribute("data-state"), "lu")
            page.get_by_role("button", name="Marquer non lu", exact=True).click()
            page.get_by_role("button", name="Marquer lu", exact=True).wait_for()
            self.assertEqual(tile.get_attribute("data-state"), "possede")
            page.get_by_role("button", name="Retirer de la collection", exact=True).click()
            page.get_by_role("button", name="Marquer possédé", exact=True).wait_for()
            self.assertEqual(tile.get_attribute("data-state"), "manquant")
            page.get_by_role("button", name="Marquer possédé", exact=True).click()
            page.get_by_role("button", name="Marquer lu", exact=True).wait_for()
            self.assertEqual(tile.get_attribute("data-state"), "possede")

            page.keyboard.press("Escape")
            page.locator(".back-link").click()
            page.wait_for_url("**/#/collection?q=Lame")
            page.goto("/#/stats/editeurs")
            page.locator(".stats-body table, .stats-body .card").first.wait_for()
            if page.locator(".stats-filter-btn").is_visible():  # < 768 px : filtres dans la feuille « Filtrer »
                page.locator(".stats-filter-btn").click()
                page.locator("dialog.sheet .stats-filters").wait_for()
            page.get_by_label("Éditeur", exact=True).select_option("Éditions Fictives")
            page.get_by_role("button", name="Appliquer les filtres").click()
            page.locator(".stats-body table tbody tr").first.wait_for()
            self.assertEqual(page.locator(".stats-body tbody tr").count(), 1)
            self.assertIn("Éditions Fictives", page.locator(".stats-body tbody").inner_text())
            self.assertNotIn("null", page.locator(".stats-body").inner_text().splitlines())

            page.goto("/#/magasin?isbn=9782723492607")
            page.get_by_text("Déjà possédé", exact=True).first.wait_for()
            self.assert_no_overflow(page, "verdict magasin")
            page.goto("/#/parametres/donnees")
            with page.expect_download() as download:
                page.get_by_role("button", name="Collection (CSV)").click()
            self.assertRegex(download.value.suggested_filename, r"^ma-collection-manga-\d{4}-\d{2}-\d{2}\.csv$")
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual(errors, [])


    def test_v4_stats_dashboard_customize_and_chart_tooltips(self):
        """Stats › Vue d'ensemble : blocs personnalisables (préférence `stats_blocks`), info-bulles
        au clavier, légende d'anneau focalisable, étagère et valeur estimée ; thème sombre."""
        for width in (1440, 390):
            with self.subTest(width=width):
                context, page, external, errors = self.open(width, 900)
                try:
                    page.emulate_media(color_scheme="dark" if width == 390 else "light")
                    page.goto("/#/stats")
                    self.settle(page)
                    board = page.locator(".stats-board")
                    board.locator(".stats-block[data-block=kpi] .stat-tiles").wait_for()
                    self.assertGreaterEqual(board.locator(".stats-block").count(), 8)
                    shelf = board.locator(".stats-block[data-block=etagere]")
                    self.assertRegex(shelf.inner_text(), r"≈ \d")
                    self.assertIn("estimation", shelf.inner_text())
                    stats = context.request.get("/api/stats").json()
                    if stats["finance"].get("estimated_value") is not None:
                        value = board.locator(".stats-block[data-block=valeur]")
                        self.assertIn("Payé réel", value.inner_text())
                        self.assertIn("Valeur actuelle estimée", value.inner_text())
                    # « Par démographie » (shōnen, seinen…) : seulement si le serveur fournit by_demographic.
                    demo = board.locator(".stats-block[data-block=demographie]")
                    self.assertEqual(demo.count(), 1 if stats.get("by_demographic") is not None else 0)
                    # Info-bulle au clavier : focus sur l'histogramme puis ← (mois précédent).
                    host = board.locator(".stats-block[data-block=ajouts] .chart-host")
                    host.focus()
                    page.keyboard.press("ArrowLeft")
                    tip = host.locator(".chart-tip")
                    tip.wait_for(state="visible")
                    self.assertRegex(tip.inner_text(), r"\d")
                    # Légende de l'anneau : le focus d'une ligne affiche sa part au centre.
                    row = board.locator(".stats-block[data-block=editeurs] .chart-legend-row").first
                    row.focus()
                    self.assertIn("%", board.locator(".stats-block[data-block=editeurs] .donut-value").inner_text())
                    self.assert_clean_view(page, f"stats-board-{width}")
                    page.screenshot(path=str(SHOTS / f"v4-{width}-stats-board.png"), full_page=True)

                    # Personnaliser : masquer « Séries les plus fournies », monter « Longueur d'étagère ».
                    order = lambda: page.locator(".stats-board .stats-block").evaluate_all("(els) => els.map((e) => e.dataset.block)")
                    before = order()
                    page.get_by_role("button", name="Personnaliser").click()
                    sheet = page.locator("dialog.sheet")
                    sheet.get_by_label("Séries les plus fournies").uncheck()
                    sheet.get_by_role("button", name="Monter « Longueur d'étagère »").click()
                    self.assertTrue(sheet.get_by_role("button", name="Monter « Longueur d'étagère »").evaluate("(b) => b === document.activeElement"))
                    sheet.get_by_role("button", name="Enregistrer").click()
                    sheet.wait_for(state="detached")
                    page.locator(".stats-board .stats-block[data-block=series]").wait_for(state="detached")
                    page.locator(".stats-board .stats-block[data-block=etagere]").wait_for()  # tableau redessiné
                    self.assertTrue(page.get_by_role("button", name="Personnaliser").evaluate("(b) => b === document.activeElement"))
                    after = order()
                    self.assertLess(after.index("etagere"), before.index("etagere"))
                    saved = context.request.get("/api/preferences").json()["stats_blocks"]
                    self.assertIn("series", saved["hidden"])
                    page.reload()
                    self.settle(page)
                    page.locator(".stats-board .stats-block[data-block=kpi]").wait_for()
                    self.assertEqual(page.locator(".stats-board .stats-block[data-block=series]").count(), 0)
                    self.assertEqual(order(), after)
                    # Rétablir par défaut (les autres scénarios attendent la vue par défaut).
                    page.get_by_role("button", name="Personnaliser").click()
                    sheet.get_by_role("button", name="Rétablir par défaut").click()
                    sheet.get_by_role("button", name="Enregistrer").click()
                    page.locator(".stats-board .stats-block[data-block=series]").wait_for()
                    self.assertEqual(order(), before)
                    if stats.get("by_demographic") is not None:
                        # Filtre Démographie (une part de l'anneau y mène) : appliqué à /api/stats.
                        with page.expect_response(lambda r: "/api/stats?" in r.url and "demographic=inconnu" in r.url) as hit:
                            page.goto("/#/stats/genres?demographie=inconnu")
                        self.assertTrue(hit.value.ok)
                        self.settle(page)
                        self.assertEqual(page.get_by_label("Démographie", exact=True).input_value(), "inconnu")
                        self.assert_clean_view(page, f"stats-demographie-{width}")
                finally:
                    context.close()
                self.assertEqual(external, [])
                self.assertEqual([e for e in errors if "favicon" not in e], [])

    def test_v4_shops_and_previous_missing_volumes(self):
        context, page, external, errors = self.open(390, 844)
        query = "Naruto Two Blue Vortex tome 1"
        try:
            page.route("**/api/shops/search?**", lambda route: route.fulfill(json={
                "results": [{"shop": "demo", "name": "Librairie Démo", "status": "ok", "url_recherche": self.base,
                             "results": [{"price": 7.5, "match": None, "url": self.base}]}],
            }))
            search = page.locator("#global-search")
            search.fill(query)
            page.get_by_role("link", name="Voir tous les résultats").click()
            page.get_by_text("Comparer les prix en boutique", exact=True).click()
            page.get_by_text("Librairie Démo", exact=True).wait_for(timeout=5000)
            page.get_by_role("button", name="Ajouter à la liste d’achats").click()
            page.get_by_role("link", name="Voir la liste d’achats").wait_for(timeout=5000)
            # « … tome 1 » : la page Ajout reçoit le titre seul (main.js, renderResults).
            self.assertTrue(any(t["label"] == "Naruto Two Blue Vortex" for t in context.request.get("/api/todos").json()))

            data = context.request.get("/api/data").json()
            vols = {v["number"]: v for v in data["volumes"] if v["series"] == "Brume Céleste"}
            headers = {"X-Requested-With": "fetch"}
            for number in (2, 4):
                self.assertTrue(context.request.put(f"/api/volumes/{vols[number]['id']}/owned",
                                                    data={"owned": False}, headers=headers).ok)
            page.goto("/#/collection?q=Brume")
            page.reload()
            page.locator(".lib-results a[href^='#/serie']").first.click()
            page.locator(f'.vol-grid a[data-volume-id="{vols[4]["id"]}"]').click()
            page.get_by_text("Marquer aussi les tomes précédents comme possédés ? 2").wait_for(timeout=5000)
            page.get_by_role("button", name="Marquer ce tome et les précédents").click()
            page.get_by_role("button", name="Retirer de la collection").wait_for(timeout=5000)
            data = context.request.get("/api/data").json()
            updated = {v["id"]: v for v in data["volumes"]}
            for number in (2, 4):
                self.assertEqual(updated[vols[number]["id"]]["state"], "possede")
                self.assertFalse(updated[vols[number]["id"]]["read"])
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual(errors, [])


    def test_v4_universal_search_opens_an_unfollowed_profile(self):
        context, page, external, errors = self.open(390, 844)
        try:
            headers = {"X-Requested-With": "fetch"}
            created = context.request.post("/api/local/series/create", headers=headers, data={
                "title": "Lame d’Encre — Héritage", "publisher": "Éditions Fictives", "released": 2,
            }).json()
            eid = created["edition_id"]
            self.assertTrue(context.request.put(f"/api/editions/{eid}/follow", headers=headers,
                                                data={"following": None}).ok)
            page.locator("#global-search").fill("Lame")
            outside = page.get_by_role("option", name="Lame d’Encre — Héritage")
            outside.wait_for(timeout=5000)
            self.assertIn("non suivie", outside.inner_text())
            self.assertTrue(page.get_by_role("option", name="Lame d'Encre", exact=False).first.is_visible())
            outside.click()
            page.get_by_role("heading", name="Lame d’Encre — Héritage").first.wait_for(timeout=5000)
            page.get_by_label("Tome et édition").select_option(index=1)
            page.get_by_role("heading", name="Lame d’Encre — Héritage — tome 1").wait_for(timeout=5000)
            self.assertFalse(context.request.get(f"/api/series/{created['series_id']}/sheet").json()["in_collection"])
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual(errors, [])


    def test_v4_remove_and_restore_a_collected_series(self):
        context, page, external, errors = self.open(390, 844)
        try:
            headers = {"X-Requested-With": "fetch"}
            title = "Série à retirer"
            created = context.request.post("/api/local/series/create", headers=headers, data={
                "title": title, "publisher": "Éditions Fictives", "released": 3, "owned": "1-2",
            })
            self.assertTrue(created.ok)
            sid = created.json()["series_id"]
            page.goto(f"/#/serie/{sid}")
            page.reload()
            page.set_default_timeout(7000)
            # Actions destructives regroupées dans le menu ⋯ de la fiche.
            more = page.get_by_role("button", name="Plus d'actions sur la série")
            more.click()
            page.get_by_role("menuitem", name="Retirer cette série").click()
            dialog = page.get_by_role("dialog", name="Retirer cette série de la collection ?")
            dialog.get_by_role("button", name="Annuler").click()
            self.assertTrue(context.request.get(f"/api/series/{sid}/sheet").json()["in_collection"])
            more.click()
            page.get_by_role("menuitem", name="Retirer cette série").click()
            dialog.get_by_role("button", name="Retirer la série", exact=True).click()
            page.get_by_role("button", name="Réintégrer à la collection").wait_for()
            self.assertFalse(context.request.get(f"/api/series/{sid}/sheet").json()["in_collection"])
            page.goto("/#/collection")
            page.get_by_role("searchbox", name="Rechercher dans la collection").fill(title)
            page.wait_for_url("**/#/collection?q=*")
            self.assertEqual(page.locator(f'.lib-results a[href="#/serie/{sid}"]').count(), 0)
            page.locator("#global-search").fill(title)
            page.locator("[data-group=connues]").get_by_role("option", name=title).click()
            page.get_by_role("button", name="Réintégrer à la collection").click()
            more.wait_for()
            restored = context.request.get(f"/api/series/{sid}/sheet").json()
            self.assertTrue(restored["in_collection"])
            self.assertEqual(restored["progress"]["owned"], 2)
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual(errors, [])


    # ------------------------------------------------------------------ scénarios v3 portés en v4
    def test_desktop_tour(self):
        self.tour((1440, 1920), "desktop", expert=True)

    def test_mobile_tour(self):
        self.tour((390, 768), "mobile")

    def test_receive_order_in_browser(self):
        context, page, external, errors = self.open(1280, 900)
        page.set_default_timeout(8000)
        try:
            page.goto("/#/achats")
            self.settle(page)
            page.get_by_role("button", name="Reçu", exact=True).first.click()
            page.get_by_role("dialog").get_by_role("button", name="Marquer reçu").click()
            page.locator(".toast", has_text="Reçu").first.wait_for()
            data = context.request.get("/api/budget/overview").json()
            self.assertEqual(data["committed"], 0)
            self.assertGreater(data["paid"], 0)
            # Deuxième réception impossible depuis l'interface : plus aucune commande en cours.
            page.wait_for_timeout(500)
            self.assertEqual(page.get_by_role("button", name="Reçu", exact=True).count(), 0)
            self.assert_clean_view(page, "achats après réception")
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual(errors, [])

    def test_offline_pwa_queue_replay_and_purge(self):
        context = self.browser.new_context(base_url=self.base, viewport={"width": 390, "height": 844})
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_default_timeout(15000)
        try:
            page.goto("/login")
            page.fill("input[name=username]", "admin")
            page.fill("input[name=password]", PASSWORD)
            page.click("button[type=submit]")
            page.locator("#view [data-widget]").first.wait_for()
            page.evaluate("async () => { await navigator.serviceWorker.ready; }")
            page.reload()  # cette fois servie via le service worker : la coquille est en cache
            page.locator("#view [data-widget]").first.wait_for()
            # Le service worker met en cache à la volée : seules les pages déjà ouvertes en ligne
            # (modules pages/*.js) sont disponibles hors ligne.
            page.goto("/#/collection")
            page.locator(".lib-results a[href^='#/serie']").first.wait_for()
            page.goto("/#/")
            page.wait_for_timeout(800)  # instantané IndexedDB écrit après le chargement
            context.set_offline(True)
            page.reload()
            page.locator("#offline-banner", has_text="Hors ligne").wait_for()
            page.locator("#view [data-widget]").first.wait_for()
            page.goto("/#/collection")
            page.locator(".lib-results a[href^='#/serie']").first.wait_for()  # collection lue dans l'instantané
            page.screenshot(path=str(SHOTS / "mobile-hors-ligne.png"), full_page=True)
            # Écriture hors ligne par le client d'API de l'application (même module que les pages).
            result = page.evaluate("""async (vid) => { const api = await import('/assets/v4/core/api.js');
                return api.send(`/api/volumes/${vid}/owned`, 'PUT', { owned: true }); }""", self.offline_volume)
            self.assertTrue(result["queued"])
            page.locator("#offline-banner", has_text="1 modification").wait_for()
            context.set_offline(False)
            page.evaluate("async () => { const off = await import('/assets/v4/core/offline.js'); await off.replay(); }")
            page.locator(".toast", has_text="envoyée").first.wait_for()
            state = {v["id"]: v["state"] for v in context.request.get("/api/data").json()["volumes"]}
            self.assertEqual(state[self.offline_volume], "possede")
            # Déconnexion (Paramètres › Compte) : bases locales, cache et service worker purgés.
            page.goto("/#/parametres/compte")
            page.get_by_role("button", name="Se déconnecter").click()
            for _ in range(75):  # la navigation peut être relancée pendant la purge du service worker
                if page.url.endswith("/login"):
                    break
                page.wait_for_timeout(200)
            page.wait_for_selector("input[name=password]")
            left = page.evaluate("""async () => ({
                dbs: (await indexedDB.databases()).map((d) => d.name).filter((n) => n.startsWith('manga-offline-')),
                caches: await caches.keys(), user: localStorage.getItem('manga-offline-user') })""")
            self.assertEqual(left, {"dbs": [], "caches": [], "user": None})
        finally:
            context.close()
        self.assertEqual(errors, [])

    def test_excel_import_preview_then_apply(self):
        from openpyxl import Workbook
        workbook = Workbook()
        workbook.active.append(["Série", "Tome", "Possédé", "Éditeur"])
        for number in (1, 2, 3):
            workbook.active.append(["Import Excel Démo", number, "oui" if number < 3 else "non", "Éditions Fictives"])
        path = Path(self.tmp.name) / "collection.xlsx"
        workbook.save(path)
        context, page, external, errors = self.open(1280, 900)
        page.set_default_timeout(15000)
        try:
            page.goto("/#/parametres/donnees")
            self.settle(page)
            page.set_input_files("#import-file", str(path))
            dialog = page.get_by_role("dialog", name="Aperçu de l'import — collection.xlsx")
            dialog.get_by_text("Import Excel Démo").wait_for()
            self.assertIn("1 série créée : Import Excel Démo", dialog.inner_text())
            page.screenshot(path=str(SHOTS / "desktop-import-apercu.png"))
            titles = {e["series"] for e in context.request.get("/api/data").json()["editions"]}
            self.assertNotIn("Import Excel Démo", titles)  # aperçu : rien d'écrit
            dialog.get_by_role("button", name="Importer").click()
            page.locator(".toast", has_text="Import terminé").first.wait_for()
            editions = {e["series"]: e for e in context.request.get("/api/data").json()["editions"]}
            self.assertEqual(editions["Import Excel Démo"]["owned"], 2)
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual(errors, [])

    def test_box_created_from_edition_dialog(self):
        """Coffret possédé → tomes possédés (v3 : fiche édition). La saisie du coffret dans la fiche
        série est couverte par tests/e2e/test_v4_serie.py ; ici, ses effets dans la v4 hors fiche
        (recherche coffret:, statistiques) et la plage de tomes par la sélection de la collection."""
        context, page, external, errors = self.open(390, 844)
        page.set_default_timeout(8000)
        headers = {"X-Requested-With": "fetch"}
        try:
            data = context.request.get("/api/data").json()
            edition = next(e for e in data["editions"] if e["series"] == "Lame d'Encre")
            created = context.request.post("/api/boxes", headers=headers, data={
                "edition_id": edition["id"], "title": "Coffret fin de série", "numbers": "13-14", "owned": True})
            self.assertTrue(created.ok, created.text())
            volumes = context.request.get("/api/data").json()["volumes"]
            owned = sorted(v["number"] for v in volumes if v["edition_id"] == edition["id"] and v["state"] == "possede")
            self.assertIn(13, owned)
            self.assertIn(14, owned)
            self.assertEqual(context.request.get("/api/stats").json()["collection"]["boxes"], 1)
            page.reload()
            page.goto("/#/stats/collection")
            self.settle(page)
            self.assertRegex(page.locator("#view").inner_text(), r"Coffrets\s+1\s")
            # Plage « 12 » → possédé, depuis Collection › Tomes › Sélection › Possédé.
            page.goto("/#/collection?q=%22Lame%20d'Encre%22%20tome%3A12")
            self.settle(page)
            self.mobile_tomes_selection(page)
            page.get_by_role("button", name="Tout (1)").click()
            page.locator(".lib-selbar-actions").get_by_role("button", name="Possédé").click()
            page.get_by_role("dialog").get_by_role("button", name="Marquer possédés").click()
            page.locator(".toast", has_text="1 tome marqué possédé").first.wait_for()
            self.assert_clean_view(page, "mobile/collection-tomes")
            page.screenshot(path=str(SHOTS / "mobile-collection-plage.png"))
            volumes = context.request.get("/api/data").json()["volumes"]
            self.assertIn(12, [v["number"] for v in volumes if v["edition_id"] == edition["id"] and v["state"] == "possede"])
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual(errors, [])

    def test_reading_view_mark_read_and_queue(self):
        context, page, external, errors = self.open(390, 844)
        page.set_default_timeout(8000)
        try:
            page.goto("/#/collection/lecture")
            self.settle(page)
            page.get_by_role("button", name="À lire ensuite").first.click()
            page.locator(".toast", has_text="pile à lire").first.wait_for()
            page.get_by_role("button", name="Retirer de la pile").first.wait_for()
            page.locator(".lib-read-list").first.get_by_role("button", name="Lu : t.").first.click()
            page.locator(".toast", has_text="marqué lu").first.wait_for()
            stats = context.request.get("/api/reading").json()["stats"]
            self.assertGreaterEqual(stats["read_volumes"], 1)
            self.assertGreaterEqual(stats["this_month"], 1)
            self.assertGreaterEqual(len(context.request.get("/api/reading").json()["queue"]), 1)
            page.wait_for_timeout(400)
            self.assert_clean_view(page, "mobile/lecture")
            page.screenshot(path=str(SHOTS / "mobile-lecture-apres.png"), full_page=True)
            for asset in ("/assets/manifest.webmanifest", "/assets/icon-192.png", "/assets/icon-512.png", "/assets/icon-maskable-512.png"):
                self.assertEqual(context.request.get(asset).status, 200, asset)
            manifest = context.request.get("/assets/manifest.webmanifest").json()
            self.assertEqual(manifest["short_name"], "MangaTrack")
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual(errors, [])

    def test_dark_mode_screens(self):
        context = self.browser.new_context(base_url=self.base, viewport={"width": 390, "height": 844}, color_scheme="dark")
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        try:
            page.goto("/login")
            page.fill("input[name=username]", "admin")
            page.fill("input[name=password]", PASSWORD)
            page.click("button[type=submit]")
            page.locator("#view [data-widget]").first.wait_for(timeout=15000)
            background = page.evaluate("getComputedStyle(document.body).backgroundColor")
            self.assertEqual(background, "rgb(17, 16, 20)")  # --bg sombre (#111014)
            page.screenshot(path=str(SHOTS / "mobile-sombre-accueil.png"), full_page=True)
            page.goto("/#/achats/budget")
            self.settle(page)
            page.screenshot(path=str(SHOTS / "mobile-sombre-achats.png"))
        finally:
            context.close()
        self.assertEqual(errors, [])

    def test_store_mode_cart_and_purchase(self):
        context, page, external, errors = self.open(390, 844)
        page.set_default_timeout(10000)
        try:
            page.goto("/#/magasin")
            self.settle(page)
            field = page.get_by_label("ISBN ou titre")
            verdicts = {"978-2-505-08828-8": "Il vous manque", "9782723492607": "Déjà possédé", "9780000000002": "ISBN 9780000000002 inconnu"}
            for isbn, expected in verdicts.items():
                field.fill(isbn)
                field.press("Enter")
                page.locator(".shop-verdict", has_text=expected).wait_for()
                if expected == "Il vous manque":
                    page.get_by_role("button", name="Ajouter au panier").click()
                    page.locator(".shop-cart", has_text=f"t.{self.store_missing['number']}").wait_for()
            self.assert_clean_view(page, "mobile/magasin")
            page.screenshot(path=str(SHOTS / "mobile-magasin.png"), full_page=True)
            page.get_by_role("button", name="J'ai acheté ces tomes").click()
            page.locator(".toast", has_text="Achat enregistré").first.wait_for()
            state = {v["id"]: v["state"] for v in context.request.get("/api/data").json()["volumes"]}
            self.assertEqual(state[self.store_missing["id"]], "possede")
            paid = context.request.get("/api/ledger").json()["lines"]
            self.assertTrue(any(line.get("volume_id") == self.store_missing["id"] for line in paid), "achat direct au registre")
            # Tome avec ISBN : lien d'achat direct (fiche produit Amazon) proposé par le serveur au panneau tome.
            links = context.request.get(f"/api/volumes/{self.store_owned['id']}/shops").json()["links"]
            self.assertIn("https://www.amazon.fr/dp/2723492605", [link.get("buy_url") for link in links])
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual(errors, [])

    def test_bulk_read_in_series_sheet_and_theme_toggle(self):
        """Lecture en masse (v3 : grille de la fiche ; le mode Lecture de la fiche est couvert par
        test_v4_serie.py) depuis Collection › Tomes › Sélection › Lu, puis thème mémorisé."""
        context, page, external, errors = self.open(390, 844)
        page.set_default_timeout(8000)
        try:
            data = context.request.get("/api/data").json()
            edition = next(e for e in data["editions"] if e["series"] == "Le Dernier Sabre")
            page.goto("/#/collection?q=%22Le%20Dernier%20Sabre%22%20tome%3C5")
            self.settle(page)
            self.mobile_tomes_selection(page)
            page.get_by_role("button", name="Tout (4)").click()
            page.locator(".lib-selbar-actions").get_by_role("button", name="Lu").click()
            page.get_by_role("dialog").get_by_role("button", name="Marquer lus").click()
            page.locator(".toast", has_text="4 tomes marqués lus").first.wait_for()
            volumes = context.request.get("/api/data").json()["volumes"]
            read = sorted(v["number"] for v in volumes if v["edition_id"] == edition["id"] and v["read"])
            self.assertEqual(read, [1, 2, 3, 4])
            page.screenshot(path=str(SHOTS / "mobile-collection-lus.png"))
            page.get_by_role("button", name="Fermer la sélection").click()

            page.goto("/#/parametres/apparence")
            self.settle(page)
            theme = page.locator(".segmented[aria-label='Thème']")
            theme.get_by_role("button", name="Clair").click()
            self.assertEqual(page.evaluate("document.documentElement.dataset.theme"), "light")
            theme.get_by_role("button", name="Sombre").click()
            page.wait_for_timeout(300)
            self.assertEqual(page.evaluate("getComputedStyle(document.body).backgroundColor"), "rgb(17, 16, 20)")
            page.reload()
            self.settle(page)
            self.assertEqual(page.evaluate("document.documentElement.dataset.theme"), "dark")  # mémorisé
            page.goto("/#/collection")
            self.settle(page)
            page.screenshot(path=str(SHOTS / "mobile-collection-sombre.png"))
            page.goto("/#/parametres/apparence")
            self.settle(page)
            page.locator(".segmented[aria-label='Thème']").get_by_role("button", name="Automatique").click()
            self.assertIsNone(page.evaluate("localStorage.getItem('manga-theme')"))
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual(errors, [])

    def test_connector_toggle_in_settings(self):
        context, page, external, errors = self.open(1280, 900)
        page.set_default_timeout(8000)
        try:
            page.goto("/#/parametres/connecteurs")
            self.settle(page)
            row = page.locator(".connector-row", has_text="AniList")
            self.assertFalse(row.locator("input[role=switch]").is_checked())
            row.locator(".switch").click()  # la case native est masquée sous l'interrupteur
            page.locator(".toast", has_text="AniList activé").first.wait_for()
            listed = context.request.get("/api/connectors").json()
            self.assertTrue(next(c for c in listed if c["id"] == "anilist")["enabled"])
            page.locator(".connector-row", has_text="AniList").locator(".switch").click()
            page.locator(".toast", has_text="AniList désactivé").first.wait_for()
            listed = context.request.get("/api/connectors").json()
            self.assertFalse(next(c for c in listed if c["id"] == "anilist")["enabled"])
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual(errors, [])

    # ------------------------------------------------------------------ parité hors fiche (rapport audit-4.0)
    def test_v4_loans_copies_outbox_and_honest_texts(self):
        """Prêts et doublons saisis depuis la collection, report ⇄ consultable et soldé, budget sans
        « null », Idées sans fausse « analyse lancée » quand AniList est coupé."""
        context, page, external, errors = self.open(390, 844)
        page.set_default_timeout(8000)
        headers = {"X-Requested-With": "fetch"}
        tools = [{"id": "nautiljon", "name": "Nautiljon", "url": "https://www.google.com/search?q={query}", "active": True}]
        try:
            api = context.request
            self.assertTrue(api.put("/api/settings", headers=headers, data={"tools": tools}).ok)
            data = api.get("/api/data").json()
            sabre = sorted((v for v in data["volumes"] if v["series"] == "Le Dernier Sabre"), key=lambda v: v["number"])
            self.assertTrue(api.put(f"/api/volumes/{sabre[17]['id']}/owned", headers=headers, data={"owned": True}).ok)

            # Prêts : « Prêter des tomes » dans l'onglet, puis « Rendu ».
            page.goto("/#/collection/prets")
            self.settle(page)
            self.assertNotIn("panneau", page.locator("#view").inner_text())
            page.get_by_role("button", name="Prêter des tomes").first.click()
            dialog = page.get_by_role("dialog", name="Prêter des tomes")
            dialog.get_by_label("Série").select_option(label="Le Dernier Sabre")
            dialog.get_by_label("Tomes prêtés").fill("5-6")
            dialog.get_by_label("Prêtés à").fill("Camille")
            dialog.get_by_role("button", name="Prêter", exact=True).click()
            page.locator(".toast", has_text="2 tomes prêtés à Camille").first.wait_for()
            loans = [r for r in api.get("/api/loans").json() if not r["returned_at"]]
            self.assertEqual(sorted(r["label"] for r in loans), ["Le Dernier Sabre t.5", "Le Dernier Sabre t.6"])
            page.get_by_role("button", name="Rendu", exact=True).first.click()
            page.locator(".toast", has_text="rendu").first.wait_for()
            self.assertEqual(len([r for r in api.get("/api/loans").json() if not r["returned_at"]]), 1)
            self.assert_clean_view(page, "prêts")

            # Doublons : exemplaire supplémentaire sans prix, listé ensuite.
            page.goto("/#/collection/doublons")
            self.settle(page)
            self.assertNotIn("panneau", page.locator("#view").inner_text())
            page.get_by_role("button", name="Ajouter un exemplaire").first.click()
            dialog = page.get_by_role("dialog", name="Ajouter un exemplaire")
            dialog.get_by_label("Série").select_option(label="Le Dernier Sabre")
            dialog.get_by_label("Tome", exact=True).fill("7")
            dialog.get_by_role("button", name="Ajouter l'exemplaire").click()
            page.locator(".toast", has_text="Exemplaire supplémentaire ajouté").first.wait_for()
            page.get_by_role("link", name="Le Dernier Sabre t.7").wait_for()
            copies = api.get(f"/api/volumes/{sabre[6]['id']}/copies").json()
            self.assertEqual(len(copies["extra"]), 1)
            self.assert_clean_view(page, "doublons")

            # Report ⇄ : compteur d'en-tête (mode avancé), liste, « Fait ».
            pending = api.get("/api/outbox").json()
            self.assertGreaterEqual(len(pending), 1)
            page.evaluate("localStorage.setItem('mt4:expert', '1')")
            page.goto("/#/parametres/avance")
            page.reload()
            self.settle(page)
            page.locator("#outbox-link", has_text=f"⇄ {len(pending)}").wait_for()
            report = page.locator("#report")
            report.get_by_role("heading", name=f"À reporter ({len(pending)})").wait_for()
            self.assertEqual(report.get_by_role("link", name="Nautiljon").first.get_attribute("target"), "_blank")
            page.screenshot(path=str(SHOTS / "mobile-report.png"), full_page=True)
            report.get_by_role("button", name="Tout marquer fait").click()
            page.get_by_role("dialog").get_by_role("button", name="Tout marquer fait").click()
            page.locator("#report").get_by_text("Rien à reporter").wait_for()
            self.assertEqual(api.get("/api/outbox").json(), [])
            page.locator("#outbox-link").wait_for(state="hidden")
            self.assert_clean_view(page, "avancé")

            # Textes : budget sans « null », accords ; Idées sans analyse annoncée à tort.
            page.goto("/#/achats/budget")
            self.settle(page)
            self.assertNotIn("tome manquants", page.locator("#view").inner_text())
            self.assert_clean_view(page, "budget")
            page.goto("/#/collection/idees")
            self.settle(page)
            self.assertEqual(page.get_by_role("button", name="Lancer l'analyse").count(), 0)
            if not page.get_by_text("Suggestions du catalogue").count():
                page.get_by_role("link", name="Activer AniList").wait_for()
        finally:
            context.close()
            api_ctx = self.browser.new_context(base_url=self.base)
            api_ctx.request.post("/api/login", data={"username": "admin", "password": PASSWORD}, headers=headers)
            api_ctx.request.put("/api/settings", headers=headers, data={"tools": [{**tools[0], "active": False}]})
            api_ctx.close()
        self.assertEqual(external, [])
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
