"""Sauvegardes : base SQLite complète, données personnelles en JSON, restauration, et
sauvegarde nocturne vers un dossier monté (NAS, dossier synchronisé Drive/Nextcloud…).

Les données « personnelles » sont celles que l'addon ne peut pas reconstruire depuis
MangaCollec : liste d'achats, notes, prêts, exemplaires, mode local, réglages, prix.
"""
import json
import logging
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from . import db, ledger, timeutil

log = logging.getLogger("mangatrack.backup")
FORMAT = "mangatrack/personal-v3"
# v1 omettait les séries créées dans l'application ; v2 le registre des dépenses et les
# listes (reconstruit à la restauration) : relus pour compatibilité, y compris sous
# l'ancien nom du projet (mangacollec-addon, avant le renommage en MangaTrack).
LEGACY = ("mangacollec-addon/personal-v1", "mangacollec-addon/personal-v2", "mangacollec-addon/personal-v3")
ACCEPTED = LEGACY + ("mangatrack/personal-v1", "mangatrack/personal-v2", FORMAT)
PERSONAL_TABLES = ["todos", "series_personal", "volume_notes", "loans", "local_follows", "local_possessions",
                   "edition_prices", "reading", "dismissed", "settings", "prices", "price_history", "series_info",
                   "outbox", "imports", "overrides", "external_ids", "local_box_possessions", "copies",
                   "connectors", "budgets", "reads", "reading_queue", "ledger", "lists", "list_items",
                   "source_decisions", "bug_reports"]
# Secrets retirés de la copie .db téléchargée par défaut : qui détient le fichier ne peut ni
# forger une session ni utiliser le webhook, les clés ou les adresses secrètes.
# « brave_api_key » : plus lue depuis le retrait de Brave Search (26/12/2026), mais une ancienne base
# peut encore la contenir : elle reste retirée des exports.
SECRET_META = ("session_secret", "session_version", "discord_webhook", "brave_api_key", "calendar_token", "gift_token")
SNAPSHOTS_KEEP = 10
# Catalogue créé dans l'application (identifiants local-…) : seule source de ces lignes,
# donc indispensable à la restauration ; les lignes des sources externes ne sont pas touchées.
LOCAL_CATALOG_TABLES = ["types", "publishers", "series", "editions", "volumes", "boxes", "authors", "jobs", "tasks"]
KEEP = int(os.getenv("BACKUP_KEEP", "14"))


def sqlite_bytes(include_secrets=True):
    """Copie cohérente de la base (API de sauvegarde SQLite), même en cours d'écriture.

    include_secrets=False : compte (hachage), clé de session, webhook, clés et jetons secrets
    sont retirés, puis la copie est compactée (VACUUM) pour qu'aucune page libre ne les
    contienne encore. Restaurer ce fichier ramène à l'assistant de première installation."""
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory) / "copy.db"
        with db.session() as connection:
            destination = sqlite3.connect(target)
            connection.backup(destination)
            destination.close()
        if not include_secrets:
            with closing(sqlite3.connect(target)) as copy:
                copy.execute(f"DELETE FROM meta WHERE key IN ({','.join('?' * len(SECRET_META))})", SECRET_META)  # noqa: S608
                copy.execute("DELETE FROM account")
                copy.commit()
                copy.execute("VACUUM")
        return target.read_bytes()


def snapshot(reason="pre-restore"):
    """Instantané de la base courante dans DATA_DIR/backups (retour arrière d'une restauration)."""
    from . import config
    directory = Path(config.DB_PATH).parent / "backups"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{reason}-{timeutil.now().strftime('%Y%m%d-%H%M%S-%f')}.db"
    with db.session() as connection:
        destination = sqlite3.connect(target)
        connection.commit()
        connection.backup(destination)
        destination.close()
    for old in sorted(directory.glob(f"{reason}-*.db"))[:-SNAPSHOTS_KEEP]:
        old.unlink(missing_ok=True)
    return target


