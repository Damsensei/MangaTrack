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
from pathlib import Path

from . import db, timeutil

log = logging.getLogger("mangacollec_addon.backup")
FORMAT = "mangacollec-addon/personal-v2"
# v1 omettait les séries créées dans l'application : relu pour compatibilité.
ACCEPTED = ("mangacollec-addon/personal-v1", FORMAT)
PERSONAL_TABLES = ["todos", "series_personal", "volume_notes", "loans", "local_follows", "local_possessions",
                   "edition_prices", "reading", "dismissed", "settings", "prices", "price_history", "series_info",
                   "outbox", "imports", "overrides", "external_ids", "local_box_possessions", "copies",
                   "connectors", "budgets", "reads", "reading_queue"]
# Catalogue créé dans l'application (identifiants local-…) : seule source de ces lignes,
# donc indispensable à la restauration ; les lignes des sources externes ne sont pas touchées.
LOCAL_CATALOG_TABLES = ["types", "publishers", "series", "editions", "volumes", "boxes", "authors", "jobs", "tasks"]
KEEP = int(os.getenv("BACKUP_KEEP", "14"))


def sqlite_bytes():
    """Copie cohérente de la base (API de sauvegarde SQLite), même en cours d'écriture."""
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory) / "copy.db"
        with db.session() as connection:
            destination = sqlite3.connect(target)
            connection.backup(destination)
            destination.close()
        return target.read_bytes()


def personal_json():
    with db.session() as connection:
        tables = {}
        for table in PERSONAL_TABLES:
            tables[table] = [dict(r) for r in connection.execute(f"SELECT * FROM {table}")]  # noqa: S608 - liste fixe
        for table in LOCAL_CATALOG_TABLES:
            tables["local_" + table] = [dict(r) for r in connection.execute(
                f"SELECT * FROM {table} WHERE id LIKE 'local-%'")]  # noqa: S608 - liste fixe
    return {"format": FORMAT, "exported_at": timeutil.now_iso(), "tables": tables}


def restore_personal(data):
    """Remplace les données personnelles par celles du fichier (le catalogue n'est pas touché)."""
    if not isinstance(data, dict) or data.get("format") not in ACCEPTED:
        raise ValueError("Fichier non reconnu (format attendu : sauvegarde personnelle MangaTrack).")
    restored = {}
    tables_data = data.get("tables")
    if not isinstance(tables_data, dict):
        raise ValueError("Fichier incomplet : aucune table.")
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
    return restored


def run_scheduled():
    """Sauvegarde nocturne si BACKUP_DIR est monté ; conserve les KEEP dernières."""
    directory = os.getenv("BACKUP_DIR")
    if not directory or not Path(directory).is_dir():
        return None
    stamp = timeutil.now().strftime("%Y%m%d-%H%M")
    target = Path(directory)
    try:
        (target / f"mangacollec-addon-{stamp}.db").write_bytes(sqlite_bytes())
        (target / f"mangacollec-addon-{stamp}.json").write_text(json.dumps(personal_json(), ensure_ascii=False), encoding="utf-8")
    except OSError:
        log.exception("Sauvegarde vers %s impossible", directory)
        return None
    for pattern in ("mangacollec-addon-*.db", "mangacollec-addon-*.json"):
        for old in sorted(target.glob(pattern))[:-KEEP]:
            old.unlink(missing_ok=True)
    with db.session() as connection:
        db.set_meta(connection, "last_backup", timeutil.now_iso())
    return stamp
