"""Vinted — catalogue public ?search_text=ISBN (autorisé par robots.txt, Content-Signal search=yes).
Les annonces n'exposent pas d'ISBN : correspondance par série + tome + édition (sinon écartée)."""
import commun as c
import correspondance as m
from app import shops  # parse_vinted (lecture seule)

SOURCE = "vinted"


def cherche(item):
    isbn = item["isbn"]
    url = f"https://www.vinted.fr/catalog?search_text={isbn}"
    r = c.page_autorisee(SOURCE, url)
    if r["resultat"] != "ok":
        return {"resultat": r["resultat"], "duree": r["duree"], "status": r["status"], "offres": [], "ecartes": 0}
    annonces = shops.parse_vinted(r["page"])
    offres, ecartes, raisons = [], 0, {}
    for a in annonces:
        ok, raison = m.titre_correspond(a["title"], item)
        if not ok:
            ecartes += 1
            raisons[raison] = raisons.get(raison, 0) + 1
            continue
        offres.append(c.offre(isbn13=isbn, titre=a["title"], tome=item.get("tome"), edition=item.get("serie"),
                              vendeur="Particulier Vinted", prix=a["price"], devise="EUR",
                              frais_livraison=None, prix_total=a["total"],
                              etat="neuf" if "neuf" in (a["condition"] or "").lower() else "occasion",
                              disponibilite="en_stock", url=a["url"], source=SOURCE, confiance="moyenne",
                              preuve=f"titre « {a['title'][:60]} » ; {raison} ; état « {a['condition']} » ; "
                                     f"total affiché (avec protection acheteurs) {a['total']} €"))
    c.journal(SOURCE, url, r["status"], r["duree"], "ok" if offres else "vide",
              f"{len(annonces)} annonces, {len(offres)} retenues, écartées {raisons}")
    return {"resultat": "ok" if offres else "vide", "duree": r["duree"], "status": r["status"], "offres": offres,
            "ecartes": ecartes, "raisons": raisons, "brut": len(annonces)}
