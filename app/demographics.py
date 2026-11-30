"""Démographie éditoriale d'une série (shōnen, seinen, shōjo, josei, kodomo, autre).

Détection sans réseau, depuis les données déjà stockées, dans cet ordre :
1. correction manuelle (`PUT /api/catalog/series/{id} {field:"demographic"}`) — prime toujours ;
2. genres de la série (`kinds` : MangaCollec ou saisie locale) ;
3. tags puis genres AniList en cache (`series_info.anilist_json`, connecteur AniList) ;
4. type de la série (ex. un type « Kodomo »).
À chaque niveau, une seule démographie trouvée l'emporte ; plusieurs (ex. « Shonen » et
« Seinen ») sont ambiguës et laissent la main au niveau suivant ; si aucun niveau ne tranche, la
première trouvée est retenue. Rien trouvé : null (inconnu). « autre » n'est jamais déduit : il
sert à corriger à la main une série hors de ces catégories.

Les variantes d'écriture sont ramenées au code (« Shōnen », « Shounen », « Shonen manga » →
`shonen`) ; « Shōnen-ai » / « Shōjo-ai » sont des genres, pas des démographies."""
import re
import unicodedata

CODES = ("shonen", "seinen", "shojo", "josei", "kodomo", "autre")
LABELS = {"shonen": "Shōnen", "seinen": "Seinen", "shojo": "Shōjo", "josei": "Josei", "kodomo": "Kodomo",
          "autre": "Autre", None: "Inconnu"}
SOURCES = ("correction", "genre", "anilist", "type")

# Formes normalisées (minuscules, sans accents ni ponctuation) reconnues pour chaque code.
_VARIANTS = {
    "shonen": ("shonen", "shounen", "shonnen", "shonen manga", "shounen manga"),
    "seinen": ("seinen", "seinen manga", "seinnen"),
    "shojo": ("shojo", "shoujo", "shoujo manga", "shojo manga", "shoujyo", "shojyo"),
    "josei": ("josei", "josei manga", "redisu", "ladies comics"),
    "kodomo": ("kodomo", "kodomomuke", "kodomo muke", "kodomo manga", "kids", "kid", "jeunesse", "enfants", "enfant"),
    "autre": ("autre", "other", "autres"),
}
_LOOKUP = {variant: code for code, variants in _VARIANTS.items() for variant in variants}


def _normalize(text):
    """Même règle que catalog.normalize (copie locale : catalog importe ce module)."""
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def normalize_value(text):
    """Code de démographie d'un libellé (« Shōnen » → "shonen"), ou None s'il n'en est pas une."""
    if text is None:
        return None
    return _LOOKUP.get(_normalize(str(text)))


def check(value):
    """Validation d'une correction manuelle : code ou variante reconnue ; vide = annuler."""
    if value is None or not str(value).strip():
        return None
    code = normalize_value(value)
    if code is None:
        raise ValueError(f"Démographie inconnue (attendu : {', '.join(CODES)}).")
    return code


def _pick(labels):
    found = list(dict.fromkeys(code for code in map(normalize_value, labels or ()) if code and code != "autre"))
    return found


def detect(kinds=(), tags=(), genres=(), type_title=None):
    """(code, source) d'après les données de la série ; (None, None) si rien n'est reconnu."""
    first = None
    for source, labels in (("genre", kinds), ("anilist", list(tags or ()) + list(genres or ())), ("type", [type_title])):
        found = _pick(labels)
        if len(found) == 1:
            return found[0], source
        if found and first is None:
            first = (found[0], source)
    return first or (None, None)
