"""Routes 4.0 : registre des dépenses, achat direct, fiche série agrégée, listes
(favoris, collections personnalisées, filtres sauvegardés) et préférences d'interface.

La logique métier vit dans ledger.py, purchases.py, sheet.py ; ce module valide et route."""
import json
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

from . import (auth, catalog as catalog_module, connectors, covers, db, ledger, pricing, purchases, sheet, timeutil,
               valuation, wishlist)

router = APIRouter()
Auth = [Depends(auth.require_user)]
DATE = r"^\d{4}-\d{2}-\d{2}$"
PERIOD = r"^\d{4}-\d{2}(-\d{2})?$"
MAX_LISTS = 200
MAX_LIST_ITEMS = 5000
MAX_PAYLOAD = 10_000
MAX_PREFERENCES = 20_000


def _guard(callable_, *args, **kwargs):
    try:
        return callable_(*args, **kwargs)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


# ---- erreurs de saisie lisibles ----------------------------------------------------------------
_MESSAGES = {
    "missing": "champ obligatoire",
    "too_long": "{actual_length} éléments, {max_length} au maximum",
    "too_short": "au moins {min_length} élément(s)",
    "string_too_long": "{max_length} caractères au maximum",
    "string_too_short": "au moins {min_length} caractère(s)",
    "greater_than_equal": "valeur minimale {ge}",
    "less_than_equal": "valeur maximale {le}",
    "string_pattern_mismatch": "format invalide",
    "literal_error": "valeur non autorisée (attendu : {expected})",
    "int_parsing": "nombre entier attendu",
    "float_parsing": "nombre attendu",
    "bool_parsing": "vrai ou faux attendu",
    "json_invalid": "JSON invalide",
    "model_attributes_type": "objet JSON attendu",
    "list_type": "liste attendue",
}


def jsonable_errors(errors):
    return [{"loc": list(e.get("loc", ())), "type": e.get("type"), "msg": str(e.get("msg"))} for e in errors]


def readable_errors(errors, limit=5):
    """« items : 5001 éléments, 5000 au maximum » plutôt que le texte brut de Pydantic."""
    parts = []
    for error in errors[:limit]:
        loc = [str(p) for p in error.get("loc", ()) if p not in ("body", "query", "path")]
        template = _MESSAGES.get(error.get("type"))
        try:
            message = template.format(**(error.get("ctx") or {})) if template else str(error.get("msg"))
        except (KeyError, IndexError):
            message = str(error.get("msg"))
        parts.append(f"{' › '.join(loc) or 'requête'} : {message}")
    more = len(errors) - limit
    return "Saisie invalide — " + " ; ".join(parts) + (f" (et {more} autre(s))" if more > 0 else "") + "."


# ---- registre des dépenses -------------------------------------------------------------------
class LedgerInput(BaseModel):
    kind: Literal["achat", "port", "remboursement", "revente"]
    amount: float = Field(gt=0, le=100000)
    booked_on: str = Field(pattern=DATE)
    label: str = Field(min_length=1, max_length=200)
    shop: Optional[str] = Field(default=None, max_length=100)
    volume_id: Optional[str] = Field(default=None, max_length=80)


@router.get("/api/ledger", dependencies=Auth)
def ledger_list(start: Optional[str] = Query(default=None, alias="from", pattern=PERIOD),
                end: Optional[str] = Query(default=None, alias="to", pattern=PERIOD)):
    """Lignes du registre (date de débit entre `from` et `to`, AAAA-MM ou AAAA-MM-JJ, bornes
    incluses), totaux (payé = achats + port − remboursements ; revente à part) et cumul mensuel."""
    with db.session() as connection:
        lines = ledger.rows(connection, start, end)
        cat = catalog_module.Catalog(connection)
    by_month = {}
    for line in lines:
        series_id = purchases.line_series(cat, line)
        line["series_id"] = series_id
        line["series"] = cat.series.get(series_id, {}).get("title") if series_id else None
        volume = cat.volumes.get(line["volume_id"]) if line["volume_id"] else None
        line["number"] = volume["number"] if volume else None
        month = (line["booked_on"] or "")[:7] or "inconnu"
        by_month.setdefault(month, []).append(line)
    return {"from": start, "to": end, "totals": ledger.summarize(lines), "lines": lines,
            "by_month": [{"month": m, **ledger.summarize(items)} for m, items in sorted(by_month.items(), reverse=True)]}


@router.post("/api/ledger", dependencies=Auth, status_code=201)
def ledger_add(values: LedgerInput):
    """Ligne saisie à la main : frais de port d'une commande groupée, achat hors catalogue…"""
    with db.session() as connection:
        line_id = _guard(ledger.add_manual, connection, values.kind, values.amount, values.booked_on, values.label,
                         values.shop, values.volume_id)
    return {"id": line_id}


