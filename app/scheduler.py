"""Tâches périodiques dans le processus (un seul worker uvicorn) : synchro nocturne et alertes."""
import logging
import threading

from . import backup, bnf, config, db, enrich, notify, runtime, sync, timeutil

log = logging.getLogger("mangatrack.scheduler")
_stop = threading.Event()


def tick():
    if not runtime.mangacollec_user():
        with db.session() as connection:
            if not sync.has_local_collection(connection):
                return  # première installation pas encore terminée (ni pseudo, ni collection locale)
    now = timeutil.now()
    today = now.date().isoformat()
    with db.session() as connection:
        never_synced = db.get_meta(connection, "last_collection_sync") is None
        last_sync_day = db.get_meta(connection, "scheduled_sync_day")
        last_notify_day = db.get_meta(connection, "scheduled_notify_day")
    if never_synced or (now.hour >= config.SYNC_HOUR and last_sync_day != today):
        with db.session() as connection:
            db.set_meta(connection, "scheduled_sync_day", today)
        sync.run("complet", notifier=notify.notify_new_volumes)
        enrich.enrich_collection(limit=40)  # AniList/Wikipédia, par lots polis
        backup.run_scheduled()
    with db.session() as connection:
        last_bnf_day = db.get_meta(connection, "scheduled_bnf_day")
    if last_bnf_day != today and not sync.state["running"]:
        # Prix éditeur officiels (source de base) : une fois par jour, tomes sans prix à jour seulement.
        with db.session() as connection:
            db.set_meta(connection, "scheduled_bnf_day", today)
        try:
            bnf.start()
        except RuntimeError:
            pass  # relevé déjà en cours
    if now.hour >= config.NOTIFY_HOUR and last_notify_day != today and not sync.state["running"]:
        with db.session() as connection:
            db.set_meta(connection, "scheduled_notify_day", today)
        try:
            sent = notify.notify_releases()
            if sent:
                log.info("%s alertes de sortie envoyées", sent)
        except notify.NotifyError:
            log.exception("Alertes de sortie non envoyées")
        with db.session() as connection:
            digest_month = db.get_meta(connection, "monthly_digest_month")
        if now.day == 1 and digest_month != today[:7]:
            with db.session() as connection:
                db.set_meta(connection, "monthly_digest_month", today[:7])
            try:
                notify.monthly_digest()
            except notify.NotifyError:
                log.exception("Récapitulatif mensuel non envoyé")


def _loop():
    while not _stop.wait(60):
        try:
            tick()
        except Exception:  # noqa: BLE001 - le planificateur ne doit jamais s'arrêter
            log.exception("Erreur du planificateur")


def start():
    if config.SCHEDULER_ENABLED:
        _stop.clear()
        threading.Thread(target=_loop, name="scheduler", daemon=True).start()


def stop():
    _stop.set()
