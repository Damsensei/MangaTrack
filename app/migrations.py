"""Migrations de schéma versionnées, transactionnelles, avec sauvegarde préalable.

Le schéma de base (`db.SCHEMA`) reste en `CREATE TABLE IF NOT EXISTS` : il crée les tables
historiques. Chaque évolution ultérieure est une fonction `_vN` numérotée, appliquée une
seule fois dans l'ordre ; la version courante est dans `meta.schema_version`.

Règles : idempotente (vérifier avant ALTER), jamais de suppression de données utilisateur,
jamais renuméroter une migration publiée.
"""
import json
import logging
import os
import sqlite3
from pathlib import Path

from . import timeutil

log = logging.getLogger("mangatrack.migrations")


def _columns(connection, table):
    return {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}  # noqa: S608 - nom interne


def _add(connection, table, column, ddl):
    if column not in _columns(connection, table):
        connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")  # noqa: S608 - noms internes


def _script(connection, sql):
    """Comme executescript, sans le COMMIT implicite qui romprait la transaction de migration."""
    lines = [line for line in sql.splitlines() if not line.strip().startswith("--")]
    for statement in "\n".join(lines).split(";"):
        if statement.strip():
            connection.execute(statement)


def _v1(connection):
    """Colonnes de la liste d'achats ajoutées en v1.x (anciennement db.migrate)."""
    _add(connection, "todos", "purchased_at", "TEXT")
    _add(connection, "todos", "gift", "INTEGER NOT NULL DEFAULT 1")


def _v2(connection):
    """Socle v3 : corrections manuelles verrouillées, correspondances externes, coffrets,
    exemplaires multiples, cycle de commande."""
    _script(connection, """
    -- Correction manuelle d'un champ d'une entité de source externe : prime sur la source,
    -- jamais écrasée par une synchronisation, annulable.
    CREATE TABLE IF NOT EXISTS overrides (
        entity TEXT NOT NULL, entity_id TEXT NOT NULL, field TEXT NOT NULL, value TEXT,
        updated_at TEXT NOT NULL, PRIMARY KEY (entity, entity_id, field)
    );
    -- Identifiant interne <-> identifiant chez une source (provenance, rapprochement).
    CREATE TABLE IF NOT EXISTS external_ids (
        entity TEXT NOT NULL, entity_id TEXT NOT NULL, source TEXT NOT NULL, external_id TEXT NOT NULL,
        seen_at TEXT, PRIMARY KEY (entity, entity_id, source)
    );
    CREATE INDEX IF NOT EXISTS external_ids_lookup ON external_ids(source, external_id);
    -- Coffrets : contenu (numéros de tomes), prix, ISBN ; source MangaCollec ou locale.
    CREATE TABLE IF NOT EXISTS boxes (
        id TEXT PRIMARY KEY, edition_id TEXT, title TEXT, numbers TEXT, isbn TEXT,
        release_date TEXT, price REAL, image_url TEXT, source TEXT NOT NULL DEFAULT 'local'
    );
    -- Possession locale d'un coffret (1 possédé, 0 non possédé), prioritaire sur la source.
    CREATE TABLE IF NOT EXISTS local_box_possessions (box_id TEXT PRIMARY KEY, owned INTEGER NOT NULL, updated_at TEXT);
    -- Exemplaires physiques supplémentaires (doublons volontaires, exemplaire de lecture…).
    -- Le premier exemplaire reste décrit par volume_notes (compatibilité).
    CREATE TABLE IF NOT EXISTS copies (
        id INTEGER PRIMARY KEY AUTOINCREMENT, volume_id TEXT NOT NULL, condition TEXT, location TEXT,
        paid_price REAL, purchase_date TEXT, shop TEXT, special TEXT, note TEXT,
        status TEXT NOT NULL DEFAULT 'possede', sold_price REAL, sold_at TEXT, created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS copies_volume ON copies(volume_id);
    """)
    # Cycle d'achat : commande -> réception (idempotente) -> remboursement éventuel.
    for column, ddl in (("ordered_at", "TEXT"), ("received_at", "TEXT"), ("shipping", "REAL"),
                        ("refund", "REAL"), ("condition", "TEXT"), ("order_ref", "TEXT"),
                        ("target_price", "REAL")):
        _add(connection, "todos", column, ddl)
    # Les séries de source externe déjà connues : correspondance MangaCollec explicite.
    now = timeutil.now_iso()
    for table, entity in (("series", "series"), ("editions", "edition"), ("volumes", "volume")):
        connection.execute(
            f"""INSERT OR IGNORE INTO external_ids(entity, entity_id, source, external_id, seen_at)
                SELECT '{entity}', id, 'mangacollec', id, ? FROM {table} WHERE id NOT LIKE 'local-%'""",  # noqa: S608
            (now,))
    connection.execute(
        """INSERT OR IGNORE INTO external_ids(entity, entity_id, source, external_id, seen_at)
           SELECT 'series', series_id, 'anilist', CAST(anilist_id AS TEXT), ? FROM series_info WHERE anilist_id IS NOT NULL""",
        (now,))


