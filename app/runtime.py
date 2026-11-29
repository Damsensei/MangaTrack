"""Valeurs effectives : l'environnement (ou un fichier secret) est prioritaire,
sinon la valeur saisie dans l'assistant de première installation ou les Réglages."""
from . import config, db


def _meta(key):
    with db.session() as connection:
        return db.get_meta(connection, key) or ""


def mangacollec_user():
    return config.MANGACOLLEC_USER or _meta("mangacollec_user")


def discord_webhook():
    return config.DISCORD_WEBHOOK_URL or _meta("discord_webhook")


def brave_key():
    return config.BRAVE_API_KEY or _meta("brave_api_key")


def google_books_key():
    return config.GOOGLE_BOOKS_API_KEY or _meta("google_books_api_key")
