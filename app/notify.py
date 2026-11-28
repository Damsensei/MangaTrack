"""Alertes Discord par webhook : sorties à venir et nouveaux tomes annoncés."""
import json
import logging
import urllib.error
import urllib.request
from datetime import date, timedelta

from . import catalog as catalog_module, config, connectors, db, runtime, shops, timeutil

log = logging.getLogger("mangacollec_addon.notify")
COLOR = 0xE4572E


class NotifyError(Exception):
    pass


def enabled(connection=None):
    if not runtime.discord_webhook():
        return False
    if connection is None:
        return True
    return bool(db.get_setting(connection, "notify_enabled"))


def post(payload, opener=None):
    webhook = runtime.discord_webhook()
    if not webhook:
        raise NotifyError("Webhook Discord non configuré (Réglages → Compte et intégrations).")
    if not connectors.is_enabled("discord"):
        raise NotifyError("Connecteur Discord désactivé (Réglages → Sources et connecteurs).")
    request = urllib.request.Request(
        webhook, data=json.dumps(payload).encode(), method="POST",
        headers={"Content-Type": "application/json", "User-Agent": config.USER_AGENT})
    try:
        with (opener or urllib.request.urlopen)(request, timeout=15):
            return True
    except urllib.error.HTTPError as error:
        raise NotifyError(f"Discord a répondu HTTP {error.code}") from error
    except urllib.error.URLError as error:
        raise NotifyError(f"Discord injoignable : {error.reason}") from error


def _embed(volume, headline, shop_list):
    title = f'{volume["series"]} — tome {volume["number"]}'
    if volume["edition"] != "Édition simple":
        title += f' ({volume["edition"]})'
    links = shops.links(volume, [s for s in shop_list if s["condition"] == "neuf"])
    embed = {
        "title": title[:250],
        "description": headline + "\n" + " · ".join(f'[{l["name"]}]({l["url"]})' for l in links),
        "color": COLOR,
        "fields": [
            {"name": "Sortie", "value": _fr_date(volume["release_date"]), "inline": True},
            {"name": "Éditeur", "value": volume["publisher"] or "?", "inline": True},
            {"name": "Prix estimé", "value": f'{volume["price_new"]:.2f} €', "inline": True},
        ],
    }
    if volume.get("isbn"):
        embed["footer"] = {"text": "ISBN " + volume["isbn"]}
    if volume.get("image"):
        embed["thumbnail"] = {"url": volume["image"]}
    return embed


def _fr_date(value):
    if not value:
        return "date inconnue"
    return date.fromisoformat(value).strftime("%d/%m/%Y")


def _send(connection, items, opener=None):
    """items = [(volume, kind, headline)] ; envoie par paquets de 10 embeds et marque comme notifié."""
    shop_list = db.get_setting(connection, "shops")
    sent = 0
    for start in range(0, len(items), 10):
        chunk = items[start:start + 10]
        post({"username": "MangaCollec Addon",
              "embeds": [_embed(v, headline, shop_list) for v, _, headline in chunk]}, opener)
        now = timeutil.now_iso()
        connection.executemany("INSERT OR IGNORE INTO notified VALUES(?,?,?)",
                               [(v["id"], kind, now) for v, kind, _ in chunk])
        sent += len(chunk)
    return sent


def release_items(connection):
    """Tomes de séries suivies sortant dans N jours (N ∈ notify_days_before), non possédés, non notifiés."""
    days = sorted({int(d) for d in db.get_setting(connection, "notify_days_before")}, reverse=True)
    catalog = catalog_module.Catalog(connection)
    _, volumes = catalog.collection()
    today = date.fromisoformat(catalog.today)
    done = {(r["volume_id"], r["kind"]) for r in connection.execute("SELECT volume_id, kind FROM notified")}
    items = []
    for volume in volumes:
        if volume["state"] == "possede" or not catalog.follows.get(volume["edition_id"]) or not volume["release_date"]:
            continue
        delta = (date.fromisoformat(volume["release_date"]) - today).days
        # Chaque rappel couvre l'intervalle jusqu'au rappel suivant : un jour sans
        # passage du planificateur ne fait pas perdre l'alerte.
        for index, day in enumerate(days):
            lower = days[index + 1] if index + 1 < len(days) else -2
            kind = f"j-{day}"
            if lower < delta <= day and (volume["id"], kind) not in done:
                if delta > 0:
                    headline = f"⏳ Sort dans {delta} jour{'s' if delta > 1 else ''} — précommande possible"
                else:
                    headline = "📚 **Sort aujourd'hui !**" if delta == 0 else "📚 **Sorti hier**"
                items.append((volume, kind, headline))
                break
    return items


