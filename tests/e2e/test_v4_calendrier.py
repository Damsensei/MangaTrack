"""Calendrier mensuel (core/calendar.js) : Achats › Calendrier et widget d'accueil « Prochaines sorties ».

Serveur isolé de test_e2e.BrowserTests (connecteurs coupés, appels externes bloqués), sans ses tests.
Lancement : E2E=1 python -m unittest tests.e2e.test_v4_calendrier -v
Captures : tests/e2e/screenshots/apres/calendrier/ (e2e-*).
"""
import datetime
import unittest

from tests.e2e import test_e2e as base

SHOTS = base.SHOTS / "apres" / "calendrier"
H = {"X-Requested-With": "fetch"}


@unittest.skipUnless(base.os.getenv("E2E") == "1" and base.sync_playwright, "E2E=1 et Playwright requis")
class CalendarBrowserTests(unittest.TestCase):
    setUpClass = classmethod(base.BrowserTests.setUpClass.__func__)
    tearDownClass = classmethod(base.BrowserTests.tearDownClass.__func__)
    open = base.BrowserTests.open
    settle = base.BrowserTests.settle
    assert_no_overflow = base.BrowserTests.assert_no_overflow
    assert_clean_view = base.BrowserTests.assert_clean_view
    STRAY_TEXT = base.BrowserTests.STRAY_TEXT

    @classmethod
    def seed(cls):
        """Une série suivie avec deux tomes à paraître le même jour (dans 10 jours)."""
        context = cls.browser.new_context(base_url=cls.base)
        api = context.request
        assert api.post("/api/login", data={"username": "admin", "password": base.PASSWORD}, headers=H).ok
        made = api.post("/api/local/series/create", headers=H, data={
            "title": "Calendrier Test", "publisher": "Éditions Fictives", "released": 3, "total": 5, "owned": "1-3", "status": "en_cours"}).json()
        cls.day = (datetime.date.today() + datetime.timedelta(days=10)).isoformat()
        volumes = [v for v in api.get("/api/data").json()["volumes"] if v["edition_id"] == made["edition_id"] and v["state"] != "possede"]
        for v in volumes:
            assert api.put(f"/api/catalog/volume/{v['id']}", headers=H, data={"field": "release_date", "value": cls.day}).ok
        context.close()

    def setUp(self):
        SHOTS.mkdir(parents=True, exist_ok=True)

    def test_calendar_filter_and_toggle(self):
        for width in (390, 1440):
            with self.subTest(width=width):
                context, page, external, errors = self.open(width, 900)
                page.set_default_timeout(8000)
                try:
                    page.goto("/#/achats/calendrier")
                    self.settle(page)
                    if self.day[:7] != datetime.date.today().isoformat()[:7]:
                        page.get_by_role("button", name="Mois suivant").click()
                    day = page.locator(f'.mcal-day[data-date="{self.day}"]')
                    self.assertIn(": 2 sorties", day.get_attribute("aria-label"))
                    day.click()
                    self.assertEqual(day.get_attribute("aria-pressed"), "true")
                    self.assertEqual(page.locator("[data-testid=calendrier-sorties] .todo-card").count(), 2)
                    self.assert_clean_view(page, f"calendrier-{width}")
                    page.screenshot(path=str(SHOTS / f"e2e-achats-{width}.png"), full_page=True)
                    page.locator(f'.mcal-day[data-date="{self.day}"]').click()
                    self.assertEqual(page.locator(f'.mcal-day[data-date="{self.day}"]').get_attribute("aria-pressed"), "false")
                    # Masquer : mémorisé (préférences) après rechargement, puis réaffiché.
                    page.get_by_role("button", name="Masquer le calendrier").click()
                    page.locator(".mcal").wait_for(state="detached")
                    page.wait_for_timeout(500)
                    page.reload()
                    page.get_by_role("button", name="Afficher le calendrier").click()
                    page.locator(".mcal").wait_for()
                    # Accueil : mini-calendrier du widget « Prochaines sorties ».
                    page.goto("/#/")
                    page.locator("[data-widget=sorties] .mcal").wait_for()
                    self.assert_no_overflow(page, f"accueil-{width}")
                    page.locator("[data-widget=sorties]").screenshot(path=str(SHOTS / f"e2e-accueil-{width}.png"))
                finally:
                    page.wait_for_timeout(300)
                    context.close()
                self.assertEqual(external, [])
                self.assertEqual(errors, [])
