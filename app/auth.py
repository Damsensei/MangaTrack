"""Connexion par mot de passe : hachage scrypt, cookie signé HMAC, limitation des essais.

Sessions révocables : le cookie porte la version de session (`meta.session_version`) en
vigueur à son émission. La déconnexion et le changement de mot de passe incrémentent cette
version : tout cookie antérieur, même rejoué avant son expiration, est refusé (401)."""
import base64
import hashlib
import hmac
import json
import secrets
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from . import config, db, timeutil

COOKIE = "mca_session"
MAX_FAILURES = 5
WINDOW_SECONDS = 15 * 60
_failures = defaultdict(deque)


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)
    return base64.b64encode(salt).decode() + ":" + base64.b64encode(digest).decode()


def credentials():
    """(utilisateur, hachage, source) : secret monté prioritaire, sinon compte de l'assistant, sinon None."""
    if config.ADMIN_HASH:
        return config.ADMIN_USER, config.ADMIN_HASH, "secret"
    with db.session() as connection:
        row = connection.execute("SELECT username, hash FROM account WHERE id=1").fetchone()
    return (row["username"], row["hash"], "assistant") if row else None


def setup_needed():
    return credentials() is None


def create_account(username, password):
    """Crée le compte unique ; False si un compte existe déjà (premier arrivé seulement)."""
    with db.session() as connection:
        cursor = connection.execute("INSERT OR IGNORE INTO account VALUES(1, ?, ?, ?)",
                                    (username, hash_password(password), timeutil.now_iso()))
        return cursor.rowcount == 1


def change_password(password):
    with db.session() as connection:
        connection.execute("UPDATE account SET hash=? WHERE id=1", (hash_password(password),))
    revoke_sessions()


def session_version():
    with db.session() as connection:
        return int(db.get_meta(connection, "session_version", "0") or 0)


def revoke_sessions():
    """Invalide tous les cookies émis jusqu'ici (déconnexion partout)."""
    with db.session() as connection:
        current = int(db.get_meta(connection, "session_version", "0") or 0)
        db.set_meta(connection, "session_version", str(current + 1))
    return current + 1


def ensure_session_secret():
    """Sans secret monté, la clé de session est générée une fois et gardée dans le volume de données."""
    if config.SESSION_SECRET:
        return
    with db.session() as connection:
        value = db.get_meta(connection, "session_secret")
        if not value:
            value = secrets.token_urlsafe(48)
            db.set_meta(connection, "session_secret", value)
    config.SESSION_SECRET = value


def verify_password(username, password, stored=None):
    if stored is None:
        found = credentials()
        if not found:
            return False
        expected_user, stored = found[0], found[1]
    else:
        expected_user = config.ADMIN_USER
    try:
        salt_text, digest_text = stored.split(":")
        salt, expected = base64.b64decode(salt_text), base64.b64decode(digest_text)
    except ValueError:
        return False
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)
    # Comparaison complète des deux champs pour un temps constant.
    return hmac.compare_digest(username.encode(), expected_user.encode()) & hmac.compare_digest(digest, expected)


def _sign(data):
    return hmac.new(config.SESSION_SECRET.encode(), data, hashlib.sha256).digest()


def _b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def issue(username):
    payload = json.dumps({"u": username, "exp": int(time.time()) + config.SESSION_HOURS * 3600,
                          "v": session_version()}).encode()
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
    found = credentials()
    if data.get("exp", 0) < time.time() or not found or data.get("u") != found[0]:
        return None
    if data.get("v", 0) != session_version():  # session révoquée (déconnexion, mot de passe changé)
        return None
    return data["u"]


def require_user(request: Request):
    """Dépendance FastAPI : refuse (401) toute requête sans session valide."""
    user = read(request.cookies.get(COOKIE))
    if not user:
        raise HTTPException(status_code=401, detail="Connexion requise.")
    return user


def throttled(client):
    attempts = _failures[client]
    while attempts and attempts[0] < time.time() - WINDOW_SECONDS:
        attempts.popleft()
    return len(attempts) >= MAX_FAILURES


def record_failure(client):
    _failures[client].append(time.time())


def clear_failures(client):
    _failures.pop(client, None)