def notify_releases(opener=None):
    with db.session() as connection:
        if not enabled(connection):
            return 0
        return _send(connection, release_items(connection), opener)


def notify_new_volumes(volume_ids, opener=None):
    with db.session() as connection:
        if not enabled(connection) or not db.get_setting(connection, "notify_new_volumes"):
            return 0
        catalog = catalog_module.Catalog(connection)
        _, volumes = catalog.collection()
        wanted = set(volume_ids)
        done = {r["volume_id"] for r in connection.execute("SELECT volume_id FROM notified WHERE kind='annonce'")}
        items = [(v, "annonce", "🆕 **Nouveau tome annoncé**") for v in volumes
                 if v["id"] in wanted and v["id"] not in done]
        try:
            return _send(connection, items, opener)
        except NotifyError:
            log.exception("Alerte nouveaux tomes non envoyée")
            return 0


def send_test(opener=None):
    post({"username": "MangaCollec Addon", "embeds": [{
        "title": "Test de notification", "color": COLOR,
        "description": "Les alertes de sortie de vos mangas arriveront ici."}]}, opener)


def monthly_digest(opener=None):
    """1er du mois : budget, coût des sorties suivies du mois et liste des tomes concernés."""
    with db.session() as connection:
        if not enabled(connection):
            return 0
        catalog = catalog_module.Catalog(connection)
        _, volumes = catalog.collection()
        month = catalog.today[:7]
        budget = float(db.get_setting(connection, "monthly_budget") or 0)
        rows = sorted((v for v in volumes if v["state"] in ("a_paraitre", "manquant") and catalog.follows.get(v["edition_id"])
                       and (v["release_date"] or "").startswith(month)), key=lambda v: v["release_date"])
    cost = sum(v["price_new"] for v in rows)
    lines = [f'`{_fr_date(v["release_date"])}` **{v["series"]}** t.{v["number"]} — {v["price_new"]:.2f} €' for v in rows]
    verdict = ("✅ dans le budget" if cost <= budget else f"⚠️ dépasse le budget de {cost - budget:.2f} €") if budget else ""
    post({"username": "MangaCollec Addon", "embeds": [{
        "title": f"Budget mangas — {date.fromisoformat(month + '-01'):%m/%Y}", "color": COLOR,
        "description": (f"Budget : **{budget:.2f} €** · sorties suivies : **{cost:.2f} €** ({len(rows)} tomes) {verdict}\n\n"
                        + ("\n".join(lines) or "Aucune sortie suivie ce mois-ci."))[:4000]}]}, opener)
    return len(rows)


def upcoming_digest(days=30):
    """Utilisé par le bouton « Envoyer le planning » : liste des sorties suivies des N prochains jours."""
    with db.session() as connection:
        catalog = catalog_module.Catalog(connection)
        _, volumes = catalog.collection()
        limit = (date.fromisoformat(catalog.today) + timedelta(days=days)).isoformat()
        rows = sorted((v for v in volumes if v["state"] == "a_paraitre" and catalog.follows.get(v["edition_id"])
                       and v["release_date"] <= limit), key=lambda v: v["release_date"])
    lines = [f'`{_fr_date(v["release_date"])}` **{v["series"]}** t.{v["number"]} — {v["publisher"]}' for v in rows]
    text = "\n".join(lines) or "Aucune sortie suivie sur la période."
    post({"username": "MangaCollec Addon", "embeds": [{
        "title": f"Planning des {days} prochains jours ({len(rows)} tomes)", "color": COLOR,
        "description": text[:4000]}]})
    return len(rows)
