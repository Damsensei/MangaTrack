"""Stockage SQLite : copie locale du catalogue MangaCollec et données propres à l'addon."""
import json
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from . import config, migrations

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS account (
    id INTEGER PRIMARY KEY CHECK (id = 1), username TEXT NOT NULL, hash TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS types (id TEXT PRIMARY KEY, title TEXT);
CREATE TABLE IF NOT EXISTS kinds (id TEXT PRIMARY KEY, title TEXT);
CREATE TABLE IF NOT EXISTS publishers (id TEXT PRIMARY KEY, title TEXT, closed INTEGER);
CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, title TEXT);
CREATE TABLE IF NOT EXISTS authors (
    id TEXT PRIMARY KEY, name TEXT, first_name TEXT, fetched_at TEXT
);
CREATE TABLE IF NOT EXISTS series (
    id TEXT PRIMARY KEY, title TEXT, type_id TEXT, adult INTEGER,
    kinds_ids TEXT, editions_count INTEGER, fetched_at TEXT
);
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY, series_id TEXT, author_id TEXT, job_id TEXT
);
CREATE TABLE IF NOT EXISTS editions (
    id TEXT PRIMARY KEY, series_id TEXT, title TEXT, publisher_id TEXT,
    parent_edition_id TEXT, volumes_count INTEGER, last_volume_number INTEGER,
    commercial_stop INTEGER, not_finished INTEGER, follow_count INTEGER
);
CREATE TABLE IF NOT EXISTS volumes (
    id TEXT PRIMARY KEY, edition_id TEXT, number INTEGER, title TEXT,
    release_date TEXT, isbn TEXT, asin TEXT, image_url TEXT, nb_pages INTEGER,
    not_sold INTEGER, popularity INTEGER, first_seen TEXT
);
CREATE INDEX IF NOT EXISTS volumes_edition ON volumes(edition_id);
CREATE INDEX IF NOT EXISTS editions_series ON editions(series_id);
CREATE INDEX IF NOT EXISTS tasks_author ON tasks(author_id);

CREATE TABLE IF NOT EXISTS follows (edition_id TEXT PRIMARY KEY, following INTEGER);
CREATE TABLE IF NOT EXISTS possessions (volume_id TEXT PRIMARY KEY, created_at TEXT);
CREATE TABLE IF NOT EXISTS box_possessions (box_id TEXT PRIMARY KEY, created_at TEXT);

