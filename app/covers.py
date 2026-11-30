"""Couverture choisie pour un tome (besoin D5).

Deux façons de choisir : une adresse https (correction `PUT /api/catalog/volume/{id}
{field:"image", value}`) ou un fichier téléversé (`POST /api/volumes/{id}/cover`, corps = l'image).
Le fichier est vérifié par sa signature (PNG, JPEG, WebP ; jamais SVG ni HTML), borné à 2 Mo,
rangé dans `DATA_DIR/covers/` sous un nom aléatoire et servi par `GET /api/covers/{nom}`
(session requise, même origine : couvert par `img-src 'self'` de la CSP). Le tome pointe alors
vers `/api/covers/{nom}` (correction verrouillée pour un tome de source externe, valeur directe
pour un tome local). Remplacer ou retirer la couverture supprime l'ancien fichier."""
import re
import secrets
from pathlib import Path

from . import config, db, overrides

MAX_BYTES = 2 * 1024 * 1024
PREFIX = "/api/covers/"
NAME = re.compile(r"^[0-9a-f]{32}\.(png|jpg|webp)$")
MEDIA_TYPES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}
DECLARED = {"image/png": "png", "image/jpeg": "jpg", "image/jpg": "jpg", "image/webp": "webp"}


class UnsupportedImage(ValueError):
    """Type refusé (415)."""


class TooLarge(ValueError):
    """Fichier trop volumineux (413)."""


def directory():
    return Path(config.DATA_DIR) / "covers"


def sniff(data):
    """Extension d'après la signature du fichier, ou None."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def path_of(name):
    """Chemin d'un fichier de couverture, ou None si le nom n'est pas un nom généré."""
    if not NAME.match(name or ""):
        return None
    target = directory() / name
    return target if target.is_file() else None


def discard(value):
    """Supprime le fichier d'une couverture téléversée (valeur `/api/covers/…`) ; ignore le reste."""
    if not isinstance(value, str) or not value.startswith(PREFIX):
        return False
    name = value[len(PREFIX):]
    if not NAME.match(name):
        return False
    (directory() / name).unlink(missing_ok=True)
    return True


def _current(connection, volume_id):
    row = connection.execute("SELECT image_url FROM volumes WHERE id=?", (volume_id,)).fetchone()
    if row is None:
        raise LookupError("Tome inconnu.")
    fixed = connection.execute(
        "SELECT value FROM overrides WHERE entity='volume' AND entity_id=? AND field='image_url'", (volume_id,)).fetchone()
    return fixed[0] if fixed is not None else row[0]


def store(volume_id, data, declared_type=None):
    """Enregistre l'image comme couverture du tome. → {volume_id, image, size, media_type}."""
    if len(data) > MAX_BYTES:
        raise TooLarge("Image trop volumineuse (2 Mo au maximum).")
    if not data:
        raise UnsupportedImage("Fichier vide.")
    kind = sniff(data)
    if kind is None:
        raise UnsupportedImage("Format non accepté : PNG, JPEG ou WebP.")
    declared = (declared_type or "").split(";")[0].strip().lower()
    if declared and declared != "application/octet-stream" and DECLARED.get(declared) != kind:
        raise UnsupportedImage("Le type annoncé ne correspond pas au contenu du fichier.")
    with db.session() as connection:
        previous = _current(connection, volume_id)
    folder = directory()
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{secrets.token_hex(16)}.{kind}"
    temporary = folder / f".{name}.part"
    temporary.write_bytes(data)
    temporary.replace(folder / name)
    value = PREFIX + name
    try:
        overrides.write("volume", volume_id, "image_url", value)
    except Exception:
        (folder / name).unlink(missing_ok=True)
        raise
    if previous != value:
        discard(previous)
    return {"volume_id": volume_id, "image": value, "size": len(data), "media_type": MEDIA_TYPES[kind]}


def remove(volume_id):
    """Retire la couverture choisie : tome externe → couverture de la source ; tome local → aucune
    (si la couverture actuelle est un fichier téléversé ou une adresse choisie)."""
    with db.session() as connection:
        previous = _current(connection, volume_id)
        if str(volume_id).startswith(overrides.LOCAL):
            connection.execute("UPDATE volumes SET image_url=NULL WHERE id=?", (volume_id,))
            removed = previous is not None
        else:
            removed = connection.execute(
                "DELETE FROM overrides WHERE entity='volume' AND entity_id=? AND field='image_url'", (volume_id,)).rowcount > 0
    discard(previous)
    return {"volume_id": volume_id, "removed": removed}
