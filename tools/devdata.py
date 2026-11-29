"""Jeux de données fictifs représentatifs (audits, captures, performance). Jamais la base réelle.

Profils : vide, petit (~50 tomes), moyen (~500), grand (~3 000), complexe (éditions, coffrets,
collectors, doublons, commandes, précommandes, prêts, lectures, budgets).

Usage : python tools/devdata.py --profile moyen --data-dir C:/tmp/manga-moyen
"""
import argparse
import os
import random
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PROFILES = {"vide": 0, "petit": 6, "moyen": 45, "grand": 260, "complexe": 40}
WORDS = ["Lame", "Brume", "Sabre", "Lune", "Ombre", "Écho", "Cendre", "Givre", "Rônin", "Kitsune", "Tempête", "Jardin",
         "Spectre", "Étoile", "Dragon", "Pétale", "Abysse", "Vent", "Forge", "Sanctuaire", "Masque", "Horizon", "Encre", "Sakura"]
LINKS = ["de la", "du", "des", "et la", "sous la", "au-delà du"]
PUBLISHERS = ["Éditions Kumo", "Hoshi Manga", "Studio Tsuki", "Maison Ryū", "Neko Press", "Yoru Éditions", "Kaze Comics"]
AUTHORS = ["Aiko Tanabe", "Ren Mizuno", "Haru Sato", "Mei Kobayashi", "Sora Fujii", "Kenji Arai", "Yui Hoshino",
           "Taro Inoue", "Nao Kimura", "Rin Takeda", "Jun Okada", "Emi Nakamura", "Daichi Mori", "Saki Ueda"]
KINDS = ["Shōnen", "Seinen", "Shōjo", "Josei", "Fantasy", "Action", "Romance", "Horreur", "Tranche de vie", "Science-fiction"]
COLORS = ["#5b4fe0", "#e0567b", "#2f9e8f", "#e08a2f", "#3c6fd8", "#8a4fe0", "#d84c3c", "#3a9d5d", "#c2416e", "#2c7da0"]


def cover(title, number, color):
    """Couverture SVG en data: URI (pas de réseau, la CSP autorise img-src data:)."""
    from urllib.parse import quote
    initials = "".join(w[0] for w in title.split()[:2]).upper()
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 200 300'><defs><linearGradient id='g' x1='0' y1='0' x2='1' y2='1'>"
           f"<stop offset='0' stop-color='{color}'/><stop offset='1' stop-color='#14161b'/></linearGradient></defs>"
           f"<rect width='200' height='300' fill='url(#g)'/><text x='100' y='150' font-family='sans-serif' font-size='64' "
           f"font-weight='800' fill='white' text-anchor='middle'>{initials}</text><text x='100' y='260' font-family='sans-serif' "
           f"font-size='28' fill='white' text-anchor='middle' opacity='.85'>{number}</text></svg>")
    return "data:image/svg+xml;utf8," + quote(svg)


def title_for(rng, used):
    while True:
        t = f"{rng.choice(WORDS)} {rng.choice(LINKS)} {rng.choice(WORDS)}" if rng.random() < .6 else f"{rng.choice(WORDS)} {rng.choice(WORDS)}"
        if t not in used:
            used.add(t)
            return t


