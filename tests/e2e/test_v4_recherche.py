"""Recherche universelle, règle « collection = possession » et descriptifs (navigateur réel).

Serveur Uvicorn isolé (base temporaire, connecteurs désactivés) ; les réponses AniList sont
simulées côté navigateur (page.route) ou écrites dans la base de test : aucun réseau externe.
Lancement : E2E=1 python -m unittest tests.e2e.test_v4_recherche -v
"""
import json
import sqlite3
import unittest
from contextlib import closing

from tests.e2e import test_e2e as base

PASSWORD, SHOTS = base.PASSWORD, base.SHOTS

H = {"X-Requested-With": "fetch"}
ANILIST = {"anilist_id": 515151, "title": "Kaze no Shirube", "title_en": "Wind Guide", "native": "風の標", "volumes": 7,
           "status": "FINISHED", "score": 78, "cover": None, "genres": ["Adventure"], "url": "https://anilist.co/manga/515151",
           "match": 0.95, "years": [2015, 2019]}
DISCOVER = {"anilist_id": 515151, "errors": [], "title": "Wind Guide", "native": "風の標", "cover": None, "score": 78,
            "status": "FINISHED", "volumes_jp": 7, "genres": ["Adventure"], "tags": ["Travel"], "years": [2015, 2019],
            "summary": "Une guide traverse les plaines venteuses.", "summary_source": "Wikipédia", "links": [], "shops": [],
            "series_id": None, "in_collection": False}
CACHED_ANILIST = {"anilist_id": 99, "url": "https://anilist.co/manga/99", "match": 1.0, "title": "Lame d'Encre", "title_en": None,
                  "native": None, "score": 84, "popularity": 4321, "favourites": 1, "status": "RELEASING", "volumes": 15,
                  "chapters": None, "years": [2018, None], "country": "JP", "format": "MANGA", "genres": ["Action", "Drama"],
                  "tags": ["Calligraphie"], "description_en": "An ink blade.", "cover": None, "recommendations": []}
CACHED_WIKI = {"title": "Lame d'Encre", "extract": "Un calligraphe découvre que son encre tranche le réel.",
               "url": "https://fr.wikipedia.org/wiki/Lame", "thumbnail": None}


