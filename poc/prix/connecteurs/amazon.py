"""Amazon.fr — page de résultats /s?k=ISBN (autorisée par robots.txt pour User-agent *).
Correspondance forte : data-asin d'un livre papier = ISBN-10. Conditions d'utilisation Amazon :
interdisent « robots, data mining » → voir rapport (verdict non exploitable en production)."""
import html
import re

import commun as c
import correspondance as m

SOURCE = "amazon"


def cherche(item):
    isbn = item["isbn"]
    url = f"https://www.amazon.fr/s?k={isbn}"
    r = c.page_autorisee(SOURCE, url)
    if r["resultat"] != "ok":
        return {"resultat": r["resultat"], "duree": r["duree"], "status": r["status"], "offres": [], "ecartes": 0}
    cartes = re.split(r'(?=<div[^>]+data-component-type="s-search-result")', r["page"])[1:]
    cible = m.isbn10(isbn)
    offres, ecartes = [], 0
    for carte in cartes:
        asin = (re.search(r'data-asin="([^"]*)"', carte) or [None, ""])[1]
        if asin != cible:
            ecartes += 1
            continue
        titre = re.search(r"<h2[^>]*>.*?<span[^>]*>(.*?)</span>", carte, re.S)
        prix = re.search(r'<span class="a-offscreen">([^<]+)</span>', carte)
        texte = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", carte))
        livraison = re.search(r"Livraison à ([0-9,]+\s*€)[^.]*?(dès [0-9]+ ?€[^A-Z]*?)?(?= Ou |$| Ajouter)", texte)
        prix_v = c.nombre(html.unescape(prix.group(1))) if prix else None
        dispo = "en_stock" if re.search(r"Ajouter au panier|Livraison", texte) else (
            "epuise" if "Actuellement indisponible" in texte else "inconnu")
        offres.append(c.offre(isbn13=isbn, titre=html.unescape(titre.group(1).strip()) if titre else None,
                              tome=item.get("tome"), edition=item.get("serie"), vendeur="Amazon.fr (vendeur non affiché)",
                              prix=prix_v, devise="EUR" if prix_v else None, etat="neuf" if prix_v else "inconnu",
                              disponibilite=dispo, url=f"https://www.amazon.fr/dp/{asin}", source=SOURCE,
                              confiance="haute" if prix_v else "faible",
                              preuve=f"data-asin={asin} (ISBN-10) ; prix « {prix.group(1).strip() if prix else '-'} » ; "
                                     f"{livraison.group(0)[:80] if livraison else 'livraison non affichée'}"))
    c.journal(SOURCE, url, r["status"], r["duree"], "ok" if offres else "vide",
              f"{len(cartes)} cartes, {len(offres)} correspondance(s) ISBN")
    return {"resultat": "ok" if offres else "vide", "duree": r["duree"], "status": r["status"], "offres": offres,
            "ecartes": ecartes}
