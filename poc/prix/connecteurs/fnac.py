"""FNAC — page de recherche ResultList.aspx?Search=ISBN (autorisée par robots.txt) puis fiche /aNNN
pour vérifier l'ISBN (JSON-LD/microdonnées). DataDome est présent : arrêt au premier défi."""
import html
import re

import commun as c

SOURCE = "fnac"


def _fiche(url, isbn):
    """Vérifie l'ISBN sur la fiche produit (données structurées ou texte EAN)."""
    r = c.page_autorisee(SOURCE, url)
    if r["resultat"] != "ok":
        return None, r
    d = c.structure(r["page"], r["url"])
    ids = set()
    for p in c.produits(d):
        ids |= p["ids"]
    texte_ean = re.search(r"(?:ISBN|EAN)[^0-9]{0,40}(97[89]\d{10})", r["page"])
    if texte_ean:
        ids.add(texte_ean.group(1))
    c.journal(SOURCE, url, r["status"], r["duree"], "ok", f"fiche : identifiants {sorted(ids)[:4]}")
    return ids, r


def cherche(item, verifier=True):
    isbn = item["isbn"]
    url = f"https://www.fnac.com/SearchResult/ResultList.aspx?Search={isbn}"
    r = c.page_autorisee(SOURCE, url)
    if r["resultat"] != "ok":
        return {"resultat": r["resultat"], "duree": r["duree"], "status": r["status"], "offres": [], "ecartes": 0}
    page = r["page"]
    cartes = re.split(r'(?=<article[^>]+class="[^"]*Article-item)', page)[1:] or \
        re.split(r'(?=class="[^"]*Article-item)', page)[1:]
    nb = re.search(r"\((\d+)\)\s*</span>\s*R[ée]sultats|(\d+)\s+r[ée]sultat", page)
    offres, ecartes, fp = [], 0, 0
    for i, carte in enumerate(cartes):
        lien = re.search(r'href="(https://www\.fnac\.com/a\d+/[^"]+)"[^>]*class="[^"]*Article-title', carte)
        if not lien:
            continue
        titre = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", re.search(
            r'class="[^"]*Article-title[^"]*">(.*?)</a>', carte, re.S).group(1)))).strip()
        # premier prix = format principal (papier) ; on coupe avant « Format ebook »
        principal = re.split(r"Format ebook|ePub", carte)[0]
        prix = re.search(r'class="userPrice[^"]*">\s*([0-9]+,[0-9]{2})', principal)
        neuf = re.search(r'(\d+) neufs?\s*(?:&#224;|à|�)\s*<span class="f-faMpMoreOffers__price">([0-9,]+)', principal)
        occ = re.search(r'(\d+) occasions?\s*(?:&#224;|à|�)\s*<span class="f-faMpMoreOffers__price">([0-9,]+)', principal)
        stock = "en_stock" if re.search(r"En stock|Livrable|Ajouter au panier", principal) else "inconnu"
        if i > 0:
            ecartes += 1
            continue
        ids, rf = (_fiche(lien.group(1), isbn) if verifier else (None, None))
        if ids is not None and ids and isbn not in ids:
            fp += 1
            c.journal(SOURCE, lien.group(1), rf["status"], rf["duree"], "vide", f"faux positif : fiche ISBN {sorted(ids)}")
            continue
        conf = "haute" if ids and isbn in ids else "moyenne"
        preuve = ("ISBN confirmé sur la fiche" if conf == "haute" else "recherche exacte par ISBN, fiche non vérifiée")
        base = dict(isbn13=isbn, titre=titre, tome=item.get("tome"), edition=item.get("serie"), devise="EUR",
                    url=lien.group(1), source=SOURCE, confiance=conf)
        texte = re.sub(r"\s+", " ", html.unescape(re.sub(r"<script.*?</script>|<[^>]+>", " ", principal, flags=re.S)))
        partenaire = re.search(r"Vendu et livr\S* par (.+?) (?:TOP VENDEUR|Vendeur|Les crit)", texte)
        etat_mp = re.search(r"(Occasion|Neuf)\s*-\s*[ÉE]tat\s*:\s*([^0-9]+?) Livraison", texte)
        port = re.search(r"Livraison à domicile\s*:\s*([0-9]+,[0-9]{2})", texte)
        if prix and partenaire:
            # pas d'offre Fnac : le prix principal est celui d'un vendeur partenaire (marketplace)
            p_v, f_v = c.nombre(prix.group(1)), (c.nombre(port.group(1)) if port else None)
            offres.append(c.offre(**base, vendeur=f"{partenaire.group(1).strip()} (marketplace Fnac)", prix=p_v,
                                  frais_livraison=f_v, etat="occasion" if (etat_mp and etat_mp.group(1) == "Occasion") else
                                  ("neuf" if etat_mp else "inconnu"), disponibilite=stock,
                                  preuve=f"{preuve} ; « Vendu et livré par {partenaire.group(1).strip()} » "
                                         f"{etat_mp.group(0)[:40] if etat_mp else ''} ; prix {prix.group(1)} €"))
        elif prix:
            offres.append(c.offre(**base, vendeur="Fnac", prix=c.nombre(prix.group(1)), etat="neuf",
                                  disponibilite=stock, preuve=f"{preuve} ; userPrice {prix.group(1)} € vendu par Fnac"))
        if occ and not partenaire:
            offres.append(c.offre(**base, vendeur=f"Marketplace Fnac ({occ.group(1)} vendeur(s), le moins cher)",
                                  prix=c.nombre(occ.group(2)), etat="occasion", disponibilite="en_stock",
                                  preuve=f"{preuve} ; « {occ.group(1)} occasion à {occ.group(2)} € » (hors port)"))
        if rf and rf["resultat"] != "ok":
            break
    c.journal(SOURCE, url, r["status"], r["duree"], "ok" if offres else "vide",
              f"{len(cartes)} cartes ; {len(offres)} offre(s) ; faux positifs {fp}")
    return {"resultat": "ok" if offres else "vide", "duree": r["duree"], "status": r["status"], "offres": offres,
            "ecartes": ecartes, "faux_positifs": fp}