def seed(profile, data_dir, seed_value=42):
    os.environ["DATA_DIR"] = str(data_dir)
    os.environ.setdefault("SCHEDULER_ENABLED", "false")
    from app import config, db, library, purchases, reading, timeutil
    config.DATA_DIR = Path(data_dir)
    config.DB_PATH = config.DATA_DIR / "mangacollec-addon.db"
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    db.reset_for_tests()
    with db.session():
        pass
    rng = random.Random(seed_value)
    count = PROFILES[profile]
    today = date.fromisoformat(timeutil.today())
    used, created = set(), []
    for i in range(count):
        title = title_for(rng, used)
        released = rng.choice([3, 5, 8, 10, 12, 15, 20, 24, 30, 42]) if profile != "petit" else rng.choice([4, 6, 8, 10])
        upcoming = rng.choice([0, 0, 0, 1, 2])
        status = "terminee" if upcoming == 0 and rng.random() < .45 else "en_cours"
        owned_upto = max(0, released - rng.choice([0, 0, 0, 1, 2, 3, released // 2]))
        owned = f"1-{owned_upto}" if owned_upto else ""
        authors = ", ".join(rng.sample(AUTHORS, rng.choice([1, 1, 2])))
        r = library.create_series(title, rng.choice(PUBLISHERS), "Manga", released=released, owned=owned, status=status,
                                  total=released + upcoming, authors=authors)
        color = COLORS[i % len(COLORS)]
        with db.session() as connection:
            vols = connection.execute("SELECT id, number FROM volumes WHERE edition_id=? ORDER BY number", (r["edition_id"],)).fetchall()
            for v in vols:
                connection.execute("UPDATE volumes SET image_url=?, nb_pages=?, isbn=? WHERE id=?",
                                   (cover(title, v["number"], color), rng.choice([176, 192, 200, 208]),
                                    f"979{rng.randrange(10**9, 10**10)}", v["id"]))
                if v["number"] > released:  # à paraître : dates réelles dans les 4 prochains mois
                    connection.execute("UPDATE volumes SET release_date=?, date_precision=NULL WHERE id=?",
                                       ((today + timedelta(days=rng.randrange(3, 120))).isoformat(), v["id"]))
            # Achat daté réaliste (12 derniers mois) pour les statistiques temporelles.
            for v in vols[:owned_upto]:
                day = (today - timedelta(days=rng.randrange(0, 400))).isoformat()
                connection.execute("UPDATE local_possessions SET updated_at=? WHERE volume_id=?", (day + "T12:00:00", v["id"]))
                if rng.random() < .35:
                    connection.execute("INSERT OR REPLACE INTO volume_notes(volume_id, paid_price, purchase_date, shop, updated_at) VALUES(?,?,?,?,?)",
                                       (v["id"], rng.choice([6.9, 7.2, 7.5, 7.95, 8.5]), day, rng.choice(["Librairie", "Fnac", "Cultura", "Amazon"]), day))
            # Genres (kinds) attachés à la série.
            kinds = rng.sample(KINDS, 2)
            for k in kinds:
                connection.execute("INSERT OR IGNORE INTO kinds VALUES(?,?)", (f"local-kind-{k}", k))
            connection.execute("UPDATE series SET kinds_ids=? WHERE id=?", (__import__("json").dumps([f"local-kind-{k}" for k in kinds]), r["series_id"]))
        # Lecture : une partie des tomes possédés, datée sur l'année.
        if owned_upto and rng.random() < .7:
            upto = rng.randrange(1, owned_upto + 1)
            reading.set_read_until(vols[upto - 1]["id"])
            with db.session() as connection:
                for v in vols[:upto]:
                    connection.execute("UPDATE reads SET read_at=? WHERE volume_id=?",
                                       ((today - timedelta(days=rng.randrange(0, 330))).isoformat(), v["id"]))
        created.append((r, vols, title, released, owned_upto))
    if profile == "complexe" and created:
        r, vols, title, released, owned_upto = created[0]
        ed = library.add_edition(r["series_id"], "Collector", "Éditions Kumo", released=4, owned="1-2")
        purchases.create_box(r["edition_id"], f"Coffret {title} 1-3", "1-3", price=21.9, owned=True)
        purchases.add_copy(vols[0]["id"], condition="bon", status="a_vendre", paid_price=3.5)  # doublon
        for r2, vols2, title2, released2, owned2 in created[1:8]:
            missing = [v for v in vols2 if v["number"] > owned2]
            for v in missing[:2]:
                with db.session() as connection:
                    connection.execute("INSERT OR IGNORE INTO todos(kind, ref_id, label, status, priority, price, created_at, updated_at) VALUES('volume',?,?, 'a_acheter', 2, 7.2, ?, ?)",
                                       (v["id"], f"{title2} t.{v['number']}", timeutil.now_iso(), timeutil.now_iso()))
                    todo_id = connection.execute("SELECT id FROM todos WHERE ref_id=?", (v["id"],)).fetchone()[0]
                if v["number"] > released2:
                    purchases.order(todo_id, shipping=0, shop="Librairie")  # précommande
                elif rng.random() < .5:
                    purchases.order(todo_id, shipping=2.5, shop="En ligne")
        with db.session() as connection:
            connection.execute("INSERT INTO loans(volume_id, borrower, lent_at) VALUES(?,?,?)", (created[2][1][0]["id"], "Léa", timeutil.today()))
        purchases.add_budget("annuel", 900)
        with db.session() as connection:
            db.set_setting(connection, "monthly_budget", 80)
    db.reset_for_tests()
    total = sum(len(c[1]) for c in created)
    return {"profile": profile, "series": len(created), "volumes": total, "data_dir": str(data_dir)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", choices=PROFILES, default="moyen")
    parser.add_argument("--data-dir", required=True)
    args = parser.parse_args()
    print(seed(args.profile, args.data_dir))
