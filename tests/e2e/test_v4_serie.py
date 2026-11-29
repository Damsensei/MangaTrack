"""Fiche série v4, outils d'édition et panneau tome (navigateur réel).

Serveur Uvicorn isolé de tests/e2e/test_e2e.py (base temporaire, connecteurs coupés, réseau
externe bloqué). Chaque scénario crée sa propre série locale par l'API : aucun ordre imposé.
Lancement : E2E=1 python -m unittest tests.e2e.test_v4_serie -v
"""
import unittest

from tests.e2e import test_e2e as base

SHOTS = base.SHOTS
H = {"X-Requested-With": "fetch"}


class SerieBrowserTests(base.BrowserTests):
    """Réutilise le serveur, les données fictives et la connexion de tests/e2e/test_e2e.py."""

    # ------------------------------------------------------------------ outils
    def make(self, context, title, released, owned, total=None):
        body = {"title": title, "publisher": "Éditions Fictives", "released": released, "owned": owned}
        if total:
            body["total"] = total
        created = context.request.post("/api/local/series/create", headers=H, data=body)
        self.assertTrue(created.ok, created.text())
        made = created.json()
        return made["series_id"], made["edition_id"]

    def volumes(self, context, edition_id):
        data = context.request.get("/api/data").json()
        return {v["number"]: v for v in data["volumes"] if v["edition_id"] == edition_id}

    def goto(self, page, sid):
        page.goto(f"/#/serie/{sid}")
        page.reload()  # store rechargé après les écritures faites par l'API
        page.locator(".vol-grid .vol").first.wait_for()

    def tile(self, page, vid):
        return page.locator(f'.vol-grid .vol[data-volume-id="{vid}"]')

    def panel(self, page, vid):
        self.tile(page, vid).click()
        panel = page.locator(".sheet .tome-panel")
        panel.wait_for()
        return panel

    def finish(self, external, errors):
        self.assertEqual(external, [])
        self.assertEqual([e for e in errors if "favicon" not in e], [])

    def shot(self, page, label):
        self.assert_no_overflow(page, label)
        page.screenshot(path=str(SHOTS / f"serie-{label}.png"), full_page=True)

    # ------------------------------------------------------------------ mode Lecture
    def test_reading_mode_marks_until_then_unmarks(self):
        context, page, external, errors = self.open(390, 844)
        page.set_default_timeout(8000)
        try:
            sid, eid = self.make(context, "Lecture Test", 6, "1-5")
            vols = self.volumes(context, eid)
            self.goto(page, sid)
            page.get_by_role("button", name="Lecture", exact=True).click()
            page.get_by_text("Mode Lecture : touchez un tome").wait_for()
            self.tile(page, vols[3]["id"]).click()
            self.tile(page, vols[3]["id"]).and_(page.locator("[data-state=lu]")).wait_for()
            page.wait_for_function(f"""fetch('/api/data').then(r => r.json()).then(d => d.volumes.filter(v => v.edition_id === {eid!r} && v.read).length === 3)""")
            read = sorted(n for n, v in self.volumes(context, eid).items() if v["read"])
            self.assertEqual(read, [1, 2, 3])
            # Seuls les lus sont verts : un possédé non lu n'a pas le fond d'un lu.
            lu = self.tile(page, vols[1]["id"]).evaluate("(el) => getComputedStyle(el).backgroundColor")
            unread = self.tile(page, vols[4]["id"]).evaluate("(el) => getComputedStyle(el).backgroundColor")
            self.assertNotEqual(lu, unread)
            self.assertEqual(self.tile(page, vols[6]["id"]).get_attribute("data-state"), "manquant")
            self.assertEqual(page.locator(".sheet").count(), 0, "le mode Lecture n'ouvre pas le panneau")
            self.shot(page, "390-lecture")
            # Retoucher un tome lu : non lus de ce tome à la fin.
            self.tile(page, vols[2]["id"]).click()
            page.wait_for_function(f"""fetch('/api/data').then(r => r.json()).then(d => d.volumes.filter(v => v.edition_id === {eid!r} && v.read).length === 1)""")
            self.assertEqual(sorted(n for n, v in self.volumes(context, eid).items() if v["read"]), [1])
            self.tile(page, vols[2]["id"]).and_(page.locator("[data-state=possede]")).wait_for()
            # Mode Collection : toucher = panneau.
            page.get_by_role("button", name="Collection", exact=True).click()
            self.panel(page, vols[4]["id"])
            page.wait_for_url(f"**/#/serie/{sid}/tome/{vols[4]['id']}")
        finally:
            context.close()
        self.finish(external, errors)

    # ------------------------------------------------------------------ panneau par état
    def test_volume_panel_by_state_buy_list_preorder_and_fix(self):
        for width in (390, 1440):
            with self.subTest(width=width):
                self._panel_by_state(width)

    def _panel_by_state(self, width):
        context, page, external, errors = self.open(width, 900)
        page.set_default_timeout(8000)
        try:
            sid, eid = self.make(context, f"Panneau {width}", 4, "1", total=6)
            vols = self.volumes(context, eid)
            self.goto(page, sid)
            # Possédé : actions et rubriques (libellés cités par Collection › Prêts / Doublons).
            panel = self.panel(page, vols[1]["id"])
            for label in ("Marquer lu", "Retirer de la collection", "Mon exemplaire", "Prêter", "Exemplaires", "Où l'acheter", "Corriger"):
                self.assertTrue(panel.get_by_role("button", name=label, exact=True).is_visible(), label)
            panel.get_by_role("button", name="Mon exemplaire", exact=True).click()
            form = panel.get_by_role("form", name="Mon exemplaire")
            form.get_by_label("Prix payé (€)").fill("6,20")
            form.get_by_label("Boutique").fill("Librairie Démo")
            form.get_by_label("État").select_option("très bon")
            form.get_by_label("Emplacement").fill("Étagère B")
            form.get_by_role("button", name="Enregistrer mon exemplaire").click()
            page.get_by_text("Exemplaire enregistré.").wait_for()
            notes = context.request.get(f"/api/volumes/{vols[1]['id']}/personal").json()["notes"]
            self.assertEqual((notes["paid_price"], notes["shop"], notes["condition"], notes["location"]), (6.2, "Librairie Démo", "très bon", "Étagère B"))
            self.shot(page, f"{width}-panneau-possede")
            page.keyboard.press("Escape")

            # Manquant : ajouter à la liste puis prix cible ; acheter directement un autre tome.
            panel = self.panel(page, vols[2]["id"])
            panel.get_by_role("button", name="Ajouter à la liste", exact=True).click()
            panel.get_by_text("Ce tome est dans votre liste d'achats").wait_for()
            self.assertTrue(any(t["ref_id"] == vols[2]["id"] and t["status"] == "a_acheter" for t in context.request.get("/api/todos").json()))
            panel.get_by_role("button", name="Prix cible", exact=True).click()
            dialog = page.get_by_role("dialog", name="Prix cible")
            dialog.get_by_label("Acheter si le prix descend à (€)").fill("5")
            dialog.get_by_role("button", name="Enregistrer").click()
            panel.get_by_role("button", name="Prix cible 5,00 €").wait_for()
            page.keyboard.press("Escape")
            panel = self.panel(page, vols[3]["id"])
            panel.get_by_role("button", name="Acheter", exact=True).click()
            dialog = page.get_by_role("dialog", name=f"Acheter Panneau {width} t.3")
            dialog.get_by_label("Prix payé (€)").fill("7,10")
            dialog.get_by_role("button", name="Enregistrer l'achat").click()
            panel = page.locator(".sheet .tome-panel")
            panel.get_by_role("button", name="Marquer lu", exact=True).wait_for()
            self.assertEqual(self.volumes(context, eid)[3]["state"], "possede")
            self.assertEqual(context.request.get(f"/api/volumes/{vols[3]['id']}/personal").json()["paid"]["total"], 7.1)

            # Où l'acheter : liens boutiques (aucun appel externe), relevé désactivé expliqué.
            panel.get_by_role("button", name="Où l'acheter", exact=True).click()
            panel.locator(".tome-shops li").first.wait_for()
            panel.get_by_text("activez le connecteur Boutiques").wait_for()
            page.keyboard.press("Escape")

            # À paraître : précommander (liste + commande).
            panel = self.panel(page, vols[5]["id"])
            panel.get_by_text("À paraître").first.wait_for()
            panel.get_by_role("button", name="Précommander", exact=True).click()
            panel.get_by_text("Ce tome est précommandé").wait_for()
            todo = next(t for t in context.request.get("/api/todos").json() if t["ref_id"] == vols[5]["id"])
            self.assertIn(todo["status"], ("commande", "precommande"))
            self.shot(page, f"{width}-panneau-a-paraitre")
            # À paraître : ajouter à la liste (sans commande).
            page.keyboard.press("Escape")
            panel = self.panel(page, vols[6]["id"])
            panel.get_by_role("button", name="Ajouter à la liste", exact=True).click()
            panel.get_by_text("Ce tome est dans votre liste d'achats").wait_for()

            # Corriger : date et ISBN.
            panel.get_by_role("button", name="Corriger", exact=True).click()
            fix = panel.get_by_role("form", name="Corriger les informations du tome")
            fix.get_by_label("Date de sortie").fill("2031-05-04")
            fix.get_by_label("ISBN").fill("9782505088288")
            fix.get_by_role("button", name="Enregistrer les corrections").click()
            page.get_by_text("Informations corrigées.").wait_for()
            fixed = self.volumes(context, eid)[6]
            self.assertEqual((fixed["release_date"], fixed["isbn"]), ("2031-05-04", "9782505088288"))
        finally:
            context.close()
        self.finish(external, errors)

    # ------------------------------------------------------------------ prêt et exemplaires
    def test_loan_then_return_and_extra_copy_resale(self):
        context, page, external, errors = self.open(390, 844)
        page.set_default_timeout(8000)
        try:
            sid, eid = self.make(context, "Prêt Test", 3, "1-3")
            vols = self.volumes(context, eid)
            self.goto(page, sid)
            panel = self.panel(page, vols[2]["id"])
            panel.get_by_role("button", name="Prêter", exact=True).click()
            loan = panel.get_by_role("form", name="Prêter ce tome")
            loan.get_by_label("Prêté à").fill("Alex")
            loan.get_by_text("Toute l'édition (3 tomes possédés)").click()
            loan.get_by_role("button", name="Enregistrer le prêt").click()
            panel = page.locator(".sheet .tome-panel")
            panel.get_by_role("button", name="Rendu", exact=True).wait_for()
            loaned = {n: v["loaned_to"] for n, v in self.volumes(context, eid).items()}
            self.assertEqual(loaned, {1: "Alex", 2: "Alex", 3: "Alex"})
            self.assertEqual(self.tile(page, vols[2]["id"]).locator(".vol-loan").count(), 1)
            panel.get_by_role("button", name="Rendu", exact=True).click()
            panel.get_by_role("button", name="Prêter", exact=True).wait_for()
            self.assertIsNone(self.volumes(context, eid)[2]["loaned_to"])

            panel.get_by_role("button", name="Exemplaires", exact=True).click()
            add = panel.get_by_role("form", name="Ajouter un exemplaire")
            add.get_by_label("Prix payé (€)").fill("3")
            add.get_by_label("Emplacement").fill("Carton")
            add.get_by_role("button", name="Ajouter l'exemplaire").click()
            row = page.locator(".sheet .tome-copy").first
            row.wait_for()
            copies = context.request.get(f"/api/volumes/{vols[2]['id']}/copies").json()
            self.assertEqual(len(copies["extra"]), 1)
            row.get_by_label("Statut de l'exemplaire").select_option("vendu")
            dialog = page.get_by_role("dialog", name="Exemplaire vendu")
            dialog.get_by_label("Prix de vente (€)").fill("4,50")
            dialog.get_by_role("button", name="Enregistrer la vente").click()
            page.get_by_text("Vente enregistrée").wait_for()
            extra = context.request.get(f"/api/volumes/{vols[2]['id']}/copies").json()["extra"][0]
            self.assertEqual((extra["status"], extra["sold_price"]), ("vendu", 4.5))
            self.shot(page, "390-exemplaires")
            page.locator(".sheet .tome-copy").first.get_by_role("button", name="Supprimer l'exemplaire").click()
            page.get_by_role("dialog", name="Supprimer cet exemplaire ?").get_by_role("button", name="Supprimer").click()
            page.get_by_text("Exemplaire supprimé.").wait_for()
            self.assertEqual(context.request.get(f"/api/volumes/{vols[2]['id']}/copies").json()["extra"], [])
        finally:
            context.close()
        self.finish(external, errors)

    # ------------------------------------------------------------------ outils d'édition
    def test_edition_tools_range_box_price_new_volume_and_new_edition(self):
        context, page, external, errors = self.open(1440, 900)
        page.set_default_timeout(8000)
        try:
            sid, eid = self.make(context, "Outils Test", 8, "1-2")
            self.goto(page, sid)
            tools = page.locator(f'.edition-tools[data-edition-id="{eid}"]')
            tools.locator("summary").first.click()
            # Plage « 3-5 » possédés puis 5 retiré.
            plage = tools.get_by_role("form", name="Plage de tomes")
            plage.get_by_label("Tomes (ex. 3-12, 15)").fill("3 - 5")
            plage.get_by_role("button", name="Je les ai").click()
            page.get_by_text("3 tome(s) marqué(s) possédé(s).").wait_for()
            plage.get_by_label("Tomes (ex. 3-12, 15)").fill("5")
            plage.get_by_role("button", name="Je ne les ai plus").click()
            page.get_by_text("1 tome(s) retiré(s) de la collection.").wait_for()
            owned = sorted(n for n, v in self.volumes(context, eid).items() if v["state"] == "possede")
            self.assertEqual(owned, [1, 2, 3, 4])
            # Prix unitaire.
            price = tools.get_by_role("form", name="Prix unitaire de l'édition")
            price.get_by_label("Prix unitaire (€)").fill("7,25")
            price.get_by_role("button", name="Enregistrer le prix").click()
            tools.get_by_text("Prix unitaire : 7,25 €").wait_for()
            # Coffret possédé → tomes possédés.
            tools.get_by_text("Créer un coffret").click()
            box = tools.get_by_role("form", name="Nouveau coffret")
            box.get_by_label("Titre du coffret").fill("Coffret fin")
            box.get_by_label("Tomes contenus").fill("7-8")
            box.get_by_text("Je l'ai (ses tomes deviennent possédés)").click()
            box.get_by_role("button", name="Créer le coffret").click()
            tools.locator(".serie-box", has_text="Coffret fin").get_by_text("Possédé").wait_for()
            states = self.volumes(context, eid)
            self.assertEqual((states[7]["state"], states[8]["state"]), ("possede", "possede"))
            self.assertTrue(any(b["title"] == "Coffret fin" and b["owned"] for b in context.request.get("/api/boxes").json()))
            # Nouveau tome (édition locale).
            new = tools.get_by_role("form", name="Nouveau tome")
            new.get_by_text("Je l'ai", exact=True).click()
            new.get_by_role("button", name="Ajouter le tome").click()
            page.get_by_text("Tome 9 ajouté (possédé).").wait_for()
            self.assertEqual(self.volumes(context, eid)[9]["state"], "possede")
            self.shot(page, "1440-outils-edition")
            # Créer une autre édition, puis la retrouver dans « Autres éditions » une fois plus suivie.
            page.get_by_text("Créer une autre édition", exact=True).click()
            create = page.get_by_role("form", name="Créer une autre édition")
            create.get_by_label("Nom de l'édition").fill("Perfect")
            create.get_by_label("Tomes parus").fill("3")
            create.get_by_role("button", name="Créer l'édition").click()
            page.get_by_text("Édition « Perfect » créée.").wait_for()
            page.locator(".vol-grid").nth(1).wait_for()
            perfect = next(e for e in context.request.get("/api/data").json()["editions"] if e["series_id"] == sid and e["edition"] == "Perfect")
            self.assertEqual(perfect["following"], "suivie")
            self.assertTrue(context.request.put(f"/api/editions/{perfect['id']}/follow", headers=H, data={"following": None}).ok)
            self.goto(page, sid)
            others = page.locator(f'.serie-editions li[data-edition-id="{perfect["id"]}"]')
            others.get_by_role("button", name="Suivre cette édition").click()
            page.locator(f'.edition-tools[data-edition-id="{perfect["id"]}"]').wait_for()
            followed = next(e for e in context.request.get("/api/data").json()["editions"] if e["id"] == perfect["id"])
            self.assertEqual(followed["following"], "suivie")
        finally:
            context.close()
        self.finish(external, errors)

    # ------------------------------------------------------------------ favori, priorité, manquants, suppression
    def test_favorite_priority_missing_to_list_and_delete_local_series(self):
        for width in (768, 1920):
            with self.subTest(width=width):
                self._favorite(width)

    def _favorite(self, width):
        context, page, external, errors = self.open(width, 900)
        page.set_default_timeout(8000)
        try:
            title = f"Favori Test {width}"
            sid, eid = self.make(context, title, 5, "1-2")
            self.goto(page, sid)
            self.assertTrue(page.get_by_role("list", name="Légende des tomes").is_visible())
            fav = page.get_by_role("button", name="Favori", exact=True)
            fav.click()
            page.get_by_text("Ajoutée aux favoris.").wait_for()
            self.assertEqual(fav.get_attribute("aria-pressed"), "true")
            self.assertTrue(context.request.get(f"/api/series/{sid}/sheet").json()["personal"]["favorite"])
            page.get_by_label("Priorité de la série").select_option("1")
            page.get_by_text("Priorité enregistrée.").wait_for()
            self.assertEqual(context.request.get(f"/api/series/{sid}/sheet").json()["personal"]["priority"], 1)
            page.get_by_role("button", name="Manquants → liste d'achats (3)").click()
            page.get_by_text("3 tome(s) ajouté(s) à la liste d'achats.").wait_for()
            vols = self.volumes(context, eid)
            listed = {t["ref_id"] for t in context.request.get("/api/todos").json()}
            self.assertTrue({vols[n]["id"] for n in (3, 4, 5)} <= listed)
            self.shot(page, f"{width}-fiche")
            page.reload()
            page.locator(".vol-grid .vol").first.wait_for()
            page.get_by_role("button", name="Favori", exact=True).and_(page.locator("[aria-pressed=true]")).wait_for()
            # Suppression définitive d'une série locale (confirmation).
            # Suppression : menu ⋯ unique (plus de bloc « Supprimer la série » dans la carte Éditions).
            self.assertEqual(page.locator(".serie-editions").get_by_text("Supprimer", exact=False).count(), 0)
            more = page.get_by_role("button", name="Plus d'actions sur la série")
            more.click()
            page.get_by_role("menuitem", name="Supprimer définitivement la série").click()
            dialog = page.get_by_role("dialog", name="Supprimer définitivement cette série ?")
            dialog.get_by_role("button", name="Annuler").click()
            self.assertEqual(context.request.get(f"/api/series/{sid}/sheet").status, 200)
            more.click()
            page.get_by_role("menuitem", name="Supprimer définitivement la série").click()
            dialog.get_by_role("button", name="Supprimer définitivement").click()
            page.wait_for_url("**/#/collection")
            self.assertEqual(context.request.get(f"/api/series/{sid}/sheet").status, 404)
        finally:
            context.close()
        self.finish(external, errors)


# Les scénarios hérités sont exécutés par tests/e2e/test_e2e.py, pas ici.
for _name in [n for n in dir(base.BrowserTests) if n.startswith("test_")]:
    setattr(SerieBrowserTests, _name, None)


if __name__ == "__main__":
    unittest.main()
