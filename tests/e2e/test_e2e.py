"""Parcours navigateur (Playwright Python) : installation neuve, sans compte externe, réseau
externe bloqué, desktop 1280 px et mobile 390 px.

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

    def assert_no_overflow(self, page, label):
        width = page.evaluate("document.documentElement.scrollWidth")
        inner = page.evaluate("window.innerWidth")
        self.assertLessEqual(width, inner + 1, f"débordement horizontal : {label} ({width} > {inner})")

    def tour(self, width, height, name):
        context, page, external, errors = self.open(width, height)
        try:
            for view, selector in (("accueil", ".tiles"), ("collection", "#view .card, #view .shelf, #view table, #view .wall"),
                                   ("lecture", "#reading-body .tiles"), ("stats", "#stats-table table, #stats-table .cards, #stats-table"),
                                   ("manquants", "#view"), ("todo", "#budget .tiles"), ("suggestions", "#view"),
                                   ("reglages", "#connectors-card .shop-list")):
                page.goto(f"/#{view}")
                if view == "reglages":  # rubriques en accordéon : ouvrir celle des connecteurs
                    page.wait_for_selector("#connectors-card .shop-list", state="attached", timeout=15000)
                    page.click("#connectors-card > h2")
                page.wait_for_selector(selector, timeout=15000)
                page.wait_for_timeout(300)
                self.assert_no_overflow(page, f"{name}/{view}")
                page.screenshot(path=str(SHOTS / f"{name}-{view}.png"), full_page=True)
            # Fiche tome : exemplaires et corrections (v3)
            page.goto("/#todo")
            page.wait_for_selector("[data-todo-action]")
            page.screenshot(path=str(SHOTS / f"{name}-commandes.png"), full_page=True)
            page.evaluate(f"openVolume({json.dumps(self.volume_id)})")
            page.wait_for_selector("#volume-v3 [data-copy-form]", state="attached", timeout=10000)
            self.assert_no_overflow(page, f"{name}/fiche-tome")
            page.screenshot(path=str(SHOTS / f"{name}-fiche-tome.png"))
        finally:
            context.close()
        self.assertEqual(external, [], "aucune requête externe ne doit partir du navigateur")
        self.assertEqual([e for e in errors if "favicon" not in e], [])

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
            page.get_by_role("button", name="Lecture", exact=True).click()
            unread = page.locator(".vol-grid .vol[data-mode=lecture][data-state=possede]").first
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


    def test_v4_shops_and_previous_missing_volumes(self):
        context, page, external, errors = self.open(390, 844)
        query = "Naruto Two Blue Vortex tome 1"
        try:
            page.route("**/api/search", lambda route: route.fulfill(json={
                "results": [{"name": "Librairie Démo", "status": "ok", "url": self.base,
                             "results": [{"price": 7.5, "match": True, "url": self.base}]}],
            }))
            search = page.locator("#global-search")
            search.fill(query)
            page.get_by_role("link", name="Voir tous les résultats").click()
            page.get_by_text("Comparer les prix en boutique", exact=True).click()
            page.get_by_text("Librairie Démo", exact=True).wait_for(timeout=5000)
            page.get_by_role("button", name="Ajouter à la liste d’achats").click()
            page.get_by_role("link", name="Voir la liste d’achats").wait_for(timeout=5000)
            self.assertTrue(any(t["label"] == query for t in context.request.get("/api/todos").json()))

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
            remove = page.get_by_role("button", name="Retirer cette série", exact=True)
            remove.click()
            dialog = page.get_by_role("dialog", name="Retirer cette série de la collection ?")
            dialog.get_by_role("button", name="Annuler").click()
            self.assertTrue(context.request.get(f"/api/series/{sid}/sheet").json()["in_collection"])
            remove.click()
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
            remove.wait_for()
            restored = context.request.get(f"/api/series/{sid}/sheet").json()
            self.assertTrue(restored["in_collection"])
            self.assertEqual(restored["progress"]["owned"], 2)
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual(errors, [])


    def test_desktop_tour(self):
        self.tour(1280, 900, "desktop")

    def test_mobile_tour(self):
        self.tour(390, 844, "mobile")

    def test_receive_order_in_browser(self):
        context, page, _external, errors = self.open(1280, 900)
        try:
            page.goto("/#todo")
            page.wait_for_selector("[data-todo-action=receive]")
            page.click("[data-todo-action=receive]")
            page.wait_for_selector("#toast:has-text('Reçu')")
            data = page.evaluate("fetch('/api/budget/overview').then(r => r.json())")
            self.assertEqual(data["committed"], 0)
            self.assertGreater(data["paid"], 0)
            # Deuxième réception impossible depuis l'interface : le bouton a disparu.
            page.wait_for_timeout(500)
            self.assertEqual(page.locator("[data-todo-action=receive]").count(), 0)
        finally:
            context.close()
        self.assertEqual(errors, [])

    def test_offline_pwa_queue_replay_and_purge(self):
        context = self.browser.new_context(base_url=self.base, viewport={"width": 390, "height": 844})
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        try:
            page.goto("/login")
            page.fill("input[name=password]", PASSWORD)
            page.click("button[type=submit]")
            page.wait_for_selector("#view .tiles", timeout=15000)
            page.evaluate("async () => { await navigator.serviceWorker.ready; }")
            page.reload()  # cette fois servie via le service worker : la coquille est mise en cache
            page.wait_for_selector("#view .tiles", timeout=15000)
            page.wait_for_timeout(800)  # instantané IndexedDB écrit après le chargement
            context.set_offline(True)
            page.reload()
            page.wait_for_selector("#offline-banner:has-text('Hors ligne')", timeout=15000)
            page.wait_for_selector("#view .tiles", timeout=15000)
            page.screenshot(path=str(SHOTS / "mobile-hors-ligne.png"), full_page=True)
            result = page.evaluate(f"send('/api/volumes/{self.offline_volume}/owned', 'PUT', {{ owned: true }})")
            self.assertTrue(result["queued"])
            page.wait_for_selector("#offline-banner:has-text('1 modification')")
            context.set_offline(False)
            page.evaluate("offlineReplay()")
            page.wait_for_selector("#toast:has-text('envoyée')", timeout=15000)
            state = {v["id"]: v["state"] for v in context.request.get("/api/data").json()["volumes"]}
            self.assertEqual(state[self.offline_volume], "possede")
            # Déconnexion : bases locales, cache et service worker purgés.
            page.evaluate("document.querySelector('[data-logout]') || (location.hash = 'reglages')")
            page.wait_for_selector("[data-logout]", state="attached", timeout=10000)
            page.evaluate("document.querySelector('[data-logout]').click()")
            for _ in range(75):  # la navigation peut être relancée pendant la purge du service worker
                if page.url.endswith("/login"):
                    break
                page.wait_for_timeout(200)
            page.wait_for_selector("input[name=password]", timeout=15000)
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
        try:
            page.goto("/#reglages")
            page.wait_for_selector("#sources-card [data-import-file]", state="attached", timeout=15000)
            page.click("#sources-card > h2")
            page.set_input_files("#sources-card [data-import-file]", str(path))
            page.wait_for_selector(".import-preview:has-text('Import Excel Démo')", timeout=15000)
            page.screenshot(path=str(SHOTS / "desktop-import-apercu.png"))
            titles = {e["series"] for e in page.evaluate("fetch('/api/data').then(r => r.json())")["editions"]}
            self.assertNotIn("Import Excel Démo", titles)  # aperçu : rien d'écrit
            page.click("[data-import-apply]")
            page.wait_for_selector("#import-report:has-text('séries créées')", timeout=15000)
            editions = {e["series"]: e for e in page.evaluate("fetch('/api/data').then(r => r.json())")["editions"]}
            self.assertEqual(editions["Import Excel Démo"]["owned"], 2)
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual(errors, [])

    def test_box_created_from_edition_dialog(self):
        context, page, external, errors = self.open(390, 844)
        try:
            data = page.evaluate("fetch('/api/data').then(r => r.json())")
            edition = next(e for e in data["editions"] if e["series"] == "Lame d'Encre")
            page.evaluate(f"openEdition({json.dumps(edition['id'])})")
            page.wait_for_selector("#edition-v3 [data-box-form]", state="attached", timeout=10000)
            page.click("#edition-v3 details summary:has-text('coffret')")
            page.fill("[data-box-form] input[name=title]", "Coffret fin de série")
            page.fill("[data-box-form] input[name=numbers]", "13-14")
            page.check("[data-box-form] input[name=owned]")
            page.click("[data-box-form] button[type=submit]")
            page.wait_for_selector("#edition-v3 [data-box]:checked", timeout=10000)
            self.assert_no_overflow(page, "mobile/fiche-edition")
            page.screenshot(path=str(SHOTS / "mobile-fiche-edition.png"))
            volumes = page.evaluate("fetch('/api/data').then(r => r.json())")["volumes"]
            owned = sorted(v["number"] for v in volumes if v["edition_id"] == edition["id"] and v["state"] == "possede")
            self.assertIn(13, owned)
            self.assertIn(14, owned)
            page.wait_for_selector("#edition-v3 [data-range-form]", state="attached", timeout=10000)
            page.fill("[data-range-form] input[name=numbers]", "12")
            page.click("[data-range-form] button[value='1']")
            page.wait_for_selector("#toast:has-text('1 tome(s) ajouté(s)')", timeout=10000)
            volumes = page.evaluate("fetch('/api/data').then(r => r.json())")["volumes"]
            self.assertIn(12, [v["number"] for v in volumes if v["edition_id"] == edition["id"] and v["state"] == "possede"])
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual(errors, [])

    def test_reading_view_mark_read_and_queue(self):
        context, page, external, errors = self.open(390, 844)
        try:
            page.goto("/#lecture")
            page.wait_for_selector("#reading-body [data-queue]", timeout=15000)
            page.click("#reading-body [data-queue]")
            page.wait_for_selector("#toast:has-text('liste de lecture')")
            page.wait_for_selector("#reading-body [data-unqueue]", timeout=10000)
            page.click("#reading-body [data-read]")
            page.wait_for_selector("#toast:has-text('Lu')")
            stats = page.evaluate("fetch('/api/reading').then(r => r.json())")["stats"]
            self.assertGreaterEqual(stats["read_volumes"], 1); self.assertGreaterEqual(stats["this_month"], 1)
            page.wait_for_timeout(400)
            self.assert_no_overflow(page, "mobile/lecture")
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
        try:
            page.goto("/login")
            page.fill("input[name=password]", PASSWORD)
            page.click("button[type=submit]")
            page.wait_for_selector("#view .tiles", timeout=15000)
            background = page.evaluate("getComputedStyle(document.body).backgroundColor")
            self.assertEqual(background, "rgb(14, 15, 19)")  # --bg sombre
            page.screenshot(path=str(SHOTS / "mobile-sombre-accueil.png"), full_page=True)
            page.goto("/#todo")
            page.wait_for_selector("#budget .tiles", timeout=15000)
            page.screenshot(path=str(SHOTS / "mobile-sombre-achats.png"))
        finally:
            context.close()

    def test_store_mode_cart_and_purchase(self):
        context, page, external, errors = self.open(390, 844)
        try:
            page.goto("/#magasin")
            page.wait_for_selector("[data-store-form]", timeout=15000)
            for isbn in ("978-2-505-08828-8", "9782723492607", "9780000000002"):
                page.fill("[data-store-form] input[name=isbn]", isbn)
                page.press("[data-store-form] input[name=isbn]", "Enter")
                page.wait_for_timeout(500)
            page.wait_for_selector(".store-line:has-text('Il vous manque')", timeout=10000)
            page.wait_for_selector(".store-line:has-text('Déjà possédé')")
            page.wait_for_selector("#store-cart:has-text('9780000000002')")  # inconnu signalé
            self.assert_no_overflow(page, "mobile/magasin")
            page.screenshot(path=str(SHOTS / "mobile-magasin.png"), full_page=True)
            page.click("[data-cart-bought]")
            page.wait_for_selector("#toast:has-text('Achats enregistrés')", timeout=10000)
            state = {v["id"]: v["state"] for v in page.evaluate("fetch('/api/data').then(r => r.json())")["volumes"]}
            self.assertEqual(state[self.store_missing["id"]], "possede")
            # Fiche du tome possédé avec ISBN : bouton d'achat direct (fiche produit Amazon).
            page.evaluate(f"openVolume({json.dumps(self.store_owned['id'])})")
            page.wait_for_selector("a:has-text('Acheter sur Amazon')", timeout=10000)
            href = page.get_attribute("a:has-text('Acheter sur Amazon')", "href")
            self.assertEqual(href, "https://www.amazon.fr/dp/2723492605")
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual(errors, [])

    def test_bulk_read_in_series_sheet_and_theme_toggle(self):
        context, page, external, errors = self.open(390, 844)
        try:
            data = page.evaluate("fetch('/api/data').then(r => r.json())")
            edition = next(e for e in data["editions"] if e["series"] == "Brume Céleste")
            fourth = next(v for v in data["volumes"] if v["edition_id"] == edition["id"] and v["number"] == 4)
            page.evaluate(f"openSeries({json.dumps(edition['series_id'])})")
            page.wait_for_selector("#dialog [data-grid-mode=lecture]", timeout=10000)
            page.click("#dialog [data-grid-mode=lecture]")
            page.wait_for_selector("#dialog .vol-grid.reading-mode", timeout=10000)
            page.click(f"#dialog .vol-grid.reading-mode [data-vol='{fourth['id']}']")
            page.wait_for_selector("#toast:has-text('Lu jusqu')", timeout=10000)
            page.wait_for_selector(f"#dialog [data-vol='{fourth['id']}'].read", timeout=10000)
            page.screenshot(path=str(SHOTS / "mobile-serie-lecture.png"))
            volumes = page.evaluate("fetch('/api/data').then(r => r.json())")["volumes"]
            read = sorted(v["number"] for v in volumes if v["edition_id"] == edition["id"] and v["read"])
            self.assertEqual(read, [1, 2, 3, 4])
            page.keyboard.press("Escape")
            page.goto("/#collection")
            page.wait_for_selector(".shelf-read", timeout=10000)
            page.click("#theme-btn")  # auto -> clair
            self.assertEqual(page.evaluate("document.documentElement.dataset.theme"), "light")
            page.click("#theme-btn")  # clair -> sombre
            self.assertEqual(page.evaluate("getComputedStyle(document.body).backgroundColor"), "rgb(14, 15, 19)")
            page.reload()
            page.wait_for_selector("#view .shelf", timeout=10000)
            self.assertEqual(page.evaluate("document.documentElement.dataset.theme"), "dark")  # mémorisé
            page.screenshot(path=str(SHOTS / "mobile-collection-sombre.png"))
            page.click("#theme-btn")  # retour automatique
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual(errors, [])

    def test_connector_toggle_in_settings(self):
        context, page, _external, errors = self.open(1280, 900)
        try:
            page.goto("/#reglages")
            page.wait_for_selector("[data-connector=anilist]", state="attached")
            page.click("#connectors-card > h2")
            self.assertFalse(page.is_checked("[data-connector=anilist]"))
            page.check("[data-connector=anilist]")
            page.wait_for_selector("#toast:has-text('Activé')")
            listed = page.evaluate("fetch('/api/connectors').then(r => r.json())")
            self.assertTrue(next(c for c in listed if c["id"] == "anilist")["enabled"])
            page.uncheck("[data-connector=anilist]")
            page.wait_for_timeout(500)
        finally:
            context.close()
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
