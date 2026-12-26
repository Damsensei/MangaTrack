"""Écarts entre MangaTrack et les sources synchronisées (app/sources_diff.py).

Base fictive (tests/fixtures.py) : sur MangaCollec, Naruto t.1-3 et Saint Seiya t.1 possédés,
éditions e-naruto et e-ongoing suivies, coffret box-1. Aucun appel réseau (FakeClient)."""
from app import catalog, config, connectors, db, migrations, sync, timeutil
from tests import fixtures as fx
from tests.test_features import Base, H


def _local(sql, *args):
    with db.session() as connection:
        connection.execute(sql, args)


class SourcesDiffTests(Base):
    def diff(self):
        response = self.client.get("/api/sources/diff")
        self.assertEqual(response.status_code, 200)
        return next(s for s in response.json()["sources"] if s["id"] == "mangacollec")

    def decide(self, choice, *refs, status=200):
        response = self.client.post("/api/sources/diff/decisions", json={
            "source": "mangacollec", "choice": choice, "items": [{"kind": k, "ref_id": r} for k, r in refs]}, headers=H)
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def items(self, source=None):
        return {(i["kind"], i["ref_id"]): i for i in (source or self.diff())["items"]}

    def test_no_difference_right_after_sync(self):
        source = self.diff()
        self.assertTrue(source["available"])
        self.assertEqual(source["counts"]["total"], 0)
        self.assertIsNotNone(source["last_sync"])

    def test_differences_in_both_directions(self):
        _local("INSERT INTO local_possessions VALUES('v-o2', 1, ?)", timeutil.now_iso())   # ajouté dans MangaTrack
        _local("INSERT INTO local_possessions VALUES('v-n2', 0, ?)", timeutil.now_iso())   # retiré dans MangaTrack
        _local("INSERT INTO local_follows VALUES('e-ongoing', -1, ?)", timeutil.now_iso())  # édition retirée
        items = self.items()
        self.assertEqual(set(items), {("volume", "v-o2"), ("volume", "v-n2"), ("edition", "e-ongoing")})
        added = items[("volume", "v-o2")]
        self.assertEqual((added["side"], added["mangatrack_label"], added["source_label"]), ("mangatrack_only", "Possédé", "Absent"))
        self.assertEqual((added["series_id"], added["number"], added["edition_title"]), ("s-ongoing", 2, "Édition simple"))
        self.assertTrue(added["pushable"])
        self.assertIsNone(added["decision"])
        self.assertEqual(items[("volume", "v-n2")]["side"], "source_only")
        self.assertEqual((items[("edition", "e-ongoing")]["mangatrack"], items[("edition", "e-ongoing")]["source"]), (None, True))

    def test_push_lists_change_then_next_sync_closes_it(self):
        _local("INSERT INTO local_possessions VALUES('v-o2', 1, ?)", timeutil.now_iso())
        self.assertEqual(self.decide("push", ("volume", "v-o2"))["applied"], 1)
        source = self.diff()
        self.assertEqual(source["counts"], {"total": 1, "to_decide": 0, "push": 1, "ignore": 0})
        [group] = source["outgoing"]
        self.assertEqual(group["series_id"], "s-ongoing")
        self.assertTrue(group["url"].endswith("/series/s-ongoing"))
        self.assertEqual(group["lines"], ["Cocher t. 2 : Édition simple"])

        # L'utilisateur coche le tome sur MangaCollec : la synchro suivante constate le report.
        sync.run("rapide", client=fx.FakeClient(collection=fx.collection_store(extra_possessions=["v-o2"])))
        source = self.diff()
        self.assertEqual(source["counts"]["total"], 0)
        with db.session() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM source_decisions").fetchone()[0], 0)
            detail = connection.execute("SELECT detail FROM sync_log ORDER BY id DESC LIMIT 1").fetchone()[0]
        self.assertIn("1 report(s) vérifié(s) sur MangaCollec", detail)

    def test_take_source_value_rewrites_local_entry(self):
        _local("INSERT INTO local_possessions VALUES('v-n2', 0, ?)", timeutil.now_iso())
        _local("INSERT INTO local_possessions VALUES('v-o2', 1, ?)", timeutil.now_iso())
        _local("INSERT INTO local_follows VALUES('e-ongoing', 0, ?)", timeutil.now_iso())
        result = self.decide("source", ("volume", "v-n2"), ("volume", "v-o2"), ("edition", "e-ongoing"))
        self.assertEqual(result["applied"], 3)
        self.assertEqual(self.diff()["counts"]["total"], 0)
        with db.session() as connection:
            # Identiques à MangaCollec : les saisies locales disparaissent (MangaCollec refait foi).
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM local_possessions").fetchone()[0], 0)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM local_follows").fetchone()[0], 0)
        owned = {v["id"] for v in self.volumes().values() if v.get("state") == "possede"}
        self.assertIn("v-n2", owned)
        self.assertNotIn("v-o2", owned)

    def test_decision_becomes_stale_when_mangatrack_changes(self):
        _local("INSERT INTO local_possessions VALUES('v-n2', 0, ?)", timeutil.now_iso())
        self.decide("push", ("volume", "v-n2"))
        self.assertEqual(self.diff()["counts"]["push"], 1)
        # Écart désormais dans l'autre sens pour la même édition : nouvel élément, à décider.
        _local("DELETE FROM local_possessions WHERE volume_id='v-n2'")
        _local("INSERT INTO local_possessions VALUES('v-n3', 0, ?)", timeutil.now_iso())
        with db.session() as connection:
            sync.sources_diff.reconcile(connection)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM source_decisions").fetchone()[0], 0)
        self.assertEqual(self.diff()["counts"], {"total": 1, "to_decide": 1, "push": 0, "ignore": 0})

    def test_ignore_and_reset(self):
        _local("INSERT INTO local_possessions VALUES('v-o2', 1, ?)", timeutil.now_iso())
        self.decide("ignore", ("volume", "v-o2"))
        self.assertEqual(self.diff()["counts"], {"total": 1, "to_decide": 0, "push": 0, "ignore": 1})
        self.assertEqual(self.diff()["outgoing"], [])
        self.decide("reset", ("volume", "v-o2"))
        self.assertEqual(self.diff()["counts"]["to_decide"], 1)

    def test_local_only_items_cannot_be_pushed(self):
        _local("INSERT INTO local_possessions VALUES('local-v1', 1, ?)", timeutil.now_iso())
        item = self.items()[("volume", "local-v1")]
        self.assertFalse(item["pushable"])
        self.assertEqual(self.decide("push", ("volume", "local-v1")), {"applied": 0, "skipped": 0, "not_pushable": 1})

    def test_removed_series_differs_and_source_restores_it(self):
        _local("INSERT INTO dismissed VALUES(?, 's-naruto')", catalog.COLLECTION_REMOVED)
        items = self.items()
        self.assertTrue({("volume", "v-n1"), ("volume", "v-n2"), ("volume", "v-n3"), ("edition", "e-naruto")} <= set(items))
        self.assertTrue(items[("volume", "v-n1")]["series_removed"])
        self.decide("source", ("volume", "v-n1"))
        with db.session() as connection:
            self.assertIsNone(connection.execute("SELECT 1 FROM dismissed WHERE ref_id='s-naruto'").fetchone())
        self.assertEqual(self.diff()["counts"]["total"], 0)

    def test_items_without_difference_are_skipped(self):
        self.assertEqual(self.decide("push", ("volume", "v-n1")), {"applied": 0, "skipped": 1, "not_pushable": 0})

    def test_inactive_source_is_reported_not_compared(self):
        connectors.set_enabled("mangacollec", False)
        source = self.diff()
        self.assertFalse(source["available"])
        self.assertIn("inactif", source["reason"])
        self.decide("push", ("volume", "v-o2"), status=422)

    def test_input_validation(self):
        bad = [{"source": "mangacollec", "choice": "write", "items": [{"kind": "volume", "ref_id": "v-n1"}]},
               {"source": "mangacollec", "choice": "push", "items": []},
               {"source": "mangacollec", "choice": "push", "items": [{"kind": "serie", "ref_id": "x"}]},
               {"source": "../x", "choice": "push", "items": [{"kind": "volume", "ref_id": "v-n1"}]}]
        for body in bad:
            self.assertEqual(self.client.post("/api/sources/diff/decisions", json=body, headers=H).status_code, 422, body)
        self.assertEqual(self.client.post("/api/sources/diff/decisions", json={
            "source": "inconnue", "choice": "push", "items": [{"kind": "volume", "ref_id": "v-n1"}]}, headers=H).status_code, 422)


