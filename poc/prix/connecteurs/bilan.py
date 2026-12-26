"""Agrège stats_run1.json (toutes sources), stats.json (relance FNAC après correction du parseur)
et offers.jsonl (vérité finale après revue) en stats_final.json."""
import json
from collections import defaultdict

from commun import ICI, isbns

run1 = json.loads((ICI / "stats_run1.json").read_text(encoding="utf-8"))
fnac = json.loads((ICI / "stats.json").read_text(encoding="utf-8"))
final = {**run1, **fnac}
offres = [json.loads(l) for l in (ICI / "offers.jsonl").open(encoding="utf-8") if l.strip()]
par = defaultdict(list)
for o in offres:
    par[o["source"]].append(o)
for s, st in final.items():
    st.pop("par_isbn", None)
    os_ = par.get(s, [])
    fiables = [o for o in os_ if o["confiance"] != "faible" and o["prix"] is not None]
    st["offres"] = len(os_)
    st["offres_fiables"] = len(fiables)
    st["isbn_avec_prix"] = len({o["isbn13"] for o in fiables})
    st["offres_isbn_verifie"] = sum(o["confiance"] == "haute" for o in fiables)
    st["faible"] = sum(o["confiance"] == "faible" for o in os_)
    st["neuf"] = sum(o["etat"] == "neuf" for o in fiables)
    st["occasion"] = sum(o["etat"] == "occasion" for o in fiables)
    st["avec_port"] = sum(o["frais_livraison"] is not None or o["prix_total"] is not None for o in fiables)
# écart prix marchand neuf vs prix éditeur BnF
bnf = {o["isbn13"]: o["prix"] for o in par["bnf"]}
ecarts = []
for s in ("amazon", "fnac"):
    for o in par[s]:
        if o["etat"] == "neuf" and o["isbn13"] in bnf and o["confiance"] == "haute":
            ecarts.append((s, o["isbn13"], bnf[o["isbn13"]], o["prix"]))
final["_ecarts_neuf_vs_bnf"] = ecarts
(ICI / "stats_final.json").write_text(json.dumps(final, ensure_ascii=False, indent=1), encoding="utf-8")
for s, st in final.items():
    if not s.startswith("_"):
        print(s, {k: st[k] for k in ("recherches", "reussies", "isbn_avec_prix", "offres_fiables", "offres_isbn_verifie",
                                     "faible", "neuf", "occasion", "avec_port", "ecartes", "faux_positifs", "duree_moy_ms", "http", "resultats")})
print(len([e for e in ecarts if e[2] == e[3]]), "/", len(ecarts), "prix neufs = prix éditeur BnF ;", [e for e in ecarts if e[2] != e[3]])
