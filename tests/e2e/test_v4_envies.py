"""Envies (Achats › Envies, besoin B5) et couverture par tome (besoin D5), navigateur réel.

Serveur isolé de test_e2e.BrowserTests (connecteurs coupés, appels externes bloqués), sans ses tests.
Lancement : E2E=1 python -m unittest tests.e2e.test_v4_envies -v
Captures : tests/e2e/screenshots/apres/prix/ (envies-*, couverture-*).
"""
import base64
import unittest

from tests.e2e import test_e2e as base

SHOTS = base.SHOTS / "apres" / "prix"
H = {"X-Requested-With": "fetch"}
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
COVER_URL = "https://exemple.invalid/couverture-t2.jpg"


@unittest.skipUnless(base.os.getenv("E2E") == "1" and base.sync_playwright, "E2E=1 et Playwright requis")
class EnviesBrowserTests(unittest.TestCase):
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

    def make(self, context, title, released, owned):
        made = context.request.post("/api/local/series/create", headers=H, data={
            "title": title, "publisher": "Éditions Fictives", "released": released, "owned": owned})
        self.assertTrue(made.ok, made.text())
        return made.json()

    def wish_item(self, context, sid, sort="priority"):
        items = context.request.get(f"/api/wishlist?sort={sort}").json()["items"]
        return next((i for i in items if i["kind"] == "series" and i["series_id"] == sid), None)

    # ------------------------------------------------------------------ envies
    def test_wishlist_add_priority_sort_remove(self):
        for width in (390, 1440):
            with self.subTest(width=width):
                context, page, external, errors = self.open(width, 900)
                page.set_default_timeout(8000)
                try:
                    made = self.make(context, f"Envie Test {width}", 3, "")
                    sid = made["series_id"]
                    page.goto(f"/#/serie/{sid}")
                    page.reload()
                    page.get_by_role("button", name="Ajouter à mes envies").click()
                    page.get_by_role("button", name="Dans mes envies").wait_for()
                    item = self.wish_item(context, sid)
                    self.assertTrue(item and item["wish"])
                    owned = [v for v in context.request.get("/api/data").json()["volumes"] if v["edition_id"] == made["edition_id"] and v["state"] == "possede"]
                    self.assertEqual(owned, [], "une envie n'entre jamais dans la collection")
                    page.goto("/#/achats/envies")
                    self.settle(page)
                    row = page.locator(f'.envie-row[data-series-id="{sid}"]')
                    row.wait_for()
                    self.assertIn("Normale", row.locator(".prio-badge").inner_text())
                    row.get_by_label(f"Priorité de Envie Test {width}").select_option("1")
                    page.get_by_text("Priorité enregistrée.").wait_for()
                    page.locator(f'.envie-row[data-series-id="{sid}"][data-priority="1"]').wait_for()
                    self.assertEqual(self.wish_item(context, sid)["priority"], 1)
                    self.assertTrue(self.wish_item(context, sid)["wish"], "changer la priorité garde l'envie")
                    page.get_by_role("group", name="Trier les envies").get_by_role("button", name="Coût").click()
                    page.locator(f'.envie-row[data-series-id="{sid}"]').wait_for()
                    self.assertGreaterEqual(page.locator(".envies-total").count(), 1)
                    self.assert_clean_view(page, f"envies-{width}")
                    page.screenshot(path=str(SHOTS / f"envies-{width}.png"), full_page=True)
                    page.locator(f'.envie-row[data-series-id="{sid}"]').get_by_role("button", name="Retirer des envies").click()
                    page.get_by_text("Retirée des envies.").wait_for()
                    item = self.wish_item(context, sid)
                    self.assertFalse(item and item["wish"])
                finally:
                    context.close()
                self.assertEqual(external, [])
                self.assertEqual([e for e in errors if "favicon" not in e], [])

    def test_wishlist_dark_capture(self):
        context, page, external, errors = self.open(768, 900)
        page.emulate_media(color_scheme="dark")
        try:
            sid = self.make(context, "Envie Sombre", 2, "")["series_id"]
            context.request.put(f"/api/wishlist/series/{sid}", headers=H, data={"wish": True, "priority": 3})
            page.goto("/#/achats/envies")
            self.settle(page)
            page.locator(f'.envie-row[data-series-id="{sid}"][data-priority="3"]').wait_for()
            self.assert_clean_view(page, "envies-sombre")
            page.screenshot(path=str(SHOTS / "envies-768-dark.png"), full_page=True)
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual([e for e in errors if "favicon" not in e], [])

    # ------------------------------------------------------------------ couverture par tome
    def test_volume_cover_url_file_errors_and_grid(self):
        context, page, external, errors = self.open(390, 844)
        page.set_default_timeout(8000)
        api = context.request
        try:
            made = self.make(context, "Couverture Test", 3, "1-3")
            vid = next(v["id"] for v in api.get("/api/data").json()["volumes"] if v["edition_id"] == made["edition_id"] and v["number"] == 2)
            sid = made["series_id"]
            page.goto(f"/#/serie/{sid}/tome/{vid}")
            page.reload()
            panel = page.locator(".sheet .tome-panel")
            panel.get_by_role("button", name="Changer la couverture").click()
            pane = panel.locator("[data-pane=couverture]")
            # Adresse https (l'image externe est bloquée par le test : seul l'enregistrement compte).
            pane.get_by_label("Adresse de l'image (https)").fill(COVER_URL)
            pane.get_by_role("button", name="Utiliser cette adresse").click()
            page.get_by_text("Couverture enregistrée.").wait_for()
            vol = next(v for v in api.get("/api/data").json()["volumes"] if v["id"] == vid)
            self.assertEqual(vol["image"], COVER_URL)  # tome local : écrit directement (image_custom réservé à la surcouche)
            # Fichier PNG valide.
            pane = page.locator(".sheet [data-pane=couverture]")
            pane.locator("input[type=file]").set_input_files({"name": "t2.png", "mimeType": "image/png", "buffer": PNG})
            pane.get_by_role("button", name="Importer le fichier").click()
            page.get_by_text("Couverture importée.").wait_for()
            vol = next(v for v in api.get("/api/data").json()["volumes"] if v["id"] == vid)
            self.assertTrue(vol["image"].startswith("/api/covers/"), vol["image"])
            # Faux PNG : refus serveur 415, message clair ; fichier trop lourd : refus avant envoi.
            pane = page.locator(".sheet [data-pane=couverture]")
            pane.locator("input[type=file]").set_input_files({"name": "faux.png", "mimeType": "image/png", "buffer": b"<svg></svg>"})
            pane.get_by_role("button", name="Importer le fichier").click()
            page.get_by_text("Format refusé").wait_for()
            pane.locator("input[type=file]").set_input_files({"name": "gros.png", "mimeType": "image/png", "buffer": PNG + b"0" * (2 * 1024 * 1024)})
            pane.get_by_role("button", name="Importer le fichier").click()
            page.get_by_text("Image trop lourde").wait_for()
            self.assert_no_overflow(page, "couverture-panneau")
            page.screenshot(path=str(SHOTS / "couverture-390.png"))
            # Grille : option « Couvertures des tomes », le tome 2 a sa couverture propre.
            page.keyboard.press("Escape")
            page.locator(".sheet").wait_for(state="detached")
            page.get_by_text("Couvertures des tomes").click()
            cell = page.locator(f'.vol-grid--covers .vol-cover-cell:has(.vol[data-volume-id="{vid}"])')
            cell.wait_for()
            self.assertEqual(cell.get_attribute("data-own"), "1")
            self.assert_clean_view(page, "couverture-grille")
            page.screenshot(path=str(SHOTS / "couverture-grille-390.png"), full_page=True)
            # Retirer : retour à la couverture de la source (tome local : aucune).
            page.goto(f"/#/serie/{sid}/tome/{vid}")
            panel = page.locator(".sheet .tome-panel")
            panel.get_by_role("button", name="Changer la couverture").click()
            panel.get_by_role("button", name="Retirer la couverture choisie").click()
            page.get_by_text("Couverture retirée.").wait_for()
            vol = next(v for v in api.get("/api/data").json()["volumes"] if v["id"] == vid)
            self.assertIsNone(vol["image"])
        finally:
            context.close()
        self.assertEqual([u for u in external if u != COVER_URL], [])
        # 415 attendu, journalisé par Chromium comme ressource en échec (pas une erreur JS).
        self.assertEqual([e for e in errors if "favicon" not in e and "status of 415" not in e
                          and "ERR_FAILED" not in e], [])


if __name__ == "__main__":
    unittest.main()