@router.delete("/api/ledger/{line_id}", dependencies=Auth)
def ledger_delete(line_id: int):
    with db.session() as connection:
        _guard(ledger.delete_manual, connection, line_id)
    return {"status": "ok"}


# ---- achat direct ------------------------------------------------------------------------------
class BuyInput(BaseModel):
    price: Optional[float] = Field(default=None, ge=0, le=100000)
    purchased_at: Optional[str] = Field(default=None, pattern=DATE)
    shop: Optional[str] = Field(default=None, max_length=100)
    condition: Optional[str] = Field(default=None, max_length=40)
    extra_copy: bool = False  # tome déjà possédé : acheter un exemplaire supplémentaire


@router.post("/api/volumes/{volume_id}/buy", dependencies=Auth)
def volume_buy(volume_id: str, values: BuyInput):
    return _guard(purchases.buy_volume, volume_id, **values.model_dump())


# ---- fiche série ---------------------------------------------------------------------------------
@router.get("/api/series/{series_id}/sheet", dependencies=Auth)
def series_sheet(series_id: str):
    return _guard(sheet.build, series_id)


# ---- listes ------------------------------------------------------------------------------------
ListKind = Literal["favoris", "collection", "filtre"]
RefKind = Literal["series", "edition", "volume"]


def _bounded_json(value, limit):
    text = json.dumps(value, ensure_ascii=False)
    if len(text) > limit:
        raise ValueError(f"Contenu trop volumineux ({limit} caractères au maximum).")
    return text


class ListInput(BaseModel):
    kind: ListKind
    name: str = Field(min_length=1, max_length=80)
    payload: Optional[Any] = None  # filtre sauvegardé : {q, filters, sort, view…} (libre, borné)
    position: int = Field(default=0, ge=0, le=10000)

    @field_validator("payload")
    @classmethod
    def size(cls, value):
        _bounded_json(value, MAX_PAYLOAD)
        return value


class ListPatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    payload: Optional[Any] = None
    position: Optional[int] = Field(default=None, ge=0, le=10000)

    @field_validator("payload")
    @classmethod
    def size(cls, value):
        _bounded_json(value, MAX_PAYLOAD)
        return value


class ItemRef(BaseModel):
    ref_kind: RefKind
    ref_id: str = Field(min_length=1, max_length=80)


class ItemsInput(BaseModel):
    items: list[ItemRef] = Field(min_length=1, max_length=MAX_LIST_ITEMS)