def _v3(connection):
    """Connecteurs : état individuel (activation, santé) et budget multi-périodes."""
    _script(connection, """
    CREATE TABLE IF NOT EXISTS connectors (
        id TEXT PRIMARY KEY, enabled INTEGER, config TEXT,  -- NULL = automatique (actif si configuré)

        last_ok TEXT, last_error TEXT, last_error_at TEXT, updated_at TEXT
    );
    CREATE TABLE IF NOT EXISTS budgets (
        id INTEGER PRIMARY KEY AUTOINCREMENT, period TEXT NOT NULL, amount REAL NOT NULL,
        scope TEXT NOT NULL DEFAULT 'global', scope_id TEXT, label TEXT, carry_over INTEGER NOT NULL DEFAULT 0,
        strict INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
    );
    """)
    # Installation existante : on conserve le comportement actuel (MangaCollec et
    # enrichissement actifs). Installation neuve : tout reste désactivé par défaut.
    existing = connection.execute(
        "SELECT 1 FROM meta WHERE key IN ('mangacollec_user','last_collection_sync','initial_sync_done') LIMIT 1").fetchone()
    if existing:
        now = timeutil.now_iso()
        mc_disabled = connection.execute("SELECT value FROM meta WHERE key='mangacollec_disabled'").fetchone()
        enabled_mc = 0 if mc_disabled and mc_disabled[0] == "1" else 1
        for connector_id, enabled in (("mangacollec", enabled_mc), ("anilist", 1), ("wikipedia", 1),
                                      ("openlibrary", 1), ("googlebooks", 1), ("shops", 1), ("discord", 1), ("smtp", 1)):
            connection.execute("INSERT OR IGNORE INTO connectors(id, enabled, updated_at) VALUES(?,?,?)",
                               (connector_id, enabled, now))


def _v4(connection):
    """Précision de la date de sortie : 'paru' = déjà sorti, date réelle inconnue.

    Jusqu'ici, une série saisie à la main datait ses tomes parus du jour de la saisie : ils
    passaient pour des « sorties du mois » (plan, prévisionnel, alertes jour J). Les tomes
    locaux datés exactement du jour de leur création sont requalifiés."""
    _add(connection, "volumes", "date_precision", "TEXT")
    connection.execute(
        """UPDATE volumes SET date_precision='paru'
           WHERE id LIKE 'local-%' AND date_precision IS NULL AND release_date IS NOT NULL
             AND release_date = substr(first_seen, 1, 10)""")


def _v5(connection):
    """Lecture : tome par tome (date de lecture) et liste de lecture ordonnée.
    Reprise de l'existant : « lu jusqu'au tome N » devient N tomes lus, date inconnue."""
    _script(connection, """
    CREATE TABLE IF NOT EXISTS reads (volume_id TEXT PRIMARY KEY, read_at TEXT, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS reading_queue (edition_id TEXT PRIMARY KEY, position INTEGER NOT NULL, added_at TEXT NOT NULL)
    """)
    connection.execute(
        """INSERT OR IGNORE INTO reads(volume_id, read_at, created_at)
           SELECT v.id, NULL, r.updated_at FROM reading r JOIN volumes v ON v.edition_id = r.edition_id
           WHERE v.number IS NOT NULL AND v.number <= r.read_upto""")


def _v6(connection):
    """Registre des dépenses (`ledger`), source unique de « payé ».

    Reprise sans double comptage : achats reçus de la liste (prix, port, remboursement),
    puis prix payés des premiers exemplaires **seulement** pour les tomes sans achat reçu
    (la réception recopiait le même prix dans volume_notes), puis exemplaires
    supplémentaires (achat, revente). Aucune donnée d'origine n'est modifiée."""
    from . import ledger
    _add(connection, "todos", "refunded_at", "TEXT")
    for column in ("paid_price REAL", "purchase_date TEXT", "shop TEXT"):
        name, ddl = column.split(" ")
        _add(connection, "local_box_possessions", name, ddl)
    _script(connection, ledger.SCHEMA)
    ledger.rebuild(connection)


def _v7(connection):
    """Précommande : statut `precommande` (commande d'un tome non paru), engagée sans être
    payée, débitée à la réception. Reprise : une commande passée avant la date de sortie
    connue du tome devient une précommande. `expected_at` = sortie attendue (information)."""
    _add(connection, "todos", "expected_at", "TEXT")
    connection.execute(
        """UPDATE todos SET status='precommande', expected_at=(SELECT release_date FROM volumes WHERE volumes.id=todos.ref_id)
           WHERE status='commande' AND kind='volume' AND EXISTS (
               SELECT 1 FROM volumes v WHERE v.id=todos.ref_id AND v.release_date IS NOT NULL
               AND COALESCE(v.date_precision, '') <> 'paru'
               AND v.release_date > COALESCE(todos.ordered_at, substr(todos.created_at, 1, 10)))""")


