"""Identification d'une offre : ISBN d'abord ; à défaut série + tome + édition (sinon confiance faible)."""
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))   # racine MangaTrack (lecture seule)
from app import shops  # noqa: E402  (isbn10_of)

# Mots d'édition qui doivent apparaître pour une annonce sans ISBN (éditions particulières).
EDITION = {
    "9782380714340": ["collector", "coffret"], "9782344012406": ["edition originale", "grand format", "noir et blanc"],
    "9782344074886": ["speciale", "special", "collector"], "9782505010593": ["deluxe"],
    "9782344031759": ["deluxe"], "9782723486729": ["perfect"], "9782344072226": ["originale"],
    "9791039121613": ["coffret", "1 & 2", "1 et 2"], "9782300016929": ["collector"],
    "9791032724170": ["prelude", "prélude"],
}


def isbn10(isbn13):
    return shops.isbn10_of(isbn13)


def plat(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9&]+", " ", s).strip()


_LOT = re.compile(r"\b(lot|lots|tomes|mangas|livres|integrale|collection|coffret complet|pack)\b|\b\d+\s*(?:a|au|-)\s*\d+\b")


_AUTRE_EDITION = re.compile(r"collector|jaquette|exclusi\w*|limitee?|variant\w*|deluxe|perfect|coffret|leclerc|"
                            r"edition speciale|speciale|ultimate|kanzenban|anglais|english|japonais|vo\b")


def serie_cle(serie):
    s = plat(re.sub(r"\(.*?\)", "", serie))
    return s.split(" naruto")[0] if s.startswith("boruto") else s


def titre_correspond(titre, item):
    """(ok, raison) pour une annonce SANS ISBN : série + tome exact + édition si particulière, pas un lot."""
    t = plat(titre)
    serie = serie_cle(item["serie"])
    if not serie or serie not in t.replace("  ", " "):
        return False, "série absente"
    if _LOT.search(t) and "1 & 2" not in str(item.get("tome")):
        return False, "lot / plusieurs tomes"
    tome = item.get("tome")
    if tome is None:
        return False, "tome non identifiable (hors-série/titre)"
    if isinstance(tome, int):
        nums = [int(n) for n in re.findall(r"(?<![0-9])(\d{1,3})(?![0-9])", t)]
        if tome not in nums:
            return False, "tome différent ou absent"
        if any(n != tome and n < 200 for n in nums if str(n) not in serie):
            return False, "plusieurs numéros (ambigu)"
    mots = EDITION.get(item["isbn"])
    autre = _AUTRE_EDITION.search(t)
    if autre and not (mots and any(plat(m) in autre.group(0) or autre.group(0) in plat(m) for m in mots)):
        return False, f"autre édition ({autre.group(0)})"
    if mots and not any(plat(m) in t for m in mots):
        return False, "édition non précisée"
    return True, "série + tome" + (" + édition" if mots else "")