def _list_row(connection, list_id, with_items=True):
    row = connection.execute("SELECT * FROM lists WHERE id=?", (list_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Liste inconnue.")
    result = {**dict(row), "payload": json.loads(row["payload"]) if row["payload"] else None}
    count = connection.execute("SELECT COUNT(*) FROM list_items WHERE list_id=?", (list_id,)).fetchone()[0]
    result["count"] = count
    if with_items:
        result["items"] = [dict(r) for r in connection.execute(
            "SELECT ref_kind, ref_id, added_at FROM list_items WHERE list_id=? ORDER BY added_at, ref_id", (list_id,))]
    return result


@router.get("/api/lists", dependencies=Auth)
def lists_index(kind: Optional[ListKind] = None):
    with db.session() as connection:
        ids = [r[0] for r in connection.execute(
            "SELECT id FROM lists WHERE (? IS NULL OR kind=?) ORDER BY kind, position, id", (kind, kind))]
        return [_list_row(connection, list_id, with_items=False) for list_id in ids]


@router.post("/api/lists", dependencies=Auth, status_code=201)
def lists_create(values: ListInput):
    with db.session() as connection:
        if connection.execute("SELECT COUNT(*) FROM lists").fetchone()[0] >= MAX_LISTS:
            raise HTTPException(status_code=422, detail=f"{MAX_LISTS} listes au maximum.")
        now = timeutil.now_iso()
        cursor = connection.execute(
            "INSERT INTO lists(kind, name, payload, position, created_at, updated_at) VALUES(?,?,?,?,?,?)",
            (values.kind, values.name.strip(), json.dumps(values.payload, ensure_ascii=False) if values.payload is not None else None,
             values.position, now, now))
        return _list_row(connection, cursor.lastrowid)


@router.get("/api/lists/{list_id}", dependencies=Auth)
def lists_get(list_id: int):
    with db.session() as connection:
        return _list_row(connection, list_id)


@router.put("/api/lists/{list_id}", dependencies=Auth)
def lists_update(list_id: int, values: ListPatch):
    changes = values.model_dump(exclude_unset=True)
    with db.session() as connection:
        _list_row(connection, list_id, with_items=False)
        if "payload" in changes:
            changes["payload"] = json.dumps(changes["payload"], ensure_ascii=False) if changes["payload"] is not None else None
        if "name" in changes and changes["name"]:
            changes["name"] = changes["name"].strip()
        if changes:
            connection.execute(f"UPDATE lists SET {', '.join(f'{k}=?' for k in changes)}, updated_at=? WHERE id=?",  # noqa: S608
                               [*changes.values(), timeutil.now_iso(), list_id])
        return _list_row(connection, list_id)


@router.delete("/api/lists/{list_id}", dependencies=Auth)
def lists_delete(list_id: int):
    with db.session() as connection:
        _list_row(connection, list_id, with_items=False)
        connection.execute("DELETE FROM list_items WHERE list_id=?", (list_id,))
        connection.execute("DELETE FROM lists WHERE id=?", (list_id,))
    return {"status": "ok"}


@router.post("/api/lists/{list_id}/items", dependencies=Auth)
def lists_add_items(list_id: int, values: ItemsInput):
    with db.session() as connection:
        current = _list_row(connection, list_id, with_items=False)
        if current["kind"] == "filtre":
            raise HTTPException(status_code=422, detail="Un filtre sauvegardé ne contient pas d'éléments (voir payload).")
        now = timeutil.now_iso()
        added = sum(connection.execute("INSERT OR IGNORE INTO list_items(list_id, ref_kind, ref_id, added_at) VALUES(?,?,?,?)",
                                       (list_id, item.ref_kind, item.ref_id, now)).rowcount for item in values.items)
        if current["count"] + added > MAX_LIST_ITEMS:
            raise HTTPException(status_code=422, detail=f"{MAX_LIST_ITEMS} éléments au maximum par liste.")
        return {"added": added, "count": current["count"] + added}


@router.delete("/api/lists/{list_id}/items", dependencies=Auth)
def lists_remove_items(list_id: int, ref_kind: RefKind, ref_id: str):
    with db.session() as connection:
        _list_row(connection, list_id, with_items=False)
        removed = connection.execute("DELETE FROM list_items WHERE list_id=? AND ref_kind=? AND ref_id=?",
                                     (list_id, ref_kind, ref_id)).rowcount
    return {"removed": removed}


# ---- préférences d'interface -------------------------------------------------------------------
def _depth(value, level=0):
    if level > 6:
        raise ValueError("Préférences trop imbriquées (6 niveaux au maximum).")
    if isinstance(value, dict):
        for item in value.values():
            _depth(item, level + 1)
    elif isinstance(value, list):
        for item in value:
            _depth(item, level + 1)


@router.get("/api/preferences", dependencies=Auth)
def preferences_get():
    """Préférences libres du front (widgets : ordre/masqués, vue de bibliothèque, densité…)."""
    with db.session() as connection:
        stored = db.get_meta(connection, "preferences")
    return json.loads(stored) if stored else {}


@router.put("/api/preferences", dependencies=Auth)
def preferences_put(values: dict[str, Any]):
    """Remplace l'objet de préférences (JSON objet, 20 000 caractères et 6 niveaux au maximum)."""
    try:
        _depth(values)
        text = _bounded_json(values, MAX_PREFERENCES)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    with db.session() as connection:
        db.set_meta(connection, "preferences", text)
    return values


# ---- valeur estimée et relevés de prix (app/valuation.py, app/pricing.py) ----------------------
@router.get("/api/valuation", dependencies=Auth)
def valuation_overview(group: Literal["categorie", "serie", "editeur", "demographie"] = "categorie"):
    """Payé réel (registre) et valeur actuelle estimée (fictive) de la collection, par groupe."""
    with db.session() as connection:
        return _guard(valuation.compute, connection, None, group)


@router.get("/api/volumes/{volume_id}/prices", dependencies=Auth)
def volume_prices(volume_id: str, refresh: int = Query(default=0, ge=0, le=1)):
    """Relevés par boutique + Google Books + barème. refresh=0 : cache seul (aucun réseau) ;
    refresh=1 : nouveau relevé (connecteurs « Boutiques » / « Google Books » actifs seulement)."""
    return _guard(valuation.volume_prices, volume_id, bool(refresh))


class PriceRefreshInput(BaseModel):
    volume_ids: Optional[list[str]] = Field(default=None, min_length=1, max_length=pricing.MAX_REFRESH)
    series_id: Optional[str] = Field(default=None, max_length=80)
    force: bool = False  # ignorer le cache (relevés de moins de 7 jours)


@router.post("/api/prices/refresh", dependencies=Auth, status_code=202)
def prices_refresh(values: PriceRefreshInput):
    """Relevé en tâche de fond, ≤ 50 tomes par appel (tomes possédés de la série d'abord)."""
    if bool(values.volume_ids) == bool(values.series_id):
        raise HTTPException(status_code=422, detail="Indiquer volume_ids ou series_id (un seul des deux).")
    if not (connectors.is_enabled("shops") or connectors.is_enabled("googlebooks")):
        raise HTTPException(status_code=409, detail="Connecteurs « Boutiques » et « Google Books » désactivés "
                                                    "(Paramètres → Sources et connecteurs).")
    with db.session() as connection:
        cat = catalog_module.Catalog(connection)
        if values.series_id:
            if values.series_id not in cat.series:
                raise HTTPException(status_code=404, detail="Série inconnue.")
            ids = [v["id"] for e in cat.editions_by_series.get(values.series_id, [])
                   for v in cat.volumes_by_edition.get(e["id"], [])]
            ids.sort(key=lambda vid: vid not in cat.possessions)
        else:
            ids = [vid for vid in dict.fromkeys(values.volume_ids) if vid in cat.volumes]
    if not ids:
        raise HTTPException(status_code=404, detail="Aucun tome connu à relever.")
    kept, skipped = ids[:pricing.MAX_REFRESH], max(0, len(ids) - pricing.MAX_REFRESH)
    try:
        job = pricing.start_refresh(kept, values.force)
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return {**job, "volume_ids": kept, "skipped": skipped}


@router.get("/api/prices/refresh", dependencies=Auth)
def prices_refresh_status():
    """État de la tâche : running, total, done, ok, errors, started_at, finished_at, error."""
    return pricing.job_status()


@router.get("/api/shops/search", dependencies=Auth)
def shops_search(q: str = Query(default="", max_length=200),
                 isbn: Optional[str] = Query(default=None, pattern=r"^[0-9Xx-]{10,17}$"),
                 shop_ids: Optional[str] = Query(default=None, alias="shops", max_length=400),
                 refresh: int = Query(default=0, ge=0, le=1)):
    """Mode magasin et comparateur : recherche directe dans les boutiques configurées (aussi hors
    collection). refresh=1 : ignore le cache de 6 h (robots.txt et délai par domaine inchangés)."""
    wanted = {s.strip() for s in shop_ids.split(",") if s.strip()} if shop_ids else None
    return _guard(pricing.search, q, isbn, wanted, refresh=bool(refresh))


# ---- envies / liste par priorité (app/wishlist.py) ---------------------------------------------
@router.get("/api/wishlist", dependencies=Auth)
def wishlist_index(sort: Literal["priority", "release", "cost"] = "priority"):
    """Séries non possédées (suivies, « envie », idées en liste) + tomes « à acheter » de la liste,
    avec priorité, prochaine sortie, nombre de tomes, coût estimé et totaux par priorité."""
    return _guard(wishlist.build, sort)


class WishInput(BaseModel):
    wish: bool
    priority: Optional[int] = Field(default=None, ge=1, le=3)


@router.put("/api/wishlist/series/{series_id}", dependencies=Auth)
def wishlist_series(series_id: str, values: WishInput):
    """Ajoute/retire une série non possédée des envies (ni suivi, ni possession)."""
    return _guard(wishlist.set_series, series_id, values.wish, values.priority)


# ---- couverture choisie d'un tome (app/covers.py) ----------------------------------------------
@router.post("/api/volumes/{volume_id}/cover", dependencies=Auth)
async def volume_cover_upload(volume_id: str, request: Request):
    """Corps = l'image (PNG, JPEG ou WebP, ≤ 2 Mo, type vérifié par signature)."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > covers.MAX_BYTES:
        raise HTTPException(status_code=413, detail="Image trop volumineuse (2 Mo au maximum).")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > covers.MAX_BYTES:
            raise HTTPException(status_code=413, detail="Image trop volumineuse (2 Mo au maximum).")
    try:
        return await run_in_threadpool(covers.store, volume_id, bytes(data), request.headers.get("content-type"))
    except covers.TooLarge as error:
        raise HTTPException(status_code=413, detail=str(error)) from error
    except covers.UnsupportedImage as error:
        raise HTTPException(status_code=415, detail=str(error)) from error
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.delete("/api/volumes/{volume_id}/cover", dependencies=Auth)
def volume_cover_remove(volume_id: str):
    """Retire la couverture choisie (tome de source externe : retour à celle de la source)."""
    return _guard(covers.remove, volume_id)


@router.get("/api/covers/{name}", dependencies=Auth)
def cover_file(name: str):
    target = covers.path_of(name)
    if target is None:
        raise HTTPException(status_code=404, detail="Couverture inconnue.")
    # Nom aléatoire jamais réutilisé : réponse immuable (cache privé du navigateur).
    return FileResponse(target, media_type=covers.MEDIA_TYPES[name.rsplit(".", 1)[1]],
                        headers={"Cache-Control": "private, max-age=31536000, immutable"})