def personal_json():
    with db.session() as connection:
        tables = {}
        for table in PERSONAL_TABLES:
            tables[table] = [dict(r) for r in connection.execute(f"SELECT * FROM {table}")]  # noqa: S608 - liste fixe
        for table in LOCAL_CATALOG_TABLES:
            tables["local_" + table] = [dict(r) for r in connection.execute(
                f"SELECT * FROM {table} WHERE id LIKE 'local-%'")]  # noqa: S608 - liste fixe
        preferences = db.get_meta(connection, "preferences")
    return {"format": FORMAT, "exported_at": timeutil.now_iso(), "tables": tables,
            "preferences": json.loads(preferences) if preferences else None}


def restore_personal(data, snapshot_first=True):
    """Remplace les données personnelles par celles du fichier (le catalogue n'est pas touché).

    Un instantané de la base courante est écrit avant toute écriture (DATA_DIR/backups/
    pre-restore-*.db). Sauvegarde sans registre (v1, v2) : le registre est reconstruit depuis
    les achats, exemplaires et coffrets restaurés (mêmes règles que la migration v6)."""
    if not isinstance(data, dict) or data.get("format") not in ACCEPTED:
        raise ValueError("Fichier non reconnu (format attendu : sauvegarde personnelle MangaTrack).")
    restored = {}
    tables_data = data.get("tables")
    if not isinstance(tables_data, dict):
        raise ValueError("Fichier incomplet : aucune table.")
    if snapshot_first:
        restored["_snapshot"] = snapshot().name
    with db.session() as connection:
        for table in LOCAL_CATALOG_TABLES:
            rows = tables_data.get("local_" + table)
            if rows is None:
                continue
            columns = {r["name"] for r in connection.execute(f"PRAGMA table_info({table})")}  # noqa: S608
            connection.execute(f"DELETE FROM {table} WHERE id LIKE 'local-%'")  # noqa: S608
            for row in rows:
                if not str(row.get("id", "")).startswith("local-"):
                    continue  # jamais de ligne de source externe depuis une sauvegarde personnelle
                keys = [k for k in row if k in columns]
                connection.execute(f"INSERT OR REPLACE INTO {table}({','.join(keys)}) VALUES({','.join('?' * len(keys))})",  # noqa: S608
                                   [row[k] for k in keys])
            restored["local_" + table] = len(rows)
        for table in PERSONAL_TABLES:
            rows = tables_data.get(table)
            if rows is None:
                continue
            columns = {r["name"] for r in connection.execute(f"PRAGMA table_info({table})")}  # noqa: S608
            connection.execute(f"DELETE FROM {table}")  # noqa: S608
            for row in rows:
                keys = [k for k in row if k in columns]  # colonnes inconnues ignorées (versions futures)
                if keys:
                    connection.execute(f"INSERT OR REPLACE INTO {table}({','.join(keys)}) VALUES({','.join('?' * len(keys))})",  # noqa: S608
                                       [row[k] for k in keys])
            restored[table] = len(rows)
        if tables_data.get("ledger") is None:
            ledger.rebuild(connection)
            restored["ledger"] = "reconstruit"
        if isinstance(data.get("preferences"), dict):
            db.set_meta(connection, "preferences", json.dumps(data["preferences"], ensure_ascii=False))
    return restored


def run_scheduled():
    """Sauvegarde nocturne si BACKUP_DIR est monté ; conserve les KEEP dernières."""
    directory = os.getenv("BACKUP_DIR")
    if not directory or not Path(directory).is_dir():
        return None
    stamp = timeutil.now().strftime("%Y%m%d-%H%M")
    target = Path(directory)
    try:
        (target / f"mangatrack-{stamp}.db").write_bytes(sqlite_bytes())
        (target / f"mangatrack-{stamp}.json").write_text(json.dumps(personal_json(), ensure_ascii=False), encoding="utf-8")
    except OSError:
        log.exception("Sauvegarde vers %s impossible", directory)
        return None
    for pattern in ("mangatrack-*.db", "mangatrack-*.json"):
        for old in sorted(target.glob(pattern))[:-KEEP]:
            old.unlink(missing_ok=True)
    with db.session() as connection:
        db.set_meta(connection, "last_backup", timeutil.now_iso())
    return stamp
