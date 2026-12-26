"""AbeBooks.fr — page produit par ISBN /products/isbn/ISBN (autorisée ; /servlet/ et /search/ interdits).
JSON-LD Book (isbn) + AggregateOffer ; offres individuelles lues dans la liste HTML de la page."""
import html
import re

import commun as c

SOURCE = "abebooks"


def cherche(item):
    isbn = item["isbn"]
    url = f"https://www.abebooks.fr/products/isbn/{isbn}"
    r = c.page_autorisee(SOURCE, url)
    if r["resultat"] != "ok":
        return {"resultat": r["resultat"], "duree": r["duree"], "status": r["status"], "offres": [], "ecartes": 0}
    d = c.structure(r["page"], r["url"])
    ids, agg, nom = set(), None, None
    for p in c.produits(d):
        ids |= p["ids"]
        nom = nom or p["nom"]
        for o in p["offres"]:
            if "AggregateOffer" in str(o.get("@type")):
                agg = o
    if isbn not in ids:
        c.journal(SOURCE, r["url"], r["status"], r["duree"], "vide", f"pas de fiche pour cet ISBN (ids {sorted(ids)[:3]})")
        return {"resultat": "vide", "duree": r["duree"], "status": r["status"], "offres": [], "ecartes": 0}
    offres, vus = [], set()
    for bloc in re.split(r'(?=<div id="book-\d+")', r["page"])[1:]:
        bloc = bloc.split('<div id="recently-viewed"')[0]
        prix = re.search(r'data-csa-c-cost="([0-9.,]+)"', bloc)
        port = re.search(r'data-csa-c-shipping-cost="([0-9.,]+)"', bloc)
        cond = re.search(r'data-csa-c-item-condition="([^"]+)"', bloc)
        dev = re.search(r'data-csa-c-purchase-currency="([A-Z]{3})"', bloc)
        vend = re.search(r'data-csa-c-navigate="sellerstorefront"[^>]*>([^<]+)</a>', bloc)
        lieu = re.search(r'</a></b><span class="no-wrap">,\s*([^<]+)</span>', bloc)
        item_id = re.search(r'data-csa-c-item-id="(\d+)"', bloc)
        isbn_lien = re.search(r"isbn13=(97[89]\d{10})", bloc)
        titre = re.search(r'<h2>\s*<a[^>]*>\s*<span>([^<]+)</span>', bloc)
        if not prix or (item_id and item_id.group(1) in vus):
            continue
        if item_id:
            vus.add(item_id.group(1))
        if isbn_lien and isbn_lien.group(1) != isbn:
            continue
        p, f = c.nombre(prix.group(1).replace(",", ".")), c.nombre(port.group(1)) if port else None
        etat = "neuf" if cond and "neuf" in cond.group(1) else ("occasion" if cond else "inconnu")
        offres.append(c.offre(
            isbn13=isbn, titre=html.unescape(titre.group(1)) if titre else nom, tome=item.get("tome"),
            edition=item.get("serie"), vendeur=html.unescape(vend.group(1)) + (f" ({lieu.group(1).strip()})" if lieu else "") if vend else None,
            prix=p, devise=dev.group(1) if dev else "EUR", frais_livraison=f,
            prix_total=round(p + f, 2) if p is not None and f is not None else None, etat=etat,
            disponibilite="en_stock", url=f"https://www.abebooks.fr/servlet/BookDetailsPL?bi={item_id.group(1)}" if item_id else r["url"],
            source=SOURCE, confiance="haute" if isbn_lien else "moyenne",
            preuve=f"JSON-LD Book isbn={isbn} ; listing isbn13={isbn_lien.group(1) if isbn_lien else '?'} cost={prix.group(1)} "
                   f"port={port.group(1) if port else '?'} état={cond.group(1) if cond else '?'}"))
    if not offres and agg and agg.get("lowPrice"):
        offres.append(c.offre(isbn13=isbn, titre=nom, tome=item.get("tome"), edition=item.get("serie"),
                              vendeur="AbeBooks (prix plancher agrégé)", prix=c.nombre(agg["lowPrice"]),
                              devise=agg.get("priceCurrency"), etat=c.etat(agg.get("itemCondition")),
                              disponibilite="en_stock", url=r["url"], source=SOURCE, confiance="haute",
                              preuve=f"JSON-LD AggregateOffer lowPrice={agg['lowPrice']} offerCount={agg.get('offerCount')}"))
    c.journal(SOURCE, r["url"], r["status"], r["duree"], "ok" if offres else "vide",
              f"fiche ISBN trouvée ; {len(offres)} offre(s) ; agrégat {agg.get('lowPrice') if agg else None}/{agg.get('offerCount') if agg else 0}")
    return {"resultat": "ok" if offres else "vide", "duree": r["duree"], "status": r["status"], "offres": offres, "ecartes": 0}
