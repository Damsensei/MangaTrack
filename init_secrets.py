"""Initialise les secrets une seule fois ; n'imprime jamais leur valeur.

Crée : admin_password (à lire une fois puis supprimer si souhaité), admin_hash,
session_secret, et deux fichiers optionnels vides : discord_webhook, smtp_password.
"""
import argparse
import os
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from app.auth import hash_password  # noqa: E402


def write(path, value, owner):
    with path.open("x", encoding="utf-8") as stream:
        stream.write(value + ("\n" if value else ""))
    path.chmod(0o600)
    if owner is not None:
        os.chown(path, owner, owner)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", default="secrets")
    parser.add_argument("--owner", type=int, help="UID propriétaire (10001 = utilisateur du conteneur)")
    parser.add_argument("--reset-password", action="store_true", help="Regénère uniquement le mot de passe admin")
    args = parser.parse_args()
    directory = Path(args.directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)

    if args.reset_password:
        for name in ("admin_password", "admin_hash"):
            (directory / name).unlink(missing_ok=True)
        password = secrets.token_urlsafe(18)
        write(directory / "admin_password", password, args.owner)
        write(directory / "admin_hash", hash_password(password), args.owner)
        print("Mot de passe regénéré : voir admin_password. Redémarrer le conteneur app.")
        sys.exit(0)

    required = [directory / n for n in ("admin_password", "admin_hash", "session_secret")]
    if any(p.exists() for p in required):
        raise SystemExit("Secrets déjà présents : aucune modification effectuée.")
    password = secrets.token_urlsafe(18)
    write(directory / "admin_password", password, args.owner)
    write(directory / "admin_hash", hash_password(password), args.owner)
    write(directory / "session_secret", secrets.token_urlsafe(48), args.owner)
    for optional in ("discord_webhook", "smtp_password"):
        if not (directory / optional).exists():
            write(directory / optional, "", args.owner)
    print(f"Secrets créés dans {directory}. Mot de passe initial : fichier admin_password.")
