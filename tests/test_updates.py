"""Vérification des mises à jour sur GitHub (app/updates.py) et boutiques retirées. Aucun appel réseau : faux opener."""
import io
import json
import urllib.error

from app import config, connectors, updates
from tests.test_features import Base, H


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def opener_for(routes, calls=None):
    def opener(request, timeout=None):
        if calls is not None:
            calls.append(request.full_url)
        for suffix, payload in routes.items():
            if request.full_url.endswith(suffix):
                if isinstance(payload, int):
                    raise urllib.error.HTTPError(request.full_url, payload, "err", {}, None)
                return FakeResponse(json.dumps(payload).encode())
        raise urllib.error.URLError("hors ligne")
    return opener


class VersionTests(Base):
    def test_parse_and_compare(self):
        self.assertEqual(updates.parse_version("v4.2.0"), (4, 2))
        self.assertEqual(updates.parse_version("MangaTrack 4.10-beta"), (4, 10))
        self.assertIsNone(updates.parse_version("latest"))
        self.assertTrue(updates.is_newer("v4.10", "4.9"))
        self.assertFalse(updates.is_newer("v4.1", "4.1"))
        self.assertFalse(updates.is_newer("nightly", "4.1"))


class UpdateCheckTests(Base):
    def test_disabled_by_default_no_request(self):
        calls = []
        state = updates.check(opener=opener_for({}, calls))
        self.assertFalse(state["enabled"])
        self.assertFalse(state["update_available"])
        self.assertEqual(calls, [])
        response = self.client.post("/api/system/update/check", headers=H)
        self.assertEqual(response.status_code, 409)

    def test_release_newer_than_current(self):
        connectors.set_enabled("github", True)
        release = {"tag_name": "v99.0", "name": "MangaTrack 99", "html_url": "https://github.com/x/y/releases/tag/v99.0",
                   "body": "Nouveautés", "published_at": "2026-12-01T10:00:00Z"}
        state = updates.check(force=True, opener=opener_for({"releases/latest": release}))
        self.assertTrue(state["update_available"])
        self.assertEqual(state["latest"]["version"], "v99.0")
        self.assertEqual(state["current"], config.APP_VERSION)
        # Résultat gardé 24 h : pas de nouvelle requête.
        calls = []
        again = updates.check(opener=opener_for({}, calls))
        self.assertEqual(calls, [])
        self.assertTrue(again["update_available"])
        self.assertTrue(self.client.get("/api/system/update").json()["update_available"])

    def test_falls_back_to_tags_and_keeps_last_known_on_error(self):
        connectors.set_enabled("github", True)
        state = updates.check(force=True, opener=opener_for({"releases/latest": 404, "tags?per_page=20": [{"name": "v4.0"}, {"name": "v4.1"}, {"name": "dev"}]}))
        self.assertEqual(state["latest"]["version"], "v4.1")
        self.assertFalse(state["update_available"])  # même version que celle installée
        state = updates.check(force=True, opener=opener_for({}))
        self.assertEqual(state["error"], "GitHub injoignable")
        self.assertEqual(state["latest"]["version"], "v4.1")

    def test_no_release_published(self):
        connectors.set_enabled("github", True)
        state = updates.check(force=True, opener=opener_for({"releases/latest": 404, "tags?per_page=20": 404}))
        self.assertIsNone(state["latest"])
        self.assertIsNone(state["error"])


class RetiredShopTests(Base):
    def test_decitre_removed_from_saved_shop_list(self):
        from app import db
        with db.session() as connection:
            saved = [{"id": "bdfugue", "name": "BDfugue", "url": "https://www.bdfugue.com/?q={isbn}"},
                     {"id": "decitre", "name": "Decitre", "url": "https://www.decitre.fr/?q={isbn}"}]
            db.set_setting(connection, "shops", saved)
            shops = db.all_settings(connection)["shops"]
        self.assertEqual([s["id"] for s in shops], ["bdfugue"])
        self.assertNotIn("decitre", [s["id"] for s in db.DEFAULT_SETTINGS["shops"]])
