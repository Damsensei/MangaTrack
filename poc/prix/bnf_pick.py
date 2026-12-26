"""Sélection d'ISBN réels via l'API SRU de la BnF (notices de dépôt légal)."""
import json, re, sys, time, urllib.parse, urllib.request
sys.path.insert(0, r"C:\Users\Dams\Github\MangaTrack")
from app import bnf
UA = "MangaTrack-POC/0.1 (recherche personnelle, ISBN)"
QUERIES = [
    ('bib.title all "One Piece" and bib.publisher all "Glenat"', "ancien/long"),
    ('bib.title all "Boruto" and bib.publisher all "Kana"', "récent"),
    ('bib.title all "Akira" and bib.publisher all "Glenat"', "ancien/réédition"),
    ('bib.title all "Gunnm" and bib.publisher all "Glenat"', "ancien"),
    ('bib.title all "Chainsaw man" and bib.publisher all "Kaze"', "récent"),
    ('bib.title all "Frieren" and bib.publisher all "Ki-oon"', "récent 979?"),
    ('bib.title all "Berserk" and bib.publisher all "Glenat"', "deluxe/collector"),
    ('bib.title all "Dragon ball" and bib.title all "perfect"', "perfect edition"),
    ('bib.title all "Monster" and bib.publisher all "Kana"', "épuisé/réédition"),
    ('bib.title all "Blame" and bib.publisher all "Glenat"', "rare/deluxe"),
    ('bib.title all "Spy family" and bib.publisher all "Kurokawa"', "récent"),
    ('bib.title all "Jujutsu kaisen" and bib.publisher all "Ki-oon"', "récent"),
    ('bib.title all "Ranma" and bib.publisher all "Glenat"', "ancien"),
    ('bib.title all "collector" and bib.title all "manga"', "collector"),
]
def sru(q):
    url = bnf.SRU + "?" + urllib.parse.urlencode({"version": "1.2", "operation": "searchRetrieve", "query": q,
          "recordSchema": "unimarcxchange", "maximumRecords": "20"})
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
        return r.read().decode("utf-8", "replace")
out = []
for q, kind in QUERIES:
    xml = sru(q); time.sleep(2)
    for rec in xml.split("<srw:record>")[1:]:
        fields = {}
        for tag, body in bnf._FIELD.findall(rec):
            fields.setdefault(tag, []).append(dict(bnf._SUB.findall(body)))
        for f in fields.get("010", []):
            isbn = re.sub(r"[^0-9X]", "", f.get("a", ""))
            if len(isbn) == 13:
                t = (fields.get("200") or [{}])[0]
                out.append({"isbn": isbn, "title": t.get("a"), "part": t.get("h"), "price": bnf.parse_price(f.get("d")),
                            "price_raw": f.get("d"), "kind": kind})
                break
json.dump(out, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(len(out), "notices ;", sum(1 for x in out if x["isbn"].startswith("979")), "en 979")
