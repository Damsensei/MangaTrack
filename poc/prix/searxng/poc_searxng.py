"""POC MangaTrack — prix trouvés dans les résultats indexés d'un SearXNG local.

Deux sous-commandes :
  collect  : interroge l'API JSON SearXNG (127.0.0.1:8890 par défaut), 3 requêtes max par ISBN,
             >= 4 s entre deux requêtes, résultats bruts dans raw/, journal dans requests.jsonl.
  extract  : relit raw/ (aucun réseau), produit offers.jsonl et stats.json.

Le script n'ouvre jamais les pages marchandes : il ne lit que ce que les moteurs ont indexé
(titre, extrait). Les prix sont donc de type « prix_indexe_possiblement_obsolete ».
Aucun prix n'est inventé : sans montant en € dans le titre/extrait, pas d'offre.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

try:  # price-parser (Zyte, BSD-3) : normalisation du montant ; facultatif.
    from price_parser import Price
except ImportError:  # pragma: no cover
    Price = None

HERE = Path(__file__).resolve().parent
ISBNS = HERE.parent / "isbns.json"
RAW = HERE / "raw"
DELAI_S = 4.0

# domaine (suffixe) -> identifiant de source
SOURCES = {
    "amazon.fr": "amazon", "fnac.com": "fnac", "cultura.com": "cultura", "bdfugue.com": "bdfugue",
    "decitre.fr": "decitre", "momox-shop.fr": "momox", "rakuten.com": "rakuten",
    "recyclivre.com": "recyclivre", "vinted.fr": "vinted", "leboncoin.fr": "leboncoin",
    "bazardumanga.com": "bazardumanga", "abebooks.fr": "abebooks", "abebooks.com": "abebooks",
    "leslibraires.fr": "leslibraires", "placedeslibraires.fr": "placedeslibraires",
}
SITES_REQ2 = ["amazon.fr", "fnac.com", "cultura.com", "bdfugue.com", "decitre.fr", "momox-shop.fr",
              "rakuten.com", "recyclivre.com", "vinted.fr", "leboncoin.fr", "bazardumanga.com",
              "abebooks.fr", "leslibraires.fr", "placedeslibraires.fr"]
# sources qui vendent du neuf (prix unique du livre, loi Lang : remise max 5 %)
NEUF = {"fnac", "cultura", "bdfugue", "decitre", "leslibraires", "placedeslibraires"}

# \b devant EUR : sans lui « Longueur 25.6 », « Vendeur 5 étoiles » devenaient des prix (vu au 1er passage).
PRIX_RE = re.compile(
    r"(?:(?P<c1>\d{1,4})\s?€\s?,(?P<c2>\d{2})\b)"  # « 4 € ,82 » (rendu E.Leclerc)
    r"|(?:(?:€|\bEUR)\s?(?P<a>\d{1,4}(?:[.,]\d{1,2})?)(?![\d.,]*\s?(?:cm|mm|g|kg|%)\b))"
    r"|(?:(?<![\w.,])(?P<b>\d{1,4}(?:[.,]\d{1,2})?)\s?(?:€|EUR\b|euros?\b))",
    re.IGNORECASE,
)
# montants qui ne sont pas le prix du livre : seuils de livraison, HT, formats numériques
AVANT_EXCLU = re.compile(r"(?:\bd[eè]s|frais de port(?: [aà])?|livraison gratuite|epub|ebook|kindle|num[eé]rique"
                         r"|collection compl[eè]te)\s*:?\s*$", re.IGNORECASE)
APRES_EXCLU = re.compile(r"^\s?(?:d['’]achat|HT\b)", re.IGNORECASE)
PRIX_EDITEUR_CTX = re.compile(r"prix [eé]diteur|au prix de|\bPrix\s*:?\s*$", re.IGNORECASE)
EDITEURS = {"glenat.com", "kana.fr", "ki-oon.com", "kazemanga.fr", "kurokawa.fr", "vegamanga.fr",
            "nautiljon.com", "mangabase.fr", "manga-news.com"}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def isbn10(isbn13: str) -> str | None:
    if not isbn13.startswith("978"):
        return None
    core = isbn13[3:12]
    s = sum((10 - i) * int(c) for i, c in enumerate(core))
    chk = (11 - s % 11) % 11
    return core + ("X" if chk == 10 else str(chk))


def norm(txt: str) -> str:
    txt = unicodedata.normalize("NFKD", txt or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9& ]", " ", txt)).strip()


def requetes(item: dict) -> list[str]:
    isbn = item["isbn"]
    sites = " OR ".join(f"site:{d}" for d in SITES_REQ2)
    serie = item["serie"].split(" (")[0]
    tome = f" tome {item['tome']}" if item.get("tome") not in (None, "") else ""
    return [f'"{isbn}"', f'"{isbn}" {sites}', f"{serie}{tome} {item['editeur']} prix"]


# ---------------------------------------------------------------- collect
def collect(base: str, limit: int | None) -> None:
    RAW.mkdir(exist_ok=True)
    items = json.loads(ISBNS.read_text(encoding="utf-8"))[:limit]
    journal = (HERE / "requests.jsonl").open("a", encoding="utf-8")
    first = True
    for item in items:
        for n, q in enumerate(requetes(item), 1):
            if not first:
                time.sleep(DELAI_S)
            first = False
            url = f"{base}/search?" + urllib.parse.urlencode(
                {"q": q, "format": "json", "language": "fr-FR", "safesearch": 0})
            t0 = time.perf_counter()
            status, data, note = None, None, ""
            try:
                with urllib.request.urlopen(url, timeout=30) as r:
                    status = r.status
                    data = json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                status, note = e.code, str(e)
            except Exception as e:  # noqa: BLE001 — journalisé tel quel
                note = repr(e)
            ms = int((time.perf_counter() - t0) * 1000)
            if data is not None:
                data["_poc"] = {"isbn": item["isbn"], "requete": n, "q": q, "duree_ms": ms, "date": now()}
                (RAW / f"{item['isbn']}_q{n}.json").write_text(
                    json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
                res = "ok" if data.get("results") else "vide"
                note = f"q{n} {len(data.get('results', []))} résultats"
            else:
                res = "erreur"
            journal.write(json.dumps({"source": "searxng:local", "url": url, "status_http": status,
                                      "duree_ms": ms, "resultat": res, "note": note,
                                      "isbn": item["isbn"], "date": now()}, ensure_ascii=False) + "\n")
            # un enregistrement par moteur en échec (CAPTCHA, 403, 429, timeout…)
            for eng, err in (data or {}).get("unresponsive_engines", []):
                e = err.lower()
                kind = ("captcha" if "captcha" in e else
                        "bloque" if any(k in e for k in ("denied", "too many", "suspended", "403", "429")) else
                        "erreur")
                journal.write(json.dumps({"source": f"searxng:{eng}", "url": None, "status_http": None,
                                          "duree_ms": None, "resultat": kind, "note": err,
                                          "isbn": item["isbn"], "date": now()}, ensure_ascii=False) + "\n")
            journal.flush()
            print(f"{item['isbn']} q{n} {res} {ms} ms", flush=True)
    journal.close()


# ---------------------------------------------------------------- extract
def source_of(url: str) -> str | None:
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    for dom, src in SOURCES.items():
        if host == dom or host.endswith("." + dom):
            return src
    return None


def montant(txt: str) -> float | None:
    if Price is not None:
        p = Price.fromstring(txt, decimal_separator="," if "," in txt else ".")
        return float(p.amount) if p.amount is not None else None
    return float(txt.replace("€", "").replace("EUR", "").strip().replace(",", "."))


EDITION_MOTS = ("collector", "coffret", "deluxe", "perfect", "integrale", "edition speciale",
               "edition originale", "grand format")


def tome_ok(item: dict, texte: str, complet: str = "") -> tuple[bool, str]:
    """Série + tome + édition sans ambiguïté (titre/URL normalisés ; extrait pour les contrôles)."""
    t = norm(texte)
    autres = {i for i in re.findall(r"97[89]\d{10}", re.sub(r"[-\s]", "", complet)) if i != item["isbn"]}
    if autres:
        return False, f"autre ISBN dans le résultat {sorted(autres)[0]}"
    ref = norm(f"{item['serie']} {item.get('categorie', '')}")
    tc = norm(f"{texte} {complet}")
    for mot in EDITION_MOTS:
        if (mot in tc) != (mot in ref):
            return False, f"édition ambiguë ({mot})"
    serie = norm(item["serie"].split(" (")[0].split(" - ")[0])
    if not serie or serie not in t:
        return False, "série absente"
    tome = item.get("tome")
    if tome in (None, ""):
        return False, "tome non numéroté : série seule insuffisante"
    nums = set(re.findall(r"(?:tome|tomes|t|vol|volume|n)\s?0*(\d{1,3})\b", t))
    if str(tome).split(" ")[0] in nums and len(nums) == 1:
        return True, f"série + tome {tome}"
    return False, f"tomes trouvés {sorted(nums) or 'aucun'}"


def etat_dispo(ctx: str) -> tuple[str, str]:
    c = norm(ctx)
    etat = "occasion" if "occasion" in c else ("neuf" if re.search(r"\bneuf\b", c) else "inconnu")
    dispo = ("epuise" if re.search(r"epuise|indisponible|rupture", c) else
             "en_stock" if re.search(r"en stock|disponible|expedie", c) else "inconnu")
    return etat, dispo


def extract() -> None:
    items = {i["isbn"]: i for i in json.loads(ISBNS.read_text(encoding="utf-8"))}
    offers, stats = [], {}
    seen = set()

    def st(src):
        return stats.setdefault(src, {"resultats": 0, "isbn_trouves": set(), "resultats_isbn_ok": 0,
                                      "resultats_tome_ok": 0, "offres_prix": 0, "offres_prix_fiables": 0,
                                      "suspects": []})

    for f in sorted(RAW.glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        meta = data["_poc"]
        item = items[meta["isbn"]]
        isbn = item["isbn"]
        i10 = isbn10(isbn)
        for r in data.get("results", []):
            url = r.get("url") or ""
            src = source_of(url)
            if src is None:
                host = (urllib.parse.urlsplit(url).hostname or "?").removeprefix("www.")
                src = f"autre:{host}"
            titre, extrait = r.get("title") or "", r.get("content") or ""
            texte = f"{titre} {extrait}"
            brut = re.sub(r"[-\s]", "", f"{url} {texte}").upper()
            isbn_ok = isbn in brut or (i10 is not None and i10.upper() in brut)
            t_ok, t_note = tome_ok(item, f"{titre} {url}", texte)
            s = st(src)
            key_res = (isbn, url)
            if key_res not in seen:
                seen.add(key_res)
                s["resultats"] += 1
                s["resultats_isbn_ok"] += isbn_ok
                s["resultats_tome_ok"] += (not isbn_ok) and t_ok
                if isbn_ok or t_ok:
                    s["isbn_trouves"].add(isbn)
            prix_vus = set()
            for m in PRIX_RE.finditer(texte):
                if m.group("c1"):
                    brut_p = f"{m.group('c1')},{m.group('c2')}"
                else:
                    brut_p = m.group("a") or m.group("b")
                avant, apres = texte[max(0, m.start() - 30):m.start()], texte[m.end():m.end() + 12]
                if AVANT_EXCLU.search(avant) or APRES_EXCLU.search(apres):
                    s_ex = st(src)
                    s_ex["montants_exclus"] = s_ex.get("montants_exclus", 0) + 1
                    continue
                try:
                    val = montant(brut_p)
                except (ValueError, TypeError):
                    val = None
                if val is None or val <= 0 or (val, url) in prix_vus:
                    continue
                prix_vus.add((val, url))
                a, b = max(0, m.start() - 70), min(len(texte), m.end() + 50)
                ctx = texte[a:b].replace("\n", " ")
                etat, dispo = etat_dispo(ctx)
                conf = "haute" if isbn_ok else ("moyenne" if t_ok else "faible")
                host = (urllib.parse.urlsplit(url).hostname or "").removeprefix("www.")
                est_editeur = host in EDITEURS or bool(PRIX_EDITEUR_CTX.search(avant))
                type_prix = "prix_editeur_indexe" if est_editeur else "prix_indexe_possiblement_obsolete"
                # contrôle de vraisemblance vs prix éditeur BnF (pas une vérité : le prix a pu évoluer)
                bnf = item.get("bnf_prix")
                alerte = None
                if bnf and src in NEUF and etat != "occasion" and abs(val - bnf) / bnf > 0.15:
                    alerte = f"écart {val} vs prix éditeur BnF {bnf}"
                if conf != "faible" and bnf and val > 3 * bnf:
                    alerte = f"prix {val} > 3x prix éditeur {bnf}"
                offer = {
                    "isbn13": isbn if conf != "faible" else None, "isbn_recherche": isbn,
                    "titre": titre[:200], "tome": item.get("tome") if conf != "faible" else None,
                    "edition": item["editeur"] if conf != "faible" else None,
                    "vendeur": src.split(":")[-1], "prix": val, "devise": "EUR",
                    "frais_livraison": None, "prix_total": None, "etat": etat, "disponibilite": dispo,
                    "url": url, "source": f"searxng:{'+'.join(r.get('engines') or [r.get('engine', '?')])}",
                    "site": src, "methode": "index_moteur", "type_prix": type_prix,
                    "date_collecte": meta["date"], "date_source": r.get("publishedDate"),
                    "confiance": conf, "correspondance": "isbn" if isbn_ok else t_note,
                    "alerte": alerte, "requete": meta["requete"], "preuve": ctx[:200],
                }
                offers.append(offer)
                s["offres_prix"] += 1
                if conf != "faible":
                    s["offres_prix_fiables"] += 1
                    if alerte:
                        s["suspects"].append(f"{isbn} {val} € {alerte} — {url}")

    with (HERE / "offers.jsonl").open("w", encoding="utf-8") as fh:
        for o in offers:
            fh.write(json.dumps(o, ensure_ascii=False) + "\n")
    for s in stats.values():
        s["isbn_trouves"] = sorted(s["isbn_trouves"])
    (HERE / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(offers)} offres ({sum(o['confiance'] != 'faible' for o in offers)} haute/moyenne)")


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--base", default="http://127.0.0.1:8890")
    c.add_argument("--limit", type=int)
    sub.add_parser("extract")
    a = ap.parse_args()
    if a.cmd == "collect":
        if not a.base.startswith(("http://127.0.0.1", "http://localhost")):
            sys.exit("SearXNG local uniquement")
        collect(a.base, a.limit)
    else:
        extract()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
