"""Connexion par mot de passe : hachage scrypt, cookie signé HMAC, limitation des essais."""
import base64
import hashlib
import hmac
import json
import secrets
import time
from collections import defaultdict, deque

from . import config

COOKIE = "mca_session"
MAX_FAILURES = 5
WINDOW_SECONDS = 15 * 60
_failures = defaultdict(deque)


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)
    return base64.b64encode(salt).decode() + ":" + base64.b64encode(digest).decode()


def verify_password(username, password, stored=None):
    stored = stored if stored is not None else config.ADMIN_HASH
    try:
        salt_text, digest_text = stored.split(":")
        salt, expected = base64.b64decode(salt_text), base64.b64decode(digest_text)
    except ValueError:
        return False
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)
    # Comparaison complète des deux champs pour un temps constant.
    return hmac.compare_digest(username.encode(), config.ADMIN_USER.encode()) & hmac.compare_digest(digest, expected)


def _sign(data):
    return hmac.new(config.SESSION_SECRET.encode(), data, hashlib.sha256).digest()


def _b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def issue(username):
    payload = json.dumps({"u": username, "exp": int(time.time()) + config.SESSION_HOURS * 3600}).encode()
    return _b64(payload) + "." + _b64(_sign(payload))


def read(token):
    if not token or "." not in token or not config.SESSION_SECRET:
        return None
    try:
        payload_text, signature_text = token.split(".", 1)
        payload = _unb64(payload_text)
        if not hmac.compare_digest(_sign(payload), _unb64(signature_text)):
            return None
        data = json.loads(payload)
    except (ValueError, json.JSONDecodeError):
        return None
    if data.get("exp", 0) < time.time() or data.get("u") != config.ADMIN_USER:
        return None
    return data["u"]


def throttled(client):
    attempts = _failures[client]
    while attempts and attempts[0] < time.time() - WINDOW_SECONDS:
        attempts.popleft()
    return len(attempts) >= MAX_FAILURES


def record_failure(client):
    _failures[client].append(time.time())


def clear_failures(client):
    _failures.pop(client, None)