def _v8(connection):
    """Listes (favoris, collections personnalisées, filtres sauvegardés) et préférences
    d'interface ; priorité et favori d'une série."""
    _script(connection, """
    CREATE TABLE IF NOT EXISTS lists (
        id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, name TEXT NOT NULL, payload TEXT,
        position INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT
    );
    CREATE TABLE IF NOT EXISTS list_items (
        list_id INTEGER NOT NULL, ref_kind TEXT NOT NULL, ref_id TEXT NOT NULL, added_at TEXT,
        PRIMARY KEY (list_id, ref_kind, ref_id)
    );
    CREATE INDEX IF NOT EXISTS list_items_ref ON list_items(ref_kind, ref_id)
    """)
    _add(connection, "series_personal", "priority", "INTEGER")
    _add(connection, "series_personal", "favorite", "INTEGER NOT NULL DEFAULT 0")


def _v9(connection):
    """Registre : chaque ligne a une date de débit. Un prix saisi sans date d'achat comptait
    dans Stats (total) mais dans aucun mois du Budget ni de l'Accueil. Reprise des lignes sans
    date (date de saisie de la source, sinon de la ligne, sinon du jour) ; montants inchangés."""
    from . import ledger
    filled = ledger.fill_missing_dates(connection)
    if filled:
        log.info("Registre : %s ligne(s) sans date de débit datée(s)", filled)


def _v10(connection):
    """Fiches Google Books mises en cache par ISBN (résumé, prix catalogue en euros) pour la
    valeur estimée (app/valuation.py). Les prix des boutiques restent dans `prices`."""
    _script(connection, """
    CREATE TABLE IF NOT EXISTS book_info (
        isbn TEXT PRIMARY KEY, source TEXT NOT NULL DEFAULT 'googlebooks', status TEXT NOT NULL,
        price REAL, currency TEXT, payload TEXT, fetched_at TEXT NOT NULL
    )
    """)


def _v11(connection):
    """Envies et démographie (4.1). `series_personal.wish` : série non possédée marquée « envie »
    (want list des Achats, sans suivi ni possession). `series.demographic` : démographie saisie
    pour une série locale (les séries de source externe passent par `overrides`) ; NULL = détection
    automatique (app/demographics.py). Ajouts de colonnes seulement : aucune donnée modifiée."""
    _add(connection, "series_personal", "wish", "INTEGER NOT NULL DEFAULT 0")
    _add(connection, "series", "demographic", "TEXT")


def _v12(connection):
    """Provenance des relevés de prix (4.1) : `prices.source` = `releve` (relevé automatique de
    l'application) ou `capture` (prix envoyé par le navigateur de l'utilisateur et confirmé,
    app/capture.py) ; NULL pour les relevés antérieurs (provenance inconnue).
    Reprise : le journal temporaire `meta.price_captures` (avant la v12) marque `capture` les
    relevés encore identiques (même tome, boutique, état, prix et date), puis il est supprimé
    (un relevé remplacé depuis par un autre n'est pas une capture). Aucun prix modifié."""
    _add(connection, "prices", "source", "TEXT")
    row = connection.execute("SELECT value FROM meta WHERE key='price_captures'").fetchone()
    if row is None:
        return
    try:
        entries = json.loads(row[0] or "[]")
    except ValueError:
        entries = []
    marked = 0
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        marked += connection.execute(
            """UPDATE prices SET source='capture' WHERE volume_id=? AND shop=? AND condition=? AND price=?
               AND fetched_at=? AND status='ok'""",
            (entry.get("volume_id"), entry.get("shop"), entry.get("condition"), entry.get("price"),
             entry.get("at"))).rowcount
    connection.execute("DELETE FROM meta WHERE key='price_captures'")
    if marked:
        log.info("Prix : %s relevé(s) repris comme captures", marked)


def _v13(connection):
    """Arbitrage des écarts entre MangaTrack et les sources synchronisées (app/sources_diff.py).
    choice : push (à reporter sur la source) | ignore ; expected : valeur MangaTrack au moment du choix (JSON)."""
    _script(connection, """
    CREATE TABLE IF NOT EXISTS source_decisions (
        source TEXT NOT NULL, kind TEXT NOT NULL, ref_id TEXT NOT NULL, choice TEXT NOT NULL,
        expected TEXT NOT NULL, decided_at TEXT NOT NULL, PRIMARY KEY (source, kind, ref_id)
    )
    """)


