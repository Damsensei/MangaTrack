"""Lanceur du POC « sources directes » : 20 ISBN × sources accessibles, à la demande.

Usage : python lanceur.py [source ...]   (défaut : toutes)
Sorties : offers.jsonl, requests.jsonl (ajout), stats.json (agrégats par source).
"""
import json
import statistics
import sys
import time

import commun as c
import amazon, fnac, abebooks, vinted, editeur  # noqa: E401

CONNECTEURS = {
    "bnf": editeur.bnf_cherche,
    "openlibrary": editeur.openlibrary_cherche,
    "googlebooks": editeur.googlebooks_cherche,
    "amazon": amazon.cherche,
    "fnac": fnac.cherche,
    "abebooks": abebooks.cherche,
    "vinted": vinted.cherche,
}


def main(choix):
    items = c.isbns()
    stats = {s: {"recherches": 0, "reussies": 0, "isbn_trouves": 0, "offres": 0, "offres_fiables": 0, "prix": 0,
                 "ecartes": 0, "faux_positifs": 0, "durees": [], "http": {}, "resultats": {}, "par_isbn": {}}
             for s in choix}
    for item in items:
        for s in choix:
            if s in c.BLOQUES:
                continue
            t0 = time.monotonic()
            try:
                r = CONNECTEURS[s](item)
            except Exception as e:  # erreur de parseur : notée, on continue
                c.journal(s, item["isbn"], None, 0, "erreur", f"exception {type(e).__name__}: {e}")
                r = {"resultat": "erreur", "duree": 0, "status": None, "offres": [], "ecartes": 0}
            st = stats[s]
            st["recherches"] += 1
            st["resultats"][r["resultat"]] = st["resultats"].get(r["resultat"], 0) + 1
            if r.get("status"):
                st["http"][str(r["status"])] = st["http"].get(str(r["status"]), 0) + 1
            if r["duree"]:
                st["durees"].append(r["duree"])
            st["ecartes"] += r.get("ecartes", 0)
            st["faux_positifs"] += r.get("faux_positifs", 0)
            fiables = [o for o in r["offres"] if o["confiance"] != "faible" and o["prix"] is not None]
            st["offres"] += len(r["offres"])
            st["offres_fiables"] += len(fiables)
            if r["resultat"] in ("ok", "vide"):
                st["reussies"] += 1
            if fiables:
                st["prix"] += 1
            if any(o["confiance"] == "haute" for o in r["offres"]) or r.get("notice"):
                st["isbn_trouves"] += 1
            st["par_isbn"][item["isbn"]] = {"resultat": r["resultat"], "prix": sorted({o["prix"] for o in fiables}),
                                            "brut": r.get("brut"), "raisons": r.get("raisons")}
            print(f"{item['isbn']} {s:12} {r['resultat']:12} {r.get('status')} {r['duree']:>5}ms "
                  f"offres={len(fiables)} {sorted({(o['etat'], o['prix']) for o in fiables})[:4]}", flush=True)
    for s, st in stats.items():
        d = st.pop("durees")
        st["duree_moy_ms"] = int(statistics.mean(d)) if d else None
        st["bloquee"] = s in c.BLOQUES
    (c.ICI / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:] or list(CONNECTEURS))
