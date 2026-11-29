"""Hors ligne v4 (validation utilisateurs 4.0, P1) : une page jamais ouverte en ligne s'affiche
hors ligne (modules pré-cachés par le service worker) et un écran en erreur se relance seul au
retour du réseau. Serveur et données de tests/e2e/test_e2e.py.
Lancement : E2E=1 python -m unittest tests.e2e.test_v4_offline -v
"""
from tests.e2e import test_e2e as base


class OfflineBrowserTests(base.BrowserTests):
    def test_never_visited_page_offline_then_auto_retry_online(self):
        context = self.browser.new_context(base_url=self.base, viewport={"width": 390, "height": 844})
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_default_timeout(15000)
        try:
            page.goto("/login")
            page.fill("input[name=username]", "admin")
            page.fill("input[name=password]", base.PASSWORD)
            page.click("button[type=submit]")
            page.locator("#view [data-widget]").first.wait_for()
            page.evaluate("async () => { await navigator.serviceWorker.ready; }")
            # Pré-cache à l'installation : modules de page jamais visités compris.
            page.wait_for_function("""async () => {
                const keys = await caches.keys();
                for (const k of keys) {
                    const c = await caches.open(k);
                    if (await c.match('/assets/v4/pages/stats.js') && await c.match('/assets/v4/pages/parametres.js')) return true;
                }
                return false; }""", polling=200)
            page.reload()
            page.locator("#view [data-widget]").first.wait_for()
            page.wait_for_timeout(800)  # instantané IndexedDB
            context.set_offline(True)
            page.goto("/#/stats")  # jamais ouverte en ligne dans ce contexte
            page.wait_for_function("() => !document.querySelector('#view[aria-busy]')")
            page.wait_for_timeout(500)
            text = page.locator("#view").inner_text()
            self.assertNotIn("dynamically imported module", text)
            self.assertNotIn("Failed to fetch", text)
            # Écran resté en erreur (données du serveur requises) : relancé au retour du réseau.
            page.goto("/#/parametres/donnees")
            page.locator("#view .error-state").wait_for()
            context.set_offline(False)
            page.evaluate("window.dispatchEvent(new Event('online'))")  # set_offline ne l'émet pas toujours
            page.locator("#view .error-state").wait_for(state="detached")
            page.get_by_text("Sauvegardes").first.wait_for()
        finally:
            context.close()
        self.assertEqual([e for e in errors if "Failed to fetch" not in e], [])