def _v14(connection):
    """Rapports de bug et idées (app/reports.py) : rédigés dans Paramètres › Signaler un problème,
    gardés pour être exportés (Markdown), envoyés par e-mail ou ouverts en ticket GitHub.
    kind : bug | idee ; status : ouvert | traite ; context : informations techniques jointes (JSON)."""
    _script(connection, """
    CREATE TABLE IF NOT EXISTS bug_reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, title TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '', steps TEXT NOT NULL DEFAULT '', expected TEXT NOT NULL DEFAULT '',
        context TEXT, status TEXT NOT NULL DEFAULT 'ouvert', created_at TEXT NOT NULL, updated_at TEXT
    )
    """)


def _v15(connection):
    """Prix éditeur officiels (app/bnf.py) : prix public lu dans la notice de dépôt légal de la BnF
    (zone 010 $d), par ISBN. Base fiable des prix par défaut (catalogue et valeur estimée), à la place
    des barèmes modifiables. status : ok | introuvable | erreur | refuse."""
    _script(connection, """
    CREATE TABLE IF NOT EXISTS official_prices (
        isbn TEXT PRIMARY KEY, source TEXT NOT NULL DEFAULT 'bnf', status TEXT NOT NULL,
        price REAL, currency TEXT, title TEXT, url TEXT, fetched_at TEXT NOT NULL
    )
    """)


MIGRATIONS = [(1, _v1), (2, _v2), (3, _v3), (4, _v4), (5, _v5), (6, _v6), (7, _v7), (8, _v8), (9, _v9), (10, _v10),
              (11, _v11), (12, _v12), (13, _v13), (14, _v14), (15, _v15)]
LATEST = MIGRATIONS[-1][0]


def current_version(connection):
    row = connection.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
    return int(row[0]) if row else 0


def inventory(connection):
    """Nombre de lignes par table : comparaison avant/après migration ou restauration."""
    tables = [r[0] for r in connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    return {table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in tables}  # noqa: S608


def _has_user_data(connection):
    for table in ("possessions", "local_possessions", "local_follows", "todos", "volume_notes", "series"):
        try:
            if connection.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():  # noqa: S608
                return True
        except sqlite3.OperationalError:
            continue
    return False


def _backup_directory(db_path):
    """BACKUP_DIR (volume distinct de la base : la sauvegarde survit à la perte du volume de
    données) s'il est configuré et accessible en écriture ; sinon DATA_DIR/backups."""
    local = Path(db_path).parent / "backups"
    configured = os.getenv("BACKUP_DIR")
    if not configured:
        return local
    directory = Path(configured)
    if directory.is_dir() and os.access(directory, os.W_OK):
        return directory
    log.warning("BACKUP_DIR %s absent ou non inscriptible : sauvegarde avant migration dans %s", directory, local)
    return local


def backup_before(connection, db_path, version):
    """Copie cohérente de la base avant migration (rollback = restaurer ce fichier)."""
    if not db_path or str(db_path) == ":memory:":
        return None
    name = f"pre-migration-v{version}-{timeutil.now().strftime('%Y%m%d-%H%M%S')}.db"
    connection.commit()
    directory = _backup_directory(db_path)
    local = Path(db_path).parent / "backups"
    for candidate in dict.fromkeys((directory, local)):
        target = candidate / name
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            destination = sqlite3.connect(target)
            try:
                connection.backup(destination)
            finally:
                destination.close()
            return target
        except (OSError, sqlite3.Error):
            if candidate == local:
                raise
            log.warning("Sauvegarde avant migration impossible dans %s : repli sur %s", candidate, local, exc_info=True)
            Path(target).unlink(missing_ok=True)
    return None


def apply(connection, db_path=None):
    """Applique les migrations manquantes, chacune dans une transaction. Retourne le rapport."""
    version = current_version(connection)
    if version >= LATEST:
        return {"from": version, "to": version, "applied": [], "backup": None}
    backup = None
    if version > 0 or _has_user_data(connection):
        backup = backup_before(connection, db_path, version)
        if backup:
            log.info("Sauvegarde avant migration : %s", backup)
    applied = []
    connection.commit()
    for number, function in MIGRATIONS:
        if number <= version:
            continue
        try:
            connection.execute("SAVEPOINT migration")
            function(connection)
            connection.execute(
                "INSERT INTO meta(key, value) VALUES('schema_version', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (str(number),))
            connection.execute("RELEASE SAVEPOINT migration")
            connection.commit()
            applied.append(number)
        except Exception:
            connection.execute("ROLLBACK TO SAVEPOINT migration")
            connection.execute("RELEASE SAVEPOINT migration")
            connection.commit()
            log.exception("Migration v%s en échec : base laissée en v%s", number, applied[-1] if applied else version)
            raise
    return {"from": version, "to": applied[-1] if applied else version, "applied": applied,
            "backup": str(backup) if backup else None}
