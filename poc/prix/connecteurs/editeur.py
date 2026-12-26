"""Prix éditeur / métadonnées : BnF SRU (app/bnf.py), Open Library, Google Books (sans clé)."""
import json

import commun as c
from app import bnf  # query_url / parse_records (lecture seule)


def bnf_cherche(item):
    isbn = item["isbn"]
    url = bnf.query_url(isbn)
    r = c.page_autorisee("bnf", url, accept="application/xml")
    if r["resultat"] != "ok":
        return {"resultat": r["resultat"], "duree": r["duree"], "status": r["status"], "offres": [], "ecartes": 0}
    statut, carte = bnf.parse_records(r["page"], isbn)
    offres = []
    if statut == "ok":
        offres.append(c.offre(isbn13=isbn, titre=carte["title"], tome=item.get("tome"), edition=item.get("serie"),
                              vendeur=item.get("editeur") + " (prix éditeur, dépôt légal)", prix=carte["price"],
                              devise="EUR", etat="neuf", url=carte["url"], source="bnf", methode="editeur",
                              type_prix="prix_editeur", confiance="haute",
                              preuve=f"UNIMARC 010 $a={isbn} $d={carte['price']} EUR"))
    c.journal("bnf", url, r["status"], r["duree"], "ok" if offres else "vide", f"statut {statut}")
    return {"resultat": "ok" if offres else "vide", "duree": r["duree"], "status": r["status"], "offres": offres, "ecartes": 0}


def openlibrary_cherche(item):
    isbn = item["isbn"]
    url = f"https://openlibrary.org/isbn/{isbn}.json"
    r = c.page_autorisee("openlibrary", url, accept="application/json")
    if r["resultat"] != "ok":
        return {"resultat": r["resultat"], "duree": r["duree"], "status": r["status"], "offres": [], "ecartes": 0,
                "notice": False}
    try:
        d = json.loads(r["page"])
    except ValueError:
        d = {}
    champs_prix = [k for k in d if "price" in k.lower()]
    c.journal("openlibrary", url, r["status"], r["duree"], "vide",
              f"notice « {str(d.get('title'))[:50]} » ; champs prix : {champs_prix or 'aucun'}")
    return {"resultat": "vide", "duree": r["duree"], "status": r["status"], "offres": [], "ecartes": 0,
            "notice": bool(d.get("title"))}


def googlebooks_cherche(item):
    isbn = item["isbn"]
    url = f"https://www.googleapis.com/books/v1/volumes?q=isbn:{isbn}&country=FR"
    r = c.page_autorisee("googlebooks", url, accept="application/json")
    if r["resultat"] != "ok":
        return {"resultat": r["resultat"], "duree": r["duree"], "status": r["status"], "offres": [], "ecartes": 0}
    d = json.loads(r["page"] or "{}")
    offres = []
    for v in d.get("items") or []:
        ids = {x.get("identifier") for x in v.get("volumeInfo", {}).get("industryIdentifiers", [])}
        si = v.get("saleInfo", {})
        lp = si.get("retailPrice") or si.get("listPrice")
        if isbn in ids and lp:
            offres.append(c.offre(isbn13=isbn, titre=v["volumeInfo"].get("title"), vendeur="Google Play Livres",
                                  prix=lp.get("amount"), devise=lp.get("currencyCode"), etat="neuf",
                                  url=v.get("volumeInfo", {}).get("infoLink"), source="googlebooks", methode="flux",
                                  confiance="moyenne", preuve="saleInfo (souvent l'ebook, pas le papier)"))
    c.journal("googlebooks", url, r["status"], r["duree"], "ok" if offres else "vide", f"{d.get('totalItems')} volume(s)")
    return {"resultat": "ok" if offres else "vide", "duree": r["duree"], "status": r["status"], "offres": offres, "ecartes": 0}
