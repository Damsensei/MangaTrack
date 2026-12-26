"""Sonde : robots.txt + UNE page de recherche par ISBN par source (2 requêtes max si blocage).

Usage : python sonde.py [isbn] [source...]  — enregistre un aperçu brut dans le scratchpad (hors dépôt).
"""
import json
import sys
from pathlib import Path

import commun as c

SCRATCH = Path(r"C:\Users\Dams\AppData\Local\Temp\claude\s\447787872280\scratchpad\sonde")

SOURCES = {
    "amazon": "https://www.amazon.fr/s?k={isbn}",
    "fnac": "https://www.fnac.com/SearchResult/ResultList.aspx?Search={isbn}",
    "cultura": "https://www.cultura.com/search/results?search_query={isbn}",
    "bdfugue": "https://www.bdfugue.com/catalogsearch/result/?q={isbn}",
    "decitre": "https://www.decitre.fr/rechercher/result?q={isbn}",
    "momox_shop": "https://www.momox-shop.fr/angebote?searchparam={isbn}",
    "rakuten": "https://fr.shopping.rakuten.com/search/{isbn}",
    "recyclivre": "https://www.recyclivre.com/search?q={isbn}",
    "vinted": "https://www.vinted.fr/catalog?search_text={isbn}",
    "leboncoin": "https://www.leboncoin.fr/recherche?text={isbn}",
    "bazardumanga": "https://www.bazardumanga.com/recherche?controller=search&s={isbn}",
    "abebooks": "https://www.abebooks.fr/servlet/SearchResults?isbn={isbn}",
    "leslibraires": "https://www.leslibraires.fr/recherche/?q={isbn}",
    "placedeslibraires": "https://www.placedeslibraires.fr/listeliv.php?base=allbooks&mots_recherche={isbn}",
    "gallimard": "https://www.librairie-gallimard.com/listeliv.php?base=allbooks&mots_recherche={isbn}",
    "mollat": "https://www.mollat.com/Recherche?query={isbn}",
    "librest": "https://www.librest.com/listeliv.php?base=allbooks&mots_recherche={isbn}",
    "chasse_aux_livres": "https://www.chasse-aux-livres.fr/prix/{isbn}",
    "leclerc": "https://www.e.leclerc/recherche?q={isbn}",
    "gibert": "https://www.gibert.com/catalogsearch/result/?q={isbn}",
    "furet": "https://www.furet.com/recherche?q={isbn}",
    "lalibrairie": "https://www.lalibrairie.com/livres/recherche.html?rapid-search={isbn}",
    "librairie_decitre_fallback": "https://www.decitre.fr/livres/{isbn}.html",
    "mangastore": "https://www.mangastore.fr/recherche?controller=search&s={isbn}",
    "openlibrary": "https://openlibrary.org/isbn/{isbn}.json",
    "googlebooks": "https://www.googleapis.com/books/v1/volumes?q=isbn:{isbn}&country=FR",
}

if __name__ == "__main__":
    isbn = sys.argv[1] if len(sys.argv) > 1 else "9782344071137"
    choix = sys.argv[2:] or list(SOURCES)
    SCRATCH.mkdir(parents=True, exist_ok=True)
    for src in choix:
        url = SOURCES[src].format(isbn=isbn)
        r = c.page_autorisee(src, url)
        d = {}
        if r["resultat"] == "ok":
            d = c.structure(r["page"], r["url"])
            c.journal(src, url, r["status"], r["duree"], "ok" if isbn in r["page"] else "vide",
                      f"sonde ; isbn dans page={isbn in r['page']} ; {len(r['page'])} o")
        (SCRATCH / f"{src}.html").write_text(r["page"] or "", encoding="utf-8")
        prods = c.produits(d) if d else []
        print(f"{src:28} {r['resultat']:13} {r['status']} {r['duree']}ms len={len(r['page'])} "
              f"isbn_in={isbn in (r['page'] or '')} prods={len(prods)} {r['note'][:80]} -> {r['url'][:90]}")
        for p in prods[:3]:
            print("     ", p["syntaxe"], str(p["nom"])[:60], p["ids"], [(o.get("price"), o.get("priceCurrency")) for o in p["offres"][:3]])