class MigrationV13Tests(Base):
    def test_v13_on_a_v12_base_keeps_data_and_is_idempotent(self):
        with db.session() as connection:
            connection.execute("INSERT INTO local_possessions VALUES('v-o2', 1, ?)", (timeutil.now_iso(),))
            connection.execute("DROP TABLE source_decisions")
            connection.execute("UPDATE meta SET value='12' WHERE key='schema_version'")
            connection.commit()
            before = migrations.inventory(connection)
            report = migrations.apply(connection, config.DB_PATH)
            self.assertEqual(report["applied"], list(range(13, migrations.LATEST + 1)))
            self.assertTrue(report["backup"])
            after = migrations.inventory(connection)
            self.assertEqual(after.pop("source_decisions"), 0)
            before.pop("bug_reports", None)  # v14 : déjà présente (base de test au dernier schéma)
            after.pop("bug_reports", None)
            before.pop("official_prices", None)  # v15 : idem
            after.pop("official_prices", None)
            self.assertEqual(before, after)  # aucune autre table touchée
            migrations._v13(connection)  # idempotente
            self.assertEqual(migrations.apply(connection, config.DB_PATH)["applied"], [])
        self.assertEqual(self.client.get("/api/sources/diff").json()["sources"][0]["counts"]["total"], 1)
