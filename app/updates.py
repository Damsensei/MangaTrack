"""Vérification des mises à jour de l'application sur GitHub (connecteur « github »).

Lecture seule de l'API publique du dépôt `config.UPDATE_REPO` : dernière version publiée
(release), à défaut dernière étiquette. Rien n'est téléchargé ni installé : MangaTrack signale
la nouvelle version et renvoie vers ses notes ; la mise à jour reste celle du déploiement
(docker compose pull, Semaphore…).

Désactivé par défaut comme tout connecteur. Activé, la vérification automatique a lieu au
plus une fois par 24 h (résultat gardé dans `meta.update_check`) ; « Vérifier maintenant »
force une lecture.
"""
import json
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from . import config, connectors, db, timeutil

CONNECTOR = "github"
META_KEY = "update_check"
MAX_AGE = timedelta(hours=24)
API = "https://api.github.com/repos/{repo}/{path}"


class UpdateError(Exception):
    pass


def parse_version(text):
    """« v4.2.1 », « 4.2 », « MangaTrack 4.10-beta » → (4, 2, 1) ; None si aucun numéro."""
    match = re.search(r"(\d+(?:\.\d+)*)", str(text or ""))
    if not match:
        return None
    parts = [int(p) for p in match.group(1).split(".")][:4]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def is_newer(latest, current):
    a, b = parse_version(latest), parse_version(current)
    return bool(a and b and a > b)


def _get(path, opener=None):
    request = urllib.request.Request(API.format(repo=config.UPDATE_REPO, path=path), headers={
        "Accept": "application/vnd.github+json", "User-Agent": config.USER_AGENT})
    try:
        with (opener or urllib.request.urlopen)(request, timeout=15) as response:
            return json.loads(response.read(2_000_000))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None  # aucune version publiée, ou dépôt privé
        raise UpdateError(f"HTTP {error.code}") from error
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
        raise UpdateError("GitHub injoignable") from error


def _fetch_latest(opener=None):
    release = _get("releases/latest", opener)
    if release and release.get("tag_name"):
        return {"version": release["tag_name"], "name": release.get("name") or release["tag_name"],
                "url": release.get("html_url"), "notes": (release.get("body") or "")[:4000],
                "published_at": release.get("published_at")}
    tags = _get("tags?per_page=20", opener) or []
    versions = sorted((t for t in tags if parse_version(t.get("name"))), key=lambda t: parse_version(t["name"]), reverse=True)
    if not versions:
        return None
    name = versions[0]["name"]
    return {"version": name, "name": name, "url": f"https://github.com/{config.UPDATE_REPO}/releases/tag/{name}",
            "notes": "", "published_at": None}


def _stored(connection):
    try:
        return json.loads(db.get_meta(connection, META_KEY, "") or "null")
    except json.JSONDecodeError:
        return None


def _result(stored, enabled):
    current = config.APP_VERSION
    latest = (stored or {}).get("latest")
    return {
        "enabled": enabled, "repo": config.UPDATE_REPO, "current": current,
        "checked_at": (stored or {}).get("checked_at"), "error": (stored or {}).get("error"),
        "latest": latest,
        "update_available": bool(latest and is_newer(latest.get("version"), current)),
        "releases_url": f"https://github.com/{config.UPDATE_REPO}/releases",
    }


def _stale(stored):
    try:
        checked = datetime.fromisoformat(stored["checked_at"])
    except (TypeError, KeyError, ValueError):
        return True
    if checked.tzinfo is None:
        checked = checked.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - checked > MAX_AGE


def check(force=False, opener=None):
    """État des mises à jour. Interroge GitHub si le connecteur est actif et que le dernier
    résultat a plus de 24 h (ou `force`). Connecteur inactif : aucune requête."""
    enabled = connectors.is_enabled(CONNECTOR)
    with db.session() as connection:
        stored = _stored(connection)
    if force and not enabled:
        connectors.guard(CONNECTOR)  # « Vérifier maintenant » sur un connecteur inactif : 409 explicite
    if not enabled or not (force or _stale(stored)):
        return _result(stored, enabled)
    connectors.guard(CONNECTOR)
    now = timeutil.now_iso()
    try:
        latest = _fetch_latest(opener)
        stored = {"checked_at": now, "latest": latest, "error": None}
        connectors.report(CONNECTOR, True)
    except UpdateError as error:
        # On garde la dernière version connue ; l'erreur est affichée telle quelle.
        stored = {"checked_at": now, "latest": (stored or {}).get("latest"), "error": str(error)}
        connectors.report(CONNECTOR, False, str(error))
    with db.session() as connection:
        db.set_meta(connection, META_KEY, json.dumps(stored, ensure_ascii=False))
    return _result(stored, enabled)