class SearchBrowserTests(base.BrowserTests):
    """Réutilise le serveur, les données fictives et la connexion de tests/e2e/test_e2e.py."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        context = cls.browser.new_context(base_url=cls.base)
        api = context.request
        assert api.post("/api/login", data={"username": "admin", "password": PASSWORD}, headers=H).ok
        cls.lame_id = next(e["series_id"] for e in api.get("/api/data").json()["editions"] if e["series"] == "Lame d'Encre")
        context.close()
        # Descriptif déjà en cache (ancien : l'actualisation échouera, connecteurs coupés).
        with closing(sqlite3.connect(f"{cls.tmp.name}/mangacollec-addon.db")) as connection, connection:
            connection.execute(
                "INSERT OR REPLACE INTO series_info(series_id, anilist_id, anilist_json, anilist_at, anilist_manual, wiki_json, wiki_at) "
                "VALUES(?,?,?,?,0,?,?)", (cls.lame_id, 99, json.dumps(CACHED_ANILIST), "2000-01-01T00:00:00+00:00",
                                          json.dumps(CACHED_WIKI), "2000-01-01T00:00:00+00:00"))

    def counters(self, context):
        stats = context.request.get("/api/stats").json()["overview"]
        totals = context.request.get("/api/data").json()["stats"]["totals"]
        return {"owned": stats["owned"], "series": stats["series"], "editions_owned": stats["editions_owned"],
                "data_series": totals["series"], "data_volumes": totals["volumes"]}

    def simulate_anilist(self, page, anilist=ANILIST, discover=DISCOVER):
        """Connecteurs AniList/Wikipédia « actifs » vus du navigateur ; réponses simulées."""
        listing = [{"id": cid, "enabled": cid in ("anilist", "wikipedia")} for cid in
                   ("mangacollec", "anilist", "wikipedia", "openlibrary", "googlebooks", "shops")]
        page.route("**/api/connectors", lambda route: route.fulfill(json=listing))
        page.route("**/api/catalog/anilist?*", lambda route: route.fulfill(json={"result": anilist}))
        page.route(f"**/api/discover/{anilist['anilist_id']}", lambda route: route.fulfill(json=discover))

    def check_page(self, page, label):
        self.assert_no_overflow(page, label)
        page.screenshot(path=str(SHOTS / f"recherche-{label}.png"), full_page=True)

    def test_follow_then_buy_an_online_series_never_enters_the_collection(self):
        for width, height in ((390, 844), (1440, 900)):
            with self.subTest(width=width):
                self._follow_then_buy(width, height)

    def _follow_then_buy(self, width, height):
        context, page, external, errors = self.open(width, height)
        page.set_default_timeout(8000)
        title = f"Wind Guide {width}"
        try:
            # Résultat AniList distinct par largeur : la série locale ne doit pas être réutilisée.
            self.simulate_anilist(page, {**ANILIST, "anilist_id": 515151 + width, "title_en": title},
                                  {**DISCOVER, "anilist_id": 515151 + width, "title": title})
            before = self.counters(context)
            search = page.locator("#global-search")
            search.fill("Wind Guide")
            online = page.locator("[data-group=en-ligne]")
            online.get_by_role("option", name=title).wait_for()
            self.assertIn("Trouvées en ligne", online.inner_text())
            self.check_page(page, f"{width}-resultats")
            online.get_by_role("option", name=title).click()
            page.wait_for_url("**/#/decouverte/*")
            page.get_by_text("Une guide traverse les plaines venteuses.").wait_for()
            self.check_page(page, f"{width}-decouverte")
            self.assertNotIn("null", page.locator("#view").inner_text())
            page.get_by_role("button", name="Suivre cette série").click()
            dialog = page.get_by_role("dialog")
            self.assertEqual(dialog.get_by_label("Titre").input_value(), title)
            self.assertEqual(dialog.get_by_label("Tomes parus en France").input_value(), "7")
            dialog.get_by_label("Éditeur").fill("Éditions Fictives")
            dialog.get_by_role("button", name="Suivre cette série").click()
            page.wait_for_url("**/#/serie/*")
            sid = page.url.rsplit("/", 1)[-1]
            page.get_by_text("Série suivie, aucun tome possédé").wait_for()
            self.assertEqual(self.counters(context), before, "suivre ne change aucun compteur de possession")
            sheet = context.request.get(f"/api/series/{sid}/sheet").json()
            self.assertEqual(sheet["progress"]["owned"], 0)

            # Espace « Suivies » (Achats) : présente ; Collection : absente.
            page.goto("/#/achats/suivies")
            page.locator(f'.suivie-row[data-series-id="{sid}"]').wait_for()
            self.check_page(page, f"{width}-suivies")
            page.goto("/#/collection")
            page.locator(".lib-results").wait_for()
            page.locator(".lib-followed a").wait_for()
            self.assertEqual(page.locator(f'.lib-results a[href="#/serie/{sid}"]').count(), 0)
            page.get_by_role("searchbox", name="Rechercher dans la collection").fill("Wind")
            page.wait_for_url("**/#/collection?q=Wind")
            self.assertEqual(page.locator(f'.lib-results a[href="#/serie/{sid}"]').count(), 0)

            # Recherche globale : rangée dans « Suivies ou connues, non possédées ».
            search.fill(title)
            known = page.locator("[data-group=connues]")
            known.get_by_role("option", name=title).wait_for()
            self.assertIn("aucun tome possédé", known.inner_text())
            self.assertTrue(page.locator("[data-group=collection]").is_hidden())
            search.fill("")

            # Ajouter à mes achats (t. 1-3) depuis l'espace Suivies.
            page.goto("/#/achats/suivies")
            page.locator(f'.suivie-row[data-series-id="{sid}"]').get_by_role("button", name="Ajouter à mes achats").click()
            dialog = page.get_by_role("dialog")
            dialog.get_by_label("Tomes à acheter").fill("1-3")
            dialog.get_by_role("button", name="Ajouter à mes achats").click()
            page.get_by_text("3 tome(s) ajouté(s) à vos achats").wait_for()
            todos = [t for t in context.request.get("/api/todos").json() if t["label"].startswith(title)]
            self.assertEqual(sorted(t["label"] for t in todos), [f"{title} t.{n}" for n in (1, 2, 3)])
            page.goto("/#/achats")
            page.get_by_text(f"{title} t.2").first.wait_for()
            self.check_page(page, f"{width}-achats")
            self.assertEqual(self.counters(context), before, "ajouter aux achats ne rend rien possédé")
            data = context.request.get("/api/data").json()
            self.assertFalse(any(v["state"] == "possede" for v in data["volumes"] if v["series"] == title))
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual([e for e in errors if "favicon" not in e], [])

    def test_series_infos_tab_shows_cached_synopsis_and_saves_my_review(self):
        for width, height in ((390, 844), (1440, 900)):
            with self.subTest(width=width):
                context, page, external, errors = self.open(width, height)
                page.set_default_timeout(8000)
                try:
                    page.goto(f"/#/serie/{self.lame_id}")
                    page.get_by_role("navigation", name="Rubriques de la série").get_by_role("link", name="Infos", exact=True).click()
                    page.wait_for_url(f"**/#/serie/{self.lame_id}/infos")
                    # Synopsis en cache dans l'onglet Infos (l'en-tête en montre aussi une version courte dépliable).
                    page.locator(".serie-infos").get_by_text("Un calligraphe découvre que son encre tranche le réel.").wait_for()
                    self.assertIn("Wikipédia FR", page.locator(".serie-synopsis").inner_text())
                    page.get_by_text("84 / 100").wait_for()
                    page.get_by_text("En cours au Japon").wait_for()
                    page.get_by_text("Calligraphie").wait_for()
                    page.get_by_text("Connecteurs AniList / Wikipédia désactivés").wait_for()
                    self.check_page(page, f"{width}-infos")
                    page.get_by_label("Ma note", exact=True).select_option("9")
                    page.get_by_label("Mon avis", exact=True).fill(f"Encre superbe {width}")
                    page.get_by_role("button", name="Enregistrer mon avis").click()
                    page.get_by_text("Note et avis enregistrés.").wait_for()
                    info = context.request.get(f"/api/series/{self.lame_id}/info").json()
                    self.assertEqual((info["personal"]["rating"], info["personal"]["note"]), (9, f"Encre superbe {width}"))
                    # Correction manuelle de la correspondance (connecteur coupé : erreur lisible, cache conservé).
                    page.get_by_text("Sources et correction").click()
                    page.get_by_role("button", name="Actualiser").click()
                    page.locator(".serie-infos").get_by_text("Un calligraphe découvre que son encre tranche le réel.").wait_for()
                    page.get_by_role("link", name="Tomes", exact=True).click()
                    page.locator(".vol-grid .vol").first.wait_for()
                finally:
                    context.close()
                self.assertEqual(external, [])
                self.assertEqual([e for e in errors if "favicon" not in e], [])

    def test_disabled_connectors_explain_and_offer_manual_creation(self):
        for width, height in ((390, 844), (1440, 900)):
            with self.subTest(width=width):
                context, page, external, errors = self.open(width, height)
                page.set_default_timeout(8000)
                title = f"Série Inventée {width}"
                try:
                    before = self.counters(context)
                    page.locator("#global-search").fill(title)
                    online = page.locator("[data-group=en-ligne]")
                    online.get_by_text("Recherche en ligne désactivée").wait_for()
                    self.assertTrue(online.get_by_role("option", name="Activer un connecteur").is_visible())
                    self.check_page(page, f"{width}-sans-connecteur")
                    online.get_by_role("option", name=f"Créer « {title} » à la main").click()
                    page.wait_for_url("**/#/ajout?*")
                    form = page.locator("form.ajout-form")
                    self.assertEqual(form.get_by_label("Titre").input_value(), title)
                    form.get_by_label("Tomes parus").fill("4")
                    form.get_by_role("button", name="Créer la série").click()
                    page.wait_for_url("**/#/serie/*")
                    page.get_by_text("Série suivie, aucun tome possédé").wait_for()
                    self.assertEqual(self.counters(context), before)
                    # Fiche découverte (Idées / recherche) : message clair quand AniList est coupé.
                    page.goto("/#/decouverte/515151?q=Wind%20Guide")
                    page.get_by_text("désactivé sur cette installation").wait_for()
                    page.goto("/#/collection/idees")
                    page.get_by_role("heading", name="Collection").wait_for()
                    self.check_page(page, f"{width}-idees")
                finally:
                    context.close()
                self.assertEqual(external, [])
                self.assertEqual([e for e in errors if "favicon" not in e], [])

    def test_ideas_open_the_discovery_page_with_actions(self):
        context, page, external, errors = self.open(1440, 900)
        page.set_default_timeout(8000)
        try:
            self.simulate_anilist(page)
            page.route("**/api/recommendations", lambda route: route.fulfill(json={"items": [{
                "anilist_id": 515151, "title": "Wind Guide", "cover": None, "because": ["Lame d'Encre"], "series_id": None}], "taste": {}}))
            page.goto("/#/collection/idees")
            page.get_by_role("button", name="Wind Guide — voir la fiche").click()
            page.wait_for_url("**/#/decouverte/515151*")
            page.get_by_text("Une guide traverse les plaines venteuses.").wait_for()
            for label in ("Suivre cette série", "Ajouter à mes achats", "Je possède déjà des tomes"):
                self.assertTrue(page.get_by_role("button", name=label).is_visible(), label)
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual([e for e in errors if "favicon" not in e], [])

    # Comptes par champ avancé, dans le navigateur (module core/search.js de la page, même store).
    COUNTS = """async (queries) => {
      const s = await import('/assets/v4/core/search.js');
      const st = await import('/assets/v4/core/store.js');
      const out = {};
      for (const [q, kind] of queries) out[`${kind} ${q}`] = s.filter(kind === 'series' ? st.seriesList() : st.volumes(), q, kind).length;
      out.unknown = s.parse('foo:bar Re:Zero').unknown;
      out.message = s.unknownFieldsMessage('foo:bar');
      return out; }"""

    def test_advanced_fields_mean_the_same_in_every_view(self):
        """coffret:, suivi:, etat:, lu:, lecture: valables en vues Séries et Tomes ; champ inconnu signalé ;
        lien « Voir les manquants » (#/achats/a-completer → etat:manquant) non vide."""
        context = self.browser.new_context(base_url=self.base)
        api = context.request
        assert api.post("/api/login", data={"username": "admin", "password": PASSWORD}, headers=H).ok
        data = api.get("/api/data").json()
        brume = next(e for e in data["editions"] if e["series"] == "Brume Céleste")
        assert api.post("/api/boxes", headers=H, data={"edition_id": brume["id"], "title": "Coffret intégral", "numbers": "1-5", "owned": True}).ok
        lame_owned = sorted((v for v in data["volumes"] if v["series"] == "Lame d'Encre" and v["state"] == "possede"), key=lambda v: v["number"])
        assert api.post(f"/api/volumes/{lame_owned[0]['id']}/read", headers=H, data={"read": True}).ok
        context.close()

        context, page, external, errors = self.open(1440, 900)
        page.set_default_timeout(8000)
        try:
            page.wait_for_timeout(2500)  # coffrets (GET /api/boxes) chargés après les données
            counts = page.evaluate(self.COUNTS, [
                ["etat:manquant", "series"], ["etat:manquant", "volume"], ["etat:commande", "volume"], ["etat:precommande", "volume"],
                ["coffret:oui", "series"], ["coffret:oui", "volume"], ["suivi:oui", "series"], ["suivi:oui", "volume"],
                ["lu:lue", "volume"], ["lu:oui", "series"], ["lu:non", "series"], ["lecture:en_cours", "series"], ["lu:non", "volume"],
            ])
            self.assertEqual(counts["series etat:manquant"], 2)   # Lame d'Encre, Le Dernier Sabre
            self.assertEqual(counts["volume etat:manquant"], 6)
            self.assertEqual(counts["volume etat:commande"], 1)   # précommandes exclues
            self.assertEqual(counts["volume etat:precommande"], 0)
            self.assertEqual(counts["series coffret:oui"], 1)
            self.assertEqual(counts["volume coffret:oui"], 5)
            self.assertEqual(counts["series suivi:oui"], 3)
            self.assertGreaterEqual(counts["volume suivi:oui"], 31)
            self.assertEqual(counts["volume lu:lue"], 1)
            self.assertEqual(counts["series lu:oui"], 0)          # série « lue » = entièrement lue
            self.assertEqual(counts["series lu:non"], 3)
            self.assertEqual(counts["series lecture:en_cours"], 1)
            self.assertEqual(counts["volume lu:non"], 30)          # tomes possédés non lus seulement
            self.assertEqual(counts["unknown"], ["foo", "re"])
            self.assertIn("Champ inconnu : foo", counts["message"])
            # Recherche globale : message explicite pour un champ inconnu
            page.locator("#global-search").fill("foo:bar")
            page.locator("#search-results").get_by_text("Champ inconnu : foo").wait_for()
            # « Voir les manquants » (accueil, stats) : la Collection n'est plus vide
            page.goto("/#/achats/a-completer")
            page.wait_for_url("**/#/collection?*")
            page.locator(".lib-results a[href^='#/serie']").first.wait_for()
            self.assertEqual(page.locator(".lib-results a[href^='#/serie']").count(), 2)
        finally:
            context.close()
        self.assertEqual(external, [])
        self.assertEqual([e for e in errors if "favicon" not in e], [])


# Les scénarios hérités sont exécutés par tests/e2e/test_e2e.py, pas ici.
for _name in [n for n in dir(base.BrowserTests) if n.startswith("test_")]:
    setattr(SearchBrowserTests, _name, None)


if __name__ == "__main__":
    unittest.main()