CREATE TABLE IF NOT EXISTS prices (
    volume_id TEXT, shop TEXT, condition TEXT, price REAL, in_stock INTEGER,
    url TEXT, status TEXT, fetched_at TEXT,
    PRIMARY KEY (volume_id, shop, condition)
);
CREATE TABLE IF NOT EXISTS shop_cache (url TEXT PRIMARY KEY, payload TEXT NOT NULL, fetched_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS edition_prices (edition_id TEXT PRIMARY KEY, unit_price REAL);

CREATE TABLE IF NOT EXISTS todos (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, ref_id TEXT,
    label TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'a_acheter',
    priority INTEGER NOT NULL DEFAULT 2, price REAL, shop TEXT, note TEXT,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS todos_ref ON todos(kind, ref_id) WHERE ref_id IS NOT NULL;
-- Enrichissement (AniList, Wikipédia FR), mis en cache.
CREATE TABLE IF NOT EXISTS series_info (
    series_id TEXT PRIMARY KEY, anilist_id INTEGER, anilist_json TEXT, anilist_at TEXT, anilist_manual INTEGER DEFAULT 0,
    wiki_json TEXT, wiki_at TEXT
);
-- Données personnelles (jamais écrasées par une synchronisation).
CREATE TABLE IF NOT EXISTS series_personal (series_id TEXT PRIMARY KEY, rating INTEGER, note TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS volume_notes (
    volume_id TEXT PRIMARY KEY, paid_price REAL, purchase_date TEXT, shop TEXT, condition TEXT,
    special TEXT, location TEXT, note TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS loans (
    id INTEGER PRIMARY KEY AUTOINCREMENT, volume_id TEXT NOT NULL, borrower TEXT NOT NULL,
    lent_at TEXT NOT NULL, returned_at TEXT
);
-- Mode local : suivis et possessions propres à l'addon, appliqués par-dessus MangaCollec.
CREATE TABLE IF NOT EXISTS local_follows (edition_id TEXT PRIMARY KEY, following INTEGER NOT NULL, updated_at TEXT);
CREATE TABLE IF NOT EXISTS local_possessions (volume_id TEXT PRIMARY KEY, owned INTEGER NOT NULL, updated_at TEXT);
CREATE TABLE IF NOT EXISTS price_history (
    volume_id TEXT, shop TEXT, condition TEXT, price REAL, in_stock INTEGER, fetched_at TEXT
);
CREATE INDEX IF NOT EXISTS price_history_volume ON price_history(volume_id);
-- Historique des imports (CSV, Excel, liste d'ISBN, adoption MangaCollec…).
CREATE TABLE IF NOT EXISTS imports (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, label TEXT, at TEXT, summary TEXT);
-- Changements faits dans l'addon, à reporter sur les autres outils (propagation assistée).
CREATE TABLE IF NOT EXISTS outbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT NOT NULL, series_id TEXT, label TEXT NOT NULL,
    detail TEXT, created_at TEXT NOT NULL, done TEXT NOT NULL DEFAULT '[]', closed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS reading (edition_id TEXT PRIMARY KEY, read_upto INTEGER NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS dismissed (kind TEXT, ref_id TEXT, PRIMARY KEY (kind, ref_id));
CREATE TABLE IF NOT EXISTS notified (volume_id TEXT, kind TEXT, sent_at TEXT, PRIMARY KEY (volume_id, kind));
CREATE TABLE IF NOT EXISTS sync_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT, finished_at TEXT,
    mode TEXT, status TEXT, detail TEXT
);
"""

# price_by_type, price_default, price_special, special_keywords : ancien barème par type, plus
# lu depuis le 26/12/2026 (un seul barème : price_reference, par catégorie, voir catalog.price_info).
# Gardés pour la compatibilité des sauvegardes et des clients qui les envoient encore.
DEFAULT_SETTINGS = {
    "price_by_type": {
        "Manga": 7.20, "Global Manga": 7.95, "Manhwa": 9.95, "Manhua": 9.95,
        "Roman": 8.50, "BD": 14.50, "Anime Comics": 9.99, "Guidebook": 12.00,
    },
    "price_default": 7.50,
    # Prix moyen par éditeur (titre exact) ; vide par défaut, proposé depuis vos prix payés/relevés.
    "price_by_publisher": {},
    "price_special": 13.50,
    "special_keywords": ["perfect", "deluxe", "collector", "ultimate", "kanzenban",
                         "intégrale", "integrale", "luxe", "master", "full color", "couleur"],
    "used_ratio": 0.55,
    # Aucun budget tant que l'utilisateur n'en a pas saisi un (jusqu'en 4.0 : 60 € fictifs
    # affichés comme un vrai budget). Lecture : `float(... or 0)` ; `budget_configured` le dit.
    "monthly_budget": None,
    "shipping_per_order": 0.0,
    "budget_strict": False,       # le plan d'achat ne dépasse jamais le budget du mois
    "budget_carry_over": False,   # le non-dépensé du mois précédent s'ajoute  # frais de port ajoutés une fois au plan d'achat
    # Autres outils de suivi où reporter les changements faits dans l'addon.
    # {query} = titre de la série ; {mangacollec} = page MangaCollec de la série si connue.
    "tools": [
        # Inactif par défaut : MangaCollec n'est qu'un outil facultatif parmi d'autres.
        {"id": "mangacollec", "name": "MangaCollec", "url": "{mangacollec}", "active": False},
        {"id": "nautiljon", "name": "Nautiljon", "url": "https://www.google.com/search?q=site%3Anautiljon.com%2Fmangas+{query}", "active": False},
        {"id": "manganews", "name": "Manga-news", "url": "https://www.google.com/search?q=site%3Amanga-news.com+{query}", "active": False},
    ],
    "notify_days_before": [7, 0],
    # Langue des résumés de séries : « fr » (défaut) ou « en ». Jamais de texte d'une autre langue.
    "content_language": "fr",
    "notify_new_volumes": True,
    "notify_enabled": True,
    "upcoming_days": 90,
    # Barème national de la « valeur estimée » (app/valuation.py) : prix public éditeur
    # moyen d'un tome neuf par catégorie, en euros. ESTIMATION (ordres de grandeur des prix
    # publics constatés en France, prix unique du livre), modifiable dans Réglages ;
    # voir docs/DECISIONS.md. Clés = catégories de valuation.CATEGORIES.
    "price_reference": {
        "poche": 7.50, "grand_format": 12.50, "kanzenban": 15.00, "collector": 13.50, "coffret": 8.00,
        "light_novel": 10.50, "artbook": 18.00, "manhwa": 10.95, "bd": 15.00,
    },
    # preview : format de l'aperçu (« jsonld », « vinted », vide = lien seul).
    # search_url : page de recherche publique lue par le mode magasin (GET /api/shops/search,
    # app/pricing.py) ; {query} = ISBN ou texte saisi. Vide = pas de recherche directe
    # (refus constatés ci-dessous, ou page Google). robots.txt est vérifié à chaque appel.
    # Constat du 27/11/2026 : Amazon (202 + vérification), FNAC, Leboncoin (403) et
    # Bazar du Manga (503) refusent les requêtes automatiques ; BDfugue refuse un
    # User-Agent non navigateur ; Vinted répond.
    "shops": [
        {"id": "bdfugue", "name": "BDfugue", "condition": "neuf",
         "url": "https://www.bdfugue.com/catalogsearch/result/?q={isbn}",
         "auto": True, "preview": "jsonld", "browser_ua": False,
         "search_url": "https://www.bdfugue.com/catalogsearch/result/?q={query}"},
        {"id": "amazon", "name": "Amazon", "condition": "neuf",
         "url": "https://www.amazon.fr/s?k={isbn}", "buy_url": "https://www.amazon.fr/dp/{asin}",
         "auto": False, "preview": "", "browser_ua": False},
        {"id": "fnac", "name": "FNAC", "condition": "neuf",
         "url": "https://www.fnac.com/SearchResult/ResultList.aspx?Search={isbn}",
         "auto": False, "preview": "", "browser_ua": False},
        {"id": "bazardumanga", "name": "Bazar du Manga", "condition": "neuf",
         "url": "https://www.google.com/search?q=site%3Abazardumanga.com+{isbn}",
         "auto": False, "preview": "", "browser_ua": False},
        {"id": "vinted", "name": "Vinted", "condition": "occasion",
         "url": "https://www.vinted.fr/catalog?search_text={query}", "auto": False, "preview": "vinted", "browser_ua": False,
         "search_url": "https://www.vinted.fr/catalog?search_text={query}"},
        {"id": "leboncoin", "name": "Leboncoin", "condition": "occasion",
         "url": "https://www.leboncoin.fr/recherche?text={query}", "auto": False, "preview": "", "browser_ua": False},
        {"id": "cultura", "name": "Cultura", "condition": "neuf",
         "url": "https://www.cultura.com/search/results?search_query={isbn}", "auto": False, "preview": "", "browser_ua": False,
         "search_url": "https://www.cultura.com/search/results?search_query={query}"},
    ],
}

_lock = threading.RLock()


def adopt_legacy_db(path):
    """Renomme la base de l'ancien nom du projet (mangacollec-addon.db, avec ses fichiers
    -wal et -shm) si la nouvelle n'existe pas encore : aucune donnée perdue au renommage."""
    path = Path(path)
    legacy = path.with_name(config.LEGACY_DB_NAME)
    if path.exists() or path.name == legacy.name or not legacy.exists():
        return False
    for suffix in ("-wal", "-shm"):
        side = legacy.with_name(legacy.name + suffix)
        if side.exists():
            side.replace(path.with_name(path.name + suffix))
    legacy.replace(path)
    return True


def connect():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    adopt_legacy_db(config.DB_PATH)
    connection = sqlite3.connect(config.DB_PATH, timeout=30, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


_connection = None
_generation = 0  # change à chaque nouvelle connexion : la version des données reste unique


def data_version(connection):
    """Version des données pour les ETag : nombre de lignes modifiées par la connexion
    partagée (unique écrivain de l'application) depuis son ouverture."""
    return f"{_generation}.{connection.total_changes}"


@contextmanager
def session():
    """Connexion unique partagée, protégée par un verrou (application mono-utilisateur)."""
    global _connection, _generation
    with _lock:
        if _connection is None:
            _generation = secrets.randbits(32)
            connection = connect()
            try:
                connection.executescript(SCHEMA)
                migrate(connection)
                migrations.apply(connection, config.DB_PATH)
            except Exception:
                connection.close()  # pas de connexion à moitié migrée : nouvel essai au prochain accès
                raise
            _connection = connection
        try:
            yield _connection
            _connection.commit()
        except Exception:
            _connection.rollback()
            raise


def migrate(connection):
    """Conservé pour compatibilité : les évolutions de schéma sont dans app/migrations.py."""
    connection.commit()


def reset_for_tests():
    global _connection
    with _lock:
        if _connection is not None:
            _connection.close()
        _connection = None


# Boutiques fermées : retirées aussi des listes déjà enregistrées (les anciens relevés restent en base).
RETIRED_SHOPS = {"decitre"}


def _complete(key, value):
    """Boutiques enregistrées avant l'ajout d'un champ (ex. buy_url) : le champ manquant
    reprend la valeur par défaut de la même boutique ; les choix enregistrés priment.
    Les boutiques de RETIRED_SHOPS disparaissent de la liste."""
    if key == "shops" and isinstance(value, list):
        defaults = {shop["id"]: shop for shop in DEFAULT_SETTINGS["shops"]}
        return [{**{k: v for k, v in defaults.get(shop.get("id"), {}).items() if k not in shop}, **shop}
                for shop in value if shop.get("id") not in RETIRED_SHOPS]
    if key == "price_reference" and isinstance(value, dict):
        # Barème partiel enregistré : les catégories absentes gardent leur valeur par défaut.
        return {**DEFAULT_SETTINGS["price_reference"], **value}
    return value


def get_setting(connection, key):
    row = connection.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return _complete(key, json.loads(row["value"])) if row else DEFAULT_SETTINGS.get(key)


def all_settings(connection):
    """Réglages complétés des valeurs par défaut, plus `budget_configured` (calculé, jamais stocké).

    Budget « configuré » = une valeur `monthly_budget` enregistrée (PUT /api/settings ne
    l'écrit que si le champ est envoyé). Base existante : la valeur par défaut de 60 € n'était
    jamais stockée, donc une base sans ligne passe à « non défini » ; une ligne présente est
    conservée telle quelle, même égale à 60, car on ne peut pas prouver qu'elle n'a pas été
    saisie (préférer garder un budget validé plutôt que l'effacer)."""
    values = dict(DEFAULT_SETTINGS)
    for row in connection.execute("SELECT key, value FROM settings"):
        if row["key"] in DEFAULT_SETTINGS:
            values[row["key"]] = _complete(row["key"], json.loads(row["value"]))
    values["budget_configured"] = values["monthly_budget"] is not None
    return values


def set_setting(connection, key, value):
    connection.execute(
        "INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value, ensure_ascii=False)),
    )


def get_meta(connection, key, default=None):
    row = connection.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_meta(connection, key, value):
    connection.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )
