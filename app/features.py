"""Fonctions « collectionneur » v2 : infos de série (AniList, Wikipédia), recommandations
de la communauté, note perso, exemplaire (prix payé, état…), prêts, mode local
(suivre / posséder sans MangaCollec), scanner ISBN, liste cadeaux partagée, sauvegardes."""
import hmac
import html
import json
import re
import secrets
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from . import auth, backup, catalog, db, enrich, library, mangacollec, runtime, shops, sync, timeutil

router = APIRouter()


def main_asset_version():
    from .main import ASSET_VERSION  # import tardif : main importe ce module
    return ASSET_VERSION
Auth = [Depends(auth.require_user)]


# ---- infos de série ------------------------------------------------------------------
@router.get("/api/series/{series_id}/info", dependencies=Auth)
def series_info(series_id: str, refresh: bool = False):
    try:
        info = enrich.series_info(series_id, refresh=refresh)
    except enrich.EnrichError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    with db.session() as connection:
        personal = connection.execute("SELECT rating, note FROM series_personal WHERE series_id=?", (series_id,)).fetchone()
    return {**info, "personal": dict(personal) if personal else {"rating": None, "note": None}}


class AnilistInput(BaseModel):
    anilist_id: Optional[int] = Field(default=None, ge=1)
    url: Optional[str] = Field(default=None, max_length=300)


@router.put("/api/series/{series_id}/anilist", dependencies=Auth)
def series_anilist(series_id: str, values: AnilistInput):
    """Corriger la correspondance : id ou lien AniList (anilist.co/manga/<id>) ; vide = recherche automatique."""
    anilist_id = values.anilist_id
    if values.url:
        found = re.search(r"anilist\.co/manga/(\d+)", values.url)
        if not found:
            raise HTTPException(status_code=422, detail="Lien AniList attendu : https://anilist.co/manga/<id>")
        anilist_id = int(found.group(1))
    return enrich.set_anilist(series_id, anilist_id)


class PersonalInput(BaseModel):
    rating: Optional[int] = Field(default=None, ge=0, le=10)
    note: Optional[str] = Field(default=None, max_length=4000)


@router.put("/api/series/{series_id}/personal", dependencies=Auth)
def series_personal(series_id: str, values: PersonalInput):
    with db.session() as connection:
        connection.execute("INSERT OR REPLACE INTO series_personal VALUES(?,?,?,?)",
                           (series_id, values.rating, values.note, timeutil.now_iso()))
    return {"status": "ok"}


@router.post("/api/enrich", dependencies=Auth)
def start_enrich():
    if not enrich.run_async():
        raise HTTPException(status_code=409, detail="Enrichissement déjà en cours.")
    return enrich.state


@router.get("/api/enrich", dependencies=Auth)
def enrich_state():
    return enrich.state


@router.get("/api/recommendations", dependencies=Auth)
def recommendations():
    with db.session() as connection:
        return {"items": enrich.community_recommendations(connection), "taste": enrich.taste_profile(connection)}


# ---- mon exemplaire, prêts, historique des prix ----------------------------------------
class VolumeNotesInput(BaseModel):
    paid_price: Optional[float] = Field(default=None, ge=0, le=10000)
    purchase_date: Optional[str] = Field(default=None, pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    shop: Optional[str] = Field(default=None, max_length=100)
    condition: Optional[Literal["", "neuf", "très bon", "bon", "moyen", "abîmé"]] = None
    special: Optional[str] = Field(default=None, max_length=200)  # collector, dédicace, EO, ex-libris…
    location: Optional[str] = Field(default=None, max_length=100)  # étagère, carton…
    note: Optional[str] = Field(default=None, max_length=2000)


@router.get("/api/volumes/{volume_id}/personal", dependencies=Auth)
def volume_personal(volume_id: str):
    with db.session() as connection:
        notes = connection.execute("SELECT * FROM volume_notes WHERE volume_id=?", (volume_id,)).fetchone()
        loans = [dict(r) for r in connection.execute("SELECT * FROM loans WHERE volume_id=? ORDER BY lent_at DESC", (volume_id,))]
        history = [dict(r) for r in connection.execute(
            "SELECT shop, condition, price, in_stock, fetched_at FROM price_history WHERE volume_id=? ORDER BY fetched_at DESC LIMIT 30",
            (volume_id,))]
        local = connection.execute("SELECT owned FROM local_possessions WHERE volume_id=?", (volume_id,)).fetchone()
    return {"notes": dict(notes) if notes else {}, "loans": loans, "price_history": history,
            "local_owned": None if local is None else bool(local["owned"])}


@router.put("/api/volumes/{volume_id}/personal", dependencies=Auth)
def save_volume_personal(volume_id: str, values: VolumeNotesInput):
    fields = values.model_dump()
    with db.session() as connection:
        connection.execute(
            """INSERT OR REPLACE INTO volume_notes(volume_id, paid_price, purchase_date, shop, condition, special, location, note, updated_at)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (volume_id, fields["paid_price"], fields["purchase_date"] or None, fields["shop"], fields["condition"] or None,
             fields["special"], fields["location"], fields["note"], timeutil.now_iso()))
    return {"status": "ok"}


class LoanInput(BaseModel):
    borrower: str = Field(min_length=1, max_length=100)
    volume_ids: list[str] = Field(min_length=1, max_length=200)


@router.post("/api/loans", dependencies=Auth, status_code=201)
def lend(values: LoanInput):
    with db.session() as connection:
        busy = {r[0] for r in connection.execute("SELECT volume_id FROM loans WHERE returned_at IS NULL")}
        added = [v for v in dict.fromkeys(values.volume_ids) if v not in busy]
        connection.executemany("INSERT INTO loans(volume_id, borrower, lent_at) VALUES(?,?,?)",
                               [(v, values.borrower.strip(), timeutil.today()) for v in added])
    return {"added": len(added), "already_lent": len(values.volume_ids) - len(added)}


@router.post("/api/loans/{loan_id}/return", dependencies=Auth)
def give_back(loan_id: int):
    with db.session() as connection:
        connection.execute("UPDATE loans SET returned_at=? WHERE id=? AND returned_at IS NULL", (timeutil.today(), loan_id))
    return {"status": "ok"}


@router.get("/api/loans", dependencies=Auth)
def loans():
    with db.session() as connection:
        data = catalog.Catalog(connection)
        rows = [dict(r) for r in connection.execute("SELECT * FROM loans ORDER BY returned_at IS NOT NULL, lent_at DESC LIMIT 500")]
    for row in rows:
        volume = data.volumes.get(row["volume_id"])
        edition = data.editions.get(volume["edition_id"]) if volume else None
        row["label"] = (f'{data.series.get(edition["series_id"], {}).get("title", "?")} t.{volume["number"]}'
                        if volume and edition else row["volume_id"])
    return rows


# ---- mode local : suivre / posséder sans MangaCollec ----------------------------------
class OwnedInput(BaseModel):
    owned: Optional[bool] = None  # null = revenir à MangaCollec


@router.put("/api/volumes/{volume_id}/owned", dependencies=Auth)
def set_owned(volume_id: str, values: OwnedInput):
    with db.session() as connection:
        if values.owned is None:
            connection.execute("DELETE FROM local_possessions WHERE volume_id=?", (volume_id,))
        else:
            connection.execute("INSERT OR REPLACE INTO local_possessions VALUES(?,?,?)",
                               (volume_id, int(values.owned), timeutil.now_iso()))
        row = connection.execute("SELECT e.series_id, v.number FROM volumes v JOIN editions e ON e.id=v.edition_id WHERE v.id=?",
                                 (volume_id,)).fetchone()
    if row and values.owned is not None:
        library.record("possede" if values.owned else "plus_possede", row["series_id"], f"t.{row['number']}")
    return {"status": "ok"}


class FollowInput(BaseModel):
    following: Optional[bool] = None


@router.put("/api/editions/{edition_id}/follow", dependencies=Auth)
def set_follow(edition_id: str, values: FollowInput):
    with db.session() as connection:
        if values.following is None:
            connection.execute("DELETE FROM local_follows WHERE edition_id=?", (edition_id,))
        else:
            connection.execute("INSERT OR REPLACE INTO local_follows VALUES(?,?,?)",
                               (edition_id, int(values.following), timeutil.now_iso()))
        row = connection.execute("SELECT series_id FROM editions WHERE id=?", (edition_id,)).fetchone()
    if row and values.following is not None:
        library.record("ajout" if values.following else "suivi", row["series_id"], "" if values.following else "abandonnée")
    return {"status": "ok"}


class AddSeriesInput(BaseModel):
    reference: str = Field(min_length=3, max_length=300)  # lien MangaCollec d'une série/édition ou identifiant


_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"


@router.post("/api/local/series", dependencies=Auth, status_code=201)
def add_series(values: AddSeriesInput):
    """Ajoute une série au suivi local depuis sa page publique MangaCollec (sans compte)."""
    found = re.search(rf"(series|editions)/({_UUID})", values.reference) or re.fullmatch(rf"()({_UUID})", values.reference.strip())
    if not found:
        raise HTTPException(status_code=422, detail="Coller le lien d'une série MangaCollec (…/series/<identifiant>).")
    kind, ident = found.group(1) or "series", found.group(2)
    client = mangacollec.Client(delay=0)
    try:
        if kind == "editions":
            with db.session() as connection:
                row = connection.execute("SELECT series_id FROM editions WHERE id=?", (ident,)).fetchone()
            if not row:
                raise HTTPException(status_code=422, detail="Édition inconnue : coller plutôt le lien de la série.")
            series_id, edition_id = row["series_id"], ident
        else:
            series_id, edition_id = ident, None
        page = client.series(series_id)
    except mangacollec.SourceError as error:
        raise HTTPException(status_code=502, detail=f"MangaCollec : {error}") from error
    # La série fait foi telle qu'elle est décrite dans la page (et non l'identifiant saisi).
    described = mangacollec.records(page, "series")
    if len(described) == 1:
        series_id = described[0]["id"]
    with db.session() as connection:
        sync.store_catalog(connection, page, fetched_series=series_id)
        if not edition_id:  # édition la plus suivie par défaut
            row = connection.execute("SELECT id FROM editions WHERE series_id=? ORDER BY follow_count DESC LIMIT 1",
                                     (series_id,)).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Aucune édition trouvée pour cette série.")
            edition_id = row["id"]
        connection.execute("INSERT OR REPLACE INTO local_follows VALUES(?,?,?)", (edition_id, 1, timeutil.now_iso()))
        title = connection.execute("SELECT title FROM series WHERE id=?", (series_id,)).fetchone()["title"]
    library.record("ajout", series_id)
    return {"series_id": series_id, "edition_id": edition_id, "title": title}


# ---- scanner ISBN ----------------------------------------------------------------------
@router.get("/api/isbn/{isbn}", dependencies=Auth)
def by_isbn(isbn: str):
    digits = re.sub(r"[^0-9Xx]", "", isbn)
    candidates = {digits}
    if len(digits) == 10:  # ISBN-10 -> ISBN-13
        core = "978" + digits[:9]
        check = (10 - sum((1 if i % 2 == 0 else 3) * int(d) for i, d in enumerate(core)) % 10) % 10
        candidates.add(core + str(check))
    with db.session() as connection:
        data = catalog.Catalog(connection)
        volume = next((v for v in data.volumes.values() if v["isbn"] in candidates), None)
        if not volume:
            return {"found": False, "isbn": digits}
        view = data.volume_view(volume, data.edition_view(volume["edition_id"]))
    return {"found": True, "isbn": digits, "volume": view, "series_id": data.editions[volume["edition_id"]]["series_id"]}


# ---- liste cadeaux partagée (lecture seule, adresse secrète) --------------------------
@router.get("/api/gift", dependencies=Auth)
def gift_info():
    with db.session() as connection:
        return {"token": db.get_meta(connection, "gift_token"), "title": db.get_meta(connection, "gift_title") or ""}


class GiftInput(BaseModel):
    action: Literal["create", "disable", "title"] = "create"
    title: Optional[str] = Field(default=None, max_length=120)


@router.post("/api/gift", dependencies=Auth)
def gift_manage(values: GiftInput):
    with db.session() as connection:
        if values.action == "disable":
            connection.execute("DELETE FROM meta WHERE key='gift_token'")
            return {"token": None}
        if values.action == "title":
            db.set_meta(connection, "gift_title", values.title or "")
            return {"token": db.get_meta(connection, "gift_token")}
        token = secrets.token_urlsafe(18)
        db.set_meta(connection, "gift_token", token)
    return {"token": token}


def _gift_items(connection):
    data = catalog.Catalog(connection)
    shop_list = [s for s in data.settings["shops"] if s["condition"] == "neuf"][:3]
    items = []
    for todo in connection.execute(
            "SELECT * FROM todos WHERE status='a_acheter' AND gift=1 ORDER BY priority, created_at").fetchall():
        volume = data.volumes.get(todo["ref_id"]) if todo["kind"] == "volume" else None
        view = data.volume_view(volume, data.edition_view(volume["edition_id"])) if volume else None
        links = shops.links(view, shop_list) if view else []
        items.append({"label": todo["label"], "price": todo["price"], "note": todo["note"],
                      "image": view["image"] if view else None, "isbn": view["isbn"] if view else None,
                      "release": view["release_date"] if view else None, "links": links, "priority": todo["priority"]})
    return items


@router.get("/gift/{token}", response_class=HTMLResponse)
def gift_page(token: str):
    """Page publique (sans connexion) : idées cadeaux, prix indicatifs et liens boutiques."""
    with db.session() as connection:
        expected = db.get_meta(connection, "gift_token")
        if not expected or not hmac.compare_digest(token.encode(), expected.encode()):
            raise HTTPException(status_code=404)
        title = db.get_meta(connection, "gift_title") or "Idées cadeaux mangas"
        items = _gift_items(connection)
    esc = html.escape
    cards = "".join(
        f"""<article class="card gift-item">{f'<img src="{esc(i["image"])}" alt="" loading="lazy" referrerpolicy="no-referrer">' if i["image"] else '<span class="cover"></span>'}
        <div><strong>{esc(i["label"])}</strong>{' <span class="badge accent">très attendu</span>' if i["priority"] == 1 else ""}<br>
        <span class="muted">{f'≈ {i["price"]:.2f} €' if i["price"] else ""}{f' · ISBN {esc(i["isbn"])}' if i["isbn"] else ""}{f' · sortie {esc(i["release"])}' if i["release"] else ""}</span>
        {f'<p class="muted">{esc(i["note"])}</p>' if i["note"] else ""}
        <div class="chips">{"".join(f'<a class="chip" href="{esc(l["url"])}" target="_blank" rel="noopener noreferrer">{esc(l["name"])} ↗</a>' for l in i["links"])}</div></div></article>"""
        for i in items) or '<p class="empty">Rien pour le moment !</p>'
    page = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>{esc(title)}</title><link rel="stylesheet" href="/assets/style.css?v={main_asset_version()}"></head>
<body class="gift-body"><main><header class="page-head"><div><h1>🎁 {esc(title)}</h1>
<p class="muted">{len(items)} idée(s) · mise à jour le {timeutil.today()}. Liste en lecture seule : pensez à prévenir les autres pour éviter les doublons.</p></div></header>
<div class="gift-list">{cards}</div></main></body></html>"""
    return HTMLResponse(page, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


# ---- sauvegardes -----------------------------------------------------------------------
@router.get("/api/backup/full.sqlite", dependencies=Auth)
def backup_full():
    return Response(backup.sqlite_bytes(), media_type="application/vnd.sqlite3",
                    headers={"Content-Disposition": f'attachment; filename="mangacollec-addon-{timeutil.today()}.db"'})


@router.get("/api/backup/personal.json", dependencies=Auth)
def backup_personal():
    content = json.dumps(backup.personal_json(), ensure_ascii=False, indent=1)
    return Response(content, media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="mangacollec-addon-perso-{timeutil.today()}.json"'})


@router.post("/api/backup/restore", dependencies=Auth)
async def backup_restore(request: Request):
    try:
        data = json.loads(await _body(request, 50))
        restored = backup.restore_personal(data)
    except (ValueError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return JSONResponse({"restored": restored})


# ---- bibliothèque locale : ajout / retrait / création de séries ------------------------
def _guard(callable_, *args, **kwargs):
    try:
        return callable_(*args, **kwargs)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/api/catalog/search", dependencies=Auth)
def catalog_search(q: str = ""):
    return {"local": library.search_catalog(q)}


@router.get("/api/catalog/anilist", dependencies=Auth)
def catalog_anilist(q: str):
    """Recherche AniList pour pré-remplir la création d'une série inconnue du catalogue."""
    try:
        media = enrich.anilist_search(q)
    except enrich.EnrichError as error:
        raise HTTPException(status_code=502, detail=f"AniList : {error}") from error
    info = enrich.compact(media, q) if media else None
    keys = ("anilist_id", "title", "title_en", "native", "volumes", "status", "score", "cover", "genres", "url", "match", "years")
    return {"result": {k: info[k] for k in keys} if info else None}


@router.post("/api/catalog/series/{series_id}/follow", dependencies=Auth, status_code=201)
def catalog_follow(series_id: str):
    result = _guard(library.follow_known_series, series_id)
    if not result["known_volumes"] and not library.is_local(series_id):
        # Série vue sur une page auteur mais jamais lue : récupérer ses tomes (page publique).
        add_series(AddSeriesInput(reference=series_id))
    return result


class CreateSeriesInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    publisher: str = Field(default="", max_length=100)
    type_name: str = Field(default="Manga", max_length=40)
    released: int = Field(default=1, ge=0, le=1000)
    total: Optional[int] = Field(default=None, ge=0, le=1000)
    owned: str = Field(default="", max_length=500)
    status: Literal["en_cours", "terminee", "arret"] = "en_cours"
    edition_title: Optional[str] = Field(default=None, max_length=100)
    cover: Optional[str] = Field(default=None, max_length=500, pattern=r"^(https://\S+)?$")
    isbn_first: Optional[str] = Field(default=None, max_length=20)
    authors: str = Field(default="", max_length=300)  # « Prénom Nom, Autre Auteur »


@router.post("/api/local/series/create", dependencies=Auth, status_code=201)
def create_local_series(values: CreateSeriesInput):
    isbns = {1: re.sub(r"[^0-9Xx]", "", values.isbn_first)} if values.isbn_first else None
    return _guard(library.create_series, values.title, values.publisher, values.type_name, values.released,
                  values.owned, values.status, values.edition_title, values.cover or None, isbns, values.total, values.authors)


class AddVolumeInput(BaseModel):
    number: Optional[int] = Field(default=None, ge=0, le=10000)
    release_date: Optional[str] = Field(default=None, pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    isbn: Optional[str] = Field(default=None, max_length=20)
    owned: bool = False


@router.post("/api/local/editions/{edition_id}/volumes", dependencies=Auth, status_code=201)
def add_local_volume(edition_id: str, values: AddVolumeInput):
    return _guard(library.add_volume, edition_id, values.number, values.release_date, values.isbn, values.owned)


@router.delete("/api/local/series/{series_id}", dependencies=Auth)
def delete_local_series(series_id: str):
    _guard(library.delete_local_series, series_id)
    return {"status": "ok"}


@router.post("/api/series/{series_id}/remove", dependencies=Auth)
def remove_series(series_id: str):
    return library.remove_from_collection(series_id)


@router.post("/api/series/{series_id}/restore", dependencies=Auth)
def restore_series(series_id: str):
    library.restore_to_collection(series_id)
    return {"status": "ok"}


@router.get("/api/isbn/{isbn}/identify", dependencies=Auth)
def identify_isbn(isbn: str):
    return {"result": library.isbn_lookup(isbn)}


# ---- connecteurs, import / export --------------------------------------------------------
@router.get("/api/sources", dependencies=Auth)
def sources():
    with db.session() as connection:
        imports = [dict(r) for r in connection.execute("SELECT * FROM imports ORDER BY id DESC LIMIT 10")]
        counts = {
            "mangacollec_follows": connection.execute("SELECT COUNT(*) FROM follows").fetchone()[0],
            "mangacollec_possessions": connection.execute("SELECT COUNT(*) FROM possessions").fetchone()[0],
            "local_follows": connection.execute("SELECT COUNT(*) FROM local_follows WHERE following=1").fetchone()[0],
            "local_possessions": connection.execute("SELECT COUNT(*) FROM local_possessions WHERE owned=1").fetchone()[0],
            "local_series": connection.execute("SELECT COUNT(*) FROM series WHERE id LIKE 'local-%'").fetchone()[0],
        }
        enabled = library.mangacollec_enabled(connection)
        last = db.get_meta(connection, "last_collection_sync")
    return {"mangacollec": {"user": runtime.mangacollec_user(), "enabled": enabled, "last_sync": last},
            "counts": counts, "imports": imports}


class ToggleInput(BaseModel):
    enabled: bool


@router.put("/api/sources/mangacollec", dependencies=Auth)
def toggle_mangacollec(values: ToggleInput):
    library.set_mangacollec_enabled(values.enabled)
    return {"status": "ok"}


@router.post("/api/sources/mangacollec/adopt", dependencies=Auth)
def adopt():
    return library.adopt_mangacollec()


async def _body(request, limit_mb):
    """Corps de requête borné (imports, restauration) : 413 au-delà."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit_mb * 1_000_000:
        raise HTTPException(status_code=413, detail=f"Fichier trop volumineux ({limit_mb} Mo au maximum).")
    body = await request.body()
    if len(body) > limit_mb * 1_000_000:
        raise HTTPException(status_code=413, detail=f"Fichier trop volumineux ({limit_mb} Mo au maximum).")
    return body


@router.post("/api/import/csv", dependencies=Auth)
async def import_csv(request: Request, create: bool = True, name: str = "CSV", preview: bool = False, allow_unown: bool = False):
    text = (await _body(request, 10)).decode("utf-8-sig", errors="replace")
    return _guard(library.import_rows, library.rows_from_csv(text), create, name[:80], preview, allow_unown)


@router.post("/api/import/xlsx", dependencies=Auth)
async def import_xlsx(request: Request, create: bool = True, name: str = "Excel", preview: bool = False, allow_unown: bool = False):
    body = await _body(request, 20)
    try:
        rows = library.rows_from_xlsx(body)
    except Exception as error:  # noqa: BLE001 - fichier non Excel
        raise HTTPException(status_code=422, detail="Fichier Excel illisible (.xlsx attendu).") from error
    return _guard(library.import_rows, rows, create, name[:80], preview, allow_unown)


class IsbnListInput(BaseModel):
    text: str = Field(min_length=10, max_length=200000)


@router.post("/api/import/isbn", dependencies=Auth)
def import_isbn(values: IsbnListInput, preview: bool = False):
    return library.import_isbns(values.text, preview=preview)


@router.get("/api/export/collection.csv", dependencies=Auth)
def export_collection():
    return Response(library.rows_to_csv(library.export_rows()), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="ma-collection-manga-{timeutil.today()}.csv"'})


# ---- propagation assistée -----------------------------------------------------------------
@router.get("/api/outbox", dependencies=Auth)
def outbox():
    return library.outbox_items()


class OutboxDoneInput(BaseModel):
    tool: Optional[str] = Field(default=None, max_length=40)


@router.post("/api/outbox/{item_id}/done", dependencies=Auth)
def outbox_done(item_id: int, values: OutboxDoneInput):
    _guard(library.outbox_done, item_id, values.tool)
    return {"status": "ok"}
