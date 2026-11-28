"""Lecture des pages publiques MangaCollec.

Le site sérialise son état dans `globalThis.APP$SERVERDATA = { SESSION_TOKEN: ..., DATA_STORE: {...} }`.
On lit uniquement DATA_STORE (catalogue et collection publique) ; le jeton de session
n'est jamais extrait ni utilisé : aucune API privée n'est appelée.
"""
import json
import re
import time
import urllib.error
import urllib.request

from . import config

_STORE = re.compile(r"DATA_STORE\s*:\s*")


class SourceError(Exception):
    pass


def extract_store(html):
    match = _STORE.search(html)
    if not match:
        raise SourceError("Structure de page MangaCollec inattendue (DATA_STORE absent).")
    try:
        store, _ = json.JSONDecoder().raw_decode(html, match.end())
    except json.JSONDecodeError as error:
        raise SourceError(f"DATA_STORE illisible : {error}") from error
    return store


def records(store, name):
    """Retourne la liste des objets d'une table normalisée du store ({data: {id: obj}})."""
    table = store.get(name) or {}
    data = table.get("data") if isinstance(table, dict) else None
    return list(data.values()) if isinstance(data, dict) else []


def parse_collection(store, username):
    """Décode publicCollection[user] = [[suivis, possessions], [coffrets suivis, coffrets], [lectures]]."""
    public = store.get("publicCollection") or {}
    parts = public.get(username) or next(iter(public.values()), None)
    if not parts:
        raise SourceError("Collection publique introuvable : vérifier le pseudo et la visibilité du profil.")

    def part(index, sub):
        try:
            return parts[index][sub] or []
        except (IndexError, TypeError):
            return []

    user = (store.get("publicUser") or {}).get(username) or {}
    return {
        "follows": part(0, 0),
        "possessions": part(0, 1),
        "box_follows": part(1, 0),
        "box_possessions": part(1, 1),
        "user": user,
    }


class Client:
    """Client HTTP lent et poli : une requête à la fois, pause entre chaque page."""

    def __init__(self, base=None, delay=None, opener=None):
        self.base = (base or config.MANGACOLLEC_BASE).rstrip("/")
        self.delay = config.SYNC_DELAY_SECONDS if delay is None else delay
        self.opener = opener or urllib.request.urlopen
        self._last = 0.0
        self.requests = 0

    def page(self, path):
        from . import connectors  # import tardif : connectors -> runtime -> db
        if not connectors.is_enabled("mangacollec"):
            raise SourceError("Connecteur MangaCollec désactivé.")
        wait = self.delay - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        request = urllib.request.Request(
            self.base + path,
            headers={"User-Agent": config.USER_AGENT, "Accept": "text/html", "Accept-Language": "fr-FR"},
        )
        try:
            with self.opener(request, timeout=30) as response:
                html = response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as error:
            raise SourceError(f"{path} : HTTP {error.code}") from error
        except (urllib.error.URLError, TimeoutError) as error:
            raise SourceError(f"{path} : {error}") from error
        finally:
            self._last = time.monotonic()
            self.requests += 1
        return extract_store(html)

    def collection(self, username):
        return self.page(f"/user/{username}/collection")

    def series(self, series_id):
        return self.page(f"/series/{series_id}")

    def author(self, author_id):
        return self.page(f"/authors/{author_id}")
