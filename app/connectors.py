"""Registre des connecteurs : sources et services externes, tous facultatifs.

Chaque connecteur déclare ses capacités. Il est actif seulement si l'utilisateur l'a activé
(table `connectors`) ; sans choix explicite, il ne l'est que s'il a été configuré par
l'utilisateur ou le déploiement (pseudo MangaCollec, webhook Discord, SMTP, clé Brave).
Une installation neuve sans configuration ne fait donc aucun appel réseau externe, sauf vers les
sources « de base » (`always_on`) : la BnF, qui fournit le prix éditeur officiel des tomes.

Tout appel réseau passe par `guard(id)` puis `report(id, ok, error)` (état de santé).
Aucune exécution de code tiers : la liste est fixe.
"""
from . import config, db, runtime, timeutil

CAPABILITIES = {
    "catalogue": "Catalogue (séries, éditions, tomes)",
    "import": "Import de collection",
    "recherche": "Recherche de séries",
    "isbn": "Identification par ISBN",
    "sorties": "Dates de sortie",
    "infos": "Informations de série",
    "recommandations": "Recommandations",
    "notes": "Note de référence",
    "casting": "Casting (auteurs, personnages)",
    "prix": "Prix",
    "disponibilite": "Disponibilité",
    "notifications": "Notifications",
    "export": "Envoi d'exports",
    "mises_a_jour": "Mises à jour de l'application",
}

CONNECTORS = {
    "mangacollec": {"name": "MangaCollec", "capabilities": ["catalogue", "import", "sorties", "recherche"],
                    "terms": "Pages publiques uniquement, une requête à la fois, aucune API privée ni jeton.",
                    "configured": lambda: bool(runtime.mangacollec_user())},
    "anilist": {"name": "AniList", "capabilities": ["recherche", "infos", "recommandations", "notes", "casting"],
                "terms": "API GraphQL publique officielle, lots limités.", "configured": lambda: False},
    "mangaupdates": {"name": "MangaUpdates", "capabilities": ["notes", "infos"],
                     "terms": "API publique officielle (sans compte) ; crédit « Données : MangaUpdates » affiché, "
                              "requêtes espacées, cache 30 jours.", "configured": lambda: False},
    "wikipedia": {"name": "Wikipédia FR", "capabilities": ["infos"],
                  "terms": "API REST officielle de Wikimedia.", "configured": lambda: False},
    "openlibrary": {"name": "Open Library", "capabilities": ["isbn"],
                    "terms": "API publique d'Open Library.", "configured": lambda: False},
    "googlebooks": {"name": "Google Books", "capabilities": ["isbn"],
                    "terms": "API publique Google Books ; clé facultative (GOOGLE_BOOKS_API_KEY) pour un quota propre.",
                    "configured": lambda: bool(config.GOOGLE_BOOKS_API_KEY)},
    "shops": {"name": "Boutiques (aperçus de prix)", "capabilities": ["prix", "disponibilite"],
              "terms": "Pages publiques ; aucun contournement anti-robot ; liens seuls sinon.", "configured": lambda: False},
    "brave": {"name": "Brave Search (repli prix)", "capabilities": ["prix"],
              "terms": "API officielle, clé personnelle.", "configured": lambda: bool(runtime.brave_key())},
    "discord": {"name": "Discord (webhook)", "capabilities": ["notifications"],
                "terms": "Webhook fourni par l'utilisateur.", "configured": lambda: bool(runtime.discord_webhook())},
    "smtp": {"name": "E-mail (SMTP)", "capabilities": ["export", "notifications"],
             "terms": "Serveur SMTP de l'utilisateur.", "configured": lambda: bool(config.SMTP_HOST)},
    "bnf": {"name": "BnF (prix éditeur officiel)", "capabilities": ["prix", "isbn"],
            "terms": "API SRU officielle du catalogue général de la BnF, données ouvertes (Licence Ouverte) ; "
                     "recherche par ISBN, robots.txt respecté, 2 s entre deux requêtes, cache 6 mois. "
                     "Source de base : toujours active.",
            "configured": lambda: True, "always_on": True},
    "github": {"name": "GitHub (mises à jour)", "capabilities": ["mises_a_jour"],
               "terms": "API publique des versions du dépôt, sans compte ; au plus une vérification par jour, "
                        "ou à la demande. Rien n'est installé automatiquement.", "configured": lambda: False},
}


class ConnectorDisabled(Exception):
    """Le connecteur est désactivé : aucune requête externe n'est faite."""


def _row(connection, connector_id):
    return connection.execute("SELECT * FROM connectors WHERE id=?", (connector_id,)).fetchone()


def is_enabled(connector_id, connection=None):
    if connector_id not in CONNECTORS:
        return False
    if CONNECTORS[connector_id].get("always_on"):
        return True
    if connection is None:
        with db.session() as own:
            row = _row(own, connector_id)
    else:
        row = _row(connection, connector_id)
    if row is not None and row["enabled"] is not None:
        return bool(row["enabled"])
    return bool(CONNECTORS[connector_id]["configured"]())


def guard(connector_id):
    if not is_enabled(connector_id):
        name = CONNECTORS.get(connector_id, {}).get("name", connector_id)
        raise ConnectorDisabled(f"Connecteur « {name} » désactivé (Réglages → Sources et connecteurs).")


def set_enabled(connector_id, enabled):
    if connector_id not in CONNECTORS:
        raise ValueError("Connecteur inconnu.")
    if CONNECTORS[connector_id].get("always_on"):
        raise ValueError(f"« {CONNECTORS[connector_id]['name']} » est une source de base : toujours active.")
    with db.session() as connection:
        connection.execute(
            """INSERT INTO connectors(id, enabled, updated_at) VALUES(?,?,?)
               ON CONFLICT(id) DO UPDATE SET enabled=excluded.enabled, updated_at=excluded.updated_at""",
            (connector_id, int(enabled), timeutil.now_iso()))
        if connector_id == "mangacollec":
            # Les données déjà lues restent prises en compte tant que la source est active.
            db.set_meta(connection, "mangacollec_disabled", "0" if enabled else "1")
    return {"id": connector_id, "enabled": bool(enabled)}


def report(connector_id, ok, error=None):
    """État de santé : dernier succès, dernière erreur (message court, sans secret)."""
    now = timeutil.now_iso()
    with db.session() as connection:
        connection.execute("INSERT OR IGNORE INTO connectors(id, enabled, updated_at) VALUES(?,NULL,?)", (connector_id, now))
        if ok:
            connection.execute("UPDATE connectors SET last_ok=? WHERE id=?", (now, connector_id))
        else:
            connection.execute("UPDATE connectors SET last_error=?, last_error_at=? WHERE id=?",
                               (str(error or "erreur")[:300], now, connector_id))


def listing():
    with db.session() as connection:
        rows = {r["id"]: dict(r) for r in connection.execute("SELECT * FROM connectors")}
        result = []
        for connector_id, spec in CONNECTORS.items():
            row = rows.get(connector_id, {})
            result.append({
                "id": connector_id, "name": spec["name"], "terms": spec["terms"],
                "capabilities": [{"id": c, "label": CAPABILITIES[c]} for c in spec["capabilities"]],
                "enabled": is_enabled(connector_id, connection), "explicit": row.get("enabled") is not None,
                "configured": bool(spec["configured"]()), "always_on": bool(spec.get("always_on")),
                "last_ok": row.get("last_ok"), "last_error": row.get("last_error"), "last_error_at": row.get("last_error_at"),
            })
    return result
