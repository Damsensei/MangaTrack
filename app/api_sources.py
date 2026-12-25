"""Routes 4.1 « sources » : note de référence, casting, liens externes, concordance MangaCollec,
capture de prix par le navigateur de l'utilisateur et favori « Envoyer à MangaTrack ».

La logique vit dans references.py (MangaUpdates, AniList, liens, concordance) et capture.py."""
import html
import urllib.parse
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field, model_validator

from . import auth, capture, db, references, sources_diff

router = APIRouter()
Auth = [Depends(auth.require_user)]


def _series(callable_, *args, **kwargs):
    try:
        return callable_(*args, **kwargs)
    except references.SeriesNotFound as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@router.get("/api/series/{series_id}/reference", dependencies=Auth)
def series_reference(series_id: str, refresh: int = Query(default=0, ge=0, le=1)):
    """Note de référence (MangaUpdates, puis AniList) avec source, crédit et lien."""
    row = _series(references.series_row, series_id)
    return {"series_id": series_id, **references.series_reference(row, refresh=bool(refresh))}


@router.get("/api/series/{series_id}/casting", dependencies=Auth)
def series_casting(series_id: str, refresh: int = Query(default=0, ge=0, le=1)):
    return {"series_id": series_id, **_series(references.casting, series_id, refresh=bool(refresh))}


@router.get("/api/series/{series_id}/external-links", dependencies=Auth)
def series_external_links(series_id: str):
    return _series(references.external_links, series_id)


@router.get("/api/series/{series_id}/concordance", dependencies=Auth)
def series_concordance(series_id: str):
    return {"series_id": series_id, **_series(references.concordance, series_id)}


# ---- écarts entre sources ------------------------------------------------------------------------
@router.get("/api/sources/diff", dependencies=Auth)
def sources_diff_report():
    """Écarts entre MangaTrack et chaque source synchronisée, décisions et changements à reporter."""
    return sources_diff.report()


class DiffRef(BaseModel):
    kind: Literal["volume", "edition", "box"]
    ref_id: str = Field(min_length=1, max_length=80)


class DiffDecisionInput(BaseModel):
    source: str = Field(pattern=r"^[a-z0-9_-]{1,40}$")
    choice: Literal["push", "source", "ignore", "reset"]
    items: list[DiffRef] = Field(min_length=1, max_length=5000)


@router.post("/api/sources/diff/decisions", dependencies=Auth)
def sources_diff_decide(values: DiffDecisionInput):
    """push : MangaTrack fait foi (à reporter) ; source : reprendre la source dans MangaTrack ;
    ignore : écart assumé ; reset : annuler la décision."""
    try:
        return sources_diff.decide(values.source, values.choice, [(i.kind, i.ref_id) for i in values.items])
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


# ---- capture de prix -----------------------------------------------------------------------------
@router.get("/capture")
def capture_page(request: Request):
    """Point d'entrée du favori et du partage PWA : n'écrit rien, renvoie vers le formulaire
    de confirmation du front (`/#/capture?…`) avec des paramètres nettoyés.

    Le cookie de session est SameSite=Strict : il n'est pas envoyé quand on arrive depuis la page
    d'une boutique. Une page intermédiaire (même origine, meta refresh : pas de script, CSP
    inchangée) relance donc la requête une fois ; sans session ensuite → connexion."""
    params = dict(request.query_params)
    if not auth.read(request.cookies.get(auth.COOKIE)):
        if params.get("_r") == "1":
            return RedirectResponse("/login", status_code=303)
        again = "/capture?" + urllib.parse.urlencode({**{k: v[:2000] for k, v in params.items()}, "_r": "1"})
        target = html.escape(again, quote=True)
        return HTMLResponse(
            f'<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer">'
            f'<meta http-equiv="refresh" content="0;url={target}"><title>MangaTrack</title>'
            f'<p><a href="{target}">Continuer vers MangaTrack</a></p>',
            headers={"Cache-Control": "no-store"})
    with db.session() as connection:
        shop_list = db.get_setting(connection, "shops")
    return RedirectResponse(capture.front_location(params, shop_list), status_code=303,
                            headers={"Cache-Control": "no-store"})


class CaptureInput(BaseModel):
    volume_id: Optional[str] = Field(default=None, max_length=64)
    isbn: Optional[str] = Field(default=None, pattern=r"^[0-9Xx-]{10,17}$")
    shop: Optional[str] = Field(default=None, max_length=40)
    price: float = Field(gt=0, lt=capture.MAX_PRICE)
    url: str = Field(min_length=10, max_length=2000, pattern=r"^https://")
    condition: Optional[Literal["neuf", "occasion"]] = None

    @model_validator(mode="after")
    def _target(self):
        if not (self.volume_id or self.isbn):
            raise ValueError("volume_id ou isbn requis")
        return self


@router.post("/api/prices/capture", dependencies=Auth, status_code=201)
def capture_price(values: CaptureInput):
    """Relevé confirmé par l'utilisateur (source « capture ») dans la table `prices`."""
    try:
        return capture.record(values.volume_id, values.isbn, values.shop, values.price, values.url, values.condition)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/api/capture/bookmarklet", dependencies=Auth)
def capture_bookmarklet(request: Request):
    """Code du favori « Envoyer à MangaTrack » pour cette installation (origine de la requête)."""
    base = urllib.parse.urlsplit(str(request.base_url))
    origin = f"{base.scheme}://{base.netloc}"
    code = capture.bookmarklet(origin)
    return {"name": "Envoyer à MangaTrack", "origin": origin, "bookmarklet": code,
            "help": "Ajouter un favori dont l'adresse est ce code (ou glisser le lien dans la barre de favoris), "
                    "puis le cliquer sur la page d'un produit : MangaTrack s'ouvre avec le prix à confirmer."}
