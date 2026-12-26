"""Configuration lue depuis l'environnement ; les secrets viennent de fichiers montés."""
import os
from pathlib import Path


def _secret(name, default=""):
    """Lit NAME_FILE (fichier monté) en priorité, puis NAME, sinon la valeur par défaut."""
    path = os.getenv(name + "_FILE")
    if path and Path(path).is_file():
        return Path(path).read_text(encoding="utf-8").strip()
    return os.getenv(name, default)


def _int(name, default):
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def _float(name, default):
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
DB_PATH = DATA_DIR / "mangatrack.db"
# Nom du fichier avant le renommage en MangaTrack : repris par db.connect().
LEGACY_DB_NAME = "mangacollec-addon.db"

# Vide = saisi dans l'assistant de première installation.
MANGACOLLEC_USER = os.getenv("MANGACOLLEC_USER", "")
MANGACOLLEC_BASE = os.getenv("MANGACOLLEC_BASE", "https://www.mangacollec.com").rstrip("/")
# Version affichée et comparée aux versions publiées sur GitHub (app/updates.py).
APP_VERSION = "4.1"
# Dépôt dont les versions publiées (releases, sinon étiquettes) annoncent les mises à jour.
UPDATE_REPO = os.getenv("UPDATE_REPO", "Damsensei/MangaTrack").strip().strip("/")
USER_AGENT = os.getenv("HTTP_USER_AGENT", "MangaTrack/3.0 (usage personnel, synchronisation lente)")
SYNC_DELAY_SECONDS = _float("SYNC_DELAY_SECONDS", 2.0)
SYNC_HOUR = _int("SYNC_HOUR", 4)
SERIES_REFRESH_HOURS = _int("SERIES_REFRESH_HOURS", 20)
FINISHED_REFRESH_DAYS = _int("FINISHED_REFRESH_DAYS", 7)
AUTHOR_REFRESH_DAYS = _int("AUTHOR_REFRESH_DAYS", 14)
SCHEDULER_ENABLED = os.getenv("SCHEDULER_ENABLED", "true").lower() == "true"

ADMIN_USER = os.getenv("ADMIN_USER", "admin")
ADMIN_HASH = _secret("ADMIN_HASH")
# Alternative au hachage : mot de passe en clair dans un fichier secret (généré par
# Ansible, qui ne sait pas produire un hachage scrypt) ; haché en mémoire au démarrage.
ADMIN_PASSWORD = _secret("ADMIN_PASSWORD")
SESSION_SECRET = _secret("SESSION_SECRET")
SESSION_HOURS = _int("SESSION_HOURS", 24 * 14)
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true").lower() == "true"

DISCORD_WEBHOOK_URL = _secret("DISCORD_WEBHOOK_URL")
# Repli de recherche boutiques (API officielle Brave Search) ; vide = désactivé.
BRAVE_API_KEY = _secret("BRAVE_API_KEY")
# Clé facultative de l'API Google Books (sans clé, quota anonyme partagé : 429 constaté le
# 29/11/2026) ; vide = appel sans clé.
GOOGLE_BOOKS_API_KEY = _secret("GOOGLE_BOOKS_API_KEY")
NOTIFY_HOUR = _int("NOTIFY_HOUR", 9)

SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = _int("SMTP_PORT", 587)
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = _secret("SMTP_PASSWORD")
SMTP_FROM = os.getenv("SMTP_FROM", SMTP_USER)
SMTP_STARTTLS = os.getenv("SMTP_STARTTLS", "true").lower() == "true"
MAIL_DEFAULT_TO = os.getenv("MAIL_DEFAULT_TO", "")

TZ = os.getenv("TZ", "Europe/Paris")
